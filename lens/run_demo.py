"""Harvest Lens v0.1 end-to-end demo on a mini bank twin.

1. Stand up TLS endpoints (classical, hybrid post-quantum, static-RSA TLS 1.2)
   and an archive of OpenPGP-encrypted files.
2. Drive a mixed client population through passive taps.
3. Classify every handshake, file and certificate without decrypting anything,
   and write a CycloneDX 1.6 CBOM.
4. Price each system's harvest-debt rate with the Q-RIN engine and rank fixes.
5. Apply the top-ranked fix, re-scan, and measure the change.

Debt parameters (volumes, values, harvest probabilities, effort) are synthetic.
The cryptographic findings are measured from real handshakes and real files.
"""
import asyncio, base64, glob, json, os, shutil, subprocess, sys, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "simulation"))
import tlsparse, pgpparse, x509scan, cbom
from tap import Tap
from harvest_debt_sim import F, SCENARIOS, CLASSES

WORK = os.path.join(HERE, "work")
OUT = os.path.join(HERE, "output")

SYSTEMS = {
    # name: tls port, server groups, tls version, debt parameters (synthetic)
    "netbanking":     dict(port=9441, groups="X25519:P-256", tls="1.3", cls="PAY", vol=3000, h=0.9, effort=2,
                           clients=dict(modern=6, legacy=2)),
    "upi-gateway":    dict(port=9442, groups="X25519MLKEM768:X25519", tls="1.3", cls="CRED", vol=20000, h=0.4, effort=6,
                           clients=dict(modern=6, legacy=2)),
    "partner-h2h":    dict(port=9443, groups="X25519:P-256", tls="1.2", ciphers="AES128-GCM-SHA256", cls="KYC",
                           vol=500, h=0.6, effort=5, clients=dict(modern=4, legacy=0)),
    "dc-replication": dict(port=9444, groups="P-256", tls="1.3", cls="KYC", vol=30000, h=0.15, effort=5,
                           clients=dict(modern=4, legacy=0)),
}
ARCHIVE = dict(name="sftp-archive", cls="KYC", stock=50000, p=0.005, effort=3)


def sh(cmd, **kw):
    return subprocess.run(cmd, shell=True, check=True, capture_output=True, text=True, **kw)


def make_material():
    os.makedirs(WORK, exist_ok=True)
    sh(f"openssl req -x509 -newkey rsa:2048 -nodes -keyout {WORK}/rsa.key -out {WORK}/rsa.crt -days 825 -subj '/CN=netbanking.bank.test'")
    sh(f"openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes -keyout {WORK}/ec.key -out {WORK}/ec.crt -days 825 -subj '/CN=api.bank.test'")
    # OpenPGP archive: RSA-3072 and Curve25519 recipients, plus one passphrase-only file
    gh = os.path.join(WORK, "gnupg"); shutil.rmtree(gh, ignore_errors=True); os.makedirs(gh, mode=0o700)
    env = dict(os.environ, GNUPGHOME=gh)
    sh("gpg --batch --pinentry-mode loopback --passphrase '' --quick-gen-key 'Bank Batch <batch@bank.test>' rsa3072 encr never", env=env)
    sh("gpg --batch --pinentry-mode loopback --passphrase '' --quick-gen-key 'Partner <ops@partner.test>' ed25519 cert never", env=env)
    fpr = [l.split(":")[9] for l in sh("gpg --batch --with-colons --list-keys ops@partner.test", env=env).stdout.splitlines() if l.startswith("fpr")][0]
    sh(f"gpg --batch --pinentry-mode loopback --passphrase '' --quick-add-key {fpr} cv25519 encr never", env=env)
    arc = os.path.join(WORK, "sftp-archive"); shutil.rmtree(arc, ignore_errors=True); os.makedirs(arc)
    files = [("salary_batch_2024_03.csv", "batch@bank.test"), ("salary_batch_2024_04.csv", "batch@bank.test"),
             ("ckyc_upload_0412.zip", "batch@bank.test"), ("nach_mandates_q1.txt", "batch@bank.test"),
             ("partner_settlement_0331.csv", "ops@partner.test"), ("partner_settlement_0430.csv", "ops@partner.test")]
    for fn, rcpt in files:
        src = os.path.join(WORK, fn)
        open(src, "w").write("synthetic test record\n" * 50)
        sh(f"gpg --batch --yes --trust-model always -r {rcpt} -o {arc}/{fn}.gpg -e {src}", env=env)
    src = os.path.join(WORK, "board_minutes.txt"); open(src, "w").write("synthetic\n")
    sh(f"gpg --batch --yes --pinentry-mode loopback --passphrase test --symmetric --cipher-algo AES256 -o {arc}/board_minutes.txt.gpg {src}", env=env)
    return arc


def server_cfg(overrides=None):
    cfg = []
    for n, s in SYSTEMS.items():
        groups = (overrides or {}).get(n, s["groups"])
        c = dict(name=n, port=s["port"], groups=groups, tls=s["tls"], key=f"{WORK}/rsa.key", cert=f"{WORK}/rsa.crt")
        if s.get("ciphers"):
            c["ciphers"] = s["ciphers"]
        cfg.append(c)
    return cfg


async def run_phase(tag, overrides=None):
    capdir = os.path.join(WORK, f"captures_{tag}"); shutil.rmtree(capdir, ignore_errors=True)
    srv = subprocess.Popen(["node", os.path.join(HERE, "testbed", "servers.js"), json.dumps(server_cfg(overrides))],
                           stdout=subprocess.PIPE, text=True)
    assert srv.stdout.readline().strip() == "ready"
    taps = [Tap(n, s["port"] + 1000, s["port"], capdir) for n, s in SYSTEMS.items()]
    servers = [await t.start() for t in taps]
    jobs = [dict(port=s["port"] + 1000, sni=f"{n}.bank.test", **s["clients"]) for n, s in SYSTEMS.items()]
    proc = await asyncio.create_subprocess_exec("node", os.path.join(HERE, "testbed", "clients.js"), json.dumps(jobs),
                                                stdout=asyncio.subprocess.PIPE)
    await proc.communicate()
    await asyncio.sleep(0.5)
    for s in servers:
        s.close()
    srv.terminate()
    return capdir


def scan_tls(capdir):
    per = {}
    for fn in sorted(glob.glob(os.path.join(capdir, "*.json"))):
        rec = json.load(open(fn))
        r = tlsparse.classify_session(base64.b64decode(rec["c2s"]), base64.b64decode(rec["s2c"]))
        if r.get("ok"):
            per.setdefault(rec["system"], []).append(r)
    return per


def summarise_tls(per):
    assets, shares = [], {}
    for sysname, sess in per.items():
        shares[sysname] = sum(s["quantum_vulnerable"] for s in sess) / len(sess)
        groups = {}
        for s in sess:
            groups.setdefault((s["tls_version"], s["key_exchange"], s["kex_class"], s["cipher_suite"],
                               s["quantum_vulnerable"], s["finding"]), []).append(s)
        for (v, kx, cl, cs, qv, fd), lst in groups.items():
            assets.append(dict(system=sysname, tls_version=v, key_exchange=kx, kex_class=cl, cipher_suite=cs,
                               quantum_vulnerable=qv, finding=fd, sessions=len(lst)))
    return assets, shares


def scan_archive(arc):
    out = []
    for fn in sorted(glob.glob(os.path.join(arc, "*.gpg"))):
        r = pgpparse.inspect(open(fn, "rb").read())
        if r:
            r.update(file=os.path.basename(fn), system=ARCHIVE["name"])
            out.append(r)
    return out


def scan_certs():
    out = []
    for fn in [f"{WORK}/rsa.crt", f"{WORK}/ec.crt"]:
        for c in x509scan.inspect_pem(open(fn, "rb").read()):
            c["file"] = os.path.basename(fn)
            out.append(c)
    return out


def fbar(L):
    return sum(SCENARIOS[s]["weight"] * float(F(L, s)) for s in SCENARIOS)


def ledger(shares, arc_share):
    rows = []
    for n, s in SYSTEMS.items():
        L, v = CLASSES[s["cls"]]
        r_full = s["vol"] * v * s["h"]
        rate = r_full * shares.get(n, 0) * fbar(L)
        rows.append(dict(system=n, data_class=s["cls"], vulnerable_share=shares.get(n, 0),
                         debt_rate=rate, effort=s["effort"], ratio=rate / s["effort"]))
    L, v = CLASSES[ARCHIVE["cls"]]
    rate = ARCHIVE["stock"] * v * ARCHIVE["p"] * arc_share * fbar(L)
    rows.append(dict(system=ARCHIVE["name"], data_class=ARCHIVE["cls"], vulnerable_share=arc_share,
                     debt_rate=rate, effort=ARCHIVE["effort"], ratio=rate / ARCHIVE["effort"]))
    rows.sort(key=lambda r: -r["ratio"])
    return rows


def main():
    global OUT
    scale = int(os.environ.get("LENS_SCALE", "1"))
    if scale > 1:
        for s in SYSTEMS.values():
            s["clients"] = {k: v * scale for k, v in s["clients"].items()}
        OUT = os.path.join(HERE, "output", f"scale{scale}")
    os.makedirs(OUT, exist_ok=True)
    t0 = time.time()
    arc = make_material()
    cap_before = asyncio.run(run_phase("before"))
    per = scan_tls(cap_before)
    tls_assets, shares = summarise_tls(per)
    pgp = scan_archive(arc)
    certs = scan_certs()
    arc_share = sum(p["quantum_vulnerable"] for p in pgp) / len(pgp)
    bom = cbom.build(tls_assets, pgp, certs)
    json.dump(bom, open(os.path.join(OUT, "cbom_before.json"), "w"), indent=1)
    led_before = ledger(shares, arc_share)

    # apply the top-ranked fix: enable hybrid ML-KEM on that endpoint, re-scan
    top = led_before[0]["system"]
    overrides = {top: "X25519MLKEM768:" + SYSTEMS[top]["groups"]} if top in SYSTEMS else {}
    cap_after = asyncio.run(run_phase("after", overrides))
    per_after = scan_tls(cap_after)
    tls_after, shares_after = summarise_tls(per_after)
    json.dump(cbom.build(tls_after, pgp, certs), open(os.path.join(OUT, "cbom_after.json"), "w"), indent=1)
    led_after = ledger(shares_after, arc_share)

    total_b = sum(r["debt_rate"] for r in led_before)
    total_a = sum(r["debt_rate"] for r in led_after)
    sessions = sum(len(v) for v in per.values()) + sum(len(v) for v in per_after.values())
    res = dict(runtime_s=round(time.time() - t0, 1), sessions_classified=sessions,
               files_inspected=len(pgp), certificates=len(certs),
               tls_assets=tls_assets, tls_assets_after=tls_after, pgp=pgp, certs=certs,
               ledger_before=led_before, ledger_after=led_after, fixed=top,
               total_rate_before=total_b, total_rate_after=total_a,
               reduction=1 - total_a / total_b, cbom_components=len(bom["components"]))
    json.dump(res, open(os.path.join(OUT, "demo_results.json"), "w"), indent=1)

    print(f"Sessions classified: {sessions}   PGP files: {len(pgp)}   certificates: {len(certs)}   runtime {res['runtime_s']}s")
    print("\nTLS findings (before):")
    for a in tls_assets:
        print(f"  {a['system']:15s} TLS {a['tls_version']}  {a['key_exchange']:18s} x{a['sessions']}  vuln={a['quantum_vulnerable']}  {a['finding']}")
    print("\nArchive:")
    for p in pgp:
        print(f"  {p['file']:32s} {','.join(r['algorithm'] for r in p['recipients']) or 'passphrase':12s} vuln={p['quantum_vulnerable']}")
    print("\nCertificates:")
    for c in certs:
        print(f"  {c['subject']:25s} {c['public_key']:16s} {c['signature_algorithm']}")
    print("\nLedger before (ranked by debt rate / effort):")
    for r in led_before:
        print(f"  {r['system']:15s} {r['data_class']:5s} vuln share {r['vulnerable_share']:.0%}  rate {r['debt_rate']:9.0f}  effort {r['effort']}  ratio {r['ratio']:8.0f}")
    print(f"\nFix applied: hybrid ML-KEM on {top}")
    for r in led_after:
        print(f"  {r['system']:15s} vuln share {r['vulnerable_share']:.0%}  rate {r['debt_rate']:9.0f}")
    print(f"\nTotal debt rate {total_b:.0f} -> {total_a:.0f} units/month  ({res['reduction']:.0%} lower)")


if __name__ == "__main__":
    main()
