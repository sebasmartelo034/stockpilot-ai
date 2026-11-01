"""Errores de la integración con Siigo.

Formato oficial de error (developers.siigo.com/docs/siigoapi/manejo-de-errores):
    {"Status": 400, "Errors": [{"Code": "...", "Message": "...", "Params": [...], "Detail": "..."}]}
"""
from dataclasses import dataclass, field
from typing import Any


@dataclass
class SiigoErrorDetail:
    code: str | None
    message: str | None
    params: list[str] = field(default_factory=list)
    detail: str | None = None


class SiigoError(Exception):
    """Siigo respondió con un error definitivo (la operación NO se aplicó)."""

    def __init__(self, status_code: int | None, message: str, details: list[SiigoErrorDetail] | None = None):
        super().__init__(message)
        self.status_code = status_code
        self.message = message
        self.details = details or []

    @property
    def first_code(self) -> str | None:
        return self.details[0].code if self.details else None

    def to_dict(self) -> dict[str, Any]:
        return {
            "status_code": self.status_code,
            "message": self.message,
            "errors": [d.__dict__ for d in self.details],
        }


class SiigoNotConfiguredError(SiigoError):
    def __init__(self) -> None:
        super().__init__(None, "La conexión con Siigo no está configurada.")


class SiigoAuthError(SiigoError):
    """Credenciales rechazadas o sin permisos (401/403 en /auth)."""


class SiigoRateLimitError(SiigoError):
    """Se agotaron los reintentos por límite de peticiones (100/min por empresa)."""


class SiigoUnavailableError(SiigoError):
    """Siigo no respondió o devolvió 5xx en una operación de solo lectura."""


class SiigoUncertainError(SiigoError):
    """Una operación de ESCRITURA se envió pero no hay certeza del resultado
    (timeout, conexión cortada o 5xx). No debe reintentarse a ciegas: hay que
    consultar Siigo para reconciliar antes de volver a enviar."""


def parse_error_body(status_code: int, body: Any) -> SiigoError:
    details: list[SiigoErrorDetail] = []
    if isinstance(body, dict):
        for item in body.get("Errors") or body.get("errors") or []:
            if isinstance(item, dict):
                params = item.get("Params") or item.get("Param") or []
                if isinstance(params, str):
                    params = [params]
                details.append(
                    SiigoErrorDetail(
                        code=item.get("Code"),
                        message=item.get("Message"),
                        params=list(params),
                        detail=item.get("Detail"),
                    )
                )
    message = "; ".join(d.message for d in details if d.message) or f"Siigo respondió HTTP {status_code}"
    return SiigoError(status_code, message, details)
