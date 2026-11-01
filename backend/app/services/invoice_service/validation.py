"""Validación matemática determinista de una factura. Nunca corrige: informa dónde está la diferencia."""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal

from app.services.invoice_service.extracted import ExtractedInvoice

LINE_TOLERANCE = Decimal("1.00")  # pesos; cubre redondeos de la DIAN a 2 decimales
TOTAL_TOLERANCE = Decimal("2.00")


@dataclass
class Issue:
    code: str  # math_line | math_vat | math_subtotal | math_total | missing
    message: str
    line_no: int | None = None
    field: str | None = None
    expected: str | None = None
    found: str | None = None


@dataclass
class ValidationReport:
    issues: list[Issue] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.issues

    def to_json(self) -> dict:
        return {"ok": self.ok, "issues": [i.__dict__ for i in self.issues]}


def money(v: Decimal) -> str:
    return f"${v.quantize(Decimal('0.01'), ROUND_HALF_UP):,.2f}"


def validate(inv: ExtractedInvoice) -> ValidationReport:
    rep = ValidationReport()
    required = {
        "supplier_nit": "NIT del proveedor",
        "invoice_number": "número de factura",
        "issue_date": "fecha de emisión",
        "total": "total de la factura",
    }
    for attr, label in required.items():
        if getattr(inv, attr) in (None, ""):
            rep.issues.append(Issue("missing", f"No se encontró el {label}.", field=attr))

    computed_sub = Decimal(0)
    computed_vat = Decimal(0)
    lines_complete = True
    for ln in inv.lines:
        if ln.quantity is None or ln.unit_price is None:
            lines_complete = False
            rep.issues.append(Issue("missing", f"Línea {ln.line_no}: falta cantidad o precio unitario.", ln.line_no, "quantity" if ln.quantity is None else "unit_price"))
            continue
        if ln.quantity <= 0:
            rep.issues.append(Issue("math_line", f"Línea {ln.line_no}: la cantidad debe ser mayor que cero.", ln.line_no, "quantity"))
        gross = ln.quantity * ln.unit_price
        expected_sub = gross - (ln.discount or 0)
        if ln.subtotal is not None and abs(expected_sub - ln.subtotal) > LINE_TOLERANCE:
            rep.issues.append(
                Issue(
                    "math_line",
                    f"Línea {ln.line_no}: cantidad × precio − descuento da {money(expected_sub)}, pero la factura dice {money(ln.subtotal)}.",
                    ln.line_no,
                    "subtotal",
                    str(expected_sub),
                    str(ln.subtotal),
                )
            )
        line_sub = ln.subtotal if ln.subtotal is not None else expected_sub
        computed_sub += line_sub
        if ln.vat_rate is not None:
            expected_vat = (line_sub * ln.vat_rate / 100).quantize(Decimal("0.01"), ROUND_HALF_UP)
            if ln.vat_amount is not None and abs(expected_vat - ln.vat_amount) > LINE_TOLERANCE:
                rep.issues.append(
                    Issue(
                        "math_vat",
                        f"Línea {ln.line_no}: el IVA del {ln.vat_rate}% sobre {money(line_sub)} es {money(expected_vat)}, pero la factura dice {money(ln.vat_amount)}.",
                        ln.line_no,
                        "vat_amount",
                        str(expected_vat),
                        str(ln.vat_amount),
                    )
                )
            computed_vat += ln.vat_amount if ln.vat_amount is not None else expected_vat
        elif ln.vat_amount is not None:
            computed_vat += ln.vat_amount

    if not inv.lines:
        rep.issues.append(Issue("missing", "La factura no tiene líneas de productos."))
        return rep
    if not lines_complete:
        return rep

    if inv.subtotal is not None and abs(computed_sub - inv.subtotal) > TOTAL_TOLERANCE:
        rep.issues.append(
            Issue("math_subtotal", f"La suma de las líneas es {money(computed_sub)}, pero el subtotal de la factura es {money(inv.subtotal)}.", field="subtotal", expected=str(computed_sub), found=str(inv.subtotal))
        )
    if inv.vat_total is not None and abs(computed_vat - inv.vat_total) > TOTAL_TOLERANCE:
        rep.issues.append(
            Issue("math_vat", f"La suma del IVA de las líneas es {money(computed_vat)}, pero el IVA total es {money(inv.vat_total)}.", field="vat_total", expected=str(computed_vat), found=str(inv.vat_total))
        )
    if inv.total is not None:
        sub = inv.subtotal if inv.subtotal is not None else computed_sub
        vat = inv.vat_total if inv.vat_total is not None else computed_vat
        # Descuentos globales (AllowanceTotal) ya restados del pagable; las retenciones no afectan el pagable DIAN.
        expected_total = sub + vat + (inv.other_taxes_total or 0) - (inv.discount_total or 0)
        if abs(expected_total - inv.total) > TOTAL_TOLERANCE:
            rep.issues.append(
                Issue(
                    "math_total",
                    f"Subtotal + impuestos − descuentos da {money(expected_total)}, pero el total de la factura es {money(inv.total)}. Diferencia: {money(inv.total - expected_total)}.",
                    field="total",
                    expected=str(expected_total),
                    found=str(inv.total),
                )
            )
    return rep
