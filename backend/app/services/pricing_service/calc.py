"""Costos y precios. Cálculo 100 % determinista: la IA nunca interviene aquí.

Definiciones:
- Costo unitario de compra = (cantidad × precio − descuento de línea) / cantidad, sin IVA.
  Si la empresa NO es responsable de IVA, el IVA pagado es parte del costo (configurable).
- Margen bruto = (precio − costo) / precio.       Precio = costo / (1 − margen).
- Recargo sobre costo = (precio − costo) / costo. Precio = costo × (1 + recargo).
  Un margen del 30 % equivale a un recargo del 42,86 %: no son intercambiables.
- Redondeo comercial: hacia arriba al múltiplo configurado (p. ej. 100 pesos), para no bajar el margen.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_CEILING, ROUND_HALF_UP, Decimal

TWO = Decimal("0.01")


def unit_cost(quantity: Decimal, unit_price: Decimal, discount: Decimal | None, vat_amount: Decimal | None, vat_is_cost: bool) -> Decimal:
    if quantity <= 0:
        raise ValueError("La cantidad debe ser mayor que cero.")
    total = quantity * unit_price - (discount or Decimal(0))
    if vat_is_cost and vat_amount:
        total += vat_amount
    return (total / quantity).quantize(TWO, ROUND_HALF_UP)


@dataclass
class CostChange:
    previous: Decimal | None
    new: Decimal
    difference: Decimal | None
    variation_pct: Decimal | None  # 18.00 = +18 %


def compare_cost(previous: Decimal | None, new: Decimal) -> CostChange:
    if previous is None or previous == 0:
        return CostChange(previous, new, None, None)
    diff = (new - previous).quantize(TWO)
    pct = (diff / previous * 100).quantize(TWO, ROUND_HALF_UP)
    return CostChange(previous, new, diff, pct)


def gross_margin(price: Decimal | None, cost: Decimal) -> Decimal | None:
    if not price or price <= 0:
        return None
    return ((price - cost) / price * 100).quantize(TWO, ROUND_HALF_UP)


def round_commercial(value: Decimal, step: Decimal | None) -> Decimal:
    if not step or step <= 0:
        return value.quantize(TWO, ROUND_HALF_UP)
    return ((value / step).to_integral_value(ROUND_CEILING) * step).quantize(TWO)


@dataclass(frozen=True)
class PricingRuleData:
    target_gross_margin: Decimal | None = None  # 0.30 = 30 %
    markup_on_cost: Decimal | None = None  # 0.30 = 30 %
    rounding_step: Decimal | None = None
    max_cost_variation: Decimal | None = None  # 0.15 = alertar si el costo cambia más de 15 %

    def __post_init__(self) -> None:
        if self.target_gross_margin is not None and self.markup_on_cost is not None:
            raise ValueError("Una regla usa margen bruto o recargo sobre costo, no ambos.")
        if self.target_gross_margin is not None and not (Decimal(0) <= self.target_gross_margin < Decimal(1)):
            raise ValueError("El margen bruto debe estar entre 0 % y 99,99 %.")
        if self.markup_on_cost is not None and self.markup_on_cost < 0:
            raise ValueError("El recargo no puede ser negativo.")


def suggested_price(cost: Decimal, rule: PricingRuleData, vat_rate_if_included: Decimal | None = None) -> Decimal | None:
    """Precio sugerido. Si el producto tiene el precio de venta con IVA incluido, se suma el IVA."""
    if rule.target_gross_margin is not None:
        base = cost / (Decimal(1) - rule.target_gross_margin)
    elif rule.markup_on_cost is not None:
        base = cost * (Decimal(1) + rule.markup_on_cost)
    else:
        return None
    if vat_rate_if_included:
        base = base * (Decimal(1) + vat_rate_if_included / 100)
    return round_commercial(base, rule.rounding_step)


def exceeds_variation(change: CostChange, rule: PricingRuleData) -> bool:
    if change.variation_pct is None or rule.max_cost_variation is None:
        return False
    return abs(change.variation_pct) > rule.max_cost_variation * 100
