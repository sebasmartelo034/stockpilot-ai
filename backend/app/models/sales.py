"""Ventas inteligentes (Camino 2): StockPilot prepara la venta y el usuario la registra en el POS de Siigo.

Una venta solo pasa a "registrada" cuando el usuario escribe el número del documento que generó el POS
(p. ej. FV-4-118). StockPilot nunca afirma que una venta quedó en Siigo sin ese número.
"""
import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, Numeric, String, Text, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base
from app.models._mixins import Timestamps, UUIDPk

MONEY = Numeric(18, 4)
QTY = Numeric(14, 4)

# Estados de una venta
SALE_STATUSES = ("pendiente_informacion", "pendiente_aprobacion", "aprobada", "registrada", "cancelada")


class Customer(UUIDPk, Timestamps, Base):
    """Cliente. Se crea en StockPilot o se carga desde un Excel exportado de Siigo. Sin duplicados por documento."""

    __tablename__ = "customers"
    __table_args__ = (
        Index("uq_customers_id_number", "id_number", unique=True),
        Index("ix_customers_name", "name"),
    )

    id_type: Mapped[str] = mapped_column(String(10), nullable=False)  # CC, NIT, CE, PP, TI, NUIP, PEP, CF
    id_number: Mapped[str] = mapped_column(String(30), nullable=False)
    check_digit: Mapped[str | None] = mapped_column(String(2))
    name: Mapped[str] = mapped_column(String(300), nullable=False)
    phone: Mapped[str | None] = mapped_column(String(40))
    email: Mapped[str | None] = mapped_column(String(200))
    address: Mapped[str | None] = mapped_column(String(300))
    city: Mapped[str | None] = mapped_column(String(120))
    is_final_consumer: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # local = creado en StockPilot (hay que crearlo también en Siigo) | siigo = vino del Excel de Siigo
    source: Mapped[str] = mapped_column(String(20), nullable=False, default="local")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))


class Sale(UUIDPk, Timestamps, Base):
    __tablename__ = "sales"
    __table_args__ = (
        Index("ix_sales_status", "status"),
        Index("uq_sales_pos_document", "pos_document_number", unique=True, postgresql_where=text("pos_document_number IS NOT NULL")),
        Index("uq_sales_idempotency", "idempotency_key", unique=True),
    )

    status: Mapped[str] = mapped_column(String(30), nullable=False, default="pendiente_informacion")
    source: Mapped[str] = mapped_column(String(20), nullable=False)  # texto | formulario
    raw_text: Mapped[str | None] = mapped_column(Text)
    idempotency_key: Mapped[str] = mapped_column(String(64), nullable=False)
    customer_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("customers.id"))
    # Cliente mencionado pero aún no resuelto (datos tal como se escribieron).
    customer_hint: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    customer_snapshot: Mapped[dict | None] = mapped_column(JSONB)  # copia fija al aprobar
    payments: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)  # [{method, amount, reference}]
    subtotal: Mapped[Decimal | None] = mapped_column(MONEY)
    discount_total: Mapped[Decimal | None] = mapped_column(MONEY)
    vat_total: Mapped[Decimal | None] = mapped_column(MONEY)
    total: Mapped[Decimal | None] = mapped_column(MONEY)
    change_due: Mapped[Decimal | None] = mapped_column(MONEY)
    notes: Mapped[str | None] = mapped_column(Text)
    warnings: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    ai_meta: Mapped[dict | None] = mapped_column(JSONB)
    created_by: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    approved_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    pos_document_number: Mapped[str | None] = mapped_column(String(40))
    registered_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    registered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelled_reason: Mapped[str | None] = mapped_column(Text)

    lines: Mapped[list["SaleLine"]] = relationship(
        back_populates="sale", cascade="all, delete-orphan", order_by="SaleLine.line_no"
    )


class SaleLine(UUIDPk, Base):
    __tablename__ = "sale_lines"
    __table_args__ = (Index("ix_sale_lines_sale", "sale_id"),)

    sale_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("sales.id", ondelete="CASCADE"), nullable=False)
    line_no: Mapped[int] = mapped_column(Integer, nullable=False)
    requested_text: Mapped[str] = mapped_column(String(500), nullable=False)  # lo que se escribió
    quantity: Mapped[Decimal | None] = mapped_column(QTY)
    # pending | proposed | confirmed | unknown
    match_status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    match_level: Mapped[str | None] = mapped_column(String(10))
    match_candidates: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    siigo_code: Mapped[str | None] = mapped_column(String(30))
    product_name: Mapped[str | None] = mapped_column(String(500))
    catalog_price: Mapped[Decimal | None] = mapped_column(MONEY)  # precio de venta 1 del catálogo
    catalog_price_includes_vat: Mapped[bool | None] = mapped_column(Boolean)
    vat_rate: Mapped[Decimal | None] = mapped_column(Numeric(6, 3))
    tax_label: Mapped[str | None] = mapped_column(String(60))
    # Precio unitario con IVA que paga el cliente (antes de descuento).
    unit_price: Mapped[Decimal | None] = mapped_column(MONEY)
    price_overridden: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    price_reason: Mapped[str | None] = mapped_column(String(300))
    mentioned_price: Mapped[Decimal | None] = mapped_column(MONEY)  # precio dicho en el texto, si lo hubo
    discount_pct: Mapped[Decimal] = mapped_column(Numeric(6, 3), nullable=False, default=0)
    discount_amount: Mapped[Decimal | None] = mapped_column(MONEY)
    subtotal: Mapped[Decimal | None] = mapped_column(MONEY)
    vat_amount: Mapped[Decimal | None] = mapped_column(MONEY)
    total: Mapped[Decimal | None] = mapped_column(MONEY)

    sale: Mapped[Sale] = relationship(back_populates="lines")
