"""Reglas de revisión (puras, sin base de datos): preguntas al usuario, estado de cada línea y propuestas
de productos nuevos. La capa de base de datos (pipeline.py) solo aplica lo que estas funciones deciden."""
from __future__ import annotations

import re
from dataclasses import dataclass
from dataclasses import field as dc_field
from decimal import Decimal
from typing import Any

from app.services.invoice_service.validation import Issue
from app.services.product_matching.engine import Candidate, MatchResult
from app.services.product_matching.normalize import basic_normalize, extract_attributes
from app.services.siigo_service.files.template import KEYS

BLOCKING_HEADER_FIELDS = {
    "supplier_nit": "el NIT del proveedor",
    "invoice_number": "el número de factura",
    "issue_date": "la fecha de emisión",
    "total": "el total de la factura",
}

_MEDICATION_WORDS = re.compile(
    r"\b(tableta|tabletas|tab|capsula|capsulas|cap|jarabe|ampolla|ampollas|suspension|solucion inyectable|"
    r"crema|unguento|gotas|ovulo|ovulos|supositorio|inyectable|comprimido|comprimidos|gel topico)\b"
)


@dataclass
class QuestionDraft:
    kind: str
    question: str
    line_no: int | None = None
    field: str | None = None
    options: list[dict[str, Any]] = dc_field(default_factory=list)
    blocking: bool = True

    @property
    def key(self) -> tuple:
        return (self.line_no, self.field, self.kind)


def candidate_option(c: Candidate) -> dict[str, Any]:
    note = ""
    if c.conflicts:
        note = "Diferencias: " + "; ".join(c.conflicts)
    elif c.missing:
        note = "Sin dato para comparar: " + ", ".join(c.missing)
    return {"action": "select", "code": c.code, "label": f"{c.code} · {c.name}", "score": round(c.score, 3), "note": note}


def match_to_line_state(result: MatchResult) -> dict[str, Any]:
    """Estado inicial de una línea según el nivel de coincidencia."""
    cands = [candidate_option(c) for c in result.candidates]
    if result.best and result.level == "exact" and result.method in ("mapping", "barcode", "code"):
        status = "confirmed"
    elif result.best and result.level in ("exact", "high", "medium"):
        status = "proposed"
    else:
        status = "unknown"
    return {
        "match_status": status,
        "match_level": result.level,
        "match_method": result.method,
        "match_confidence": Decimal(str(result.best.score)) if result.best else None,
        "siigo_code": result.best.code if result.best and status != "unknown" else None,
        "siigo_name": result.best.name if result.best and status != "unknown" else None,
        "match_candidates": cands,
    }


def questions_for_line(line_no: int, description: str, result: MatchResult) -> list[QuestionDraft]:
    qs: list[QuestionDraft] = []
    extra = [
        {"action": "create_new", "label": "Es un producto nuevo: crearlo en Siigo"},
        {"action": "exclude", "label": "No registrar esta línea"},
    ]
    if result.level == "medium" and result.best:
        why = ""
        if result.best.missing:
            why = f" No pude comparar: {', '.join(result.best.missing)}."
        qs.append(
            QuestionDraft(
                "confirm_match",
                f"«{description}» se parece a «{result.best.name}» ({result.best.code}), pero no tengo certeza.{why} ¿Es el mismo producto?",
                line_no,
                "siigo_code",
                [candidate_option(c) for c in result.candidates] + extra,
            )
        )
    elif result.level == "low":
        conflicted = [c for c in result.candidates if c.conflicts]
        if conflicted:
            c = conflicted[0]
            text = (
                f"El proveedor registra «{description}», pero en Siigo encontré «{c.name}» ({c.code}) con diferencias: "
                f"{'; '.join(c.conflicts)}. ¿Confirmas que son productos diferentes, o a cuál corresponde?"
            )
        else:
            text = f"Encontré el producto «{description}». No encuentro una coincidencia suficientemente confiable en Siigo. ¿A qué producto corresponde?"
        qs.append(QuestionDraft("unknown_product", text, line_no, "siigo_code", [candidate_option(c) for c in result.candidates] + extra))
    return qs


def is_medication(description: str) -> bool:
    t = basic_normalize(description)
    attrs = extract_attributes(description)
    has_dose = any(re.search(r"(mg|mcg|ui|g/|mg/)", c) for c in attrs.concentrations)
    return bool(has_dose and _MEDICATION_WORDS.search(t))


def regulatory_questions(line_no: int, description: str, attributes: dict[str, Any]) -> list[QuestionDraft]:
    if not is_medication(description):
        return []
    missing = [label for key, label in (("lot", "el lote"), ("expiry_date", "la fecha de vencimiento")) if not attributes.get(key)]
    if not missing:
        return []
    return [
        QuestionDraft(
            "regulatory",
            f"«{description}» parece un medicamento y no pude identificar {' ni '.join(missing)} en la factura. ¿Puedes verificarlos?",
            line_no,
            "lot_expiry",
            [{"action": "fill", "label": "Ingresar lote y vencimiento"}, {"action": "not_applicable", "label": "No viene en la factura / no aplica"}],
            blocking=False,
        )
    ]


def questions_for_issues(issues: list[Issue]) -> list[QuestionDraft]:
    qs = []
    for i in issues:
        if i.code == "missing" and i.field in BLOCKING_HEADER_FIELDS:
            qs.append(QuestionDraft("missing_data", f"No pude identificar {BLOCKING_HEADER_FIELDS[i.field]}. ¿Puedes verificarlo e ingresarlo?", None, i.field, [{"action": "fill", "label": "Ingresar el dato"}]))
        elif i.code == "missing":
            qs.append(QuestionDraft("missing_data", i.message + " ¿Puedes verificarlo?", i.line_no, i.field, [{"action": "fill", "label": "Ingresar el dato"}, {"action": "exclude", "label": "No registrar esta línea"}] if i.line_no else [{"action": "fill", "label": "Ingresar el dato"}]))
        elif i.code.startswith("math_"):
            qs.append(
                QuestionDraft(
                    "math_mismatch",
                    i.message + " Revisa el documento: corrige el dato si lo leí mal, o confirma que la factura viene así.",
                    i.line_no,
                    i.field,
                    [{"action": "fill", "label": "Corregir el dato"}, {"action": "accept", "label": "La factura viene así: continuar"}],
                )
            )
    return qs


def price_change_question(line_no: int, siigo_name: str, variation_pct: Decimal) -> QuestionDraft:
    direction = "aumentó" if variation_pct > 0 else "disminuyó"
    return QuestionDraft(
        "price_change",
        f"El costo de «{siigo_name}» {direction} un {abs(variation_pct)} % con respecto a la compra anterior. ¿Deseas conservar el precio de venta o calcular uno nuevo?",
        line_no,
        "sale_price",
        [{"action": "keep_price", "label": "Conservar el precio de venta"}, {"action": "new_price", "label": "Calcular un nuevo precio (se aprueba aparte)"}],
        blocking=False,
    )


def invoice_status(open_questions: list[dict[str, Any]], line_statuses: list[str]) -> str:
    """ready solo si no queda ninguna pregunta bloqueante sin resolver ni líneas sin producto."""
    if any(q["blocking"] and q["status"] in ("open", "postponed") for q in open_questions):
        return "needs_review"
    if any(s in ("unknown", "pending") for s in line_statuses):
        return "needs_review"
    if line_statuses and all(s == "excluded" for s in line_statuses):
        return "needs_review"
    return "ready"


# ---------------------------------------------------------------- productos nuevos
_CODE_RE = re.compile(r"^([A-Za-z]+)(\d+)$")

_VAT_TO_TAX = {Decimal(19): "1-IVA 19%", Decimal(5): "2-IVA 5%", Decimal(16): "23-IVA 16%"}


def suggest_next_code(prefix: str, existing_codes: list[str]) -> str:
    """Siguiente código con el prefijo de la empresa (PD102162 -> PD102163). Respeta el ancho numérico."""
    best_n, width = 0, 0
    for code in existing_codes:
        m = _CODE_RE.match(code or "")
        if m and m.group(1).upper() == prefix.upper():
            n = int(m.group(2))
            if n > best_n:
                best_n, width = n, len(m.group(2))
    return f"{prefix}{str(best_n + 1).zfill(width)}"


def new_product_row(
    *,
    code: str,
    name: str,
    barcode: str | None,
    vat_rate: Decimal | None,
    lists: dict[int, list[str]],
    defaults: dict[str, str],
    price_1: Decimal | None,
) -> dict[str, str]:
    """Fila completa (32 columnas) para crear el producto con la plantilla de Siigo. El usuario la revisa."""
    row = {k: "" for k in KEYS}
    categories = lists.get(2) or ["1 Productos"]
    row.update(
        {
            "type": "P-Producto",
            "category": defaults.get("category") if defaults.get("category") in categories else categories[0],
            "code": code,
            "name": " ".join(name.split()).upper()[:200],
            "inventory_control": defaults.get("inventory_control", "SI"),
            "visible_in_sales": "SI",
            "minimum_stock": "0",
            "barcode": barcode or "",
            "charge_tax": _VAT_TO_TAX.get(vat_rate, "") if vat_rate else "",
            "price_includes_vat": "NO",
            "price_1": str(price_1) if price_1 is not None else "",
            "active": "SI",
        }
    )
    return row
