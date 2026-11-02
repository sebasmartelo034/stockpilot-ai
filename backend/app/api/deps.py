import ipaddress
from datetime import UTC, datetime, timedelta

import jwt
from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.core.security import SESSION_COOKIE, decode_session_token
from app.models import User, UserSession

# Rangos de los balanceadores de Google: nunca son el cliente real.
_GOOGLE_FRONTENDS = [ipaddress.ip_network(n) for n in ("35.191.0.0/16", "130.211.0.0/22")]


def _valid_ip(value: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    try:
        return ipaddress.ip_address(value.strip())
    except ValueError:
        return None


def client_ip(request: Request) -> str | None:
    """IP real del cliente.

    En producción (Cloud Run) el balanceador de Google AGREGA al final de X-Forwarded-For la IP desde la que
    llegó la conexión. Lo que venga antes lo pudo escribir el cliente, así que se lee de derecha a izquierda.
    Así nadie puede esquivar el bloqueo de intentos fallidos inventándose una IP.
    """
    if get_settings().is_production:
        header = request.headers.get("x-forwarded-for") or ""
        for part in reversed(header.split(",")):
            ip = _valid_ip(part)
            if ip is None:
                continue
            if any(ip in net for net in _GOOGLE_FRONTENDS):
                continue
            return str(ip)
    return request.client.host if request.client else None


def get_current_user(
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> User:
    token = request.cookies.get(SESSION_COOKIE)
    unauthorized = HTTPException(status.HTTP_401_UNAUTHORIZED, "Sesión no válida o expirada.")
    if not token:
        raise unauthorized
    try:
        claims = decode_session_token(token, settings.secret_key)
    except jwt.PyJWTError:
        raise unauthorized from None

    session = db.get(UserSession, claims["sid"])
    now = datetime.now(UTC)
    if session is None or session.revoked_at is not None or session.expires_at <= now:
        raise unauthorized
    last = session.last_seen_at or session.created_at
    if now - last > timedelta(minutes=settings.session_idle_minutes):
        session.revoked_at = now
        db.commit()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "La sesión se cerró por inactividad.")
    user = db.get(User, session.user_id)
    if user is None or not user.is_active or str(user.id) != claims["sub"]:
        raise unauthorized
    if session.last_seen_at is None or now - session.last_seen_at > timedelta(seconds=60):
        session.last_seen_at = now
        db.commit()
    request.state.session_id = session.id
    return user


def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != "admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Esta acción requiere rol de administrador.")
    return user
