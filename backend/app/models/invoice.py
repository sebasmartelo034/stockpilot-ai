"""Documentos cargados, facturas extraídas, líneas, correcciones y preguntas al usuario."""
import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base
from app.models._mixins import Timestamps, UUIDPk

MONEY = Numeric(18, 4)
QTY = Numeric(14, 4)


class Document(UUIDPk, Timestamps, Base):
    """Archivo original tal como lo cargó el usuario (se guarda en Cloudflare R2)."""

    __tablename__ = "documents"

    sha256: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(100), nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    storage_key: Mapped[str] = mapped_column(String(500), nullable=False)
    uploaded_by: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)


class Invoice(UUIDPk, Timestamps, Base):
    __tablename__ = "invoices"
    __table_args__ = (
        # Una misma factura de un proveedor no puede existir dos veces (salvo rechazadas).
        Index(
            "uq_invoices_supplier_number",
            "supplier_nit",
            "invoice_prefix",
            "invoice_number",
            unique=True,
            postgresql_nulls_not_distinct=True,
            postgresql_where=text("status <> 'rejected' AND supplier_nit IS NOT NULL AND invoice_number IS NOT NULL"),
        ),
        Index("ix_invoices_status", "status"),
    )

    document_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("documents.id"), nullable=False)
    # uploaded -> extracting -> needs_review | ready -> approved -> registered
    #                       \-> failed                \-> rejected (en cualquier punto antes de registered)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="uploaded")
    source_kind: Mapped[str] = mapped_column(String(10), nullable=False)  # xml | zip | pdf | image
    error_message: Mapped[str | None] = mapped_column(Text)

    supplier_name: Mapped[str | None] = mapped_column(String(300))
    supplier_nit: Mapped[str | None] = mapped_column(String(30))
    supplier_dv: Mapped[str | None] = mapped_column(String(2))
    invoice_prefix: Mapped[str | None] = mapped_column(String(20))
    invoice_number: Mapped[str | None] = mapped_column(String(40))
    cufe: Mapped[str | None] = mapped_column(String(120))
    issue_date: Mapped[date | None] = mapped_column(Date)
    due_date: Mapped[date | None] = mapped_column(Date)
    currency: Mapped[str | None] = mapped_column(String(3))
    payment_form: Mapped[str | None] = mapped_column(String(100))
    observations: Mapped[str | None] = mapped_column(Text)

    subtotal: Mapped[Decimal | None] = mapped_column(MONEY)
    discount_total: Mapped[Decimal | None] = mapped_column(MONEY)
    tax_base: Mapped[Decimal | None] = mapped_column(MONEY)
    vat_total: Mapped[Decimal | None] = mapped_column(MONEY)
    other_taxes_total: Mapped[Decimal | None] = mapped_column(MONEY)
    withholdings_total: Mapped[Decimal | None] = mapped_column(MONEY)
    total: Mapped[Decimal | None] = mapped_column(MONEY)

    # Extracción original sin modificar (para auditoría y comparación).
    extracted_original: Mapped[dict | None] = mapped_column(JSONB)
    validation_report: Mapped[dict | None] = mapped_column(JSONB)
    warnings: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    ai_meta: Mapped[dict | None] = mapped_column(JSONB)

    created_by: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    approved_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Número del comprobante que Siigo asignó (p. ej. FC-1-73), digitado por el usuario al registrar.
    siigo_document_ref: Mapped[str | None] = mapped_column(String(60))
    registered_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    registered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rejected_reason: Mapped[str | None] = mapped_column(Text)

    lines: Mapped[list["InvoiceLine"]] = relationship(
        back_populates="invoice", cascade="all, delete-orphan", order_by="InvoiceLine.line_no"
    )


class InvoiceLine(UUIDPk, Timestamps, Base):
    __tablename__ = "invoice_lines"
    __table_args__ = (UniqueConstraint("invoice_id", "line_no"),)

    invoice_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("invoices.id", ondelete="CASCADE"))
    line_no: Mapped[int] = mapped_column(Integer, nullable=False)  # mismo orden que el XML / documento

    name: Mapped[str] = mapped_column(String(500), nullable=False)  # descripción tal como viene en la factura
    supplier_code: Mapped[str | None] = mapped_column(String(100))
    barcode: Mapped[str | None] = mapped_column(String(60))
    brand: Mapped[str | None] = mapped_column(String(120))
    model: Mapped[str | None] = mapped_column(String(120))
    unit: Mapped[str | None] = mapped_column(String(40))

    quantity: Mapped[Decimal | None] = mapped_column(QTY)
    unit_price: Mapped[Decimal | None] = mapped_column(MONEY)
    discount: Mapped[Decimal | None] = mapped_column(MONEY)
    vat_rate: Mapped[Decimal | None] = mapped_column(Numeric(6, 3))
    vat_amount: Mapped[Decimal | None] = mapped_column(MONEY)
    subtotal: Mapped[Decimal | None] = mapped_column(MONEY)
    total: Mapped[Decimal | None] = mapped_column(MONEY)

    # Datos regulatorios (lote, vencimiento, INVIMA) solo si aparecen o los confirma el usuario.
    attributes: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    extracted_original: Mapped[dict | None] = mapped_column(JSONB)

    # pending | proposed | confirmed | unknown | create_new | excluded
    match_status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    match_level: Mapped[str | None] = mapped_column(String(10))  # exact | high | medium | low
    match_method: Mapped[str | None] = mapped_column(String(20))  # mapping | barcode | code | name | manual
    match_confidence: Mapped[Decimal | None] = mapped_column(Numeric(5, 4))
    match_candidates: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    siigo_code: Mapped[str | None] = mapped_column(String(30))
    siigo_name: Mapped[str | None] = mapped_column(String(500))
    # Producto a crear en Siigo cuando match_status = create_new (fila de la plantilla de Siigo).
    new_product: Mapped[dict | None] = mapped_column(JSONB)

    unit_cost: Mapped[Decimal | None] = mapped_column(MONEY)
    previous_cost: Mapped[Decimal | None] = mapped_column(MONEY)
    current_sale_price: Mapped[Decimal | None] = mapped_column(MONEY)

    invoice: Mapped[Invoice] = relationship(back_populates="lines")


class FieldCorrection(Base):
    """Cada cambio manual de un valor extraído: qué había, qué quedó y quién lo hizo."""

    __tablename__ = "field_corrections"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    invoice_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("invoices.id", ondelete="CASCADE"), index=True)
    line_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("invoice_lines.id", ondelete="CASCADE"))
    field: Mapped[str] = mapped_column(String(80), nullable=False)
    original_value: Mapped[dict | None] = mapped_column(JSONB)
    new_value: Mapped[dict | None] = mapped_column(JSONB)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class ClarificationQuestion(UUIDPk, Timestamps, Base):
    """Pregunta del agente vinculada a un campo o línea concreta."""

    __tablename__ = "clarification_questions"
    __table_args__ = (
        # Evita repetir la misma pregunta abierta sobre el mismo campo.
        Index(
            "uq_open_question_per_field",
            "invoice_id",
            "line_id",
            "field",
            "kind",
            unique=True,
            postgresql_nulls_not_distinct=True,
            postgresql_where=text("status IN ('open', 'postponed')"),
        ),
    )

    invoice_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("invoices.id", ondelete="CASCADE"), index=True)
    line_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("invoice_lines.id", ondelete="CASCADE"))
    field: Mapped[str | None] = mapped_column(String(80))
    # unknown_product | confirm_match | review_match | price_change | missing_data | math_mismatch | duplicate | regulatory
    kind: Mapped[str] = mapped_column(String(40), nullable=False)
    question: Mapped[str] = mapped_column(Text, nullable=False)
    options: Mapped[list | None] = mapped_column(JSONB)
    blocking: Mapped[bool] = mapped_column(nullable=False, default=True)
    # open | answered | not_applicable | postponed
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="open")
    answer: Mapped[dict | None] = mapped_column(JSONB)
    answered_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    answered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
