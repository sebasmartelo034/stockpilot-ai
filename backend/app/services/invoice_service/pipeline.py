"""Flujo de una factura: carga → procesamiento → revisión → aprobación → registro en Siigo (por archivos).

Cada paso que modifica datos queda en auditoría. Nada se procesa sin que el usuario lo pida, y nada se
genera para Siigo sin aprobación.
"""
from __future__ import annotations

import logging
import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.storage import Storage
from app.models import (
    ClarificationQuestion,
    CostRecord,
    Document,
    FieldCorrection,
    Invoice,
    InvoiceLine,
    PriceChange,
    ProductMapping,
    SiigoExport,
)
from app.repositories.audit import record_audit
from app.repositories.settings import active_pricing_rule, get_setting
from app.services import catalog_service
from app.services.ai_service.extractor import AIExtractionError, InvoiceExtractor
from app.services.invoice_service.dian_xml import DianXmlError, parse_dian_invoice, read_zip
from app.services.invoice_service.extracted import ExtractedInvoice, ExtractedLine
from app.services.invoice_service.review import (
    QuestionDraft,
    invoice_status,
    match_to_line_state,
    new_product_row,
    price_change_question,
    questions_for_issues,
    questions_for_line,
    regulatory_questions,
    suggest_next_code,
)
from app.services.invoice_service.validation import validate
from app.services.ocr_service.files import CheckedFile, check_upload, image_for_api
from app.services.pricing_service.calc import compare_cost, exceeds_variation, suggested_price, unit_cost
from app.services.product_matching.engine import LineInput
from app.services.product_matching.normalize import normalized_key
from app.services.siigo_service.api.service import normalize_nit
from app.services.siigo_service.files.exporters import (
    ExportValidationError,
    GuideLine,
    build_association_guide,
    build_product_files,
    validate_product_row,
)

EDITABLE_HEADER = {
    "supplier_name": str, "supplier_nit": str, "invoice_number": str, "issue_date": date, "due_date": date,
    "payment_form": str, "observations": str, "subtotal": Decimal, "vat_total": Decimal, "discount_total": Decimal,
    "other_taxes_total": Decimal, "withholdings_total": Decimal, "total": Decimal,
}
EDITABLE_LINE = {
    "name": str, "supplier_code": str, "barcode": str, "quantity": Decimal, "unit_price": Decimal, "discount": Decimal,
    "vat_rate": Decimal, "vat_amount": Decimal, "subtotal": Decimal, "total": Decimal,
}
LINE_ATTRIBUTES = ("lot", "expiry_date", "invima")


class PipelineError(Exception):
    """Error de negocio con mensaje para el usuario."""


class DuplicateDocument(PipelineError):
    def __init__(self, invoice_id: uuid.UUID):
        super().__init__("Este archivo ya fue cargado antes.")
        self.invoice_id = invoice_id


logger = logging.getLogger("stockpilot")
STUCK_AFTER = timedelta(minutes=5)  # más que el tiempo máximo de lectura con IA (120 s)


# ------------------------------------------------------------------ carga
def register_upload(db: Session, storage: Storage, content: bytes, filename: str, user_id: uuid.UUID) -> Invoice:
    checked: CheckedFile = check_upload(content, filename)
    existing = db.scalar(select(Document).where(Document.sha256 == checked.sha256))
    if existing:
        inv = db.scalar(select(Invoice).where(Invoice.document_id == existing.id))
        if inv:
            raise DuplicateDocument(inv.id)
    key = f"documents/{checked.sha256[:2]}/{checked.sha256}{checked.extension}"
    storage.put(key, content, checked.mime)
    doc = existing or Document(
        sha256=checked.sha256,
        original_filename=filename[:255],
        mime_type=checked.mime,
        size_bytes=checked.size,
        storage_key=key,
        uploaded_by=user_id,
    )
    db.add(doc)
    db.flush()
    inv = Invoice(document_id=doc.id, status="uploaded", source_kind=checked.kind, created_by=user_id, warnings=[])
    db.add(inv)
    db.commit()
    record_audit(db, "invoice.uploaded", user_id=user_id, entity_type="invoice", entity_id=str(inv.id), details={"filename": filename[:255], "kind": checked.kind, "sha256": checked.sha256})
    return inv


# ------------------------------------------------------------------ procesamiento
def _extract(db: Session, storage: Storage, inv: Invoice, extractor_factory) -> ExtractedInvoice:
    doc = db.get(Document, inv.document_id)
    assert doc is not None
    content = storage.get(doc.storage_key)
    if inv.source_kind == "zip":
        xml, _names = read_zip(content)
        return parse_dian_invoice(xml)
    if inv.source_kind == "xml":
        return parse_dian_invoice(content)
    extractor: InvoiceExtractor = extractor_factory()
    if inv.source_kind == "image":
        data, mime = image_for_api(content)
    else:
        data, mime = content, "application/pdf"
    extracted, meta = extractor.extract(data, mime)
    inv.ai_meta = {"model": meta.get("model"), "usage": meta.get("usage")}
    return extracted


def process(db: Session, storage: Storage, inv: Invoice, user_id: uuid.UUID, extractor_factory) -> Invoice:
    if inv.status == "extracting":
        # Una lectura interrumpida (servidor reiniciado, conexión cortada) deja la factura en "extracting".
        # Pasado el tiempo máximo de lectura se puede reintentar; antes, es que todavía se está leyendo.
        started = inv.updated_at
        if started is not None and started.tzinfo is None:
            started = started.replace(tzinfo=UTC)
        if started is not None and datetime.now(UTC) - started < STUCK_AFTER:
            raise PipelineError("La factura se está leyendo en este momento. Espera un par de minutos y recarga la página.")
    elif inv.status not in ("uploaded", "failed"):
        raise PipelineError("Esta factura ya fue procesada.")
    inv.status = "extracting"
    db.commit()
    try:
        extracted = _extract(db, storage, inv, extractor_factory)
    except Exception as exc:  # cualquier fallo deja la factura reintentable, nunca "leyendo" para siempre
        known = isinstance(exc, (DianXmlError, AIExtractionError, ValueError))
        message = str(exc)[:1000] if known else "Error inesperado al leer la factura. Intenta de nuevo."
        if not known:
            logger.exception("Fallo inesperado leyendo la factura %s", inv.id)
        db.rollback()
        inv.status, inv.error_message = "failed", message
        db.commit()
        record_audit(db, "invoice.extraction_failed", user_id=user_id, entity_type="invoice", entity_id=str(inv.id), details={"error": message[:300]})
        return inv

    inv.extracted_original = extracted.to_json()
    inv.warnings = extracted.warnings
    inv.error_message = None
    _apply_header(inv, extracted)

    # Duplicado exacto: mismo NIT y número que otra factura no rechazada.
    dup = _find_duplicate(db, inv)
    if dup is not None:
        inv.status = "rejected"
        inv.rejected_reason = (
            f"Duplicada: la factura {inv.invoice_number} del NIT {inv.supplier_nit} ya está cargada "
            f"(estado: {dup.status}). Revisa la existente."
        )
        db.commit()
        record_audit(db, "invoice.duplicate_rejected", user_id=user_id, entity_type="invoice", entity_id=str(inv.id), details={"existing": str(dup.id)})
        return inv

    for ln in extracted.lines:
        inv.lines.append(_line_from_extracted(ln))
    db.flush()
    recompute(db, inv)
    record_audit(db, "invoice.processed", user_id=user_id, entity_type="invoice", entity_id=str(inv.id), details={"source": extracted.source, "lines": len(extracted.lines), "status": inv.status})
    return inv


def _apply_header(inv: Invoice, ex: ExtractedInvoice) -> None:
    nit, dv = normalize_nit(ex.supplier_nit)
    inv.supplier_name = ex.supplier_name
    inv.supplier_nit = nit
    inv.supplier_dv = ex.supplier_dv or dv
    inv.invoice_prefix = ex.invoice_prefix
    inv.invoice_number = ex.invoice_number
    inv.cufe = ex.cufe
    inv.issue_date, inv.due_date = ex.issue_date, ex.due_date
    inv.currency, inv.payment_form, inv.observations = ex.currency, ex.payment_form, ex.observations
    inv.subtotal, inv.discount_total, inv.tax_base = ex.subtotal, ex.discount_total, ex.tax_base
    inv.vat_total, inv.other_taxes_total, inv.withholdings_total, inv.total = ex.vat_total, ex.other_taxes_total, ex.withholdings_total, ex.total


def _find_duplicate(db: Session, inv: Invoice) -> Invoice | None:
    if not inv.supplier_nit or not inv.invoice_number:
        return None
    q = select(Invoice).where(
        Invoice.id != inv.id,
        Invoice.status != "rejected",
        Invoice.supplier_nit == inv.supplier_nit,
        Invoice.invoice_number == inv.invoice_number,
    )
    q = q.where(Invoice.invoice_prefix.is_(None)) if inv.invoice_prefix is None else q.where(Invoice.invoice_prefix == inv.invoice_prefix)
    return db.scalar(q)


def _line_from_extracted(ln: ExtractedLine) -> InvoiceLine:
    from dataclasses import asdict

    original = {k: (str(v) if isinstance(v, Decimal) else v) for k, v in asdict(ln).items()}
    return InvoiceLine(
        line_no=ln.line_no,
        name=(ln.description or "(sin descripción)")[:500],
        supplier_code=ln.supplier_code,
        barcode=ln.barcode,
        brand=ln.brand,
        model=ln.model,
        unit=ln.unit,
        quantity=ln.quantity,
        unit_price=ln.unit_price,
        discount=ln.discount,
        vat_rate=ln.vat_rate,
        vat_amount=ln.vat_amount,
        subtotal=ln.subtotal,
        total=ln.total,
        attributes={k: getattr(ln, k) for k in LINE_ATTRIBUTES if getattr(ln, k)},
        extracted_original=original,
        match_status="pending",
        match_candidates=[],
    )


def _as_extracted(inv: Invoice) -> ExtractedInvoice:
    ex = ExtractedInvoice(
        source="db", supplier_name=inv.supplier_name, supplier_nit=inv.supplier_nit, invoice_number=inv.invoice_number,
        issue_date=inv.issue_date, due_date=inv.due_date, subtotal=inv.subtotal, discount_total=inv.discount_total,
        vat_total=inv.vat_total, other_taxes_total=inv.other_taxes_total, withholdings_total=inv.withholdings_total, total=inv.total,
    )
    for ln in inv.lines:
        if ln.match_status == "excluded":
            continue
        ex.lines.append(
            ExtractedLine(ln.line_no, ln.name, quantity=ln.quantity, unit_price=ln.unit_price, discount=ln.discount,
                          vat_rate=ln.vat_rate, vat_amount=ln.vat_amount, subtotal=ln.subtotal, total=ln.total)
        )
    return ex


def _last_cost(db: Session, code: str, exclude_invoice: uuid.UUID) -> Decimal | None:
    return db.scalar(
        select(CostRecord.unit_cost)
        .where(CostRecord.siigo_code == code, CostRecord.invoice_id != exclude_invoice)
        .order_by(CostRecord.recorded_at.desc())
        .limit(1)
    )


def recompute(db: Session, inv: Invoice) -> Invoice:
    """Revalida, empareja las líneas no decididas, actualiza costos y sincroniza las preguntas.

    Las decisiones del usuario (líneas confirmadas, nuevas o excluidas, y preguntas respondidas) se respetan.
    """
    report = validate(_as_extracted(inv))
    inv.validation_report = report.to_json()
    vat_is_cost = bool(get_setting(db, "costs").get("vat_is_cost"))
    _rule, rule_data = active_pricing_rule(db)
    matcher = catalog_service.build_matcher(db)
    has_catalog = catalog_service.current_import(db) is not None

    drafts: list[QuestionDraft] = []
    if not has_catalog:
        drafts.append(QuestionDraft("missing_data", "Aún no has cargado el catálogo de productos de Siigo. Cárgalo en «Productos» para poder identificar las líneas.", None, "catalog", [{"action": "fill", "label": "Ir a Productos"}]))
    drafts += questions_for_issues(report.issues)

    for ln in inv.lines:
        if ln.match_status in ("pending", "unknown", "proposed") and has_catalog:
            r = matcher.match(LineInput(ln.name, inv.supplier_nit, ln.supplier_code, ln.barcode, ln.brand))
            state = match_to_line_state(r)
            if ln.match_status == "proposed" and ln.match_method == "manual":
                pass  # elegido por el usuario: no se reemplaza
            else:
                for k, v in state.items():
                    setattr(ln, k, v)
            if state["match_status"] != "confirmed" and not (ln.match_method == "manual"):
                drafts += questions_for_line(ln.line_no, ln.name, r)
        if ln.match_status == "excluded":
            continue
        drafts += regulatory_questions(ln.line_no, ln.name, ln.attributes or {})

        # Costos (solo cálculo; el precio de venta se decide aparte)
        ln.unit_cost = None
        if ln.quantity and ln.quantity > 0 and ln.unit_price is not None:
            ln.unit_cost = unit_cost(ln.quantity, ln.unit_price, ln.discount, ln.vat_amount, vat_is_cost)
        ln.previous_cost = None
        ln.current_sale_price = None
        if ln.siigo_code and ln.match_status in ("confirmed", "proposed"):
            ln.previous_cost = _last_cost(db, ln.siigo_code, inv.id)
            prod = catalog_service.product_by_code(db, ln.siigo_code)
            ln.current_sale_price = prod.sale_price_1 if prod else None
            if ln.unit_cost is not None and ln.previous_cost:
                ch = compare_cost(ln.previous_cost, ln.unit_cost)
                if ch.variation_pct and rule_data and exceeds_variation(ch, rule_data):
                    drafts.append(price_change_question(ln.line_no, ln.siigo_name or ln.name, ch.variation_pct))

    _sync_questions(db, inv, drafts)
    db.flush()
    qs = [{"blocking": q.blocking, "status": q.status} for q in _questions(db, inv.id)]
    if inv.status in ("extracting", "needs_review", "ready", "uploaded"):
        inv.status = invoice_status(qs, [ln.match_status for ln in inv.lines])
    db.commit()
    return inv


def _questions(db: Session, invoice_id: uuid.UUID) -> list[ClarificationQuestion]:
    return list(db.scalars(select(ClarificationQuestion).where(ClarificationQuestion.invoice_id == invoice_id)))


def _sync_questions(db: Session, inv: Invoice, drafts: list[QuestionDraft]) -> None:
    line_ids = {ln.line_no: ln.id for ln in inv.lines}
    existing = _questions(db, inv.id)
    by_key = {}
    for q in existing:
        line_no = next((n for n, i in line_ids.items() if i == q.line_id), None)
        by_key.setdefault((line_no, q.field, q.kind), []).append(q)
    wanted = {d.key for d in drafts}
    # Preguntas abiertas que ya no aplican (el usuario corrigió el dato): se cierran.
    for key, qs in by_key.items():
        if key not in wanted:
            for q in qs:
                if q.status in ("open", "postponed"):
                    q.status, q.answer = "resolved", {"action": "auto", "reason": "El dato ya no presenta el problema."}
    for d in drafts:
        prior = by_key.get(d.key, [])
        if any(q.status in ("answered", "not_applicable") for q in prior):
            continue  # no repetir preguntas ya respondidas
        open_q = next((q for q in prior if q.status in ("open", "postponed")), None)
        if open_q:
            open_q.question, open_q.options = d.question, d.options
            continue
        db.add(
            ClarificationQuestion(
                invoice_id=inv.id,
                line_id=line_ids.get(d.line_no) if d.line_no else None,
                field=d.field,
                kind=d.kind,
                question=d.question,
                options=d.options,
                blocking=d.blocking,
                status="open",
            )
        )


# ------------------------------------------------------------------ edición y respuestas
def _assert_editable(inv: Invoice) -> None:
    if inv.status not in ("needs_review", "ready"):
        raise PipelineError("La factura ya no se puede editar en este estado.")


def _coerce(kind, value: Any):
    if value in (None, ""):
        return None
    try:
        if kind is Decimal:
            d = Decimal(str(value).replace(",", ""))
            return d
        if kind is date:
            return date.fromisoformat(str(value)[:10])
    except (InvalidOperation, ValueError):
        raise PipelineError(f"Valor inválido: {value}") from None
    return str(value).strip()[:500]


def _jsonable(v: Any) -> Any:
    return str(v) if isinstance(v, (Decimal, date)) else v


def edit_header(db: Session, inv: Invoice, changes: dict[str, Any], user_id: uuid.UUID) -> Invoice:
    _assert_editable(inv)
    for field, value in changes.items():
        if field not in EDITABLE_HEADER:
            raise PipelineError(f"El campo {field} no se puede editar.")
        new = _coerce(EDITABLE_HEADER[field], value)
        if field == "supplier_nit" and new:
            new, dv = normalize_nit(new)
            inv.supplier_dv = dv or inv.supplier_dv
        old = getattr(inv, field)
        if old == new:
            continue
        db.add(FieldCorrection(invoice_id=inv.id, field=field, original_value={"v": _jsonable(old)}, new_value={"v": _jsonable(new)}, user_id=user_id))
        setattr(inv, field, new)
    if _find_duplicate(db, inv):
        raise PipelineError("Con ese NIT y número ya existe otra factura cargada.")
    db.flush()
    record_audit(db, "invoice.header_edited", user_id=user_id, entity_type="invoice", entity_id=str(inv.id), details={"fields": list(changes)}, commit=False)
    return recompute(db, inv)


def edit_line(db: Session, inv: Invoice, line: InvoiceLine, changes: dict[str, Any], user_id: uuid.UUID) -> Invoice:
    _assert_editable(inv)
    attrs = dict(line.attributes or {})
    for field, value in changes.items():
        if field in LINE_ATTRIBUTES:
            new = str(value).strip()[:100] if value not in (None, "") else None
            old = attrs.get(field)
            if new:
                attrs[field] = new
            else:
                attrs.pop(field, None)
        elif field in EDITABLE_LINE:
            new = _coerce(EDITABLE_LINE[field], value)
            old = getattr(line, field)
            setattr(line, field, new)
        else:
            raise PipelineError(f"El campo {field} no se puede editar.")
        if old != new:
            db.add(FieldCorrection(invoice_id=inv.id, line_id=line.id, field=field, original_value={"v": _jsonable(old)}, new_value={"v": _jsonable(new)}, user_id=user_id))
    line.attributes = attrs
    if "name" in changes and line.match_status in ("proposed", "unknown") and line.match_method != "manual":
        line.match_status = "pending"
    db.flush()
    record_audit(db, "invoice.line_edited", user_id=user_id, entity_type="invoice", entity_id=str(inv.id), details={"line": line.line_no, "fields": list(changes)}, commit=False)
    return recompute(db, inv)


def _close_line_questions(db: Session, inv: Invoice, line: InvoiceLine, kinds: tuple[str, ...], answer: dict, user_id: uuid.UUID) -> None:
    for q in _questions(db, inv.id):
        if q.line_id == line.id and q.kind in kinds and q.status in ("open", "postponed"):
            q.status, q.answer, q.answered_by, q.answered_at = "answered", answer, user_id, datetime.now(UTC)


def set_line_product(db: Session, inv: Invoice, line: InvoiceLine, action: str, user_id: uuid.UUID, code: str | None = None, new_product: dict | None = None) -> Invoice:
    """Decisión del usuario sobre a qué producto de Siigo corresponde una línea."""
    _assert_editable(inv)
    if action == "select":
        prod = catalog_service.product_by_code(db, code or "")
        if prod is None:
            raise PipelineError("Ese código no existe en el catálogo cargado de Siigo.")
        if not prod.active:
            raise PipelineError("Ese producto está inactivo en Siigo; actívalo allá o elige otro.")
        line.match_status, line.match_method, line.siigo_code, line.siigo_name, line.new_product = "confirmed", "manual", prod.code, prod.name, None
    elif action == "confirm":
        if not line.siigo_code:
            raise PipelineError("La línea no tiene un producto propuesto.")
        line.match_status = "confirmed"
    elif action == "create_new":
        imp = catalog_service.current_import(db)
        if imp is None:
            raise PipelineError("Carga primero el catálogo de Siigo.")
        settings = get_setting(db, "new_products")
        row = new_product or {}
        if not row.get("code"):
            taken = [p.code for p in catalog_service.current_products(db)] + _pending_new_codes(db)
            row_code = suggest_next_code(settings.get("code_prefix", "PD"), taken)
        else:
            row_code = str(row["code"]).strip()
        if catalog_service.product_by_code(db, row_code):
            raise PipelineError(f"El código {row_code} ya existe en Siigo.")
        if row_code in _pending_new_codes(db, exclude_line=line.id):
            raise PipelineError(f"El código {row_code} ya está propuesto para otro producto nuevo.")
        base = new_product_row(
            code=row_code, name=row.get("name") or line.name, barcode=line.barcode, vat_rate=line.vat_rate,
            lists=catalog_service.lists_of(imp), defaults=settings, price_1=None,
        )
        base.update({k: str(v).strip() for k, v in row.items() if k in base and v is not None})
        base["code"] = row_code
        if base.get("price_1"):
            try:
                if Decimal(base["price_1"].replace(",", "")) < 0:
                    raise InvalidOperation
                base["price_1"] = base["price_1"].replace(",", "")
            except InvalidOperation:
                raise PipelineError("El precio de venta debe ser un número positivo.") from None
        problems = validate_product_row(base, catalog_service.lists_of(imp))
        if problems:
            raise PipelineError("El producto nuevo no cumple las reglas de Siigo: " + " ".join(problems))
        line.match_status, line.match_method, line.siigo_code, line.siigo_name, line.new_product = "create_new", "manual", row_code, base["name"], base
    elif action == "exclude":
        line.match_status, line.match_method, line.siigo_code, line.siigo_name, line.new_product = "excluded", "manual", None, None, None
    elif action == "reset":
        line.match_status, line.match_method, line.siigo_code, line.siigo_name, line.new_product = "pending", None, None, None, None
    else:
        raise PipelineError("Acción no válida.")
    if action != "reset":
        _close_line_questions(db, inv, line, ("confirm_match", "unknown_product", "missing_data"), {"action": action, "code": line.siigo_code}, user_id)
    db.flush()
    record_audit(db, "invoice.line_product_set", user_id=user_id, entity_type="invoice", entity_id=str(inv.id), details={"line": line.line_no, "action": action, "code": line.siigo_code}, commit=False)
    return recompute(db, inv)


def _pending_new_codes(db: Session, exclude_line: uuid.UUID | None = None) -> list[str]:
    q = (
        select(InvoiceLine.siigo_code)
        .join(Invoice, Invoice.id == InvoiceLine.invoice_id)
        .where(InvoiceLine.match_status == "create_new", Invoice.status.in_(("needs_review", "ready", "approved")))
    )
    if exclude_line:
        q = q.where(InvoiceLine.id != exclude_line)
    return [c for c in db.scalars(q) if c]


def answer_question(db: Session, inv: Invoice, q: ClarificationQuestion, action: str, user_id: uuid.UUID, payload: dict | None = None) -> Invoice:
    _assert_editable(inv)
    payload = payload or {}
    if q.status not in ("open", "postponed"):
        raise PipelineError("Esta pregunta ya fue respondida.")
    line = db.get(InvoiceLine, q.line_id) if q.line_id else None
    if action in ("select", "create_new", "exclude", "confirm") and line is not None:
        return set_line_product(db, inv, line, action, user_id, code=payload.get("code"), new_product=payload.get("new_product"))
    if action == "postpone":
        q.status = "postponed"
    elif action == "not_applicable":
        if q.blocking and q.kind not in ("regulatory",):
            raise PipelineError("Esta pregunta es necesaria para continuar; corrige el dato o excluye la línea.")
        q.status = "not_applicable"
    elif action in ("accept", "keep_price", "new_price"):
        q.status = "answered"
    elif action == "fill":
        raise PipelineError("Corrige el dato directamente en el campo correspondiente.")
    else:
        raise PipelineError("Respuesta no válida.")
    if q.status != "postponed":
        q.answer, q.answered_by, q.answered_at = {"action": action, **{k: v for k, v in payload.items() if k == "note"}}, user_id, datetime.now(UTC)
    db.flush()
    record_audit(db, "invoice.question_answered", user_id=user_id, entity_type="invoice", entity_id=str(inv.id), details={"kind": q.kind, "action": action}, commit=False)
    return recompute(db, inv)


# ------------------------------------------------------------------ aprobación y archivos para Siigo
def approval_summary(db: Session, inv: Invoice) -> dict[str, Any]:
    lines = [ln for ln in inv.lines if ln.match_status != "excluded"]
    return {
        "lines_to_register": len(lines),
        "excluded": sum(1 for ln in inv.lines if ln.match_status == "excluded"),
        "new_products": [{"code": ln.siigo_code, "name": ln.siigo_name} for ln in lines if ln.match_status == "create_new"],
        "proposed_unreviewed": [{"line_no": ln.line_no, "name": ln.name, "code": ln.siigo_code, "siigo_name": ln.siigo_name} for ln in lines if ln.match_status == "proposed"],
        "mappings_to_save": sum(1 for ln in lines if ln.match_status in ("confirmed", "proposed", "create_new") and inv.supplier_nit),
    }


def approve(db: Session, storage: Storage, inv: Invoice, user_id: uuid.UUID) -> list[SiigoExport]:
    if inv.status != "ready":
        raise PipelineError("La factura tiene dudas pendientes; resuélvelas antes de aprobar.")
    imp = catalog_service.current_import(db)
    if imp is None:
        raise PipelineError("Carga el catálogo de Siigo antes de aprobar.")
    lines = [ln for ln in inv.lines if ln.match_status != "excluded"]
    if not lines:
        raise PipelineError("No hay líneas para registrar.")
    if any(ln.match_status not in ("confirmed", "proposed", "create_new") for ln in lines):
        raise PipelineError("Hay líneas sin producto asociado.")

    exports: list[SiigoExport] = []
    base = f"{(inv.supplier_nit or 'proveedor')}-{(inv.invoice_number or str(inv.id)[:8])}".replace("/", "-")
    new_rows = [ln.new_product for ln in lines if ln.match_status == "create_new" and ln.new_product]
    new_file_name = None
    if new_rows:
        try:
            files = build_product_files(new_rows, catalog_service.lists_of(imp), f"productos-nuevos-{base}")
        except ExportValidationError as exc:
            raise PipelineError(f"Los productos nuevos no cumplen las reglas de Siigo: {exc}") from exc
        for f in files:
            exports.append(_store_export(db, storage, "new_products", inv.id, f.filename, f.content, f.rows, user_id))
        new_file_name = ", ".join(f.filename for f in files)

    guide = build_association_guide(
        supplier_name=inv.supplier_name or "",
        supplier_nit=f"{inv.supplier_nit or ''}{'-' + inv.supplier_dv if inv.supplier_dv else ''}",
        invoice_number=inv.invoice_number or "",
        issue_date=inv.issue_date.isoformat() if inv.issue_date else "",
        total=inv.total,
        source_kind=inv.source_kind,
        lines=[
            GuideLine(
                ln.line_no, ln.name, ln.quantity, ln.unit_price, ln.discount, ln.vat_rate, ln.total,
                ln.siigo_code or "", ln.siigo_name or "",
                "Producto nuevo: impórtalo primero" if ln.match_status == "create_new" else "",
            )
            for ln in inv.lines
            if ln.match_status != "excluded"
        ],
        new_products_file=new_file_name,
    )
    exports.append(_store_export(db, storage, "association_guide", inv.id, f"guia-registro-{base}.xlsx", guide, len(lines), user_id))

    # Memoria de correspondencias confirmadas
    if inv.supplier_nit:
        now = datetime.now(UTC)
        for ln in lines:
            key = normalized_key(ln.name)
            existing = db.scalar(
                select(ProductMapping).where(
                    ProductMapping.supplier_nit == inv.supplier_nit,
                    ProductMapping.is_active.is_(True),
                    (ProductMapping.supplier_code == ln.supplier_code) if ln.supplier_code else (ProductMapping.supplier_description_normalized == key),
                )
            )
            if existing and existing.siigo_product_code == ln.siigo_code:
                continue
            if existing:
                existing.is_active = False
            db.add(
                ProductMapping(
                    siigo_product_code=ln.siigo_code, supplier_nit=inv.supplier_nit, supplier_code=ln.supplier_code,
                    supplier_description=ln.name[:500], supplier_description_normalized=key[:500], brand=ln.brand,
                    is_active=True, confirmed_at=now, confirmed_by=user_id,
                )
            )
            if ln.match_status == "proposed":
                ln.match_status = "confirmed"

    inv.status, inv.approved_by, inv.approved_at = "approved", user_id, datetime.now(UTC)
    db.commit()
    record_audit(db, "invoice.approved", user_id=user_id, entity_type="invoice", entity_id=str(inv.id), details={"exports": [e.filename for e in exports], "lines": len(lines)})
    return exports


def _store_export(db: Session, storage: Storage, kind: str, invoice_id: uuid.UUID | None, filename: str, content: bytes, rows: int, user_id: uuid.UUID) -> SiigoExport:
    key = f"exports/{datetime.now(UTC):%Y/%m}/{uuid.uuid4().hex}-{filename}"
    storage.put(key, content, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    exp = SiigoExport(kind=kind, invoice_id=invoice_id, filename=filename, storage_key=key, rows=rows, created_by=user_id)
    db.add(exp)
    db.flush()
    return exp


def mark_registered(db: Session, inv: Invoice, siigo_ref: str, user_id: uuid.UUID) -> Invoice:
    """El usuario confirma que ya registró la compra en Siigo. Se guarda el historial de costos y se
    proponen (sin aplicar) los cambios de precio."""
    if inv.status != "approved":
        raise PipelineError("Solo se puede marcar como registrada una factura aprobada.")
    ref = (siigo_ref or "").strip()
    if not ref:
        raise PipelineError("Ingresa el número del comprobante que te dio Siigo (por ejemplo FC-1-73).")
    taken = db.scalar(select(func.count()).select_from(Invoice).where(Invoice.siigo_document_ref == ref, Invoice.id != inv.id))
    if taken:
        raise PipelineError(f"El comprobante {ref} ya está asociado a otra factura.")
    rule, rule_data = active_pricing_rule(db)
    keep_price_lines = {
        q.line_id for q in _questions(db, inv.id) if q.kind == "price_change" and (q.answer or {}).get("action") == "keep_price"
    }
    for ln in inv.lines:
        if ln.match_status == "excluded" or not ln.siigo_code or ln.unit_cost is None or not ln.quantity:
            continue
        db.add(CostRecord(siigo_code=ln.siigo_code, invoice_id=inv.id, line_id=ln.id, supplier_nit=inv.supplier_nit, unit_cost=ln.unit_cost, quantity=ln.quantity))
        if ln.id in keep_price_lines or ln.match_status == "create_new":
            continue
        if ln.previous_cost is not None and ln.previous_cost != ln.unit_cost:
            prod = catalog_service.product_by_code(db, ln.siigo_code)
            vat = catalog_service.vat_rate_of(prod) if prod and prod.price_includes_vat else None
            sugg = suggested_price(ln.unit_cost, rule_data, Decimal(str(vat)) if vat else None) if rule_data else None
            db.add(
                PriceChange(
                    siigo_code=ln.siigo_code, product_name=ln.siigo_name or ln.name, invoice_id=inv.id,
                    previous_cost=ln.previous_cost, new_cost=ln.unit_cost,
                    current_price=prod.sale_price_1 if prod else None, suggested_price=sugg,
                    rule_snapshot={"rule_id": str(rule.id) if rule else None, "margin": str(rule_data.target_gross_margin) if rule_data and rule_data.target_gross_margin is not None else None, "markup": str(rule_data.markup_on_cost) if rule_data and rule_data.markup_on_cost is not None else None, "rounding": str(rule_data.rounding_step) if rule_data and rule_data.rounding_step is not None else None},
                    status="suggested",
                )
            )
    inv.status, inv.siigo_document_ref, inv.registered_by, inv.registered_at = "registered", ref[:60], user_id, datetime.now(UTC)
    db.commit()
    record_audit(db, "invoice.registered", user_id=user_id, entity_type="invoice", entity_id=str(inv.id), details={"siigo_ref": ref})
    return inv


def reject(db: Session, inv: Invoice, reason: str, user_id: uuid.UUID) -> Invoice:
    if inv.status in ("registered", "rejected"):
        raise PipelineError("Esta factura no se puede rechazar en su estado actual.")
    inv.status, inv.rejected_reason = "rejected", (reason or "Rechazada por el usuario").strip()[:1000]
    db.commit()
    record_audit(db, "invoice.rejected", user_id=user_id, entity_type="invoice", entity_id=str(inv.id), details={"reason": inv.rejected_reason[:200]})
    return inv


def reopen(db: Session, inv: Invoice, user_id: uuid.UUID) -> Invoice:
    """Vuelve a revisión una factura aprobada que aún no se registró en Siigo (p. ej. para corregir)."""
    if inv.status != "approved":
        raise PipelineError("Solo se puede reabrir una factura aprobada y no registrada.")
    inv.status, inv.approved_by, inv.approved_at = "needs_review", None, None
    db.flush()
    record_audit(db, "invoice.reopened", user_id=user_id, entity_type="invoice", entity_id=str(inv.id), commit=False)
    return recompute(db, inv)
