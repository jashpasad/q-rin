"""Harvest Lens: OpenPGP header inspector.

Reads only packet headers of encrypted files (RFC 4880 / RFC 9580) to find how
the session key is protected. No decryption, no private keys needed.
"""
import base64
import re

PK_ALGOS = {
    1: ("RSA", "classical"), 2: ("RSA (encrypt-only)", "classical"),
    16: ("ElGamal", "classical"), 18: ("ECDH", "classical"),
    25: ("X25519", "classical"), 26: ("X448", "classical"),
    # draft-ietf-openpgp-pqc composite KEMs
    35: ("ML-KEM-768+X25519", "hybrid"), 36: ("ML-KEM-1024+X448", "hybrid"),
}


def _dearmor(data: bytes) -> bytes:
    if b"-----BEGIN PGP" not in data:
        return data
    text = data.decode("ascii", "ignore")
    body = re.split(r"\r?\n\r?\n", text.split("-----BEGIN PGP", 1)[1], maxsplit=1)[1]
    body = body.split("-----END PGP", 1)[0]
    lines = [l for l in body.strip().splitlines() if l and not l.startswith("=")]
    return base64.b64decode("".join(lines))


def packets(data: bytes, limit=16):
    i, n = 0, 0
    while i < len(data) and n < limit:
        h = data[i]
        if not h & 0x80:
            return
        if h & 0x40:  # new format
            tag = h & 0x3F
            l0 = data[i+1]
            if l0 < 192:
                ln, hl = l0, 2
            elif l0 < 224:
                ln, hl = ((l0 - 192) << 8) + data[i+2] + 192, 3
            elif l0 == 255:
                ln, hl = int.from_bytes(data[i+2:i+6], "big"), 6
            else:  # partial body length: header only is enough for us
                ln, hl = 1 << (l0 & 0x1F), 2
        else:
            tag = (h >> 2) & 0x0F
            lt = h & 3
            if lt == 0:
                ln, hl = data[i+1], 2
            elif lt == 1:
                ln, hl = int.from_bytes(data[i+1:i+3], "big"), 3
            elif lt == 2:
                ln, hl = int.from_bytes(data[i+1:i+5], "big"), 5
            else:
                ln, hl = len(data) - i - 1, 1
        yield tag, data[i+hl:i+hl+ln]
        i += hl + ln
        n += 1


def inspect(data: bytes):
    data = _dearmor(data)
    recips, sym = [], 0
    for tag, body in packets(data):
        if tag == 1 and body:          # Public-Key Encrypted Session Key
            ver = body[0]
            if ver == 3:
                algo = body[9]
            elif ver == 6:
                flen = body[1]
                algo = body[2 + flen]
            else:
                algo = None
            name, cls = PK_ALGOS.get(algo, (f"algo {algo}", "unknown"))
            recips.append({"algorithm": name, "class": cls})
        elif tag == 3:                 # Symmetric-Key Encrypted Session Key (passphrase)
            sym += 1
        elif tag in (18, 20):          # encrypted data starts: headers done
            break
    if not recips and not sym:
        return None
    vulnerable = any(r["class"] in ("classical", "unknown") for r in recips)
    return {
        "recipients": recips, "passphrase_keys": sym, "quantum_vulnerable": vulnerable,
        "finding": ("session key wrapped with quantum-vulnerable public key: harvestable" if vulnerable
                    else "symmetric or post-quantum key protection only"),
    }
