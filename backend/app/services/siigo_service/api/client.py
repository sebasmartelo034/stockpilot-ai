"""Cliente HTTP de bajo nivel para Siigo API (Colombia).

Comportamiento verificado contra la documentación oficial (developers.siigo.com):
- POST https://api.siigo.com/auth con {"username", "access_key"} -> {"access_token", "expires_in": 86400, ...}
- Header `Partner-Id` obligatorio en TODAS las peticiones (nombre real de la app, 3-100 alfanuméricos).
- Límite: 100 peticiones/minuto por empresa (10 en empresa de pruebas); error `requests_limit` / HTTP 429,
  con backoff exponencial recomendado.
- Bloqueo temporal del usuario API si >80 % de las peticiones fallan durante 7 días: por eso
  validamos todo localmente antes de llamar y nunca reintentamos errores 4xx.
- Idempotency-Key solo aplica a invoices, credit-notes, journals y vouchers. NO a purchases.

Este módulo no conoce la base de datos: recibe callbacks para persistir el token y registrar llamadas.
"""
from __future__ import annotations

import threading
import time
from collections import deque
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol

import httpx

from app.services.siigo_service.api.errors import (
    SiigoAuthError,
    SiigoError,
    SiigoRateLimitError,
    SiigoUnavailableError,
    SiigoUncertainError,
    parse_error_body,
)

DEFAULT_BASE_URL = "https://api.siigo.com"
TOKEN_REFRESH_MARGIN = timedelta(minutes=10)
RETRYABLE_READ_STATUSES = {429, 500, 502, 503, 504, 408}
MAX_RETRIES = 3


@dataclass(frozen=True)
class SiigoCredentials:
    username: str
    access_key: str

    def __repr__(self) -> str:  # nunca imprimir secretos en logs/tracebacks
        return f"SiigoCredentials(username={self.username!r}, access_key='***')"


@dataclass
class CachedToken:
    access_token: str
    expires_at: datetime

    def is_valid(self, now: datetime) -> bool:
        return now + TOKEN_REFRESH_MARGIN < self.expires_at


class TokenStore(Protocol):
    def load(self) -> CachedToken | None: ...
    def save(self, token: CachedToken) -> None: ...
    def clear(self) -> None: ...


@dataclass
class RequestLogEntry:
    method: str
    path: str
    status_code: int | None
    duration_ms: int
    error_code: str | None


class RateLimiter:
    """Ventana deslizante de 60 s. Bloquea (sleep) cuando se alcanza el límite."""

    def __init__(self, per_minute: int, clock: Callable[[], float] = time.monotonic, sleep: Callable[[float], None] = time.sleep):
        if per_minute < 1:
            raise ValueError("per_minute debe ser >= 1")
        self.per_minute = per_minute
        self._clock = clock
        self._sleep = sleep
        self._calls: deque[float] = deque()
        self._lock = threading.Lock()

    def acquire(self) -> None:
        while True:
            with self._lock:
                now = self._clock()
                while self._calls and now - self._calls[0] >= 60:
                    self._calls.popleft()
                if len(self._calls) < self.per_minute:
                    self._calls.append(now)
                    return
                wait = 60 - (now - self._calls[0])
            self._sleep(max(wait, 0.05))


class SiigoClient:
    def __init__(
        self,
        credentials: SiigoCredentials,
        partner_id: str,
        *,
        base_url: str = DEFAULT_BASE_URL,
        http_client: httpx.Client | None = None,
        timeout: float = 30.0,
        requests_per_minute: int = 90,
        token_store: TokenStore | None = None,
        request_logger: Callable[[RequestLogEntry], None] | None = None,
        sleep: Callable[[float], None] = time.sleep,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ):
        if not credentials.username or not credentials.access_key:
            raise ValueError("Usuario y access key de Siigo son obligatorios.")
        if not (3 <= len(partner_id) <= 100 and partner_id.isalnum()):
            raise ValueError("Partner-Id debe tener entre 3 y 100 caracteres alfanuméricos, sin espacios.")
        self._credentials = credentials
        self._partner_id = partner_id
        self._base_url = base_url.rstrip("/")
        self._http = http_client or httpx.Client(timeout=timeout)
        self._token_store = token_store
        self._log = request_logger
        self._sleep = sleep
        self._now = now
        self._limiter = RateLimiter(requests_per_minute, sleep=sleep)
        self._token: CachedToken | None = None
        self._token_lock = threading.Lock()

    # ------------------------------------------------------------------ auth
    def authenticate(self, force: bool = False) -> CachedToken:
        with self._token_lock:
            now = self._now()
            if not force:
                if self._token and self._token.is_valid(now):
                    return self._token
                if self._token_store:
                    stored = self._token_store.load()
                    if stored and stored.is_valid(now):
                        self._token = stored
                        return stored

            self._limiter.acquire()
            started = time.monotonic()
            try:
                resp = self._http.post(
                    f"{self._base_url}/auth",
                    json={"username": self._credentials.username, "access_key": self._credentials.access_key},
                    headers={"Partner-Id": self._partner_id, "Content-Type": "application/json"},
                )
            except httpx.HTTPError as exc:
                self._record("POST", "/auth", None, started, "network_error")
                raise SiigoUnavailableError(None, f"No fue posible contactar a Siigo: {exc.__class__.__name__}") from exc

            body = _safe_json(resp)
            if resp.status_code >= 400:
                err = parse_error_body(resp.status_code, body)
                self._record("POST", "/auth", resp.status_code, started, err.first_code)
                if resp.status_code in (400, 401, 403):
                    raise SiigoAuthError(resp.status_code, f"Siigo rechazó las credenciales: {err.message}", err.details)
                raise SiigoUnavailableError(resp.status_code, err.message, err.details)
            self._record("POST", "/auth", resp.status_code, started, None)

            token = (body or {}).get("access_token")
            expires_in = (body or {}).get("expires_in")
            if not token or not isinstance(expires_in, (int, float)):
                raise SiigoAuthError(resp.status_code, "Respuesta de autenticación de Siigo sin access_token/expires_in.")
            cached = CachedToken(access_token=token, expires_at=now + timedelta(seconds=int(expires_in)))
            self._token = cached
            if self._token_store:
                self._token_store.save(cached)
            return cached

    def _invalidate_token(self) -> None:
        with self._token_lock:
            self._token = None
            if self._token_store:
                self._token_store.clear()

    # --------------------------------------------------------------- request
    def request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json: Any = None,
        idempotency_key: str | None = None,
    ) -> Any:
        """Ejecuta una petición autenticada.

        Lecturas (GET): reintentos con backoff exponencial ante 429/5xx/timeout.
        Escrituras: solo se reintenta ante 429 (Siigo rechazó sin procesar) o 401 (token vencido,
        rechazo antes de procesar). Ante timeout, corte de conexión o 5xx se lanza
        SiigoUncertainError: el llamador debe reconciliar antes de reenviar.
        """
        method = method.upper()
        is_read = method == "GET"
        clean_params = {k: v for k, v in (params or {}).items() if v is not None}
        reauthed = False
        attempt = 0

        while True:
            attempt += 1
            token = self.authenticate()
            headers = {
                "Authorization": f"Bearer {token.access_token}",
                "Partner-Id": self._partner_id,
                "Content-Type": "application/json",
            }
            if idempotency_key:
                headers["Idempotency-Key"] = idempotency_key

            self._limiter.acquire()
            started = time.monotonic()
            try:
                resp = self._http.request(method, f"{self._base_url}{path}", params=clean_params, json=json, headers=headers)
            except (httpx.TimeoutException, httpx.NetworkError, httpx.RemoteProtocolError) as exc:
                self._record(method, path, None, started, exc.__class__.__name__)
                connect_failed = isinstance(exc, (httpx.ConnectError, httpx.ConnectTimeout))
                if is_read or connect_failed:
                    # ConnectError: la petición nunca salió, es seguro reintentar incluso escrituras.
                    if attempt <= MAX_RETRIES:
                        self._backoff(attempt)
                        continue
                    raise SiigoUnavailableError(None, "Siigo no respondió tras varios intentos.") from exc
                raise SiigoUncertainError(
                    None, "La petición se envió a Siigo pero no se recibió respuesta. Debe verificarse antes de reenviar."
                ) from exc

            body = _safe_json(resp)
            status = resp.status_code

            if status == 401 and not reauthed:
                self._record(method, path, status, started, "unauthorized")
                self._invalidate_token()
                reauthed = True
                continue

            if status < 400:
                self._record(method, path, status, started, None)
                return body

            err = parse_error_body(status, body)
            self._record(method, path, status, started, err.first_code)
            rate_limited = status == 429 or err.first_code == "requests_limit"

            if rate_limited:
                if attempt <= MAX_RETRIES:
                    self._backoff(attempt, base=5.0)
                    continue
                raise SiigoRateLimitError(status, "Se alcanzó el límite de peticiones de Siigo. Intenta en un minuto.", err.details)

            if status in RETRYABLE_READ_STATUSES:
                if is_read:
                    if attempt <= MAX_RETRIES:
                        self._backoff(attempt)
                        continue
                    raise SiigoUnavailableError(status, err.message, err.details)
                raise SiigoUncertainError(status, f"Siigo devolvió {status} en una escritura; el resultado es incierto.", err.details)

            raise err  # 4xx definitivo: no se reintenta

    def get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        return self.request("GET", path, params=params)

    def iter_pages(self, path: str, params: dict[str, Any] | None = None, page_size: int = 100) -> Iterator[dict]:
        """Recorre un listado paginado ({"pagination": {page, page_size, total_results}, "results": [...]})."""
        page = 1
        seen = 0
        while True:
            body = self.get(path, {**(params or {}), "page": page, "page_size": page_size}) or {}
            results = body.get("results") or []
            yield from results
            seen += len(results)
            total = (body.get("pagination") or {}).get("total_results")
            if not results or (isinstance(total, int) and seen >= total):
                return
            page += 1

    # ---------------------------------------------------------------- helpers
    def _backoff(self, attempt: int, base: float = 1.0) -> None:
        self._sleep(min(base * (2 ** (attempt - 1)), 60.0))

    def _record(self, method: str, path: str, status: int | None, started: float, error_code: str | None) -> None:
        if self._log:
            try:
                self._log(RequestLogEntry(method, path, status, int((time.monotonic() - started) * 1000), error_code))
            except Exception:  # el registro nunca debe romper la operación
                pass

    def close(self) -> None:
        self._http.close()


def _safe_json(resp: httpx.Response) -> Any:
    if not resp.content:
        return None
    try:
        return resp.json()
    except ValueError:
        return {"raw": resp.text[:500]}


__all__ = [
    "CachedToken",
    "RateLimiter",
    "RequestLogEntry",
    "SiigoClient",
    "SiigoCredentials",
    "SiigoError",
    "TokenStore",
]
