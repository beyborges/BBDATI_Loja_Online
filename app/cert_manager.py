"""PKCS#12 inspection and private certificate-password storage."""

from __future__ import annotations

import base64
import ctypes
from ctypes import wintypes
import os
from pathlib import Path
from typing import Any

from cryptography.hazmat.primitives import hashes
from cryptography.fernet import Fernet, InvalidToken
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


class _DATA_BLOB(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_byte))]


def _linux_secret_key() -> bytes:
    """Use a persistent, service-owned key outside the web document root."""
    from app.database import current_db_path

    path = Path(os.environ.get("MODAFISCAL_CERT_KEY_PATH", str(current_db_path().parent / "certs" / "password.key")))
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        pass
    else:
        with os.fdopen(fd, "wb") as handle:
            handle.write(Fernet.generate_key())
    if path.stat().st_mode & 0o077:
        raise RuntimeError("A chave do certificado deve ter permissões 0600.")
    return path.read_bytes()


def protect_cert_password(password: str) -> str:
    """Encrypt with DPAPI on Windows or a private persistent key on Linux."""
    if not password:
        return ""
    if os.name != "nt":
        return "fernet:" + Fernet(_linux_secret_key()).encrypt(password.encode("utf-8")).decode("ascii")
    raw = password.encode("utf-8")
    buf = ctypes.create_string_buffer(raw, len(raw))
    in_blob = _DATA_BLOB(len(raw), ctypes.cast(buf, ctypes.POINTER(ctypes.c_byte)))
    out_blob = _DATA_BLOB()
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    if not crypt32.CryptProtectData(ctypes.byref(in_blob), "ModaFiscalCert", None, None, None, 0, ctypes.byref(out_blob)):
        return ""
    try:
        encrypted = ctypes.string_at(out_blob.pbData, out_blob.cbData)
        return "dpapi:" + base64.b64encode(encrypted).decode("ascii")
    finally:
        kernel32.LocalFree(out_blob.pbData)


def unprotect_cert_password(stored: str) -> str:
    """Decrypt a password protected on this server."""
    if stored.startswith("fernet:") and os.name != "nt":
        try:
            return Fernet(_linux_secret_key()).decrypt(stored[7:].encode("ascii")).decode("utf-8")
        except (InvalidToken, ValueError):
            return ""
    if not stored or not stored.startswith("dpapi:") or os.name != "nt":
        return ""
    raw = base64.b64decode(stored[6:].encode("ascii"))
    buf = ctypes.create_string_buffer(raw, len(raw))
    in_blob = _DATA_BLOB(len(raw), ctypes.cast(buf, ctypes.POINTER(ctypes.c_byte)))
    out_blob = _DATA_BLOB()
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    if not crypt32.CryptUnprotectData(ctypes.byref(in_blob), None, None, None, None, 0, ctypes.byref(out_blob)):
        return ""
    try:
        decrypted = ctypes.string_at(out_blob.pbData, out_blob.cbData)
        return decrypted.decode("utf-8")
    finally:
        kernel32.LocalFree(out_blob.pbData)
