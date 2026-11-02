from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.deps import client_ip, get_current_user, require_admin
from app.api.serializers import d
from app.core.db import get_db
from app.models import CatalogProduct, ProductMapping, User
from app.repositories.audit import record_audit
from app.services import catalog_service
from app.services.siigo_service.files.catalog import CatalogFormatError

router = APIRouter(prefix="/catalog", tags=["catalog"])


@router.post("/import", status_code=201)
async def import_catalog(request: Request, file: UploadFile = File(...), db: Session = Depends(get_db), user: User = Depends(require_admin)):
    content = await file.read(catalog_service.MAX_CATALOG_BYTES + 1)
    try:
        imp, parsed = catalog_service.import_catalog(db, content, file.filename or "catalogo.xlsx", user.id)
    except (CatalogFormatError, ValueError) as exc:
        raise HTTPException(422, str(exc)) from None
    record_audit(db, "catalog.imported", user_id=user.id, entity_type="catalog_import", entity_id=str(imp.id), details={"products": imp.product_count}, ip_address=client_ip(request))
    return {"id": str(imp.id), "product_count": imp.product_count, "warnings": imp.warnings}


@router.get("")
def catalog_info(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    imp = catalog_service.current_import(db)
    if imp is None:
        return {"loaded": False}
    active = db.scalar(select(func.count()).select_from(CatalogProduct).where(CatalogProduct.import_id == imp.id, CatalogProduct.active.is_(True)))
    return {
        "loaded": True,
        "id": str(imp.id),
        "filename": imp.filename,
        "product_count": imp.product_count,
        "active_count": active,
        "imported_at": imp.created_at.isoformat(),
        "warnings": imp.warnings,
        "mappings": db.scalar(select(func.count()).select_from(ProductMapping).where(ProductMapping.is_active.is_(True))),
    }


@router.get("/products")
def products(
    q: str | None = Query(None, max_length=100),
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    imp = catalog_service.current_import(db)
    if imp is None:
        return {"total": 0, "results": []}
    query = select(CatalogProduct).where(CatalogProduct.import_id == imp.id)
    if q:
        like = f"%{q.strip()}%"
        query = query.where(or_(CatalogProduct.name.ilike(like), CatalogProduct.code.ilike(like), CatalogProduct.barcode.ilike(like)))
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.scalars(query.order_by(CatalogProduct.name).offset((page - 1) * page_size).limit(page_size))
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "results": [
            {"code": p.code, "name": p.name, "barcode": p.barcode, "active": p.active, "sale_price_1": d(p.sale_price_1), "charge_tax": p.charge_tax}
            for p in rows
        ],
    }


@router.get("/mappings")
def mappings(page: int = Query(1, ge=1), db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    q = select(ProductMapping).where(ProductMapping.is_active.is_(True)).order_by(ProductMapping.confirmed_at.desc())
    total = db.scalar(select(func.count()).select_from(q.subquery()))
    rows = db.scalars(q.offset((page - 1) * 50).limit(50))
    return {
        "total": total,
        "results": [
            {"id": str(m.id), "supplier_nit": m.supplier_nit, "supplier_code": m.supplier_code, "supplier_description": m.supplier_description, "siigo_code": m.siigo_product_code, "confirmed_at": m.confirmed_at.isoformat()}
            for m in rows
        ],
    }


@router.delete("/mappings/{mapping_id}", status_code=204)
def delete_mapping(mapping_id: str, request: Request, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    m = db.get(ProductMapping, mapping_id)
    if m is None:
        raise HTTPException(404, "Correspondencia no encontrada.")
    m.is_active = False
    db.commit()
    record_audit(db, "mapping.deactivated", user_id=user.id, entity_type="product_mapping", entity_id=str(m.id), ip_address=client_ip(request))
