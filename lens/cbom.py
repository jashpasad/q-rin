"""Harvest Lens: emit findings as a CycloneDX 1.6 cryptography bill of materials (CBOM)."""
import uuid
import datetime


def _props(d):
    return [{"name": f"qrin:{k}", "value": str(v)} for k, v in d.items()]


def build(tls_assets, pgp_assets, cert_assets):
    comps = []
    for a in tls_assets:
        comps.append({
            "type": "cryptographic-asset",
            "bom-ref": f"tls:{a['system']}:{a['key_exchange']}",
            "name": f"TLS {a['tls_version']} key exchange {a['key_exchange']} ({a['system']})",
            "cryptoProperties": {
                "assetType": "protocol",
                "protocolProperties": {
                    "type": "tls", "version": a["tls_version"],
                    "cipherSuites": [{"name": a["cipher_suite"]}],
                },
            },
            "properties": _props({
                "system": a["system"], "keyExchange": a["key_exchange"], "kexClass": a["kex_class"],
                "quantumVulnerable": a["quantum_vulnerable"], "sessions": a["sessions"],
                "finding": a["finding"]}),
        })
    for a in pgp_assets:
        alg = ",".join(r["algorithm"] for r in a["recipients"]) or "passphrase"
        comps.append({
            "type": "cryptographic-asset",
            "bom-ref": f"pgp:{a['file']}",
            "name": f"OpenPGP session-key protection {alg} ({a['file']})",
            "cryptoProperties": {"assetType": "related-crypto-material",
                                 "relatedCryptoMaterialProperties": {"type": "ciphertext"}},
            "properties": _props({"system": a["system"], "keyWrap": alg,
                                  "quantumVulnerable": a["quantum_vulnerable"], "finding": a["finding"]}),
        })
    for a in cert_assets:
        comps.append({
            "type": "cryptographic-asset",
            "bom-ref": f"cert:{a['file']}",
            "name": f"X.509 certificate {a['subject']}",
            "cryptoProperties": {"assetType": "certificate",
                                 "certificateProperties": {"subjectName": a["subject"],
                                                           "notValidAfter": a["not_after"] + "T00:00:00Z"}},
            "properties": _props({"publicKey": a["public_key"], "signatureAlgorithm": a["signature_algorithm"],
                                  "quantumVulnerableSignature": a["quantum_vulnerable_signature"]}),
        })
    return {
        "bomFormat": "CycloneDX", "specVersion": "1.6",
        "serialNumber": f"urn:uuid:{uuid.uuid4()}", "version": 1,
        "metadata": {"timestamp": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                     "tools": {"components": [{"type": "application", "name": "Q-RIN Harvest Lens", "version": "0.1"}]}},
        "components": comps,
    }
