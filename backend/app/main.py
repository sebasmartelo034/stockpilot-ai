import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import func, select, text

from app.api.routes import auth, catalog, dashboard, exports, invoices, prices, sales, settings as settings_routes
from app.core.config import get_settings
from app.core.db import get_db, get_engine
from app.core.security import hash_password
from app.models import User

logger = logging.getLogger("stockpilot")


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        docs_url=None if settings.is_production else "/docs",
        redoc_url=None,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Content-Type"],
    )

    @app.middleware("http")
    async def security_headers(request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        if settings.is_production:
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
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
