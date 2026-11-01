"""Actualización de precios de venta: operación independiente de la compra y siempre aprobada por el usuario."""
import uuid
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import client_ip, get_current_user, require_admin
from app.api.serializers import d, export_out
from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.core.storage import get_storage_from_settings
from app.models import PriceChange, User
from app.repositories.audit import record_audit
from app.services import catalog_service
from app.services.invoice_service.pipeline import _store_export
from app.services.pricing_service.calc import gross_margin
from app.services.siigo_service.files.exporters import ExportValidationError, build_product_files

router = APIRouter(prefix="/prices", tags=["prices"])


def _out(p: PriceChange) -> dict:
    var = None
    if p.previous_cost:
        var = str(((p.new_cost - p.previous_cost) / p.previous_cost * 100).quantize(Decimal("0.01")))
    return {
        "id": str(p.id),
        "siigo_code": p.siigo_code,
        "product_name": p.product_name,
        "invoice_id": str(p.invoice_id) if p.invoice_id else None,
        "previous_cost": d(p.previous_cost),
        "new_cost": d(p.new_cost),
        "cost_variation_pct": var,
        "current_price": d(p.current_price),
        "current_margin_pct": d(gross_margin(p.current_price, p.new_cost)) if p.current_price else None,
        "suggested_price": d(p.suggested_price),
        "suggested_margin_pct": d(gross_margin(p.suggested_price, p.new_cost)) if p.suggested_price else None,
        "approved_price": d(p.approved_price),
        "status": p.status,
        "rule": p.rule_snapshot,
        "created_at": p.created_at.isoformat(),
    }


@router.get("")
def list_changes(status: str = Query("suggested,approved"), db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    rows = db.scalars(select(PriceChange).where(PriceChange.status.in_(status.split(","))).order_by(PriceChange.created_at.desc()).limit(500))
    return {"results": [_out(p) for p in rows]}


class Decision(BaseModel):
    action: str  # approve | dismiss | reset
    price: str | None = None


@router.post("/{change_id}/decision")
def decide(change_id: uuid.UUID, body: Decision, request: Request, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    p = db.get(PriceChange, change_id, with_for_update=True)
    if p is None:
        raise HTTPException(404, "Propuesta no encontrada.")
    if p.status == "exported":
        raise HTTPException(409, "Este precio ya se exportó para Siigo.")
    if body.action == "approve":
        try:
            price = Decimal(str(body.price).replace(",", "")) if body.price else p.suggested_price
        except InvalidOperation:
            raise HTTPException(422, "Precio inválido.") from None
        if price is None or price <= 0:
            raise HTTPException(422, "Indica el nuevo precio de venta.")
        p.approved_price, p.status = price.quantize(Decimal("0.01")), "approved"
    elif body.action == "dismiss":
        p.status, p.approved_price = "dismissed", None
    elif body.action == "reset":
        p.status, p.approved_price = "suggested", None
    else:
        raise HTTPException(422, "Acción no válida.")
    p.decided_by, p.decided_at = user.id, datetime.now(UTC)
    db.commit()
    record_audit(db, f"price.{body.action}", user_id=user.id, entity_type="price_change", entity_id=str(p.id), details={"code": p.siigo_code, "price": d(p.approved_price)}, ip_address=client_ip(request))
    return _out(p)


@router.post("/export")
def export_approved(request: Request, db: Session = Depends(get_db), settings: Settings = Depends(get_settings), user: User = Depends(require_admin)):
    """Genera el Excel de actualización de precios con la plantilla de Siigo. Cada fila parte de la fila
    actual del producto en el catálogo y solo cambia "Precio de venta 1"."""
    imp = catalog_service.current_import(db)
    if imp is None:
        raise HTTPException(409, "Carga el catálogo de Siigo antes de exportar precios.")
    changes = list(db.scalars(select(PriceChange).where(PriceChange.status == "approved").with_for_update()))
    if not changes:
        raise HTTPException(409, "No hay precios aprobados para exportar.")
    rows, missing = [], []
    latest: dict[str, PriceChange] = {}
    for p in sorted(changes, key=lambda x: x.decided_at or x.created_at):
        latest[p.siigo_code] = p  # si hay dos para el mismo producto, gana la última decisión
    for code, p in latest.items():
        prod = catalog_service.product_by_code(db, code)
        if prod is None:
            missing.append(code)
            continue
        row = dict(prod.row)
        row["price_1"] = str(p.approved_price)
        rows.append(row)
    if missing:
        raise HTTPException(409, f"Estos productos no están en el catálogo cargado: {', '.join(missing)}. Vuelve a cargar el catálogo de Siigo.")
    try:
        files = build_product_files(rows, catalog_service.lists_of(imp), f"actualizacion-precios-{datetime.now(UTC):%Y%m%d-%H%M}")
    except ExportValidationError as exc:
        raise HTTPException(409, f"El archivo no cumple las reglas de Siigo: {exc}") from None
    storage = get_storage_from_settings(settings)
    exports = [_store_export(db, storage, "price_update", None, f.filename, f.content, f.rows, user.id) for f in files]
    for p in changes:
        p.status, p.export_id = "exported", exports[0].id
    db.commit()
    record_audit(db, "price.exported", user_id=user.id, entity_type="siigo_export", entity_id=str(exports[0].id), details={"products": len(rows)}, ip_address=client_ip(request))
    return {"exports": [export_out(e) for e in exports]}
