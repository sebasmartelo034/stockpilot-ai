"""Configuración central. Todo valor sensible llega por variables de entorno."""
from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "StockPilot AI"
    environment: str = Field(default="development", pattern="^(development|staging|production)$")

    database_url: str = "postgresql+psycopg://stockpilot:stockpilot@localhost:5432/stockpilot"

    # Firma de sesiones (JWT) y cifrado de credenciales de Siigo en reposo.
    secret_key: str = Field(min_length=32)
    # Clave Fernet (urlsafe base64, 32 bytes). Generar con:
    # python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
    credentials_encryption_key: str

    session_ttl_minutes: int = 480
    cors_origins: list[str] = ["http://localhost:3000"]

    # Siigo
    siigo_base_url: str = "https://api.siigo.com"
    # Header Partner-Id obligatorio: nombre real de la aplicación, 3-100 alfanuméricos, sin espacios.
    siigo_partner_id: str = Field(default="StockPilotAI", pattern="^[A-Za-z0-9]{3,100}$")
    # Siigo permite 100 peticiones/minuto por empresa en producción (10 en empresa de pruebas).
    siigo_requests_per_minute: int = 90
    siigo_timeout_seconds: float = 30.0

    # Usuario administrador inicial (solo se usa si no existe ningún usuario).
    bootstrap_admin_email: str | None = None
    bootstrap_admin_password: str | None = None

    @property
    def is_production(self) -> bool:
        return self.environment == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
