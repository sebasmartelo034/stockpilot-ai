"""Inicio de sesión con verificación en dos pasos, cambio de contraseña y sesiones.

Flujo de inicio de sesión (sin estado en el servidor entre pasos):
1. correo + contraseña. Si son correctos y el usuario tiene 2FA -> {"status": "mfa_required"}.
   Si la 2FA es obligatoria y aún no la configuró -> {"status": "mfa_setup", "secret": ...}.
2. correo + contraseña + código -> se valida y se crea la sesión ({"status": "ok"}).
Cada contraseña o código incorrecto cuenta para el bloqueo temporal.
"""
import secrets
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import client_ip, get_current_user
from app.core import mfa
from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.core.security import (
    MIN_PASSWORD_LENGTH,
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
    password: str = Field(max_length=256)
    code: str | None = Field(None, max_length=20)


class UserOut(BaseModel):
    id: str
    email: str
    full_name: str
    role: str
    mfa_enabled: bool


def _user_out(u: User) -> UserOut:
    return UserOut(id=str(u.id), email=u.email, full_name=u.full_name, role=u.role, mfa_enabled=u.totp_enabled_at is not None)


def _box(settings: Settings) -> mfa.SecretBox:
    return mfa.secret_box(settings.secret_key, settings.credentials_encryption_key)


def _fail(db: Session, request: Request, email: str, reason: str, message: str, user: User | None = None) -> HTTPException:
    record_audit(db, "auth.login_failed", user_id=user.id if user else None, details={"email": email, "reason": reason}, ip_address=client_ip(request))
    return HTTPException(status.HTTP_401_UNAUTHORIZED, message)


def _check_lockout(db: Session, settings: Settings, email: str, ip: str | None) -> None:
    since = datetime.now(UTC) - timedelta(minutes=settings.login_lockout_minutes)
    cond = AuditLog.details["email"].astext == email
    if ip:
        cond = cond | (AuditLog.ip_address == ip)
    failures = db.scalar(
        select(func.count()).select_from(AuditLog).where(AuditLog.action == "auth.login_failed", AuditLog.created_at >= since, cond)
    ) or 0
    if failures >= settings.login_max_failures:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            f"Demasiados intentos fallidos. Espera {settings.login_lockout_minutes} minutos e inténtalo de nuevo.",
        )


def _verify_second_factor(db: Session, settings: Settings, user: User, code: str) -> str | None:
    """Valida un código TOTP o de recuperación del usuario con 2FA activa. Devuelve 'totp', 'recovery' o None."""
    secret = _box(settings).decrypt(user.totp_secret_enc or "")
    step = mfa.verify_totp(secret, code, user.totp_last_step)
    if step is not None:
        user.totp_last_step = step
        return "totp"
    if mfa.looks_like_recovery(code):
        rest = mfa.consume_recovery(list(user.recovery_codes or []), code)
        if rest is not None:
            user.recovery_codes = rest
            return "recovery"
    return None


def _start_session(db: Session, settings: Settings, request: Request, response: Response, user: User) -> None:
    token, sid = create_session_token(str(user.id), settings.secret_key, settings.session_ttl_minutes)
    now = datetime.now(UTC)
    db.add(
        UserSession(
            id=sid,
            user_id=user.id,
            created_at=now,
            expires_at=now + timedelta(minutes=settings.session_ttl_minutes),
            last_seen_at=now,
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
        samesite="strict",
        max_age=settings.session_ttl_minutes * 60,
        path="/",
    )


@router.post("/login")
def login(payload: LoginIn, request: Request, response: Response, db: Session = Depends(get_db), settings: Settings = Depends(get_settings)):
    email = payload.email.lower()
    ip = client_ip(request)
    _check_lockout(db, settings, email, ip)

    user = db.scalar(select(User).where(func.lower(User.email) == email))
    valid = verify_password(user.password_hash if user else _DUMMY_HASH, payload.password)
    if not user or not valid or not user.is_active:
        raise _fail(db, request, email, "password", "Correo o contraseña incorrectos.")
    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(payload.password)

    code = (payload.code or "").strip()
    recovery_codes: list[str] | None = None

    if user.totp_enabled_at is not None:
        if not code:
            db.commit()
            return {"status": "mfa_required"}
        method = _verify_second_factor(db, settings, user, code)
        if method is None:
            db.commit()
            raise _fail(db, request, email, "mfa", "El código no es válido o ya se usó. Usa el código actual de tu app de autenticación.", user)
        if method == "recovery":
            record_audit(db, "auth.recovery_code_used", user_id=user.id, details={"left": len(user.recovery_codes)}, ip_address=ip, commit=False)
    elif settings.mfa_enforced:
        box = _box(settings)
        if not user.totp_pending_enc:
            user.totp_pending_enc = box.encrypt(mfa.new_secret())
        pending = box.decrypt(user.totp_pending_enc)
        if not code:
            db.commit()
            return {"status": "mfa_setup", "secret": mfa.format_secret(pending), "otpauth": mfa.otpauth_uri(pending, user.email)}
        step = mfa.verify_totp(pending, code, None)
        if step is None:
            db.commit()
            raise _fail(db, request, email, "mfa_setup", "El código no coincide. Revisa que la clave quedó bien escrita en la app y usa el código actual.", user)
        recovery_codes = _enable_mfa(user, step)
        record_audit(db, "auth.mfa_enabled", user_id=user.id, ip_address=ip, commit=False)

    _start_session(db, settings, request, response, user)
    out: dict = {"status": "ok", "user": _user_out(user).model_dump()}
    if recovery_codes:
        out["recovery_codes"] = recovery_codes
    return out


def _enable_mfa(user: User, step: int) -> list[str]:
    """Convierte la clave pendiente (ya cifrada) en la definitiva y genera códigos de recuperación."""
    user.totp_secret_enc = user.totp_pending_enc
    user.totp_pending_enc = None
    user.totp_enabled_at = datetime.now(UTC)
    user.totp_last_step = step
    codes = mfa.new_recovery_codes()
    user.recovery_codes = [mfa.hash_recovery(c) for c in codes]
    return codes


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


# ------------------------------------------------- Seguridad de la cuenta -------------------------------------------------

@router.get("/security")
def security(request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user), settings: Settings = Depends(get_settings)):
    now = datetime.now(UTC)
    sessions = db.scalars(
        select(UserSession)
        .where(UserSession.user_id == user.id, UserSession.revoked_at.is_(None), UserSession.expires_at > now)
        .order_by(UserSession.created_at.desc())
        .limit(20)
    )
    idle = timedelta(minutes=settings.session_idle_minutes)
    return {
        "mfa_enabled": user.totp_enabled_at is not None,
        "mfa_enabled_at": user.totp_enabled_at.isoformat() if user.totp_enabled_at else None,
        "mfa_required": settings.mfa_enforced,
        "recovery_codes_left": len(user.recovery_codes or []),
        "password_changed_at": user.password_changed_at.isoformat() if user.password_changed_at else None,
        "session_idle_minutes": settings.session_idle_minutes,
        "sessions": [
            {
                "id": s.id[:8],
                "current": s.id == request.state.session_id,
                "created_at": s.created_at.isoformat(),
                "last_seen_at": (s.last_seen_at or s.created_at).isoformat(),
                "ip_address": s.ip_address,
                "user_agent": s.user_agent,
            }
            for s in sessions
            if now - (s.last_seen_at or s.created_at) <= idle
        ],
    }


class PasswordChange(BaseModel):
    current_password: str = Field(max_length=256)
    new_password: str = Field(max_length=256)
    code: str | None = Field(None, max_length=20)


def _require_code(db: Session, settings: Settings, user: User, code: str | None) -> None:
    if user.totp_enabled_at is None:
        return
    if not code or _verify_second_factor(db, settings, user, code) is None:
        db.commit()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "El código de verificación no es válido.")


def _revoke_others(db: Session, user: User, keep: str | None) -> int:
    now = datetime.now(UTC)
    n = 0
    for s in db.scalars(select(UserSession).where(UserSession.user_id == user.id, UserSession.revoked_at.is_(None))):
        if s.id != keep:
            s.revoked_at = now
            n += 1
    return n


@router.post("/password")
def change_password(body: PasswordChange, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user), settings: Settings = Depends(get_settings)):
    if not verify_password(user.password_hash, body.current_password):
        record_audit(db, "auth.password_change_failed", user_id=user.id, ip_address=client_ip(request))
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "La contraseña actual no es correcta.")
    _require_code(db, settings, user, body.code)
    new = body.new_password
    if len(new) < MIN_PASSWORD_LENGTH:
        raise HTTPException(422, f"La nueva contraseña debe tener al menos {MIN_PASSWORD_LENGTH} caracteres.")
    if new == body.current_password:
        raise HTTPException(422, "La nueva contraseña debe ser distinta de la actual.")
    if new.lower() in (user.email.lower(), user.email.split("@")[0].lower()) or len(set(new)) < 6:
        raise HTTPException(422, "La contraseña es demasiado fácil de adivinar. Usa una frase larga y única.")
    user.password_hash = hash_password(new)
    user.password_changed_at = datetime.now(UTC)
    closed = _revoke_others(db, user, request.state.session_id)
    record_audit(db, "auth.password_changed", user_id=user.id, details={"sessions_closed": closed}, ip_address=client_ip(request), commit=False)
    db.commit()
    return {"ok": True, "sessions_closed": closed}


@router.post("/sessions/revoke-others")
def revoke_others(request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    closed = _revoke_others(db, user, request.state.session_id)
    record_audit(db, "auth.sessions_revoked", user_id=user.id, details={"sessions_closed": closed}, ip_address=client_ip(request), commit=False)
    db.commit()
    return {"sessions_closed": closed}


class CodeIn(BaseModel):
    code: str = Field(max_length=20)


@router.post("/mfa/setup")
def mfa_setup(db: Session = Depends(get_db), user: User = Depends(get_current_user), settings: Settings = Depends(get_settings)):
    """Activar 2FA desde la cuenta (cuando no fue obligatoria al iniciar sesión)."""
    if user.totp_enabled_at is not None:
        raise HTTPException(409, "La verificación en dos pasos ya está activa.")
    box = _box(settings)
    if not user.totp_pending_enc:
        user.totp_pending_enc = box.encrypt(mfa.new_secret())
        db.commit()
    pending = box.decrypt(user.totp_pending_enc)
    return {"secret": mfa.format_secret(pending), "otpauth": mfa.otpauth_uri(pending, user.email)}


@router.post("/mfa/confirm")
def mfa_confirm(body: CodeIn, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user), settings: Settings = Depends(get_settings)):
    if user.totp_enabled_at is not None:
        raise HTTPException(409, "La verificación en dos pasos ya está activa.")
    if not user.totp_pending_enc:
        raise HTTPException(409, "Primero genera la clave de configuración.")
    step = mfa.verify_totp(_box(settings).decrypt(user.totp_pending_enc), body.code, None)
    if step is None:
        raise HTTPException(422, "El código no coincide. Revisa la clave en la app y usa el código actual.")
    codes = _enable_mfa(user, step)
    record_audit(db, "auth.mfa_enabled", user_id=user.id, ip_address=client_ip(request), commit=False)
    db.commit()
    return {"recovery_codes": codes}


@router.post("/mfa/recovery-codes")
def new_recovery(body: CodeIn, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user), settings: Settings = Depends(get_settings)):
    if user.totp_enabled_at is None:
        raise HTTPException(409, "Activa primero la verificación en dos pasos.")
    secret = _box(settings).decrypt(user.totp_secret_enc or "")
    step = mfa.verify_totp(secret, body.code, user.totp_last_step)
    if step is None:
        raise HTTPException(401, "El código de tu app no es válido.")
    user.totp_last_step = step
    codes = mfa.new_recovery_codes()
    user.recovery_codes = [mfa.hash_recovery(c) for c in codes]
    record_audit(db, "auth.recovery_codes_regenerated", user_id=user.id, ip_address=client_ip(request), commit=False)
    db.commit()
    return {"recovery_codes": codes}
