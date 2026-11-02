import logging
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import func, select, text

from app.api.routes import auth, catalog, dashboard, exports, invoices, prices, sales, settings as settings_routes
from app.core.config import get_settings
from app.core.db import get_db, get_engine
from app.core.security import hash_password
from app.models import User

logger = logging.getLogger("stockpilot")

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
# La interfaz exportada por Next.js usa scripts y estilos en línea; todo lo demás solo del propio sitio.
CSP = "; ".join([
    "default-src 'self'",
    "script-src 'self' 'unsafe-inline'",
    "style-src 'self' 'unsafe-inline'",
    "img-src 'self' data: blob:",
    "font-src 'self' data:",
    "connect-src 'self'",
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "frame-ancestors 'none'",
])


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        docs_url=None if settings.is_production else "/docs",
        redoc_url=None,
    )
    if not settings.is_production:
        # En el PC la interfaz (puerto 3000) y la API (8000) son orígenes distintos. En internet se sirven
        # desde la misma dirección y no se permite ningún otro origen.
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origins,
            allow_credentials=True,
            allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
            allow_headers=["Content-Type"],
        )

    allowed_origins: set[str] = set()
    if not settings.is_production:
        allowed_origins = {urlsplit(o).netloc for o in settings.cors_origins}
        # En el PC la misma interfaz se abre como localhost o 127.0.0.1.
        allowed_origins |= {n.replace("localhost", "127.0.0.1") for n in allowed_origins}

    @app.middleware("http")
    async def same_origin_writes(request: Request, call_next):
        """Defensa contra CSRF: toda escritura debe venir de la propia página de StockPilot."""
        if request.method not in SAFE_METHODS and request.url.path.startswith("/api/"):
            origin = request.headers.get("origin") or request.headers.get("referer")
            if origin:
                netloc = urlsplit(origin).netloc
                host = request.headers.get("host", "")
                if netloc != host and netloc not in allowed_origins:
                    return JSONResponse({"detail": "Origen no permitido."}, status_code=403)
            elif settings.is_production:
                return JSONResponse({"detail": "Origen no permitido."}, status_code=403)
        return await call_next(request)

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        response = await call_next(request)
        h = response.headers
        h["X-Content-Type-Options"] = "nosniff"
        h["X-Frame-Options"] = "DENY"
        h["Referrer-Policy"] = "same-origin"
        h["Permissions-Policy"] = "camera=(), microphone=(), geolocation=(), payment=(), usb=(), interest-cohort=()"
        h["Cross-Origin-Opener-Policy"] = "same-origin"
        h["Cross-Origin-Resource-Policy"] = "same-origin"
        h.setdefault("Content-Security-Policy", CSP)
        if request.url.path.startswith("/api/"):
            h["Cache-Control"] = "no-store"  # datos del negocio: nunca en cachés intermedias ni del navegador
        if settings.is_production:
            h["Strict-Transport-Security"] = "max-age=63072000; includeSubDomains"
        return response

    api_prefix = "/api"
    app.include_router(auth.router, prefix=api_prefix)
    for r in (dashboard.router, catalog.router, invoices.router, exports.router, prices.router, sales.router, settings_routes.router):
        app.include_router(r, prefix=api_prefix)

    @app.get("/api/health", tags=["health"])
    def health():
        with get_engine().connect() as c:
            c.execute(text("SELECT 1"))
        return {"status": "ok"}

    @app.on_event("startup")
    def bootstrap_admin() -> None:
        """Crea el primer administrador solo si no existe ningún usuario y se definieron las variables."""
        if not (settings.bootstrap_admin_email and settings.bootstrap_admin_password):
            return
        db = next(get_db())
        try:
            if (db.scalar(select(func.count()).select_from(User)) or 0) == 0:
                db.add(
                    User(
                        email=settings.bootstrap_admin_email.lower(),
                        full_name="Administrador",
                        password_hash=hash_password(settings.bootstrap_admin_password),
                        role="admin",
                    )
                )
                db.commit()
                logger.warning("Administrador inicial creado. Elimina BOOTSTRAP_ADMIN_PASSWORD del entorno.")
        finally:
            db.close()

    if settings.static_dir:
        _mount_frontend(app, settings.static_dir)

    return app


def _mount_frontend(app: FastAPI, static_dir: str) -> None:
    """Sirve la interfaz exportada por Next.js (`next build` con STATIC_EXPORT=1 y trailingSlash).

    /factura?id=… -> factura/index.html. Las rutas /api/* nunca llegan aquí: si no existen, 404 JSON.
    """
    from pathlib import Path

    from fastapi import HTTPException
    from fastapi.responses import FileResponse

    root = Path(static_dir).resolve()
    not_found = root / "404.html"

    @app.get("/{full_path:path}", include_in_schema=False)
    def frontend(full_path: str):
        if full_path == "api" or full_path.startswith("api/"):
            raise HTTPException(404, "Ruta no encontrada.")
        candidate = (root / full_path).resolve()
        if root != candidate and root not in candidate.parents:
            raise HTTPException(404)
        for path in (candidate, candidate / "index.html", candidate.with_suffix(".html")):
            if path.is_file():
                cache = "public, max-age=31536000, immutable" if "/_next/static/" in f"/{full_path}" else "no-cache"
                return FileResponse(path, headers={"Cache-Control": cache})
        if not_found.is_file():
            return FileResponse(not_found, status_code=404)
        raise HTTPException(404)


app = create_app()
