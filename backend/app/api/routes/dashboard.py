"""Indicadores del dashboard calculados desde la base de datos. Sin cifras inventadas: si no hay datos, 0 o listas vacías."""
from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.models import AuditLog, Invoice, InvoiceLine, PriceChange, Sale, SiigoExport, User
from app.services import catalog_service

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("")
def dashboard(db: Session = Depends(get_db), settings: Settings = Depends(get_settings), _: User = Depends(get_current_user)):
    def count(model, *conds) -> int:
        return db.scalar(select(func.count()).select_from(model).where(*conds)) or 0

    imp = catalog_service.current_import(db)
    recent = db.execute(select(AuditLog, User.full_name).outerjoin(User, User.id == AuditLog.user_id).order_by(AuditLog.created_at.desc()).limit(10)).all()
    return {
        "invoices": {
            "registered": count(Invoice, Invoice.status == "registered"),
            "pending": count(Invoice, Invoice.status.in_(("uploaded", "extracting", "needs_review", "ready", "failed"))),
            "needs_review": count(Invoice, Invoice.status == "needs_review"),
            "approved": count(Invoice, Invoice.status == "approved"),
            "total": count(Invoice),
        },
        "products": {
            "identified": count(InvoiceLine, InvoiceLine.match_status == "confirmed"),
            "unknown": count(InvoiceLine, InvoiceLine.match_status == "unknown"),
            "new": count(InvoiceLine, InvoiceLine.match_status == "create_new"),
        },
        "cost_changes": count(InvoiceLine, InvoiceLine.previous_cost.is_not(None), InvoiceLine.unit_cost.is_not(None), InvoiceLine.previous_cost != InvoiceLine.unit_cost),
        "sales": {
            "needs_info": count(Sale, Sale.status == "pendiente_informacion"),
            "to_approve": count(Sale, Sale.status == "pendiente_aprobacion"),
            "to_register": count(Sale, Sale.status == "aprobada"),
            "registered": count(Sale, Sale.status == "registrada"),
        },
        "prices_pending": count(PriceChange, PriceChange.status.in_(("suggested", "approved"))),
        "files_pending_import": count(SiigoExport, SiigoExport.imported_at.is_(None), SiigoExport.kind != "association_guide"),
        "catalog": {
            "loaded": imp is not None,
            "product_count": imp.product_count if imp else 0,
            "imported_at": imp.created_at.isoformat() if imp else None,
        },
        "ai_configured": bool(settings.anthropic_api_key),
        "recent_operations": [
            {"id": a.id, "action": a.action, "user": name, "entity_type": a.entity_type, "entity_id": a.entity_id, "created_at": a.created_at.isoformat()}
            for a, name in recent
        ],
    }
