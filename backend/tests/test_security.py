import pytest
from cryptography.fernet import Fernet

from app.core.crypto import SecretBox, mask_secret


def test_secretbox_roundtrip_and_ciphertext_differs():
    box = SecretBox(Fernet.generate_key().decode())
    enc = box.encrypt("mi-access-key")
    assert "mi-access-key" not in enc
    assert box.decrypt(enc) == "mi-access-key"
    assert box.encrypt("mi-access-key") != enc  # IV aleatorio


def test_secretbox_wrong_key_fails_cleanly():
    enc = SecretBox(Fernet.generate_key().decode()).encrypt("x")
    with pytest.raises(ValueError):
        SecretBox(Fernet.generate_key().decode()).decrypt(enc)


def test_secretbox_rejects_bad_key():
    with pytest.raises(ValueError):
        SecretBox("no-es-una-clave")


def test_mask_secret():
    assert mask_secret("abcdefghij") == "••••••••ghij"
    assert mask_secret("abc") == "•••"


def test_password_hashing_and_sessions():
    pytest.importorskip("argon2")
    from app.core.security import create_session_token, decode_session_token, hash_password, verify_password

    h = hash_password("una-clave-larga-segura")
    assert verify_password(h, "una-clave-larga-segura")
    assert not verify_password(h, "otra-clave-larga-xx")
    assert not verify_password("hash-invalido", "x")
    with pytest.raises(ValueError):
        hash_password("corta")

    secret = "s" * 40
    token, sid = create_session_token("user-1", secret, 60)
    claims = decode_session_token(token, secret)
    assert claims["sub"] == "user-1" and claims["sid"] == sid
    import jwt

    with pytest.raises(jwt.PyJWTError):
        decode_session_token(token, "x" * 40)
