from datetime import UTC, datetime

import jwt
from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.core.security import SESSION_COOKIE, decode_session_token
from app.models import User, UserSession


def client_ip(request: Request) -> str | None:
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
    if session is None or session.revoked_at is not None or session.expires_at <= datetime.now(UTC):
        raise unauthorized
    user = db.get(User, session.user_id)
    if user is None or not user.is_active or str(user.id) != claims["sub"]:
        raise unauthorized
    request.state.session_id = session.id
    return user


def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != "admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Esta acción requiere rol de administrador.")
    return user
