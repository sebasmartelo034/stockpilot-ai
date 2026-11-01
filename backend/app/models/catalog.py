"""Memoria de correspondencias, atributos por categoría y reglas de precios."""
import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, Numeric, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.models._mixins import Timestamps, UUIDPk


class ProductMapping(UUIDPk, Timestamps, Base):
    """Correspondencia confirmada por un usuario entre un artículo del proveedor y un producto de Siigo."""

    __tablename__ = "product_mappings"
    __table_args__ = (
        Index("ix_product_mappings_supplier_code", "supplier_nit", "supplier_code"),
        Index("ix_product_mappings_supplier_desc", "supplier_nit", "supplier_description_normalized"),
    )

    siigo_product_code: Mapped[str] = mapped_column(String(100), nullable=False)
    siigo_product_id: Mapped[str | None] = mapped_column(String(100))
    supplier_nit: Mapped[str] = mapped_column(String(30), nullable=False)
    supplier_code: Mapped[str | None] = mapped_column(String(100))
    supplier_description: Mapped[str] = mapped_column(String(500), nullable=False)
    supplier_description_normalized: Mapped[str] = mapped_column(String(500), nullable=False)
    brand: Mapped[str | None] = mapped_column(String(120))
    presentation: Mapped[str | None] = mapped_column(String(200))
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    confirmed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    confirmed_by: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)


class CategoryAttribute(UUIDPk, Base):
    """Atributos configurables por categoría (p. ej. medicamentos: concentración, lote, vencimiento)."""

    __tablename__ = "category_attributes"
    __table_args__ = (UniqueConstraint("category", "attribute_key"),)

    category: Mapped[str] = mapped_column(String(80), nullable=False)
    attribute_key: Mapped[str] = mapped_column(String(60), nullable=False)
    label: Mapped[str] = mapped_column(String(120), nullable=False)
    required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # Atributo crítico: si difiere entre factura y Siigo, bloquea la coincidencia automática.
    critical_for_matching: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class PricingRule(UUIDPk, Timestamps, Base):
    __tablename__ = "pricing_rules"

    # global | category
    scope: Mapped[str] = mapped_column(String(20), nullable=False, default="global")
    category: Mapped[str | None] = mapped_column(String(80))
    # Margen bruto objetivo sobre precio de venta (0.30 = 30 %). PV = costo / (1 - margen)
    target_gross_margin: Mapped[Decimal | None] = mapped_column(Numeric(6, 4))
    # Recargo sobre costo (0.30 = 30 %). PV = costo * (1 + recargo). Excluyente con margen.
    markup_on_cost: Mapped[Decimal | None] = mapped_column(Numeric(6, 4))
    rounding_step: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))  # p. ej. 100 o 50 pesos
    max_cost_variation: Mapped[Decimal | None] = mapped_column(Numeric(6, 4))  # alerta si supera
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
