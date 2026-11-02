import ipaddress
from datetime import UTC, datetime, timedelta

import jwt
from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.core.security import SESSION_COOKIE, decode_session_token
from app.models import User, UserSession

# Proxies que nunca son el visitante: balanceadores de Google (Cloud Run) y la red de Cloudflare (delante de
# Render). Lista publicada en https://www.cloudflare.com/ips/
_PROXY_NETWORKS = [
    ipaddress.ip_network(n)
    for n in (
        "35.191.0.0/16", "130.211.0.0/22",
        "173.245.48.0/20", "103.21.244.0/22", "103.22.200.0/22", "103.31.4.0/22", "141.101.64.0/18",
        "108.162.192.0/18", "190.93.240.0/20", "188.114.96.0/20", "197.234.240.0/22", "198.41.128.0/17",
        "162.158.0.0/15", "104.16.0.0/13", "104.24.0.0/14", "172.64.0.0/13", "131.0.72.0/22",
        "2400:cb00::/32", "2606:4700::/32", "2803:f800::/32", "2405:b500::/32", "2405:8100::/32",
        "2a06:98c0::/29", "2c0f:f248::/32",
    )
]


def _valid_ip(value: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    try:
        return ipaddress.ip_address(value.strip())
    except ValueError:
        return None


def _is_proxy(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    return ip.is_private or ip.is_loopback or ip.is_link_local or any(ip in net for net in _PROXY_NETWORKS)


def ip_from_forwarded(header: str) -> str | None:
    """Cada proxy AGREGA al final de X-Forwarded-For la dirección desde la que le llegó la conexión; lo que
    está antes lo pudo escribir el visitante. Se lee de derecha a izquierda saltando los proxies conocidos:
    la primera dirección pública que no es un proxy es el visitante real y no se puede falsificar."""
    for part in reversed(header.split(",")):
        ip = _valid_ip(part)
        if ip is not None and not _is_proxy(ip):
            return str(ip)
    return None


def client_ip(request: Request) -> str | None:
    """IP real del cliente (para el bloqueo de intentos y la auditoría)."""
    if get_settings().is_production:
        found = ip_from_forwarded(request.headers.get("x-forwarded-for") or "")
        if found:
            return found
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
