"""Modelos de datos. Importar aquí cada modelo para que Alembic los detecte."""
from app.models.audit import AuditLog
from app.models.invoice import (
    ClarificationQuestion,
    Document,
    FieldCorrection,
    Invoice,
    InvoiceLine,
)
from app.models.catalog import CategoryAttribute, PricingRule, ProductMapping
from app.models.siigo_files import AppSetting, CatalogImport, CatalogProduct, CostRecord, PriceChange, SiigoExport, StoredFile
from app.models.sales import Customer, Sale, SaleLine
from app.models.user import User, UserSession

__all__ = [
    "AppSetting",
    "CatalogImport",
    "CatalogProduct",
    "CostRecord",
    "Customer",
    "Sale",
    "SaleLine",
    "PriceChange",
    "AuditLog",
    "CategoryAttribute",
    "ClarificationQuestion",
    "Document",
    "FieldCorrection",
    "Invoice",
    "InvoiceLine",
    "PricingRule",
    "ProductMapping",
    "SiigoExport",
    "StoredFile",
    "User",
    "UserSession",
]
