"""Cálculos de una venta. 100 % deterministas: la IA nunca calcula precios, impuestos ni totales.

Convención (igual que un POS): el precio unitario que se usa es el que PAGA el cliente, con IVA incluido.
- Si el catálogo de Siigo dice "¿Incluye IVA en precio? = SI", ese precio ya es el final.
- Si dice NO, el precio final es precio × (1 + IVA).
Por línea: bruto = cantidad × precio final; descuento = bruto × % descuento; total = bruto − descuento;
IVA = total − total / (1 + tasa); subtotal (base) = total − IVA.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

TWO = Decimal("0.01")
ZERO = Decimal(0)
PAYMENT_TOLERANCE = Decimal("1")  # pesos


def q2(v: Decimal) -> Decimal:
    return v.quantize(TWO, ROUND_HALF_UP)


def final_unit_price(catalog_price: Decimal, includes_vat: bool, vat_rate: Decimal) -> Decimal:
    if includes_vat:
        return q2(catalog_price)
    return q2(catalog_price * (1 + vat_rate / 100))


@dataclass
class LineAmounts:
    gross: Decimal
    discount: Decimal
    total: Decimal
    vat: Decimal
    subtotal: Decimal


def line_amounts(quantity: Decimal, unit_price: Decimal, discount_pct: Decimal, vat_rate: Decimal) -> LineAmounts:
    if quantity <= 0:
        raise ValueError("La cantidad debe ser mayor que cero.")
    if unit_price < 0:
        raise ValueError("El precio no puede ser negativo.")
    if not (ZERO <= discount_pct <= 100):
        raise ValueError("El descuento debe estar entre 0 % y 100 %.")
    gross = q2(quantity * unit_price)
    discount = q2(gross * discount_pct / 100)
    total = gross - discount
    vat = q2(total - total / (1 + vat_rate / 100)) if vat_rate else ZERO
    return LineAmounts(gross, discount, total, vat, total - vat)


@dataclass
class PaymentCheck:
    paid: Decimal
    difference: Decimal  # pagado − total (positivo = sobra)
    change_due: Decimal  # cambio a devolver (solo de efectivo)
    ok: bool
    message: str | None


def check_payments(total: Decimal, payments: list[dict]) -> PaymentCheck:
    """Valida pagos mixtos. Solo el efectivo puede exceder el total (se devuelve cambio)."""
    paid = sum((Decimal(str(p["amount"])) for p in payments), ZERO)
    cash = sum((Decimal(str(p["amount"])) for p in payments if is_cash(p["method"])), ZERO)
    diff = paid - total
    if abs(diff) <= PAYMENT_TOLERANCE:
        return PaymentCheck(paid, diff, ZERO, True, None)
    if diff < 0:
        return PaymentCheck(paid, diff, ZERO, False, f"Faltan ${fmt(-diff)} por pagar.")
    if cash >= diff:
        return PaymentCheck(paid, diff, q2(diff), True, None)
    return PaymentCheck(
        paid, diff, ZERO, False,
        f"Los pagos superan el total en ${fmt(diff)} y solo el efectivo puede dar cambio.",
    )


def is_cash(method: str) -> bool:
    return "efectivo" in (method or "").lower()


def fmt(v: Decimal) -> str:
    """12345.5 -> '12.345,50'; 12000 -> '12.000'."""
    v = q2(v)
    whole, _, dec = f"{v:,.2f}".partition(".")
    whole = whole.replace(",", ".")
    return whole if dec == "00" else f"{whole},{dec}"


_GROUPED = re.compile(r"^\d{1,3}([.,]\d{3})+$")


def parse_cop(text: str | None) -> Decimal | None:
    """Convierte montos escritos en Colombia: '12.000', '$ 12,000', '12000', '12 mil', '12.5k', '1.234,50'."""
    if text is None:
        return None
    s = str(text).strip().lower().replace("$", "").replace("cop", "").replace(" ", "")
    if not s:
        return None
    mult = Decimal(1)
    for suffix, m in (("mil", 1000), ("k", 1000)):
        if s.endswith(suffix):
            s, mult = s[: -len(suffix)], Decimal(m)
            break
    try:
        if _GROUPED.match(s):
            value = Decimal(re.sub(r"[.,]", "", s))
        elif re.match(r"^\d{1,3}(\.\d{3})+,\d{1,2}$", s):  # 1.234,50
            value = Decimal(s.replace(".", "").replace(",", "."))
        elif re.match(r"^\d{1,3}(,\d{3})+\.\d{1,2}$", s):  # 1,234.50
            value = Decimal(s.replace(",", ""))
        else:
            value = Decimal(s.replace(",", "."))
    except InvalidOperation:
        return None
    if value < 0:
        return None
    return q2(value * mult)
