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
from app.models.siigo import SiigoConnection, SiigoOperation, SiigoRequestLog
from app.models.user import User, UserSession

__all__ = [
    "AuditLog",
    "CategoryAttribute",
    "ClarificationQuestion",
    "Document",
    "FieldCorrection",
    "Invoice",
    "InvoiceLine",
    "PricingRule",
    "ProductMapping",
    "SiigoConnection",
    "SiigoOperation",
    "SiigoRequestLog",
    "User",
    "UserSession",
]
