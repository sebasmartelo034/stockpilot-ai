import uuid
from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, Response, UploadFile
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_admin
from app.api.serializers import invoice_detail, invoice_summary
from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.core.storage import get_storage_from_settings
from app.models import ClarificationQuestion, Document, Invoice, InvoiceLine, SiigoExport, User
from app.services.ai_service.extractor import AIConfig, InvoiceExtractor
from app.services.invoice_service import pipeline
from app.services.ocr_service.files import MAX_UPLOAD_BYTES, FileRejected

router = APIRouter(prefix="/invoices", tags=["invoices"])


def _load(db: Session, invoice_id: uuid.UUID, lock: bool = False) -> Invoice:
    inv = db.get(Invoice, invoice_id, with_for_update=lock)
    if inv is None:
        raise HTTPException(404, "Factura no encontrada.")
    return inv


def _detail(db: Session, inv: Invoice) -> dict[str, Any]:
    qs = list(db.scalars(select(ClarificationQuestion).where(ClarificationQuestion.invoice_id == inv.id)))
    exps = list(db.scalars(select(SiigoExport).where(SiigoExport.invoice_id == inv.id).order_by(SiigoExport.created_at)))
    db.refresh(inv)
    return invoice_detail(inv, qs, exps)


def _err(exc: pipeline.PipelineError) -> HTTPException:
    return HTTPException(409, str(exc))


@router.post("", status_code=201)
async def upload(
    request: Request,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    user: User = Depends(get_current_user),
):
    content = await file.read(MAX_UPLOAD_BYTES + 1)
    try:
        inv = pipeline.register_upload(db, get_storage_from_settings(settings), content, file.filename or "factura", user.id)
    except pipeline.DuplicateDocument as exc:
        raise HTTPException(409, {"message": "Este archivo ya fue cargado.", "invoice_id": str(exc.invoice_id)}) from None
    except FileRejected as exc:
        raise HTTPException(422, str(exc)) from None
    return invoice_summary(inv)


@router.get("")
def list_invoices(
    status: str | None = Query(None, max_length=60),
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    q = select(Invoice)
    if status:
        q = q.where(Invoice.status.in_(status.split(",")))
    total = db.scalar(select(func.count()).select_from(q.subquery()))
    items = db.scalars(q.order_by(Invoice.created_at.desc()).offset((page - 1) * page_size).limit(page_size))
    return {"total": total, "page": page, "page_size": page_size, "results": [invoice_summary(i) for i in items]}


@router.get("/{invoice_id}")
def get_invoice(invoice_id: uuid.UUID, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    return _detail(db, _load(db, invoice_id))


@router.get("/{invoice_id}/document")
def original_document(invoice_id: uuid.UUID, db: Session = Depends(get_db), settings: Settings = Depends(get_settings), _: User = Depends(get_current_user)):
    inv = _load(db, invoice_id)
    doc = db.get(Document, inv.document_id)
    assert doc is not None
    content = get_storage_from_settings(settings).get(doc.storage_key)
    safe_name = "".join(c for c in doc.original_filename if c.isalnum() or c in "._- ")[:120] or "documento"
    return Response(content, media_type=doc.mime_type, headers={"Content-Disposition": f'inline; filename="{safe_name}"', "Content-Security-Policy": "sandbox"})


@router.post("/{invoice_id}/process")
def process(invoice_id: uuid.UUID, db: Session = Depends(get_db), settings: Settings = Depends(get_settings), user: User = Depends(get_current_user)):
    inv = _load(db, invoice_id, lock=True)

    def factory():
        return InvoiceExtractor(AIConfig(api_key=settings.anthropic_api_key or "", model=settings.anthropic_model))

    try:
        pipeline.process(db, get_storage_from_settings(settings), inv, user.id, factory)
    except pipeline.PipelineError as exc:
        raise _err(exc) from None
    return _detail(db, inv)


class HeaderPatch(BaseModel):
    changes: dict[str, Any]


@router.patch("/{invoice_id}")
def edit_header(invoice_id: uuid.UUID, body: HeaderPatch, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    inv = _load(db, invoice_id, lock=True)
    try:
        pipeline.edit_header(db, inv, body.changes, user.id)
    except pipeline.PipelineError as exc:
        db.rollback()
        raise _err(exc) from None
    return _detail(db, inv)


def _line(db: Session, inv: Invoice, line_id: uuid.UUID) -> InvoiceLine:
    ln = db.get(InvoiceLine, line_id)
    if ln is None or ln.invoice_id != inv.id:
        raise HTTPException(404, "Línea no encontrada.")
    return ln


@router.patch("/{invoice_id}/lines/{line_id}")
def edit_line(invoice_id: uuid.UUID, line_id: uuid.UUID, body: HeaderPatch, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    inv = _load(db, invoice_id, lock=True)
    try:
        pipeline.edit_line(db, inv, _line(db, inv, line_id), body.changes, user.id)
    except pipeline.PipelineError as exc:
        db.rollback()
        raise _err(exc) from None
    return _detail(db, inv)


class ProductDecision(BaseModel):
    action: str  # select | confirm | create_new | exclude | reset
    code: str | None = None
    new_product: dict[str, Any] | None = None


@router.post("/{invoice_id}/lines/{line_id}/product")
def line_product(invoice_id: uuid.UUID, line_id: uuid.UUID, body: ProductDecision, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    inv = _load(db, invoice_id, lock=True)
    try:
        pipeline.set_line_product(db, inv, _line(db, inv, line_id), body.action, user.id, body.code, body.new_product)
    except pipeline.PipelineError as exc:
        db.rollback()
        raise _err(exc) from None
    return _detail(db, inv)


class Answer(BaseModel):
    action: str
    payload: dict[str, Any] | None = None


@router.post("/{invoice_id}/questions/{question_id}/answer")
def answer(invoice_id: uuid.UUID, question_id: uuid.UUID, body: Answer, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    inv = _load(db, invoice_id, lock=True)
    q = db.get(ClarificationQuestion, question_id)
    if q is None or q.invoice_id != inv.id:
        raise HTTPException(404, "Pregunta no encontrada.")
    try:
        pipeline.answer_question(db, inv, q, body.action, user.id, body.payload)
    except pipeline.PipelineError as exc:
        db.rollback()
        raise _err(exc) from None
    return _detail(db, inv)


@router.get("/{invoice_id}/approval-summary")
def approval_summary(invoice_id: uuid.UUID, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    return pipeline.approval_summary(db, _load(db, invoice_id))


@router.post("/{invoice_id}/approve")
def approve(invoice_id: uuid.UUID, request: Request, db: Session = Depends(get_db), settings: Settings = Depends(get_settings), user: User = Depends(require_admin)):
    inv = _load(db, invoice_id, lock=True)
    try:
        pipeline.approve(db, get_storage_from_settings(settings), inv, user.id)
    except pipeline.PipelineError as exc:
        db.rollback()
        raise _err(exc) from None
    return _detail(db, inv)


class RegisterBody(BaseModel):
    siigo_document_ref: str


@router.post("/{invoice_id}/register")
def register(invoice_id: uuid.UUID, body: RegisterBody, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    inv = _load(db, invoice_id, lock=True)
    try:
        pipeline.mark_registered(db, inv, body.siigo_document_ref, user.id)
    except pipeline.PipelineError as exc:
        db.rollback()
        raise _err(exc) from None
    return _detail(db, inv)


class RejectBody(BaseModel):
    reason: str = ""


@router.post("/{invoice_id}/reject")
def reject(invoice_id: uuid.UUID, body: RejectBody, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    inv = _load(db, invoice_id, lock=True)
    try:
        pipeline.reject(db, inv, body.reason, user.id)
    except pipeline.PipelineError as exc:
        raise _err(exc) from None
    return _detail(db, inv)


@router.post("/{invoice_id}/reopen")
def reopen(invoice_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    inv = _load(db, invoice_id, lock=True)
    try:
        pipeline.reopen(db, inv, user.id)
    except pipeline.PipelineError as exc:
        db.rollback()
        raise _err(exc) from None
    return _detail(db, inv)
