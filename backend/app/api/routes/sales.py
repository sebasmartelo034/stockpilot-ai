"""Ventas inteligentes (Camino 2) y clientes."""
import uuid
from decimal import Decimal, InvalidOperation
from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.deps import client_ip, get_current_user, require_admin
from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.models import Customer, Sale, User
from app.repositories.audit import record_audit
from app.repositories.settings import set_setting
from app.services.ai_service.extractor import AIConfig, AIExtractionError
from app.services.sales_service import customers as cust
from app.services.sales_service import engine
from app.services.sales_service.ai_parser import SaleInterpreter
from app.services.sales_service.draft import DraftLine, DraftPayment, SaleDraft, parse_text

router = APIRouter(tags=["sales"])


def _err(exc: engine.SaleError) -> HTTPException:
    return HTTPException(exc.status, str(exc))


def _dec(v: Any, field: str) -> Decimal | None:
    if v in (None, ""):
        return None
    try:
        return Decimal(str(v).replace(",", "."))
    except InvalidOperation:
        raise HTTPException(422, f"{field}: número inválido.") from None


def _get(db: Session, sale_id: uuid.UUID, lock: bool = False) -> Sale:
    sale = db.get(Sale, sale_id, with_for_update=lock)
    if sale is None:
        raise HTTPException(404, "Venta no encontrada.")
    return sale


def _done(db: Session, sale: Sale, request: Request, user: User, action: str, details: dict | None = None) -> dict:
    found = engine.recompute(db, sale) if sale.status in engine.EDITABLE else []
    record_audit(db, action, user_id=user.id, entity_type="sale", entity_id=str(sale.id), details=details or {}, ip_address=client_ip(request), commit=False)
    db.commit()
    db.refresh(sale)
    return engine.sale_out(db, sale, found)


# --------------------------------------------------- Ventas ---------------------------------------------------

class FormLine(BaseModel):
    code: str | None = Field(None, max_length=30)
    text: str | None = Field(None, max_length=500)
    quantity: str | None = None
    discount_pct: str | None = None


class FormPayment(BaseModel):
    method: str = Field(max_length=60)
    amount: str | None = None
    reference: str | None = Field(None, max_length=60)


class NewSale(BaseModel):
    mode: str = Field(pattern="^(texto|formulario)$")
    idempotency_key: str = Field(min_length=8, max_length=64)
    text: str | None = Field(None, max_length=4000)
    customer_id: uuid.UUID | None = None
    final_consumer: bool = False
    lines: list[FormLine] = Field(default_factory=list, max_length=100)
    payments: list[FormPayment] = Field(default_factory=list, max_length=6)
    notes: str | None = Field(None, max_length=1000)


@router.post("/sales", status_code=201)
def create_sale(body: NewSale, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user), settings: Settings = Depends(get_settings)):
    ai_meta: dict | None = None
    if body.mode == "texto":
        text = (body.text or "").strip()
        if len(text) < 3:
            raise HTTPException(422, "Describe la venta.")
        existing = db.scalar(select(Sale).where(Sale.idempotency_key == body.idempotency_key))
        if existing is not None:  # reintento: no se vuelve a llamar a la IA
            return engine.sale_out(db, existing)
        draft = None
        if settings.anthropic_api_key:
            try:
                draft, ai_meta = SaleInterpreter(AIConfig(api_key=settings.anthropic_api_key, model=settings.anthropic_model)).interpret(text)
            except AIExtractionError as exc:
                ai_meta = {"engine": "reglas", "ai_error": str(exc)}
        if draft is None:
            draft = parse_text(text)
            ai_meta = {**(ai_meta or {}), "engine": "reglas"}
        raw = text
    else:
        draft = SaleDraft(
            final_consumer=body.final_consumer,
            lines=[DraftLine(text=(ln.text or ln.code or "").strip(), quantity=_dec(ln.quantity, "Cantidad"), discount_pct=_dec(ln.discount_pct, "Descuento"), code=ln.code) for ln in body.lines],
            payments=[DraftPayment(method=p.method, amount=_dec(p.amount, "Pago"), reference=p.reference) for p in body.payments],
            notes=body.notes,
        )
        raw = None
    try:
        sale, created = engine.create_sale(
            db, source=body.mode, draft=draft, idempotency_key=body.idempotency_key, user=user,
            raw_text=raw, ai_meta=ai_meta, customer_id=body.customer_id,
        )
    except engine.SaleError as exc:
        db.rollback()
        raise _err(exc) from None
    if not created:
        return engine.sale_out(db, sale)
    return _done(db, sale, request, user, "sale.created", {"mode": body.mode, "lines": len(sale.lines), "engine": (ai_meta or {}).get("engine")})


@router.get("/sales")
def list_sales(
    status: str | None = Query(None, max_length=200),
    q: str | None = Query(None, max_length=100),
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    query = select(Sale)
    if status:
        query = query.where(Sale.status.in_(status.split(",")))
    if q and q.strip():
        term = f"%{q.strip()}%"
        query = query.outerjoin(Customer, Customer.id == Sale.customer_id).where(
            or_(Sale.pos_document_number.ilike(term), Customer.name.ilike(term), Customer.id_number.ilike(term), Sale.raw_text.ilike(term))
        )
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    rows = list(db.scalars(query.order_by(Sale.created_at.desc()).offset((page - 1) * page_size).limit(page_size)))
    customers = {c.id: c for c in db.scalars(select(Customer).where(Customer.id.in_({s.customer_id for s in rows if s.customer_id})))}
    return {"total": total, "page": page, "page_size": page_size, "results": [engine.sale_summary(s, customers.get(s.customer_id)) for s in rows]}


@router.get("/sales/config")
def get_config(db: Session = Depends(get_db), _: User = Depends(get_current_user), settings: Settings = Depends(get_settings)):
    return {**engine.settings_of(db), "ai_enabled": bool(settings.anthropic_api_key)}


class SalesConfig(BaseModel):
    pos_prefix: str = Field("", max_length=15)
    max_discount_pct: float = Field(ge=0, le=100)
    price_column: int = Field(1, ge=1, le=12)
    payment_methods: list[str] = Field(min_length=1, max_length=15)


@router.put("/sales/config")
def put_config(body: SalesConfig, request: Request, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    methods = []
    for m in body.payment_methods:
        m = " ".join(m.split())[:40]
        if m and m not in methods:
            methods.append(m)
    if not methods:
        raise HTTPException(422, "Agrega al menos un medio de pago.")
    value = {
        "pos_prefix": body.pos_prefix.strip().upper(),
        "max_discount_pct": body.max_discount_pct,
        "price_column": body.price_column,
        "payment_methods": methods,
    }
    out = set_setting(db, "sales", value, user.id)
    record_audit(db, "settings.sales_updated", user_id=user.id, entity_type="setting", entity_id="sales", details=value, ip_address=client_ip(request))
    return out


@router.get("/sales/{sale_id}")
def get_sale(sale_id: uuid.UUID, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    sale = _get(db, sale_id)
    return engine.sale_out(db, sale)


class CustomerChoice(BaseModel):
    customer_id: uuid.UUID | None = None
    final_consumer: bool = False
    new: dict[str, str | None] | None = None


@router.put("/sales/{sale_id}/customer")
def set_customer(sale_id: uuid.UUID, body: CustomerChoice, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    sale = _get(db, sale_id, lock=True)
    try:
        c = engine.set_customer(db, sale, customer_id=body.customer_id, final=body.final_consumer, new=body.new, user=user)
    except engine.SaleError as exc:
        db.rollback()
        raise _err(exc) from None
    if body.new:
        record_audit(db, "customer.created", user_id=user.id, entity_type="customer", entity_id=str(c.id), details={"id_number": c.id_number}, ip_address=client_ip(request), commit=False)
    return _done(db, sale, request, user, "sale.customer_set", {"customer_id": str(c.id)})


class NewLine(BaseModel):
    text: str | None = Field(None, max_length=500)
    code: str | None = Field(None, max_length=30)
    quantity: str | None = None


@router.post("/sales/{sale_id}/lines")
def add_line(sale_id: uuid.UUID, body: NewLine, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    sale = _get(db, sale_id, lock=True)
    try:
        ln = engine.add_line(db, sale, body.text or "", _dec(body.quantity, "Cantidad"), body.code)
    except engine.SaleError as exc:
        db.rollback()
        raise _err(exc) from None
    db.flush()
    return _done(db, sale, request, user, "sale.line_added", {"line_id": str(ln.id), "code": ln.siigo_code})


class LineEdit(BaseModel):
    code: str | None = Field(None, max_length=30)
    confirm: bool = False
    quantity: str | None = None
    discount_pct: str | None = None
    vat_rate: str | None = None
    unit_price: str | None = None
    price_reason: str | None = Field(None, max_length=300)
    use_catalog_price: bool = False
    use_mentioned_price: bool = False


@router.patch("/sales/{sale_id}/lines/{line_id}")
def edit_line(sale_id: uuid.UUID, line_id: uuid.UUID, body: LineEdit, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    sale = _get(db, sale_id, lock=True)
    data = body.model_dump(exclude_unset=True)
    for key, label in (("quantity", "Cantidad"), ("discount_pct", "Descuento"), ("vat_rate", "IVA"), ("unit_price", "Precio")):
        if key in data:
            data[key] = _dec(data[key], label)
    try:
        engine.update_line(db, sale, line_id, data, user)
    except engine.SaleError as exc:
        db.rollback()
        raise _err(exc) from None
    details = {k: str(v) for k, v in data.items() if v not in (None, False)}
    return _done(db, sale, request, user, "sale.line_edited", {"line_id": str(line_id), **details})


@router.delete("/sales/{sale_id}/lines/{line_id}")
def delete_line(sale_id: uuid.UUID, line_id: uuid.UUID, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    sale = _get(db, sale_id, lock=True)
    try:
        engine.remove_line(sale, line_id)
    except engine.SaleError as exc:
        raise _err(exc) from None
    return _done(db, sale, request, user, "sale.line_removed", {"line_id": str(line_id)})


class Payments(BaseModel):
    payments: list[FormPayment] = Field(max_length=6)


@router.put("/sales/{sale_id}/payments")
def put_payments(sale_id: uuid.UUID, body: Payments, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    sale = _get(db, sale_id, lock=True)
    try:
        engine.set_payments(db, sale, [p.model_dump() for p in body.payments])
    except (engine.SaleError, InvalidOperation) as exc:
        db.rollback()
        raise HTTPException(422, str(exc) if isinstance(exc, engine.SaleError) else "Monto inválido.") from None
    return _done(db, sale, request, user, "sale.payments_set", {"payments": sale.payments})


class Notes(BaseModel):
    notes: str | None = Field(None, max_length=1000)


@router.patch("/sales/{sale_id}")
def edit_notes(sale_id: uuid.UUID, body: Notes, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    sale = _get(db, sale_id, lock=True)
    if sale.status not in engine.EDITABLE:
        raise HTTPException(409, "Esta venta ya no se puede editar.")
    sale.notes = (body.notes or "").strip() or None
    return _done(db, sale, request, user, "sale.notes_edited")


@router.post("/sales/{sale_id}/approve")
def approve(sale_id: uuid.UUID, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    sale = _get(db, sale_id, lock=True)
    try:
        engine.approve(db, sale, user)
    except engine.SaleError as exc:
        db.rollback()
        raise _err(exc) from None
    return _done(db, sale, request, user, "sale.approved", {"total": str(sale.total)})


@router.post("/sales/{sale_id}/reopen")
def reopen(sale_id: uuid.UUID, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    sale = _get(db, sale_id, lock=True)
    try:
        engine.reopen(sale)
    except engine.SaleError as exc:
        raise _err(exc) from None
    return _done(db, sale, request, user, "sale.reopened")


class Register(BaseModel):
    pos_document_number: str = Field(min_length=1, max_length=40)
    allow_other_prefix: bool = False


@router.post("/sales/{sale_id}/register")
def register(sale_id: uuid.UUID, body: Register, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    sale = _get(db, sale_id, lock=True)
    try:
        engine.register(db, sale, body.pos_document_number, user, body.allow_other_prefix)
    except engine.SaleError as exc:
        db.rollback()
        raise _err(exc) from None
    return _done(db, sale, request, user, "sale.registered", {"pos_document_number": sale.pos_document_number})


class Cancel(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


@router.post("/sales/{sale_id}/cancel")
def cancel(sale_id: uuid.UUID, body: Cancel, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    sale = _get(db, sale_id, lock=True)
    try:
        engine.cancel(sale, body.reason)
    except engine.SaleError as exc:
        raise _err(exc) from None
    return _done(db, sale, request, user, "sale.cancelled", {"reason": body.reason})


# --------------------------------------------------- Clientes ---------------------------------------------------

@router.get("/customers")
def list_customers(q: str | None = Query(None, max_length=100), limit: int = Query(20, ge=1, le=100), db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    total = db.scalar(select(func.count()).select_from(Customer).where(Customer.is_active.is_(True)))
    return {"total": total, "results": [cust.customer_out(c) for c in cust.search(db, q, limit)]}


class CustomerIn(BaseModel):
    id_type: str = Field(max_length=10)
    id_number: str = Field(max_length=30)
    name: str = Field(max_length=300)
    phone: str | None = Field(None, max_length=40)
    email: str | None = Field(None, max_length=200)
    address: str | None = Field(None, max_length=300)
    city: str | None = Field(None, max_length=120)


@router.post("/customers", status_code=201)
def create_customer(body: CustomerIn, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    try:
        c = cust.create(db, body.model_dump(), user.id)
    except cust.CustomerError as exc:
        db.rollback()
        raise HTTPException(422, str(exc)) from None
    record_audit(db, "customer.created", user_id=user.id, entity_type="customer", entity_id=str(c.id), details={"id_number": c.id_number}, ip_address=client_ip(request), commit=False)
    db.commit()
    return cust.customer_out(c)


class CustomerEdit(BaseModel):
    name: str | None = Field(None, max_length=300)
    phone: str | None = Field(None, max_length=40)
    email: str | None = Field(None, max_length=200)
    address: str | None = Field(None, max_length=300)
    city: str | None = Field(None, max_length=120)


@router.patch("/customers/{customer_id}")
def edit_customer(customer_id: uuid.UUID, body: CustomerEdit, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    c = db.get(Customer, customer_id)
    if c is None:
        raise HTTPException(404, "Cliente no encontrado.")
    try:
        cust.update(c, body.model_dump(exclude_unset=True))
    except cust.CustomerError as exc:
        db.rollback()
        raise HTTPException(422, str(exc)) from None
    record_audit(db, "customer.updated", user_id=user.id, entity_type="customer", entity_id=str(c.id), details={"fields": list(body.model_dump(exclude_unset=True))}, ip_address=client_ip(request), commit=False)
    db.commit()
    return cust.customer_out(c)


@router.post("/customers/import")
async def import_customers(request: Request, file: UploadFile = File(...), db: Session = Depends(get_db), user: User = Depends(require_admin)):
    content = await file.read(cust.MAX_IMPORT_BYTES + 1)
    try:
        res = cust.import_customers(db, content, user.id)
    except cust.CustomerError as exc:
        db.rollback()
        raise HTTPException(422, str(exc)) from None
    record_audit(db, "customer.imported", user_id=user.id, entity_type="customer", details={"file": (file.filename or "")[:200], "created": res.created, "updated": res.updated, "skipped": res.skipped}, ip_address=client_ip(request), commit=False)
    db.commit()
    return {"created": res.created, "updated": res.updated, "skipped": res.skipped, "columns": res.columns, "warnings": res.warnings[:50]}
