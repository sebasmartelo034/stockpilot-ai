"""Indicadores del dashboard calculados desde la base de datos. Sin cifras inventadas: si no hay datos, se devuelve 0 / listas vacías."""
from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.models import AuditLog, Invoice, InvoiceLine, User
from app.services.siigo_service.factory import get_active_connection

router = APIRouter(prefix="/dashboard", tags=["dashboard"])

PENDING = ("uploaded", "extracting", "needs_review", "ready")


@router.get("")
def dashboard(db: Session = Depends(get_db), settings: Settings = Depends(get_settings), _: User = Depends(get_current_user)):
    def count_invoices(*statuses: str) -> int:
        q = select(func.count()).select_from(Invoice)
        if statuses:
            q = q.where(Invoice.status.in_(statuses))
        return db.scalar(q) or 0

    def count_lines(*statuses: str) -> int:
        return db.scalar(select(func.count()).select_from(InvoiceLine).where(InvoiceLine.match_status.in_(statuses))) or 0

    cost_changes = (
        db.scalar(
            select(func.count())
            .select_from(InvoiceLine)
            .where(InvoiceLine.previous_cost.is_not(None), InvoiceLine.unit_price.is_not(None), InvoiceLine.previous_cost != InvoiceLine.unit_price)
        )
        or 0
    )

    recent = db.execute(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(10)).scalars().all()
    conn = get_active_connection(db)

    return {
        "invoices": {
            "processed": count_invoices("registered"),
            "pending": count_invoices(*PENDING),
            "approved": count_invoices("approved", "registering", "registered"),
            "total": count_invoices(),
        },
        "products": {"identified": count_lines("confirmed"), "unknown": count_lines("unknown")},
        "cost_changes": cost_changes,
        "recent_operations": [
            {"id": a.id, "action": a.action, "entity_type": a.entity_type, "entity_id": a.entity_id, "created_at": a.created_at}
            for a in recent
        ],
        "siigo": {
            "configured": conn is not None,
            "last_test_ok": conn.last_test_ok if conn else None,
            "last_test_at": conn.last_test_at if conn else None,
        },
    }
