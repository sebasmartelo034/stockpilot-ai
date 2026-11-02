import secrets
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, EmailStr
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import client_ip, get_current_user
from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.core.security import (
    SESSION_COOKIE,
    create_session_token,
    hash_password,
    needs_rehash,
    verify_password,
)
from app.models import AuditLog, User, UserSession
from app.repositories.audit import record_audit

router = APIRouter(prefix="/auth", tags=["auth"])

# Hash real de una contraseña aleatoria: iguala el tiempo de respuesta cuando el correo no existe.
_DUMMY_HASH = hash_password(secrets.token_urlsafe(24))


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class UserOut(BaseModel):
    id: str
    email: str
    full_name: str
    role: str


def _user_out(u: User) -> UserOut:
    return UserOut(id=str(u.id), email=u.email, full_name=u.full_name, role=u.role)


@router.post("/login", response_model=UserOut)
def login(
    payload: LoginIn,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    # Bloqueo temporal contra ataques de fuerza bruta (por correo y por dirección IP).
    since = datetime.now(UTC) - timedelta(minutes=settings.login_lockout_minutes)
    email_l = payload.email.lower()
    ip = client_ip(request)
    failures = db.scalar(
        select(func.count())
        .select_from(AuditLog)
        .where(
            AuditLog.action == "auth.login_failed",
            AuditLog.created_at >= since,
            (AuditLog.details["email"].astext == email_l) | (AuditLog.ip_address == ip),
        )
    ) or 0
    if failures >= settings.login_max_failures:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            f"Demasiados intentos fallidos. Espera {settings.login_lockout_minutes} minutos e inténtalo de nuevo.",
        )

    user = db.scalar(select(User).where(func.lower(User.email) == payload.email.lower()))
    valid = verify_password(user.password_hash if user else _DUMMY_HASH, payload.password)
    if not user or not valid or not user.is_active:
        record_audit(db, "auth.login_failed", details={"email": payload.email.lower()}, ip_address=client_ip(request))
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Correo o contraseña incorrectos.")

    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(payload.password)

    token, sid = create_session_token(str(user.id), settings.secret_key, settings.session_ttl_minutes)
    now = datetime.now(UTC)
    db.add(
        UserSession(
            id=sid,
            user_id=user.id,
            created_at=now,
            expires_at=now + timedelta(minutes=settings.session_ttl_minutes),
            ip_address=client_ip(request),
            user_agent=(request.headers.get("user-agent") or "")[:400],
        )
    )
    user.last_login_at = now
    db.commit()
    record_audit(db, "auth.login", user_id=user.id, ip_address=client_ip(request))

    response.set_cookie(
        SESSION_COOKIE,
        token,
        httponly=True,
        secure=settings.is_production,
        samesite="lax",
        max_age=settings.session_ttl_minutes * 60,
        path="/",
    )
    return _user_out(user)


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    session = db.get(UserSession, request.state.session_id)
    if session:
        session.revoked_at = datetime.now(UTC)
        db.commit()
    record_audit(db, "auth.logout", user_id=user.id, ip_address=client_ip(request))
    response.delete_cookie(SESSION_COOKIE, path="/")


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return _user_out(user)
