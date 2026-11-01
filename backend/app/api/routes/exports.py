import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import client_ip, get_current_user
from app.api.serializers import export_out
from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.core.storage import get_storage_from_settings
from app.models import SiigoExport, User
from app.repositories.audit import record_audit

router = APIRouter(prefix="/exports", tags=["exports"])
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@router.get("")
def list_exports(
    pending: bool = Query(False, description="Solo archivos aún no importados en Siigo"),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    q = select(SiigoExport)
    if pending:
        q = q.where(SiigoExport.imported_at.is_(None), SiigoExport.kind != "association_guide")
    total = db.scalar(select(func.count()).select_from(q.subquery()))
    rows = db.scalars(q.order_by(SiigoExport.created_at.desc()).limit(200))
    return {"total": total, "results": [export_out(e) for e in rows]}


@router.get("/{export_id}/download")
def download(export_id: uuid.UUID, request: Request, db: Session = Depends(get_db), settings: Settings = Depends(get_settings), user: User = Depends(get_current_user)):
    e = db.get(SiigoExport, export_id)
    if e is None:
        raise HTTPException(404, "Archivo no encontrado.")
    content = get_storage_from_settings(settings).get(e.storage_key)
    record_audit(db, "export.downloaded", user_id=user.id, entity_type="siigo_export", entity_id=str(e.id), ip_address=client_ip(request))
    return Response(content, media_type=XLSX, headers={"Content-Disposition": f'attachment; filename="{e.filename}"'})


@router.post("/{export_id}/mark-imported")
def mark_imported(export_id: uuid.UUID, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    e = db.get(SiigoExport, export_id)
    if e is None:
        raise HTTPException(404, "Archivo no encontrado.")
    if e.kind == "association_guide":
        raise HTTPException(409, "La guía no se importa: marca la factura como registrada en su pantalla.")
    if e.imported_at is None:
        e.imported_at = datetime.now(UTC)
        db.commit()
        record_audit(db, "export.marked_imported", user_id=user.id, entity_type="siigo_export", entity_id=str(e.id), ip_address=client_ip(request))
    return export_out(e)
