"""Construye un SiigoService a partir de la configuración guardada (cifrada) en la base de datos."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.crypto import SecretBox
from app.models import SiigoConnection, SiigoRequestLog
from app.services.siigo_service.client import CachedToken, RequestLogEntry, SiigoClient, SiigoCredentials
from app.services.siigo_service.errors import SiigoNotConfiguredError
from app.services.siigo_service.service import SiigoService


class DbTokenStore:
    """Persiste el token de Siigo cifrado para reutilizarlo entre reinicios (vigencia 24 h)."""

    def __init__(self, db: Session, connection: SiigoConnection, box: SecretBox):
        self.db, self.conn, self.box = db, connection, box

    def load(self) -> CachedToken | None:
        if not self.conn.access_token_enc or not self.conn.token_expires_at:
            return None
        try:
            return CachedToken(self.box.decrypt(self.conn.access_token_enc), self.conn.token_expires_at)
        except ValueError:
            return None

    def save(self, token: CachedToken) -> None:
        self.conn.access_token_enc = self.box.encrypt(token.access_token)
        self.conn.token_expires_at = token.expires_at
        self.db.commit()

    def clear(self) -> None:
        self.conn.access_token_enc = None
        self.conn.token_expires_at = None
        self.db.commit()


def get_active_connection(db: Session) -> SiigoConnection | None:
    return db.scalar(select(SiigoConnection).where(SiigoConnection.is_active.is_(True)).order_by(SiigoConnection.updated_at.desc()))


def build_siigo_service(db: Session, settings: Settings) -> SiigoService:
    conn = get_active_connection(db)
    if conn is None:
        raise SiigoNotConfiguredError()
    box = SecretBox(settings.credentials_encryption_key)

    def log_request(entry: RequestLogEntry) -> None:
        db.add(
            SiigoRequestLog(
                method=entry.method,
                path=entry.path[:500],
                status_code=entry.status_code,
                duration_ms=entry.duration_ms,
                error_code=entry.error_code,
            )
        )
        db.commit()

    client = SiigoClient(
        SiigoCredentials(box.decrypt(conn.username_enc), box.decrypt(conn.access_key_enc)),
        settings.siigo_partner_id,
        base_url=settings.siigo_base_url,
        timeout=settings.siigo_timeout_seconds,
        requests_per_minute=settings.siigo_requests_per_minute,
        token_store=DbTokenStore(db, conn, box),
        request_logger=log_request,
    )
    return SiigoService(client)
