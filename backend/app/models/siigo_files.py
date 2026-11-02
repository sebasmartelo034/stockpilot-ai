"""Datos que vienen de Siigo (catálogo importado) y archivos que StockPilot genera para Siigo."""
import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, LargeBinary, Numeric, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.models._mixins import Timestamps, UUIDPk


class CatalogImport(UUIDPk, Base):
    """Cada carga de la plantilla de productos exportada desde Siigo. La más reciente es la vigente."""

    __tablename__ = "catalog_imports"

    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    product_count: Mapped[int] = mapped_column(Integer, nullable=False)
    lists: Mapped[dict] = mapped_column(JSONB, nullable=False)  # hoja "Listas" de Siigo
    warnings: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    imported_by: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class CatalogProduct(UUIDPk, Base):
    """Producto tal como está en Siigo según la última importación. `row` guarda las 32 columnas exactas."""

    __tablename__ = "catalog_products"
    __table_args__ = (
        Index("uq_catalog_products_import_code", "import_id", "code", unique=True),
        Index("ix_catalog_products_barcode", "barcode"),
    )

    import_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("catalog_imports.id", ondelete="CASCADE"), nullable=False)
    code: Mapped[str] = mapped_column(String(30), nullable=False)
    name: Mapped[str] = mapped_column(String(500), nullable=False)
    barcode: Mapped[str | None] = mapped_column(String(60))
    active: Mapped[bool] = mapped_column(Boolean, nullable=False)
    sale_price_1: Mapped[Decimal | None] = mapped_column(Numeric(18, 2))
    charge_tax: Mapped[str | None] = mapped_column(String(60))
    price_includes_vat: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    row: Mapped[dict] = mapped_column(JSONB, nullable=False)


class CostRecord(UUIDPk, Base):
    """Historial de costos de compra por producto de Siigo (se registra al marcar la compra como registrada)."""

    __tablename__ = "cost_records"
    __table_args__ = (Index("ix_cost_records_code_date", "siigo_code", "recorded_at"),)

    siigo_code: Mapped[str] = mapped_column(String(30), nullable=False)
    invoice_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("invoices.id"), nullable=False)
    line_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("invoice_lines.id"), nullable=False)
    supplier_nit: Mapped[str | None] = mapped_column(String(30))
    unit_cost: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class PriceChange(UUIDPk, Timestamps, Base):
    """Propuesta de nuevo precio de venta. Independiente de la compra y siempre con aprobación."""

    __tablename__ = "price_changes"
    __table_args__ = (Index("ix_price_changes_status", "status"),)

    siigo_code: Mapped[str] = mapped_column(String(30), nullable=False)
    product_name: Mapped[str] = mapped_column(String(500), nullable=False)
    invoice_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("invoices.id"))
    previous_cost: Mapped[Decimal | None] = mapped_column(Numeric(18, 2))
    new_cost: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    current_price: Mapped[Decimal | None] = mapped_column(Numeric(18, 2))
    suggested_price: Mapped[Decimal | None] = mapped_column(Numeric(18, 2))
    approved_price: Mapped[Decimal | None] = mapped_column(Numeric(18, 2))
    rule_snapshot: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    # suggested -> approved -> exported | dismissed
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="suggested")
    decided_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    export_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("siigo_exports.id"))


class SiigoExport(UUIDPk, Base):
    """Archivo generado para importar en Siigo (o guía de registro)."""

    __tablename__ = "siigo_exports"

    # association_guide | new_products | price_update
    kind: Mapped[str] = mapped_column(String(30), nullable=False)
    invoice_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("invoices.id"), index=True)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    storage_key: Mapped[str] = mapped_column(String(500), nullable=False)
    rows: Mapped[int] = mapped_column(Integer, nullable=False)
    created_by: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    # Marcado por el usuario después de importarlo en Siigo.
    imported_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    notes: Mapped[str | None] = mapped_column(Text)


class AppSetting(Base):
    """Configuración editable desde la interfaz (umbrales, IVA como costo, reglas por defecto)."""

    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(String(60), primary_key=True)
    value: Mapped[dict] = mapped_column(JSONB, nullable=False)
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)


class StoredFile(Base):
    """Archivos guardados en la base de datos (STORAGE_BACKEND=db)."""

    __tablename__ = "stored_files"

    key: Mapped[str] = mapped_column(String(500), primary_key=True)
    content: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    content_type: Mapped[str] = mapped_column(String(120), nullable=False)
    size: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
