"""Configuración central. Todo valor sensible llega por variables de entorno."""
from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "StockPilot AI"
    environment: str = Field(default="development", pattern="^(development|staging|production)$")

    database_url: str = "postgresql+psycopg://stockpilot:stockpilot@localhost:5432/stockpilot"

    # Firma de sesiones (JWT).
    secret_key: str = Field(min_length=32)
    # Clave Fernet para cifrar secretos en reposo. Solo se necesita si se activa la API de Siigo.
    credentials_encryption_key: str | None = None

    session_ttl_minutes: int = 480
    cors_origins: list[str] = ["http://localhost:3000"]

    # Lectura de PDF y fotos con IA (API de Anthropic). Los XML/ZIP DIAN se leen sin IA.
    anthropic_api_key: str | None = None
    anthropic_model: str = "claude-sonnet-5-5"

    # Almacenamiento de documentos: "local" (carpeta) o "r2" (Cloudflare R2).
    storage_backend: str = Field(default="local", pattern="^(local|r2)$")
    local_storage_dir: str = "./data/files"
    r2_account_id: str | None = None
    r2_access_key_id: str | None = None
    r2_secret_access_key: str | None = None
    r2_bucket: str | None = None

    # Usuario administrador inicial (solo se usa si no existe ningún usuario).
    bootstrap_admin_email: str | None = None
    bootstrap_admin_password: str | None = None

    @property
    def is_production(self) -> bool:
        return self.environment == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
