"""Portable PKCS#12 certificate inspection for fiscal preview settings."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.serialization.pkcs12 import load_key_and_certificates


def inspect_pfx_certificate(pfx_path: Path, password: str) -> dict[str, Any]:
    """Validate a PFX/P12 and return its public metadata."""
    try:
        private_key, cert, _ = load_key_and_certificates(pfx_path.read_bytes(), password.encode("utf-8"))
    except (OSError, ValueError) as exc:
        raise ValueError("Não foi possível abrir o certificado .pfx/.p12. Verifique o arquivo e a senha.") from exc
    if cert is None or private_key is None:
        raise ValueError("O certificado precisa conter uma chave privada.")
    return {
        "subject": cert.subject.rfc4514_string(),
        "issuer": cert.issuer.rfc4514_string(),
        "serial": str(cert.serial_number),
        "thumbprint": cert.fingerprint(hashes.SHA1()).hex().upper(),
        "valid_until": cert.not_valid_after.strftime("%Y-%m-%d %H:%M:%S"),
        "has_private_key": True,
    }
