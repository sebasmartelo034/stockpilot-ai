"""Hashing de contraseñas (Argon2id) y sesiones firmadas (JWT en cookie httpOnly)."""
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

_hasher = PasswordHasher()  # parámetros por defecto de argon2-cffi (Argon2id, RFC 9106)

SESSION_COOKIE = "sp_session"
JWT_ALGORITHM = "HS256"
MIN_PASSWORD_LENGTH = 12


def hash_password(password: str) -> str:
    if len(password) < MIN_PASSWORD_LENGTH:
        raise ValueError(f"La contraseña debe tener al menos {MIN_PASSWORD_LENGTH} caracteres.")
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def needs_rehash(password_hash: str) -> bool:
    return _hasher.check_needs_rehash(password_hash)


def create_session_token(user_id: str, secret_key: str, ttl_minutes: int) -> tuple[str, str]:
    """Devuelve (token, session_id). El session_id permite revocar sesiones en BD."""
    now = datetime.now(UTC)
    session_id = uuid4().hex
    payload = {
        "sub": user_id,
        "sid": session_id,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=ttl_minutes)).timestamp()),
    }
    return jwt.encode(payload, secret_key, algorithm=JWT_ALGORITHM), session_id


def decode_session_token(token: str, secret_key: str) -> dict:
    """Lanza jwt.PyJWTError si el token es inválido o expiró."""
    return jwt.decode(token, secret_key, algorithms=[JWT_ALGORITHM], options={"require": ["sub", "sid", "exp"]})
