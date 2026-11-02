"""Verificación en dos pasos: códigos TOTP (RFC 6238, compatibles con Google Authenticator, Microsoft
Authenticator, Authy…) y códigos de recuperación de un solo uso.

- El secreto TOTP se guarda cifrado (Fernet). La clave es CREDENTIALS_ENCRYPTION_KEY o, si no existe, una
  derivada de SECRET_KEY con HKDF. Cambiar SECRET_KEY sin definir CREDENTIALS_ENCRYPTION_KEY invalida la 2FA.
- Un mismo código no se acepta dos veces (se guarda el último paso de 30 s usado).
- Los códigos de recuperación solo se guardan como hash SHA-256 (tienen 50 bits aleatorios: no se adivinan).
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import struct
import time
from urllib.parse import quote

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from app.core.crypto import SecretBox

STEP = 30
DIGITS = 6
WINDOW = 1  # acepta el código anterior y el siguiente (relojes desfasados hasta 30 s)
ISSUER = "StockPilot AI"
RECOVERY_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # sin 0/O ni 1/I


def new_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii")


def _code(secret: str, step: int) -> str:
    key = base64.b32decode(secret, casefold=True)
    digest = hmac.new(key, struct.pack(">Q", step), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    value = struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF
    return str(value % 10**DIGITS).zfill(DIGITS)


def current_step(now: float | None = None) -> int:
    return int((time.time() if now is None else now) // STEP)


def verify_totp(secret: str, code: str, last_step: int | None, now: float | None = None) -> int | None:
    """Devuelve el paso aceptado (para impedir reutilizarlo) o None."""
    code = "".join(ch for ch in (code or "") if ch.isdigit())
    if len(code) != DIGITS:
        return None
    base = current_step(now)
    for step in range(base - WINDOW, base + WINDOW + 1):
        if last_step is not None and step <= last_step:
            continue
        if hmac.compare_digest(_code(secret, step), code):
            return step
    return None


def otpauth_uri(secret: str, account: str) -> str:
    label = quote(f"{ISSUER}:{account}")
    return f"otpauth://totp/{label}?secret={secret}&issuer={quote(ISSUER)}&algorithm=SHA1&digits={DIGITS}&period={STEP}"


def format_secret(secret: str) -> str:
    """Para escribirlo a mano en la app: grupos de 4."""
    return " ".join(secret[i : i + 4] for i in range(0, len(secret), 4))


def new_recovery_codes(n: int = 10) -> list[str]:
    def one() -> str:
        raw = "".join(secrets.choice(RECOVERY_ALPHABET) for _ in range(10))
        return f"{raw[:5]}-{raw[5:]}"

    return [one() for _ in range(n)]


def _normalize_recovery(code: str) -> str:
    return "".join(ch for ch in (code or "").upper() if ch in RECOVERY_ALPHABET)


def hash_recovery(code: str) -> str:
    return hashlib.sha256(_normalize_recovery(code).encode()).hexdigest()


def looks_like_recovery(code: str) -> bool:
    return len(_normalize_recovery(code)) == 10


def consume_recovery(hashes: list[str], code: str) -> list[str] | None:
    """Si el código es válido devuelve la lista sin él; si no, None."""
    h = hash_recovery(code)
    for stored in hashes:
        if hmac.compare_digest(stored, h):
            return [x for x in hashes if x != stored]
    return None


def secret_box(secret_key: str, encryption_key: str | None) -> SecretBox:
    if encryption_key:
        return SecretBox(encryption_key)
    derived = HKDF(algorithm=hashes.SHA256(), length=32, salt=b"stockpilot-mfa-v1", info=b"totp-secret").derive(secret_key.encode())
    return SecretBox(base64.urlsafe_b64encode(derived).decode("ascii"))
