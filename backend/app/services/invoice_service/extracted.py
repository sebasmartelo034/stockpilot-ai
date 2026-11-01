"""Estructura común de una factura extraída, venga de XML (determinista) o de PDF/foto (IA).

Todo valor ausente queda en None: nunca se rellena con supuestos.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any


@dataclass
class ExtractedLine:
    line_no: int
    description: str
    supplier_code: str | None = None
    barcode: str | None = None
    brand: str | None = None
    model: str | None = None
    unit: str | None = None
    quantity: Decimal | None = None
    unit_price: Decimal | None = None  # sin IVA
    discount: Decimal | None = None  # valor total de descuento de la línea
    vat_rate: Decimal | None = None  # porcentaje, p. ej. 19
    vat_amount: Decimal | None = None
    other_tax_amount: Decimal | None = None
    subtotal: Decimal | None = None  # cantidad x precio - descuento, sin impuestos
    total: Decimal | None = None  # subtotal + impuestos
    # Datos regulatorios solo si aparecen en el documento.
    lot: str | None = None
    expiry_date: str | None = None
    invima: str | None = None


@dataclass
class ExtractedInvoice:
    source: str  # xml | ai
    supplier_name: str | None = None
    supplier_nit: str | None = None
    supplier_dv: str | None = None
    invoice_prefix: str | None = None
    invoice_number: str | None = None  # número completo tal como aparece (con prefijo)
    cufe: str | None = None
    issue_date: date | None = None
    due_date: date | None = None
    currency: str | None = None
    payment_form: str | None = None  # Contado | Crédito
    observations: str | None = None
    subtotal: Decimal | None = None  # suma de líneas sin impuestos
    discount_total: Decimal | None = None
    tax_base: Decimal | None = None
    vat_total: Decimal | None = None
    other_taxes_total: Decimal | None = None
    withholdings_total: Decimal | None = None
    total: Decimal | None = None  # valor a pagar
    lines: list[ExtractedLine] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def to_json(self) -> dict[str, Any]:
        def conv(v: Any) -> Any:
            if isinstance(v, Decimal):
                return str(v)
            if isinstance(v, date):
                return v.isoformat()
            if isinstance(v, list):
                return [conv(x) for x in v]
            if isinstance(v, dict):
                return {k: conv(x) for k, x in v.items()}
            return v

        return conv(asdict(self))
