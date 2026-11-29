"""Harvest Lens: certificate inspector (signature risk, i.e. "trust now, forge later")."""
from cryptography import x509
from cryptography.hazmat.primitives.asymmetric import rsa, ec, ed25519, ed448


def inspect_pem(pem: bytes):
    out = []
    for cert in x509.load_pem_x509_certificates(pem):
        pk = cert.public_key()
        if isinstance(pk, rsa.RSAPublicKey):
            alg, cls = f"RSA-{pk.key_size}", "classical"
        elif isinstance(pk, ec.EllipticCurvePublicKey):
            alg, cls = f"ECDSA-{pk.curve.name}", "classical"
        elif isinstance(pk, (ed25519.Ed25519PublicKey, ed448.Ed448PublicKey)):
            alg, cls = type(pk).__name__.replace("PublicKey", ""), "classical"
        else:
            alg, cls = type(pk).__name__, "pqc-or-other"
        out.append({
            "subject": cert.subject.rfc4514_string(),
            "public_key": alg,
            "signature_algorithm": cert.signature_algorithm_oid._name,
            "not_after": cert.not_valid_after_utc.date().isoformat(),
            "quantum_vulnerable_signature": cls == "classical",
        })
    return out
