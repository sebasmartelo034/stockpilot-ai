from decimal import Decimal
from typing import Any

from app.models import ClarificationQuestion, Invoice, InvoiceLine, SiigoExport


def d(v: Decimal | None) -> str | None:
    return None if v is None else str(v)


def invoice_summary(inv: Invoice) -> dict[str, Any]:
    return {
        "id": str(inv.id),
        "status": inv.status,
        "source_kind": inv.source_kind,
        "supplier_name": inv.supplier_name,
        "supplier_nit": inv.supplier_nit,
        "invoice_number": inv.invoice_number,
        "issue_date": inv.issue_date.isoformat() if inv.issue_date else None,
        "total": d(inv.total),
        "created_at": inv.created_at.isoformat(),
        "siigo_document_ref": inv.siigo_document_ref,
        "error_message": inv.error_message,
        "rejected_reason": inv.rejected_reason,
    }


def line_out(ln: InvoiceLine) -> dict[str, Any]:
    variation = None
    if ln.previous_cost and ln.unit_cost is not None:
        variation = str(((ln.unit_cost - ln.previous_cost) / ln.previous_cost * 100).quantize(Decimal("0.01")))
    return {
        "id": str(ln.id),
        "line_no": ln.line_no,
        "name": ln.name,
        "supplier_code": ln.supplier_code,
        "barcode": ln.barcode,
        "brand": ln.brand,
        "unit": ln.unit,
        "quantity": d(ln.quantity),
        "unit_price": d(ln.unit_price),
        "discount": d(ln.discount),
        "vat_rate": d(ln.vat_rate),
        "vat_amount": d(ln.vat_amount),
        "subtotal": d(ln.subtotal),
        "total": d(ln.total),
        "attributes": ln.attributes or {},
        "match_status": ln.match_status,
        "match_level": ln.match_level,
        "match_method": ln.match_method,
        "match_confidence": d(ln.match_confidence),
        "match_candidates": ln.match_candidates or [],
        "siigo_code": ln.siigo_code,
        "siigo_name": ln.siigo_name,
        "new_product": ln.new_product,
        "unit_cost": d(ln.unit_cost),
        "previous_cost": d(ln.previous_cost),
        "cost_variation_pct": variation,
        "current_sale_price": d(ln.current_sale_price),
    }


def question_out(q: ClarificationQuestion, line_no: int | None) -> dict[str, Any]:
    return {
        "id": str(q.id),
        "line_no": line_no,
        "field": q.field,
        "kind": q.kind,
        "question": q.question,
        "options": q.options or [],
        "blocking": q.blocking,
        "status": q.status,
        "answer": q.answer,
    }


def export_out(e: SiigoExport) -> dict[str, Any]:
    return {
        "id": str(e.id),
        "kind": e.kind,
        "invoice_id": str(e.invoice_id) if e.invoice_id else None,
        "filename": e.filename,
        "rows": e.rows,
        "created_at": e.created_at.isoformat(),
        "imported_at": e.imported_at.isoformat() if e.imported_at else None,
    }


def invoice_detail(inv: Invoice, questions: list[ClarificationQuestion], exports: list[SiigoExport]) -> dict[str, Any]:
    line_no_by_id = {ln.id: ln.line_no for ln in inv.lines}
    return {
        **invoice_summary(inv),
        "supplier_dv": inv.supplier_dv,
        "invoice_prefix": inv.invoice_prefix,
        "cufe": inv.cufe,
        "due_date": inv.due_date.isoformat() if inv.due_date else None,
        "currency": inv.currency,
        "payment_form": inv.payment_form,
        "observations": inv.observations,
        "subtotal": d(inv.subtotal),
        "discount_total": d(inv.discount_total),
        "vat_total": d(inv.vat_total),
        "other_taxes_total": d(inv.other_taxes_total),
        "withholdings_total": d(inv.withholdings_total),
        "warnings": inv.warnings or [],
        "validation": inv.validation_report or {"ok": True, "issues": []},
        "approved_at": inv.approved_at.isoformat() if inv.approved_at else None,
        "registered_at": inv.registered_at.isoformat() if inv.registered_at else None,
        "lines": [line_out(ln) for ln in inv.lines],
        "questions": [question_out(q, line_no_by_id.get(q.line_id)) for q in sorted(questions, key=lambda q: (q.status not in ("open", "postponed"), not q.blocking, line_no_by_id.get(q.line_id) or 0))],
        "exports": [export_out(e) for e in exports],
    }
