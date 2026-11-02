"""Motor de Ventas inteligentes (Camino 2).

Flujo: texto o formulario -> SaleDraft -> venta con líneas -> identificación de cliente y productos
-> precios del catálogo -> cálculos -> preguntas (issues) -> aprobación explícita -> ficha de caja
-> el usuario registra la venta en el POS de Siigo -> escribe el número del documento -> "registrada".

Las preguntas no se guardan: se derivan del estado actual cada vez, así nunca quedan desactualizadas.
"""
from __future__ import annotations

import re
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import CatalogProduct, Customer, ProductMapping, Sale, SaleLine, User
from app.repositories.settings import get_setting
from app.services import catalog_service
from app.services.product_matching.engine import LineInput, Matcher
from app.services.product_matching.normalize import basic_normalize, normalized_key
from app.services.sales_service import customers as cust
from app.services.sales_service.calc import ZERO, check_payments, final_unit_price, fmt, line_amounts, parse_cop, q2
from app.services.sales_service.draft import DraftLine, DraftPayment, SaleDraft
from app.services.siigo_service.files.catalog import _decimal
from app.services.siigo_service.files.template import vat_rate_from_charge_tax

SALES_NIT = "VENTAS"  # "proveedor" con el que se guarda la memoria de nombres usados al vender
EDITABLE = ("pendiente_informacion", "pendiente_aprobacion")
POS_NUMBER_RE = re.compile(r"^[A-Z0-9]{1,10}(?:-[A-Z0-9]{1,10}){0,3}$")


def num(v: Decimal) -> str:
    """Decimal sin notación científica ni ceros sobrantes: 10 -> '10', 2.50 -> '2.5'."""
    out = format(v.normalize(), "f")
    return out


class SaleError(ValueError):
    def __init__(self, message: str, status: int = 422):
        super().__init__(message)
        self.status = status


@dataclass
class Issue:
    code: str
    message: str
    blocking: bool = True
    line_id: str | None = None
    admin: bool = False  # requiere aprobación de un administrador

    def as_dict(self) -> dict:
        return {"code": self.code, "message": self.message, "blocking": self.blocking, "line_id": self.line_id, "admin": self.admin}


def settings_of(db: Session) -> dict:
    s = get_setting(db, "sales")
    s.setdefault("pos_prefix", "FV-4-")
    s.setdefault("max_discount_pct", 10)
    s.setdefault("price_column", 1)
    s.setdefault("payment_methods", ["Efectivo", "Tarjeta débito", "Tarjeta crédito", "Transferencia", "Nequi", "Daviplata"])
    return s


# ------------------------------------------------ Construcción ------------------------------------------------

def build_matcher(db: Session) -> Matcher:
    return catalog_service.build_matcher(db)


def create_sale(
    db: Session,
    *,
    source: str,
    draft: SaleDraft,
    idempotency_key: str,
    user: User,
    raw_text: str | None = None,
    ai_meta: dict | None = None,
    customer_id: uuid.UUID | None = None,
) -> tuple[Sale, bool]:
    """Crea la venta. Devuelve (venta, creada). Con la misma clave de idempotencia devuelve la existente."""
    key = (idempotency_key or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9\-]{8,64}", key):
        raise SaleError("Falta la clave de idempotencia de la solicitud.")
    existing = db.scalar(select(Sale).where(Sale.idempotency_key == key))
    if existing is not None:
        return existing, False
    sale = Sale(
        status="pendiente_informacion",
        source=source,
        raw_text=raw_text,
        idempotency_key=key,
        customer_hint={},
        payments=[],
        warnings=[f"No se entendió con certeza: {u}" for u in draft.unclear][:20],
        ai_meta=ai_meta,
        notes=draft.notes,
        created_by=user.id,
    )
    db.add(sale)
    db.flush()
    _apply_customer(db, sale, draft, customer_id)
    matcher = build_matcher(db) if draft.lines else None
    for dl in draft.lines:
        _add_line(db, sale, dl, matcher)
    sale.payments = _payments_from_draft(db, draft.payments)
    recompute(db, sale)
    return sale, True


def _apply_customer(db: Session, sale: Sale, draft: SaleDraft, customer_id: uuid.UUID | None) -> None:
    if customer_id:
        c = db.get(Customer, customer_id)
        if c is None or not c.is_active:
            raise SaleError("El cliente seleccionado no existe.")
        sale.customer_id = c.id
        return
    if draft.final_consumer and not (draft.customer and draft.customer.id_number):
        sale.customer_id = cust.final_consumer(db).id
        return
    if draft.customer:
        sale.customer_hint = draft.customer.as_hint()
        if draft.customer.id_number:
            try:
                c = cust.find_by_id(db, draft.customer.id_number)
            except cust.CustomerError:
                c = None
            if c is not None and c.is_active:
                sale.customer_id = c.id
                if draft.customer.name and basic_normalize(draft.customer.name) not in basic_normalize(c.name) and basic_normalize(c.name) not in basic_normalize(draft.customer.name):
                    sale.warnings = [*sale.warnings, f"El documento {c.id_number} está registrado a nombre de «{c.name}», no «{draft.customer.name}». Verifica."]


def _payments_from_draft(db: Session, payments: list[DraftPayment]) -> list[dict]:
    methods = settings_of(db)["payment_methods"]
    out = []
    for p in payments:
        out.append({
            "method": resolve_method(p.method, methods),
            "said": p.method,
            "amount": str(p.amount) if p.amount is not None else None,
            "reference": (p.reference or None),
        })
    return out


def resolve_method(said: str, methods: list[str]) -> str | None:
    """Mapea lo escrito al medio configurado. Ambiguo ('tarjeta' con débito y crédito) -> None (se pregunta)."""
    s = basic_normalize(said)
    if not s:
        return None
    exact = [m for m in methods if basic_normalize(m) == s]
    if exact:
        return exact[0]
    hits = [m for m in methods if s in basic_normalize(m) or basic_normalize(m) in s]
    if len(hits) == 1:
        return hits[0]
    if "debito" in s:
        hits = [m for m in methods if "debito" in basic_normalize(m)]
    elif "credito" in s:
        hits = [m for m in methods if "credito" in basic_normalize(m)]
    return hits[0] if len(hits) == 1 else None


def _next_line_no(sale: Sale) -> int:
    return max((ln.line_no for ln in sale.lines), default=0) + 1


def _add_line(db: Session, sale: Sale, dl: DraftLine, matcher: Matcher | None) -> SaleLine:
    if dl.quantity is not None and dl.quantity <= 0:
        dl.quantity = None
    ln = SaleLine(
        sale_id=sale.id,
        line_no=_next_line_no(sale),
        requested_text=dl.text[:500] or "(sin descripción)",
        quantity=dl.quantity,
        match_status="pending",
        match_candidates=[],
        price_overridden=False,
        mentioned_price=dl.price,
        discount_pct=dl.discount_pct if dl.discount_pct is not None else ZERO,
    )
    sale.lines.append(ln)
    if dl.code:
        p = catalog_service.product_by_code(db, dl.code)
        if p is None:
            raise SaleError(f"El código {dl.code} no está en el catálogo cargado.")
        _set_product(ln, p, "confirmed", "exact", "form")
    elif matcher is not None:
        _match(ln, matcher)
    return ln


def _match(ln: SaleLine, matcher: Matcher) -> None:
    res = matcher.match(LineInput(description=ln.requested_text, supplier_nit=SALES_NIT))
    ln.match_candidates = [
        {"code": c.code, "name": c.name, "score": c.score, "level": c.level, "conflicts": c.conflicts, "missing": c.missing}
        for c in res.candidates
    ]
    ln.match_level = res.level
    if res.best is not None and res.level == "exact":
        ln.match_status, ln.siigo_code, ln.product_name = "confirmed", res.best.code, res.best.name
    elif res.best is not None and res.level == "high":
        ln.match_status, ln.siigo_code, ln.product_name = "proposed", res.best.code, res.best.name
    else:
        ln.match_status, ln.siigo_code, ln.product_name = "unknown", None, None


def _set_product(ln: SaleLine, p: CatalogProduct, status: str, level: str, method: str) -> None:
    ln.siigo_code, ln.product_name, ln.match_status, ln.match_level = p.code, p.name, status, level
    if method == "form":
        ln.match_candidates = []


# ------------------------------------------------- Cálculo -------------------------------------------------

def _catalog_price(p: CatalogProduct, column: int) -> Decimal | None:
    if column == 1:
        return p.sale_price_1
    return _decimal((p.row or {}).get(f"price_{column}", "") or "")


def _tax_of(p: CatalogProduct) -> tuple[Decimal | None, str]:
    if not (p.charge_tax or "").strip():
        return ZERO, "Sin impuesto en el catálogo"
    rate = vat_rate_from_charge_tax(p.charge_tax)
    if rate is None:
        return None, p.charge_tax or ""
    return Decimal(str(rate)), p.charge_tax or ""


def recompute(db: Session, sale: Sale) -> list[Issue]:
    """Recalcula precios, totales y estado. Solo cambia el estado si la venta está en edición."""
    cfg = settings_of(db)
    column = int(cfg.get("price_column") or 1)
    products = {}
    codes = {ln.siigo_code for ln in sale.lines if ln.siigo_code}
    for code in codes:
        p = catalog_service.product_by_code(db, code)
        if p is not None:
            products[code] = p

    subtotal = discount = vat = total = ZERO
    complete = bool(sale.lines)
    for ln in sale.lines:
        p = products.get(ln.siigo_code) if ln.siigo_code else None
        if p is not None:
            ln.catalog_price = _catalog_price(p, column)
            ln.catalog_price_includes_vat = p.price_includes_vat
            if ln.tax_label is None or not ln.tax_label.startswith("Manual"):
                rate, label = _tax_of(p)
                ln.vat_rate, ln.tax_label = rate, label
            if not ln.price_overridden:
                ln.unit_price = (
                    final_unit_price(ln.catalog_price, bool(p.price_includes_vat), ln.vat_rate)
                    if ln.catalog_price is not None and ln.vat_rate is not None
                    else None
                )
        elif ln.siigo_code is None and not ln.price_overridden:
            ln.catalog_price = ln.unit_price = None
        if ln.quantity and ln.unit_price is not None and ln.vat_rate is not None and ln.siigo_code:
            a = line_amounts(ln.quantity, ln.unit_price, ln.discount_pct or ZERO, ln.vat_rate)
            ln.discount_amount, ln.total, ln.vat_amount, ln.subtotal = a.discount, a.total, a.vat, a.subtotal
            subtotal += a.subtotal
            discount += a.discount
            vat += a.vat
            total += a.total
        else:
            ln.discount_amount = ln.total = ln.vat_amount = ln.subtotal = None
            complete = False
    if complete:
        sale.subtotal, sale.discount_total, sale.vat_total, sale.total = subtotal, discount, vat, total
        _fill_single_payment(sale)
        chk = check_payments(total, _valid_payments(sale)) if _payments_complete(sale) else None
        sale.change_due = chk.change_due if chk and chk.ok else None
    else:
        sale.subtotal = sale.discount_total = sale.vat_total = sale.total = sale.change_due = None

    found = issues(db, sale, cfg, products)
    if sale.status in EDITABLE:
        sale.status = "pendiente_informacion" if any(i.blocking for i in found) else "pendiente_aprobacion"
    return found


def _fill_single_payment(sale: Sale) -> None:
    """Un único medio de pago sin monto se entiende como el pago del total (no hay otra lectura posible)."""
    pays = list(sale.payments or [])
    if len(pays) == 1 and pays[0].get("amount") in (None, "") and sale.total is not None:
        pays[0] = {**pays[0], "amount": str(sale.total), "auto": True}
        sale.payments = pays
    elif len(pays) == 1 and pays[0].get("auto") and sale.total is not None and pays[0].get("amount") != str(sale.total):
        pays[0] = {**pays[0], "amount": str(sale.total)}
        sale.payments = pays


def _payments_complete(sale: Sale) -> bool:
    return bool(sale.payments) and all(p.get("method") and p.get("amount") not in (None, "") for p in sale.payments)


def _valid_payments(sale: Sale) -> list[dict]:
    return [{"method": p["method"], "amount": Decimal(str(p["amount"]))} for p in sale.payments]


def issues(db: Session, sale: Sale, cfg: dict | None = None, products: dict | None = None) -> list[Issue]:
    cfg = cfg or settings_of(db)
    out: list[Issue] = []
    customer = db.get(Customer, sale.customer_id) if sale.customer_id else None
    if customer is None:
        hint = sale.customer_hint or {}
        if hint.get("id_number"):
            out.append(Issue("customer_not_found", f"El cliente con documento {hint['id_number']} no está registrado. Créalo o elige otro cliente."))
        elif hint.get("name"):
            out.append(Issue("customer_missing", f"Falta el documento de «{hint['name']}». Búscalo, créalo o usa Consumidor Final."))
        else:
            out.append(Issue("customer_missing", "¿A quién se le vende? Busca el cliente, créalo o usa Consumidor Final."))
    elif customer.source == "local":
        out.append(Issue("customer_local", f"«{customer.name}» se creó en StockPilot: si no existe en Siigo, créalo en el POS al facturar.", blocking=False))

    if catalog_service.current_import(db) is None:
        out.append(Issue("catalog_missing", "No hay catálogo de Siigo cargado: cárgalo en Compras → Productos para identificar productos y precios."))
    if not sale.lines:
        out.append(Issue("no_lines", "Agrega al menos un producto."))
    max_disc = Decimal(str(cfg.get("max_discount_pct") or 0))
    for ln in sale.lines:
        lid, label = str(ln.id), f"Línea {ln.line_no} («{ln.requested_text}»)"
        if ln.match_status == "unknown" or not ln.siigo_code:
            if ln.match_candidates:
                out.append(Issue("product_ambiguous", f"{label}: elige el producto correcto entre las opciones o búscalo.", line_id=lid))
            else:
                out.append(Issue("product_not_found", f"{label}: no encontré este producto en el catálogo. Búscalo o quita la línea.", line_id=lid))
        elif ln.match_status == "proposed":
            out.append(Issue("product_confirm", f"{label}: confirma que es «{ln.product_name}» ({ln.siigo_code}).", line_id=lid))
        if ln.quantity is None:
            out.append(Issue("quantity_missing", f"{label}: ¿cuántas unidades?", line_id=lid))
        if ln.siigo_code:
            if products is not None and ln.siigo_code not in products:
                out.append(Issue("product_gone", f"{label}: el código {ln.siigo_code} ya no está en el catálogo vigente.", line_id=lid))
            if ln.vat_rate is None:
                out.append(Issue("tax_unknown", f"{label}: el impuesto del catálogo es «{ln.tax_label}». Indica la tarifa de IVA que aplica.", line_id=lid))
            if ln.unit_price is None and ln.vat_rate is not None:
                out.append(Issue("price_missing", f"{label}: el producto no tiene precio de venta en el catálogo. Escribe el precio.", line_id=lid))
            if ln.mentioned_price is not None and ln.unit_price is not None and not ln.price_overridden and q2(ln.mentioned_price) != q2(ln.unit_price):
                out.append(Issue(
                    "price_differs",
                    f"{label}: el texto dice ${fmt(ln.mentioned_price)} pero el catálogo da ${fmt(ln.unit_price)} (IVA incluido). ¿Cuál se cobra?",
                    line_id=lid,
                ))
            if ln.price_overridden:
                out.append(Issue("price_override", f"{label}: precio cambiado a ${fmt(ln.unit_price or ZERO)} (catálogo: {('$' + fmt(final_unit_price(ln.catalog_price, bool(ln.catalog_price_includes_vat), ln.vat_rate))) if ln.catalog_price is not None and ln.vat_rate is not None else 'sin precio'}). Motivo: {ln.price_reason}.", blocking=False, line_id=lid, admin=ln.catalog_price is not None))
        if ln.discount_pct and ln.discount_pct > max_disc:
            out.append(Issue("discount_over_limit", f"{label}: descuento de {num(ln.discount_pct)} % supera el máximo de {num(max_disc)} %.", blocking=False, line_id=lid, admin=True))

    if not sale.payments:
        out.append(Issue("payment_missing", "¿Cómo paga el cliente? Agrega el medio de pago."))
    else:
        for i, p in enumerate(sale.payments, start=1):
            if not p.get("method"):
                out.append(Issue("payment_method_unknown", f"Pago {i}: «{p.get('said') or ''}» no corresponde a un medio de pago configurado. Elígelo."))
        missing_amounts = [p for p in sale.payments if p.get("amount") in (None, "")]
        if missing_amounts:
            out.append(Issue("payment_amount_missing", "Con varios medios de pago, escribe cuánto se paga con cada uno."))
        elif sale.total is not None and all(p.get("method") for p in sale.payments):
            chk = check_payments(sale.total, _valid_payments(sale))
            if not chk.ok:
                out.append(Issue("payment_mismatch", chk.message or "Los pagos no cuadran con el total."))
    out.append(Issue("stock_unverified", "Existencias: StockPilot no recibe el inventario de Siigo. El POS confirmará si hay unidades.", blocking=False))
    return out


def requires_admin(found: list[Issue]) -> bool:
    return any(i.admin for i in found)


# ------------------------------------------------- Acciones -------------------------------------------------

def _editable(sale: Sale) -> None:
    if sale.status not in EDITABLE:
        raise SaleError("Esta venta ya no se puede editar. Reábrela si aún no se registró en el POS.", 409)


def set_customer(db: Session, sale: Sale, *, customer_id: uuid.UUID | None = None, final: bool = False, new: dict | None = None, user: User) -> Customer:
    _editable(sale)
    if final:
        c = cust.final_consumer(db)
    elif customer_id:
        c = db.get(Customer, customer_id)
        if c is None or not c.is_active:
            raise SaleError("Cliente no encontrado.", 404)
    elif new:
        try:
            c = cust.create(db, new, user.id)
        except cust.CustomerError as exc:
            raise SaleError(str(exc)) from None
    else:
        raise SaleError("Indica el cliente.")
    sale.customer_id = c.id
    return c


def add_line(db: Session, sale: Sale, text: str, quantity: Decimal | None, code: str | None) -> SaleLine:
    _editable(sale)
    if len(sale.lines) >= 100:
        raise SaleError("Una venta admite máximo 100 líneas.")
    text = (text or "").strip()
    if not text and not code:
        raise SaleError("Escribe el producto.")
    dl = DraftLine(text=text or code or "", quantity=quantity, code=code)
    ln = _add_line(db, sale, dl, None if code else build_matcher(db))
    if code and not text:
        ln.requested_text = ln.product_name or code
    return ln


def update_line(db: Session, sale: Sale, line_id: uuid.UUID, data: dict, user: User) -> SaleLine:
    _editable(sale)
    ln = next((x for x in sale.lines if x.id == line_id), None)
    if ln is None:
        raise SaleError("Línea no encontrada.", 404)
    if "code" in data and data["code"]:
        p = catalog_service.product_by_code(db, str(data["code"]))
        if p is None:
            raise SaleError("Ese código no está en el catálogo cargado.")
        _set_product(ln, p, "confirmed", "manual", "manual")
        ln.price_overridden, ln.price_reason, ln.tax_label, ln.vat_rate = False, None, None, None
    if data.get("confirm") and ln.match_status == "proposed":
        ln.match_status = "confirmed"
    if "quantity" in data:
        q = data["quantity"]
        if q is None or Decimal(str(q)) <= 0:
            raise SaleError("La cantidad debe ser mayor que cero.")
        ln.quantity = Decimal(str(q))
    if "discount_pct" in data:
        dp = Decimal(str(data["discount_pct"] or 0))
        if not (ZERO <= dp <= 100):
            raise SaleError("El descuento debe estar entre 0 % y 100 %.")
        ln.discount_pct = dp
    if "vat_rate" in data and data["vat_rate"] is not None:
        vr = Decimal(str(data["vat_rate"]))
        if vr not in (Decimal(0), Decimal(5), Decimal(19)):
            raise SaleError("La tarifa de IVA debe ser 0, 5 o 19 %.")
        ln.vat_rate, ln.tax_label = vr, f"Manual: IVA {num(vr)} %"
    if data.get("use_catalog_price"):
        ln.price_overridden, ln.price_reason, ln.mentioned_price = False, None, None
    if data.get("use_mentioned_price"):
        if ln.mentioned_price is None:
            raise SaleError("Esta línea no tiene un precio mencionado.")
        data = {**data, "unit_price": str(ln.mentioned_price), "price_reason": data.get("price_reason") or "Precio indicado en la venta"}
    if data.get("unit_price") not in (None, ""):
        price = Decimal(str(data["unit_price"]))
        if price <= 0:
            raise SaleError("El precio debe ser mayor que cero.")
        reason = (data.get("price_reason") or "").strip()
        if len(reason) < 3:
            raise SaleError("Escribe el motivo del cambio de precio.")
        ln.unit_price, ln.price_overridden, ln.price_reason = q2(price), True, reason[:300]
    return ln


def remove_line(sale: Sale, line_id: uuid.UUID) -> None:
    _editable(sale)
    ln = next((x for x in sale.lines if x.id == line_id), None)
    if ln is None:
        raise SaleError("Línea no encontrada.", 404)
    sale.lines.remove(ln)


def set_payments(db: Session, sale: Sale, payments: list[dict]) -> None:
    _editable(sale)
    methods = settings_of(db)["payment_methods"]
    if len(payments) > 6:
        raise SaleError("Máximo 6 medios de pago por venta.")
    out = []
    for p in payments:
        method = (p.get("method") or "").strip()
        if method not in methods:
            raise SaleError(f"«{method}» no es un medio de pago configurado.")
        amount = p.get("amount")
        if amount not in (None, ""):
            amount_d = parse_cop(str(amount))
            if amount_d is None or amount_d <= 0:
                raise SaleError("Cada pago debe ser un monto mayor que cero.")
            amount = str(amount_d)
        else:
            amount = None
        out.append({"method": method, "said": method, "amount": amount, "reference": (p.get("reference") or "").strip()[:60] or None})
    sale.payments = out


def approve(db: Session, sale: Sale, user: User) -> None:
    if sale.status != "pendiente_aprobacion":
        raise SaleError("La venta tiene información pendiente o ya fue aprobada.", 409)
    found = recompute(db, sale)
    if any(i.blocking for i in found):
        raise SaleError("Aún hay preguntas sin resolver.", 409)
    if requires_admin(found) and user.role != "admin":
        raise SaleError("Esta venta tiene precios cambiados o descuentos sobre el límite: la aprueba un administrador.", 403)
    c = db.get(Customer, sale.customer_id)
    assert c is not None
    sale.customer_snapshot = cust.customer_out(c)
    sale.status, sale.approved_by, sale.approved_at = "aprobada", user.id, datetime.now(UTC)
    _learn_names(db, sale, user)


def _learn_names(db: Session, sale: Sale, user: User) -> None:
    """Memoriza los nombres escritos que el usuario confirmó a mano (la próxima vez se reconocen solos)."""
    for ln in sale.lines:
        if sale.source != "texto" or ln.match_level == "exact" or not ln.siigo_code:
            continue
        key = normalized_key(ln.requested_text)
        if not key:
            continue
        exists = db.scalar(select(ProductMapping).where(
            ProductMapping.supplier_nit == SALES_NIT,
            ProductMapping.supplier_description_normalized == key,
            ProductMapping.is_active.is_(True),
        ))
        if exists is not None:
            exists.siigo_product_code = ln.siigo_code
            continue
        db.add(ProductMapping(
            siigo_product_code=ln.siigo_code,
            supplier_nit=SALES_NIT,
            supplier_description=ln.requested_text[:500],
            supplier_description_normalized=key[:500],
            is_active=True,
            confirmed_at=datetime.now(UTC),
            confirmed_by=user.id,
        ))


def reopen(sale: Sale) -> None:
    if sale.status != "aprobada":
        raise SaleError("Solo se reabre una venta aprobada que no se ha registrado.", 409)
    sale.status, sale.approved_by, sale.approved_at, sale.customer_snapshot = "pendiente_aprobacion", None, None, None


def normalize_pos_number(value: str) -> str:
    s = re.sub(r"\s+", "", (value or "").upper()).replace("–", "-")
    if not POS_NUMBER_RE.fullmatch(s) or not any(ch.isdigit() for ch in s):
        raise SaleError("Escribe el número del documento tal como aparece en el POS, por ejemplo FV-4-118.")
    return s


def register(db: Session, sale: Sale, pos_number: str, user: User, allow_other_prefix: bool = False) -> None:
    if sale.status == "registrada":
        if sale.pos_document_number == normalize_pos_number(pos_number):
            return  # repetir la misma confirmación no cambia nada
        raise SaleError(f"Esta venta ya está registrada como {sale.pos_document_number}.", 409)
    if sale.status != "aprobada":
        raise SaleError("Primero aprueba la venta y regístrala en el POS.", 409)
    number = normalize_pos_number(pos_number)
    prefix = (settings_of(db).get("pos_prefix") or "").upper()
    if prefix and not number.startswith(prefix) and not allow_other_prefix:
        raise SaleError(f"El número no empieza por {prefix}. Revísalo; si es correcto, confirma que el prefijo es distinto.", 422)
    other = db.scalar(select(Sale).where(Sale.pos_document_number == number, Sale.id != sale.id))
    if other is not None:
        raise SaleError(f"El documento {number} ya está asociado a otra venta de StockPilot.", 409)
    sale.pos_document_number, sale.status = number, "registrada"
    sale.registered_by, sale.registered_at = user.id, datetime.now(UTC)


def cancel(sale: Sale, reason: str) -> None:
    if sale.status == "registrada":
        raise SaleError("La venta ya está en Siigo. Anúlala con una nota crédito en Siigo; StockPilot conserva el registro.", 409)
    if sale.status == "cancelada":
        return
    reason = (reason or "").strip()
    if len(reason) < 3:
        raise SaleError("Escribe el motivo de la cancelación.")
    sale.status, sale.cancelled_reason = "cancelada", reason[:500]


# ------------------------------------------------- Salida -------------------------------------------------

def d(v: Decimal | None) -> str | None:
    return None if v is None else str(q2(v)) if isinstance(v, Decimal) else str(v)


def line_out(ln: SaleLine) -> dict:
    return {
        "id": str(ln.id),
        "line_no": ln.line_no,
        "requested_text": ln.requested_text,
        "quantity": None if ln.quantity is None else num(ln.quantity),
        "match_status": ln.match_status,
        "match_level": ln.match_level,
        "match_candidates": ln.match_candidates or [],
        "siigo_code": ln.siigo_code,
        "product_name": ln.product_name,
        "catalog_price": d(ln.catalog_price),
        "catalog_price_includes_vat": ln.catalog_price_includes_vat,
        "vat_rate": None if ln.vat_rate is None else num(ln.vat_rate),
        "tax_label": ln.tax_label,
        "unit_price": d(ln.unit_price),
        "price_overridden": ln.price_overridden,
        "price_reason": ln.price_reason,
        "mentioned_price": d(ln.mentioned_price),
        "discount_pct": num(ln.discount_pct or ZERO),
        "discount_amount": d(ln.discount_amount),
        "subtotal": d(ln.subtotal),
        "vat_amount": d(ln.vat_amount),
        "total": d(ln.total),
    }


def sale_summary(sale: Sale, customer: Customer | None = None) -> dict:
    snap = sale.customer_snapshot or (cust.customer_out(customer) if customer else None)
    return {
        "id": str(sale.id),
        "status": sale.status,
        "source": sale.source,
        "customer_name": snap["name"] if snap else (sale.customer_hint or {}).get("name"),
        "customer_id_number": snap["id_number"] if snap else (sale.customer_hint or {}).get("id_number"),
        "total": d(sale.total),
        "lines": len(sale.lines),
        "pos_document_number": sale.pos_document_number,
        "created_at": sale.created_at.isoformat() if sale.created_at else None,
        "approved_at": sale.approved_at.isoformat() if sale.approved_at else None,
        "registered_at": sale.registered_at.isoformat() if sale.registered_at else None,
    }


def sale_out(db: Session, sale: Sale, found: list[Issue] | None = None) -> dict:
    customer = db.get(Customer, sale.customer_id) if sale.customer_id else None
    if found is None:
        found = issues(db, sale) if sale.status in EDITABLE else []
    chk = None
    if sale.total is not None and _payments_complete(sale):
        c = check_payments(sale.total, _valid_payments(sale))
        chk = {"paid": d(c.paid), "difference": d(c.difference), "ok": c.ok}
    return {
        **sale_summary(sale, customer),
        "raw_text": sale.raw_text,
        "customer": cust.customer_out(customer) if customer else None,
        "customer_snapshot": sale.customer_snapshot,
        "customer_hint": sale.customer_hint or {},
        "lines": [line_out(ln) for ln in sale.lines],
        "payments": sale.payments or [],
        "payment_check": chk,
        "subtotal": d(sale.subtotal),
        "discount_total": d(sale.discount_total),
        "vat_total": d(sale.vat_total),
        "total": d(sale.total),
        "change_due": d(sale.change_due),
        "notes": sale.notes,
        "warnings": sale.warnings or [],
        "issues": [i.as_dict() for i in found],
        "requires_admin": requires_admin(found),
        "interpreted_by": (sale.ai_meta or {}).get("engine"),
        "cancelled_reason": sale.cancelled_reason,
    }
