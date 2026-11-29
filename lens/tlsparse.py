"""Harvest Lens: passive TLS handshake classifier.

Reads the cleartext part of a TLS handshake (ClientHello, ServerHello and, for
TLS 1.2, ServerKeyExchange) from captured byte streams and reports which key
exchange was negotiated. Nothing is decrypted: in TLS 1.3 the negotiated group
travels in the clear in the key_share extension; in TLS 1.2 it is in the
cipher suite and the ServerKeyExchange message.
"""
import struct

# IANA TLS Supported Groups registry (subset)
GROUPS = {
    0x0017: ("secp256r1", "classical"),
    0x0018: ("secp384r1", "classical"),
    0x0019: ("secp521r1", "classical"),
    0x001D: ("x25519", "classical"),
    0x001E: ("x448", "classical"),
    0x0100: ("ffdhe2048", "classical"),
    0x0101: ("ffdhe3072", "classical"),
    0x0102: ("ffdhe4096", "classical"),
    0x0200: ("MLKEM512", "pqc"),
    0x0201: ("MLKEM768", "pqc"),
    0x0202: ("MLKEM1024", "pqc"),
    0x11EB: ("SecP256r1MLKEM768", "hybrid"),
    0x11EC: ("X25519MLKEM768", "hybrid"),
    0x11ED: ("SecP384r1MLKEM1024", "hybrid"),
    0x6399: ("X25519Kyber768Draft00", "hybrid-draft"),
}
# TLS 1.2 cipher suites with static RSA key transport (no forward secrecy)
RSA_KEX_SUITES = {0x002F, 0x0035, 0x003C, 0x003D, 0x009C, 0x009D}
SUITE_NAMES = {
    0x1301: "TLS_AES_128_GCM_SHA256", 0x1302: "TLS_AES_256_GCM_SHA384",
    0x1303: "TLS_CHACHA20_POLY1305_SHA256",
    0x009C: "TLS_RSA_WITH_AES_128_GCM_SHA256", 0x009D: "TLS_RSA_WITH_AES_256_GCM_SHA384",
    0x002F: "TLS_RSA_WITH_AES_128_CBC_SHA", 0x0035: "TLS_RSA_WITH_AES_256_CBC_SHA",
    0xC02F: "TLS_ECDHE_RSA_WITH_AES_128_GCM_SHA256", 0xC030: "TLS_ECDHE_RSA_WITH_AES_256_GCM_SHA384",
    0xC02B: "TLS_ECDHE_ECDSA_WITH_AES_128_GCM_SHA256", 0xC02C: "TLS_ECDHE_ECDSA_WITH_AES_256_GCM_SHA384",
}
HRR_RANDOM = bytes.fromhex("CF21AD74E59A6111BE1D8C021E65B891C2A211167ABB8C5E079E09E2C8A8339C")


def group_name(g):
    return GROUPS.get(g, (f"0x{g:04x}", "unknown"))[0]


def group_class(g):
    return GROUPS.get(g, ("", "unknown"))[1]


def handshake_messages(stream: bytes, max_records=64):
    """Yield (type, body) for handshake messages in a TLS byte stream, stopping
    at the first encrypted or non-handshake record after the hellos."""
    buf, i, n = b"", 0, 0
    while i + 5 <= len(stream) and n < max_records:
        ctype, ver, length = stream[i], struct.unpack(">H", stream[i+1:i+3])[0], struct.unpack(">H", stream[i+3:i+5])[0]
        frag = stream[i+5:i+5+length]
        i += 5 + length
        n += 1
        if ctype == 20:          # change_cipher_spec (middlebox compat in TLS 1.3)
            continue
        if ctype != 22:          # application data / alert: stop
            break
        buf += frag
        while len(buf) >= 4:
            htype = buf[0]
            hlen = int.from_bytes(buf[1:4], "big")
            if len(buf) < 4 + hlen:
                break
            yield htype, buf[4:4+hlen]
            buf = buf[4+hlen:]


def _extensions(body, p):
    exts = {}
    if p + 2 > len(body):
        return exts
    total = struct.unpack(">H", body[p:p+2])[0]
    p += 2
    end = p + total
    while p + 4 <= end:
        et, el = struct.unpack(">HH", body[p:p+4])
        exts[et] = body[p+4:p+4+el]
        p += 4 + el
    return exts


def parse_client_hello(body):
    p = 2 + 32
    sid = body[p]; p += 1 + sid
    cs_len = struct.unpack(">H", body[p:p+2])[0]; p += 2
    suites = [struct.unpack(">H", body[p+k:p+k+2])[0] for k in range(0, cs_len, 2)]
    p += cs_len
    comp = body[p]; p += 1 + comp
    exts = _extensions(body, p)
    out = {"cipher_suites": suites, "supported_groups": [], "key_share_groups": [], "versions": [], "sni": None}
    if 0x000A in exts:
        e = exts[0x000A]
        out["supported_groups"] = [struct.unpack(">H", e[2+k:4+k])[0] for k in range(0, struct.unpack(">H", e[:2])[0], 2)]
    if 0x0033 in exts:
        e = exts[0x0033]; q = 2
        while q + 4 <= len(e):
            g, kl = struct.unpack(">HH", e[q:q+4])
            out["key_share_groups"].append((g, kl))
            q += 4 + kl
    if 0x002B in exts:
        e = exts[0x002B]
        out["versions"] = [struct.unpack(">H", e[1+k:3+k])[0] for k in range(0, e[0], 2)]
    if 0x0000 in exts:
        e = exts[0x0000]
        try:
            nl = struct.unpack(">H", e[3:5])[0]
            out["sni"] = e[5:5+nl].decode()
        except Exception:
            pass
    return out


def parse_server_hello(body):
    legacy = struct.unpack(">H", body[:2])[0]
    rnd = body[2:34]
    p = 34
    sid = body[p]; p += 1 + sid
    suite = struct.unpack(">H", body[p:p+2])[0]; p += 2 + 1
    exts = _extensions(body, p)
    out = {"cipher_suite": suite, "version": legacy, "group": None, "server_share_len": None,
           "hrr": rnd == HRR_RANDOM}
    if 0x002B in exts:
        out["version"] = struct.unpack(">H", exts[0x002B][:2])[0]
    if 0x0033 in exts:
        e = exts[0x0033]
        out["group"] = struct.unpack(">H", e[:2])[0]
        if len(e) >= 4:
            out["server_share_len"] = struct.unpack(">H", e[2:4])[0]
    return out


def parse_server_key_exchange(body):
    # ECDHE: curve_type(1)=3 named_curve, named_curve(2)
    if body and body[0] == 3:
        return struct.unpack(">H", body[1:3])[0]
    return None


def classify_session(c2s: bytes, s2c: bytes):
    """Return a dict describing the key exchange of one TLS connection."""
    ch = sh = None
    ske_group = None
    for t, b in handshake_messages(c2s):
        if t == 1:
            ch = parse_client_hello(b)   # keep last (after HelloRetryRequest)
    for t, b in handshake_messages(s2c):
        if t == 2:
            sh = parse_server_hello(b)
            if sh["hrr"]:
                continue
        elif t == 12:
            ske_group = parse_server_key_exchange(b)
    r = {"ok": ch is not None and sh is not None}
    if not r["ok"]:
        return r
    ver = sh["version"]
    r["tls_version"] = {0x0304: "1.3", 0x0303: "1.2", 0x0302: "1.1", 0x0301: "1.0"}.get(ver, hex(ver))
    r["cipher_suite"] = SUITE_NAMES.get(sh["cipher_suite"], f"0x{sh['cipher_suite']:04x}")
    r["sni"] = ch["sni"]
    r["client_offered_groups"] = [group_name(g) for g in ch["supported_groups"]]
    r["client_offered_pq"] = any(group_class(g) in ("hybrid", "pqc") for g in ch["supported_groups"])
    if ver == 0x0304:
        g = sh["group"]
        r["key_exchange"] = group_name(g)
        cls = group_class(g)
    elif sh["cipher_suite"] in RSA_KEX_SUITES:
        r["key_exchange"] = "RSA key transport"
        cls = "static-rsa"
    else:
        r["key_exchange"] = group_name(ske_group) if ske_group is not None else "unknown"
        cls = group_class(ske_group) if ske_group is not None else "unknown"
    r["kex_class"] = cls
    r["quantum_vulnerable"] = cls in ("classical", "static-rsa", "unknown")
    r["forward_secret"] = cls != "static-rsa"
    if r["quantum_vulnerable"] and r["client_offered_pq"]:
        r["finding"] = "client offered post-quantum key exchange but server chose classical: server-side fix"
    elif r["quantum_vulnerable"]:
        r["finding"] = "client offered only classical groups: client or library upgrade needed"
    else:
        r["finding"] = "post-quantum hybrid negotiated"
    if cls == "static-rsa":
        r["finding"] = "static RSA key transport: one future break of the server key decrypts every recorded session"
    return r
