"""Borrador de venta: lo que se entendió del texto o del formulario, ANTES de validar contra el catálogo.

Las dos modalidades (texto libre y formulario asistido) producen un SaleDraft y pasan por el mismo motor.
El intérprete de texto solo transcribe lo que está escrito: no elige productos, no pone precios y no
completa datos que falten. Lo que no está claro queda vacío y se convierte en pregunta.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from decimal import Decimal

from app.services.sales_service.calc import parse_cop


@dataclass
class DraftCustomer:
    id_type: str | None = None
    id_number: str | None = None
    name: str | None = None
    phone: str | None = None
    email: str | None = None

    def as_hint(self) -> dict:
        return {k: v for k, v in self.__dict__.items() if v}


@dataclass
class DraftLine:
    text: str
    quantity: Decimal | None = None
    price: Decimal | None = None  # precio unitario mencionado
    discount_pct: Decimal | None = None
    code: str | None = None  # el formulario puede traer el producto ya elegido


@dataclass
class DraftPayment:
    method: str
    amount: Decimal | None = None
    reference: str | None = None


@dataclass
class SaleDraft:
    customer: DraftCustomer | None = None
    final_consumer: bool = False
    lines: list[DraftLine] = field(default_factory=list)
    payments: list[DraftPayment] = field(default_factory=list)
    notes: str | None = None
    unclear: list[str] = field(default_factory=list)


# --------------------------------------------------------------------------------------------------
# Intérprete determinista (funciona sin clave de IA). Formato recomendado, una idea por renglón:
#   cliente CC 1067939941 Mary Cruz Estrada
#   2 tiras accu-chek instant x 50
#   1 glucómetro accu-chek instant a 85.000
#   pago efectivo 50.000, nequi 100.000
# --------------------------------------------------------------------------------------------------

ID_TYPES = {
    "cc": "CC", "cedula": "CC", "cédula": "CC", "c.c.": "CC", "c.c": "CC",
    "nit": "NIT", "ce": "CE", "pasaporte": "PP", "pp": "PP", "ti": "TI", "pep": "PEP",
}
PAYMENT_WORDS = ("efectivo", "tarjeta", "debito", "débito", "credito", "crédito", "transferencia", "nequi", "daviplata", "bancolombia", "datafono", "datáfono")

_MONEY = r"\$?\s*\d[\d.,]*\s*(?:mil|k)?"
_CUSTOMER_RE = re.compile(
    r"^(?:cliente|para|a nombre de)?\s*:?\s*(cc|c\.c\.?|c[ée]dula|nit|ce|pasaporte|pp|ti|pep)\s*:?\s*(?:n[o°º.]*\s*)?([\d.\-]{5,20})\s*(.*)$",
    re.I,
)
_QTY_LEAD = re.compile(r"^(\d+(?:[.,]\d+)?)\s*(?:x|und\.?|unds?\.?|unidades?|uds?\.?|cajas?|paquetes?|frascos?)?\s+(.+)$", re.I)
_PRICE = re.compile(r"\s(?:a|por|precio|@|valor)\s*:?\s*(" + _MONEY + r")\s*(?:c/u|cada uno|cada una|la unidad|unidad)?\s*$", re.I)
_DISCOUNT = re.compile(r"(?:con\s+)?(?:descuento\s*(?:del?\s*)?(\d+(?:[.,]\d+)?)\s*%|(\d+(?:[.,]\d+)?)\s*%\s*(?:de\s+)?(?:descuento|dto|dcto))", re.I)


def _split_segments(text: str) -> list[str]:
    parts: list[str] = []
    for raw in re.split(r"[\n;]+", text):
        raw = raw.strip(" -•*\t")
        if not raw:
            continue
        # "2 tiras, 1 glucómetro": coma seguida de cantidad = nuevo producto (pero no "12,5").
        parts.extend(p.strip() for p in re.split(r",\s+(?=\d+\s+[a-záéíóúñ])", raw, flags=re.I) if p.strip())
    return parts


def _parse_payments(seg: str) -> list[DraftPayment] | None:
    low = seg.lower()
    body = re.sub(r"^(pago|paga|pagó|pagos|forma de pago|medio de pago)\s*:?\s*(con\s+)?", "", low).strip()
    if body == low and not any(low.startswith(w) for w in PAYMENT_WORDS):
        return None
    out: list[DraftPayment] = []
    for chunk in re.split(r",|\s+y\s+|\s*\+\s*", body):
        chunk = chunk.strip()
        if not chunk:
            continue
        m = re.match(r"^(?:en\s+|con\s+)?([a-záéíóúñ ]+?)\s*(?:por|de)?\s*(" + _MONEY + r")?\s*(?:ref(?:erencia)?\.?\s*:?\s*(\S+))?$", chunk, re.I)
        if not m:
            return None
        method = m.group(1).strip()
        if not any(w in method for w in PAYMENT_WORDS):
            return None
        out.append(DraftPayment(method=method, amount=parse_cop(m.group(2)) if m.group(2) else None, reference=m.group(3)))
    return out or None


def parse_text(text: str) -> SaleDraft:
    draft = SaleDraft()
    for seg in _split_segments(text):
        low = seg.lower()
        if "consumidor final" in low:
            draft.final_consumer = True
            continue
        m = _CUSTOMER_RE.match(seg)
        if m:
            kind = ID_TYPES.get(m.group(1).lower().rstrip("."), ID_TYPES.get(m.group(1).lower()))
            number = re.sub(r"[.\s]", "", m.group(2))
            name = m.group(3).strip(" ,:-") or None
            draft.customer = DraftCustomer(id_type=kind, id_number=number.split("-")[0], name=name)
            continue
        if low.startswith(("cliente", "para ")):
            name = re.sub(r"^(cliente|para)\s*:?\s*", "", seg, flags=re.I).strip() or None
            draft.customer = draft.customer or DraftCustomer()
            draft.customer.name = draft.customer.name or name
            continue
        tel = re.match(r"^(?:tel(?:[eé]fono)?|cel(?:ular)?)\.?\s*:?\s*([\d +\-]{7,20})$", seg, re.I)
        if tel:
            draft.customer = draft.customer or DraftCustomer()
            draft.customer.phone = re.sub(r"\s", "", tel.group(1))
            continue
        pays = _parse_payments(seg)
        if pays is not None:
            draft.payments.extend(pays)
            continue
        if low.startswith(("nota", "observaci")):
            draft.notes = re.sub(r"^(notas?|observaci[oó]n(es)?)\s*:?\s*", "", seg, flags=re.I)
            continue
        draft.lines.append(_parse_product(seg))
    return draft


def _parse_product(seg: str) -> DraftLine:
    text, discount, price, qty = seg, None, None, None
    d = _DISCOUNT.search(text)
    if d:
        discount = Decimal((d.group(1) or d.group(2)).replace(",", "."))
        text = (text[: d.start()] + text[d.end():]).strip(" ,")
    p = _PRICE.search(" " + text)
    if p:
        price = parse_cop(p.group(1))
        text = (" " + text)[: p.start()].strip(" ,")
    q = _QTY_LEAD.match(text)
    if q:
        qty = Decimal(q.group(1).replace(",", "."))
        text = q.group(2).strip()
    # Sin cantidad al inicio no se asume ninguna: "tiras x 50" suele ser la presentación, no la cantidad.
    return DraftLine(text=text[:500], quantity=qty, price=price, discount_pct=discount)
