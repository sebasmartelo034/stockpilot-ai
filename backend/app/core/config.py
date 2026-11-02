"""Configuración central. Todo valor sensible llega por variables de entorno."""
from functools import lru_cache

from pydantic import Field, field_validator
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

    session_ttl_minutes: int = 600  # duración máxima de una sesión (10 h)
    session_idle_minutes: int = 60  # se cierra tras este tiempo sin uso
    cors_origins: list[str] = ["http://localhost:3000"]
    # Verificación en dos pasos obligatoria. Sin valor: obligatoria en producción, opcional en el PC.
    mfa_required: bool | None = None

    # Lectura de PDF y fotos con IA (API de Anthropic). Los XML/ZIP DIAN se leen sin IA.
    anthropic_api_key: str | None = None
    anthropic_model: str = "claude-sonnet-5-5"

    # Almacenamiento de documentos: "local" (carpeta), "gcs" (Google Cloud Storage) o "r2" (Cloudflare R2).
    storage_backend: str = Field(default="local", pattern="^(local|gcs|r2|db)$")
    gcs_bucket: str | None = None
    local_storage_dir: str = "./data/files"
    r2_account_id: str | None = None
    r2_access_key_id: str | None = None
    r2_secret_access_key: str | None = None
    r2_bucket: str | None = None

    # Usuario administrador inicial (solo se usa si no existe ningún usuario).
    bootstrap_admin_email: str | None = None
    bootstrap_admin_password: str | None = None

    # Carpeta con la interfaz compilada (export estático de Next.js). En Cloud Run, la API y la interfaz
    # se sirven desde el mismo contenedor y la misma dirección.
    static_dir: str | None = None

    # Bloqueo temporal tras intentos fallidos de inicio de sesión.
    login_max_failures: int = 5
    login_lockout_minutes: int = 15

    @field_validator("database_url")
    @classmethod
    def _driver(cls, v: str) -> str:
        """Acepta la cadena tal como la entrega Neon (postgresql://...) y usa el controlador psycopg 3."""
        v = v.strip()
        for prefix in ("postgres://", "postgresql://"):
            if v.startswith(prefix):
                return "postgresql+psycopg://" + v[len(prefix):]
        return v

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    @property
    def mfa_enforced(self) -> bool:
        return self.is_production if self.mfa_required is None else self.mfa_required


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
