"""Verificación en dos pasos: vectores oficiales RFC 6238, ventana de tiempo, no reutilización y recuperación."""
import base64

from app.core import mfa

RFC_SECRET = base64.b32encode(b"12345678901234567890").decode()


def test_rfc6238_vectors():
    # Valores de 8 dígitos del RFC 6238 (SHA-1); los 6 últimos son el código de 6 dígitos.
    for t, expected in ((59, "287082"), (1111111109, "081804"), (1111111111, "050471"), (1234567890, "005924"), (2000000000, "279037")):
        assert mfa._code(RFC_SECRET, t // 30) == expected


def test_window_and_replay():
    now = 1_700_000_000.0
    code = mfa._code(RFC_SECRET, mfa.current_step(now))
    step = mfa.verify_totp(RFC_SECRET, code, None, now=now)
    assert step == mfa.current_step(now)
    assert mfa.verify_totp(RFC_SECRET, code, step, now=now) is None  # el mismo código no sirve dos veces
    prev = mfa._code(RFC_SECRET, mfa.current_step(now) - 1)
    assert mfa.verify_totp(RFC_SECRET, prev, None, now=now) is not None  # reloj atrasado 30 s
    old = mfa._code(RFC_SECRET, mfa.current_step(now) - 3)
    assert mfa.verify_totp(RFC_SECRET, old, None, now=now) is None  # 90 s: vencido
    assert mfa.verify_totp(RFC_SECRET, "12345", None, now=now) is None
    assert mfa.verify_totp(RFC_SECRET, "abcdef", None, now=now) is None


def test_recovery_codes_single_use():
    codes = mfa.new_recovery_codes()
    assert len(codes) == 10 and len(set(codes)) == 10
    hashes = [mfa.hash_recovery(c) for c in codes]
    assert all(codes[0] not in h for h in hashes)  # solo se guarda el hash
    rest = mfa.consume_recovery(hashes, codes[3].lower().replace("-", " "))
    assert rest is not None and len(rest) == 9
    assert mfa.consume_recovery(rest, codes[3]) is None
    assert mfa.consume_recovery(hashes, "AAAAA-AAAAA") is None


def test_secret_encryption_and_uri():
    s = mfa.new_secret()
    box = mfa.secret_box("k" * 48, None)
    token = box.encrypt(s)
    assert s not in token and box.decrypt(token) == s
    other = mfa.secret_box("z" * 48, None)
    try:
        other.decrypt(token)
        raise AssertionError("otra clave no debe descifrar")
    except ValueError:
        pass
    uri = mfa.otpauth_uri(s, "dueno@negocio.co")
    assert uri.startswith("otpauth://totp/StockPilot%20AI%3Adueno%40negocio.co?secret=") and "issuer=StockPilot%20AI" in uri
    assert mfa.format_secret("ABCDEFGH") == "ABCD EFGH"
