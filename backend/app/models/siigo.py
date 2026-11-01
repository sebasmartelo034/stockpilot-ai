import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.models._mixins import Timestamps, UUIDPk


class SiigoConnection(UUIDPk, Timestamps, Base):
    """Credenciales de Siigo cifradas. Solo existe una fila activa por instalación."""

    __tablename__ = "siigo_connections"

    username_enc: Mapped[str] = mapped_column(Text, nullable=False)
    access_key_enc: Mapped[str] = mapped_column(Text, nullable=False)
    # Token de acceso (JWT de Siigo, vigencia 24 h) cifrado para no autenticar en cada reinicio.
    access_token_enc: Mapped[str | None] = mapped_column(Text)
    token_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    last_test_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_test_ok: Mapped[bool | None] = mapped_column(Boolean)
    last_error: Mapped[str | None] = mapped_column(Text)
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))


class SiigoOperation(UUIDPk, Timestamps, Base):
    """Operación de escritura en Siigo (crear compra, actualizar producto, actualizar precio).

    Siigo NO soporta Idempotency-Key para /v1/purchases, así que esta tabla es la
    garantía contra duplicados: una operación 'uncertain' bloquea reenvíos hasta
    reconciliar consultando Siigo.
    """

    __tablename__ = "siigo_operations"

    invoice_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("invoices.id"), index=True)
    kind: Mapped[str] = mapped_column(String(40), nullable=False)  # create_purchase | update_product | update_price
    # pending -> sending -> succeeded | failed | uncertain
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    dedupe_key: Mapped[str] = mapped_column(String(200), nullable=False, unique=True)
    request_payload: Mapped[dict] = mapped_column(JSONB, nullable=False)
    response_body: Mapped[dict | None] = mapped_column(JSONB)
    http_status: Mapped[int | None] = mapped_column(Integer)
    siigo_resource_id: Mapped[str | None] = mapped_column(String(100))
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    approved_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    error_message: Mapped[str | None] = mapped_column(Text)


class SiigoRequestLog(Base):
    """Bitácora de cada llamada HTTP a Siigo. Nunca guarda headers ni credenciales."""

    __tablename__ = "siigo_request_logs"
    __table_args__ = (Index("ix_siigo_request_logs_created_at", "created_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    operation_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("siigo_operations.id"))
    method: Mapped[str] = mapped_column(String(10), nullable=False)
    path: Mapped[str] = mapped_column(String(500), nullable=False)
    status_code: Mapped[int | None] = mapped_column(Integer)
    duration_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    error_code: Mapped[str | None] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
