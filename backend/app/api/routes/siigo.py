"""Conexión con Siigo y consultas de solo lectura. Ninguna ruta devuelve credenciales ni tokens."""
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import client_ip, get_current_user, require_admin
from app.core.config import Settings, get_settings
from app.core.crypto import SecretBox, mask_secret
from app.core.db import get_db
from app.models import SiigoConnection, User
from app.repositories.audit import record_audit
from app.services.siigo_service import (
    SiigoAuthError,
    SiigoError,
    SiigoNotConfiguredError,
    SiigoRateLimitError,
    SiigoUnavailableError,
)
from app.services.siigo_service.factory import build_siigo_service, get_active_connection

router = APIRouter(prefix="/siigo", tags=["siigo"])


def _http_from_siigo(exc: SiigoError) -> HTTPException:
    if isinstance(exc, SiigoNotConfiguredError):
        return HTTPException(409, exc.message)
    if isinstance(exc, SiigoAuthError):
        return HTTPException(502, {"message": exc.message, "siigo": exc.to_dict()})
    if isinstance(exc, SiigoRateLimitError):
        return HTTPException(429, exc.message)
    if isinstance(exc, SiigoUnavailableError):
        return HTTPException(503, exc.message)
    return HTTPException(502, {"message": exc.message, "siigo": exc.to_dict()})


class ConnectionIn(BaseModel):
    username: str = Field(min_length=3, max_length=200)
    access_key: str = Field(min_length=8, max_length=500)


class ConnectionStatus(BaseModel):
    configured: bool
    username_masked: str | None = None
    partner_id: str
    last_test_at: datetime | None = None
    last_test_ok: bool | None = None
    last_error: str | None = None
    token_valid_until: datetime | None = None


def _status(conn: SiigoConnection | None, settings: Settings) -> ConnectionStatus:
    if conn is None:
        return ConnectionStatus(configured=False, partner_id=settings.siigo_partner_id)
    box = SecretBox(settings.credentials_encryption_key)
    username = box.decrypt(conn.username_enc)
    user_part, _, domain = username.partition("@")
    masked = f"{user_part[:2]}•••@{domain}" if domain else mask_secret(username)
    return ConnectionStatus(
        configured=True,
        username_masked=masked,
        partner_id=settings.siigo_partner_id,
        last_test_at=conn.last_test_at,
        last_test_ok=conn.last_test_ok,
        last_error=conn.last_error,
        token_valid_until=conn.token_expires_at,
    )


@router.get("/connection", response_model=ConnectionStatus)
def connection_status(db: Session = Depends(get_db), settings: Settings = Depends(get_settings), _: User = Depends(get_current_user)):
    return _status(get_active_connection(db), settings)


@router.put("/connection", response_model=ConnectionStatus)
def save_connection(
    payload: ConnectionIn,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    admin: User = Depends(require_admin),
):
    """Guarda (cifradas) las credenciales. Desactiva la conexión anterior y descarta su token."""
    box = SecretBox(settings.credentials_encryption_key)
    for old in db.query(SiigoConnection).filter(SiigoConnection.is_active.is_(True)):
        old.is_active = False
        old.access_token_enc = None
        old.token_expires_at = None
    conn = SiigoConnection(
        username_enc=box.encrypt(payload.username.strip()),
        access_key_enc=box.encrypt(payload.access_key.strip()),
        updated_by=admin.id,
    )
    db.add(conn)
    db.commit()
    record_audit(db, "siigo.credentials_updated", user_id=admin.id, entity_type="siigo_connection", entity_id=str(conn.id), ip_address=client_ip(request))
    return _status(conn, settings)


@router.post("/connection/test", response_model=ConnectionStatus)
def test_connection(
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    user: User = Depends(get_current_user),
):
    conn = get_active_connection(db)
    if conn is None:
        raise HTTPException(409, "Primero configura las credenciales de Siigo.")
    try:
        service = build_siigo_service(db, settings)
        result = service.test_connection()
        conn.last_test_ok, conn.last_error = True, None
        details = {"products_total": result.products_total, "suppliers_total": result.suppliers_total}
    except SiigoError as exc:
        conn.last_test_ok, conn.last_error = False, exc.message[:1000]
        details = {"error": exc.message[:300]}
    conn.last_test_at = datetime.now(UTC)
    db.commit()
    record_audit(db, "siigo.connection_test", user_id=user.id, details={"ok": conn.last_test_ok, **details}, ip_address=client_ip(request))
    return _status(conn, settings)


@router.get("/products")
def products(
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    code: str | None = Query(None, max_length=100),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    _: User = Depends(get_current_user),
):
    try:
        items, total = build_siigo_service(db, settings).list_products(page, page_size, code=code)
    except SiigoError as exc:
        raise _http_from_siigo(exc) from None
    return {
        "page": page,
        "page_size": page_size,
        "total": total,
        "results": [
            {
                "id": p.id,
                "code": p.code,
                "name": p.name,
                "reference": p.reference,
                "brand": p.brand,
                "barcode": p.barcode,
                "active": p.active,
                "available_quantity": p.available_quantity,
                "sale_price": p.sale_price(),
                "unit": (p.unit or {}).get("name") or p.unit_label,
            }
            for p in items
        ],
    }


@router.get("/suppliers")
def suppliers(
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    identification: str | None = Query(None, max_length=30),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    _: User = Depends(get_current_user),
):
    try:
        items, total = build_siigo_service(db, settings).list_suppliers(page, page_size, identification)
    except SiigoError as exc:
        raise _http_from_siigo(exc) from None
    return {
        "page": page,
        "page_size": page_size,
        "total": total,
        "results": [
            {"id": s.id, "identification": s.identification, "check_digit": s.check_digit, "name": s.display_name, "active": s.active}
            for s in items
        ],
    }


@router.get("/purchases")
def purchases(
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    _: User = Depends(get_current_user),
):
    try:
        items, total = build_siigo_service(db, settings).list_purchases(page, page_size)
    except SiigoError as exc:
        raise _http_from_siigo(exc) from None
    return {
        "page": page,
        "page_size": page_size,
        "total": total,
        "results": [
            {
                "id": p.get("id"),
                "name": p.get("name"),
                "date": p.get("date"),
                "supplier": (p.get("supplier") or {}).get("identification"),
                "provider_invoice": p.get("provider_invoice"),
                "total": p.get("total"),
            }
            for p in items
        ],
    }
