"""Cifrado simétrico de secretos en reposo (credenciales y tokens de Siigo).

Usa Fernet (AES-128-CBC + HMAC-SHA256). La clave vive solo en variables de entorno
del backend; la base de datos nunca almacena secretos en claro.
"""
from cryptography.fernet import Fernet, InvalidToken


class SecretBox:
    def __init__(self, key: str):
        try:
            self._fernet = Fernet(key.encode() if isinstance(key, str) else key)
        except (ValueError, TypeError) as exc:  # clave mal formada
            raise ValueError(
                "CREDENTIALS_ENCRYPTION_KEY no es una clave Fernet válida (32 bytes en base64 urlsafe)."
            ) from exc

    def encrypt(self, plaintext: str) -> str:
        return self._fernet.encrypt(plaintext.encode("utf-8")).decode("ascii")

    def decrypt(self, token: str) -> str:
        try:
            return self._fernet.decrypt(token.encode("ascii")).decode("utf-8")
        except InvalidToken as exc:
            raise ValueError("No fue posible descifrar el secreto: la clave de cifrado cambió o el dato está dañado.") from exc


def mask_secret(value: str, visible: int = 4) -> str:
    """Representación segura para la interfaz: nunca se devuelve el secreto completo."""
    if not value:
        return ""
    if len(value) <= visible:
        return "•" * len(value)
    return "•" * 8 + value[-visible:]
