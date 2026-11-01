"""Pruebas del cliente Siigo con un transporte HTTP simulado.

Las respuestas simuladas reproducen el formato documentado oficialmente. Solo existen en
pruebas: la aplicación siempre usa el transporte real.
"""
from datetime import UTC, datetime, timedelta

import httpx
import pytest

from app.services.siigo_service.api import (
    CachedToken,
    SiigoAuthError,
    SiigoClient,
    SiigoCredentials,
    SiigoError,
    SiigoRateLimitError,
    SiigoService,
    SiigoUncertainError,
    normalize_nit,
)
from app.services.siigo_service.api.client import RateLimiter

BASE = "https://api.siigo.com"
AUTH_OK = {"access_token": "jwt-token-1", "expires_in": 86400, "token_type": "Bearer", "scope": "Siigo API"}


class Recorder:
    def __init__(self, handler):
        self.handler = handler
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return self.handler(request, len(self.requests))


def make_client(handler, **kw) -> tuple[SiigoClient, Recorder, list]:
    rec = Recorder(handler)
    sleeps: list[float] = []
    logs: list = []
    client = SiigoClient(
        SiigoCredentials("api@empresa.com", "secret-key"),
        "StockPilotAI",
        http_client=httpx.Client(transport=httpx.MockTransport(rec)),
        sleep=sleeps.append,
        request_logger=logs.append,
        **kw,
    )
    client._sleeps = sleeps  # type: ignore[attr-defined]
    return client, rec, logs


def test_auth_sends_partner_id_and_credentials_and_caches_token():
    def handler(req, n):
        if req.url.path == "/auth":
            return httpx.Response(201, json=AUTH_OK)
        return httpx.Response(200, json={"pagination": {"page": 1, "page_size": 1, "total_results": 0}, "results": []})

    client, rec, _ = make_client(handler)
    client.get("/v1/products")
    client.get("/v1/products")

    auth_calls = [r for r in rec.requests if r.url.path == "/auth"]
    assert len(auth_calls) == 1, "el token debe reutilizarse"
    assert auth_calls[0].headers["Partner-Id"] == "StockPilotAI"
    assert b'"access_key":"secret-key"' in auth_calls[0].content.replace(b" ", b"")
    api_call = rec.requests[1]
    assert api_call.headers["Authorization"] == "Bearer jwt-token-1"
    assert api_call.headers["Partner-Id"] == "StockPilotAI"


def test_token_refreshes_before_expiry():
    now = [datetime(2026, 11, 1, tzinfo=UTC)]

    def handler(req, n):
        if req.url.path == "/auth":
            return httpx.Response(201, json={**AUTH_OK, "access_token": f"tok-{n}"})
        return httpx.Response(200, json={})

    client, rec, _ = make_client(handler, now=lambda: now[0])
    client.get("/v1/taxes")
    now[0] += timedelta(hours=23, minutes=55)  # dentro del margen de 10 minutos
    client.get("/v1/taxes")
    assert len([r for r in rec.requests if r.url.path == "/auth"]) == 2


def test_401_triggers_single_reauth():
    def handler(req, n):
        if req.url.path == "/auth":
            return httpx.Response(201, json={**AUTH_OK, "access_token": f"tok-{n}"})
        if req.headers["Authorization"] == "Bearer tok-1":
            return httpx.Response(401, json={"Status": 401, "Errors": [{"Code": "invalid_token", "Message": "expired"}]})
        return httpx.Response(200, json={"ok": True})

    client, rec, _ = make_client(handler)
    assert client.get("/v1/taxes") == {"ok": True}
    assert [r.url.path for r in rec.requests] == ["/auth", "/v1/taxes", "/auth", "/v1/taxes"]


def test_bad_credentials_raise_auth_error_without_retry():
    def handler(req, n):
        return httpx.Response(401, json={"Status": 401, "Errors": [{"Code": "invalid_credentials", "Message": "Invalid user"}]})

    client, rec, _ = make_client(handler)
    with pytest.raises(SiigoAuthError):
        client.authenticate()
    assert len(rec.requests) == 1


def test_read_retries_on_rate_limit_with_backoff():
    def handler(req, n):
        if req.url.path == "/auth":
            return httpx.Response(201, json=AUTH_OK)
        if n < 4:
            return httpx.Response(429, json={"Status": 429, "Errors": [{"Code": "requests_limit", "Message": "Too many"}]})
        return httpx.Response(200, json={"done": 1})

    client, rec, _ = make_client(handler)
    assert client.get("/v1/products") == {"done": 1}
    assert client._sleeps == [5.0, 10.0]  # type: ignore[attr-defined]


def test_rate_limit_exhaustion_raises():
    def handler(req, n):
        if req.url.path == "/auth":
            return httpx.Response(201, json=AUTH_OK)
        return httpx.Response(429, json={})

    client, _, _ = make_client(handler)
    with pytest.raises(SiigoRateLimitError):
        client.get("/v1/products")


def test_4xx_is_definitive_and_parsed():
    def handler(req, n):
        if req.url.path == "/auth":
            return httpx.Response(201, json=AUTH_OK)
        return httpx.Response(
            400,
            json={"Status": 400, "Errors": [{"Code": "parameter_required", "Message": "The field code is required", "Params": ["code"]}]},
        )

    client, rec, logs = make_client(handler)
    with pytest.raises(SiigoError) as exc:
        client.request("POST", "/v1/purchases", json={})
    assert exc.value.status_code == 400
    assert exc.value.first_code == "parameter_required"
    assert exc.value.details[0].params == ["code"]
    assert len(rec.requests) == 2  # sin reintento
    assert logs[-1].error_code == "parameter_required"


def test_write_timeout_is_uncertain_and_not_retried():
    def handler(req, n):
        if req.url.path == "/auth":
            return httpx.Response(201, json=AUTH_OK)
        raise httpx.ReadTimeout("timeout", request=req)

    client, rec, _ = make_client(handler)
    with pytest.raises(SiigoUncertainError):
        client.request("POST", "/v1/purchases", json={"x": 1})
    assert len([r for r in rec.requests if r.url.path == "/v1/purchases"]) == 1


def test_write_5xx_is_uncertain():
    def handler(req, n):
        if req.url.path == "/auth":
            return httpx.Response(201, json=AUTH_OK)
        return httpx.Response(503, json={})

    client, rec, _ = make_client(handler)
    with pytest.raises(SiigoUncertainError):
        client.request("POST", "/v1/purchases", json={})
    assert len(rec.requests) == 2


def test_write_connect_error_is_safe_to_retry():
    def handler(req, n):
        if req.url.path == "/auth":
            return httpx.Response(201, json=AUTH_OK)
        if n == 2:
            raise httpx.ConnectError("refused", request=req)
        return httpx.Response(201, json={"id": "abc"})

    client, _, _ = make_client(handler)
    assert client.request("POST", "/v1/purchases", json={}) == {"id": "abc"}


def test_read_5xx_retries_then_succeeds():
    def handler(req, n):
        if req.url.path == "/auth":
            return httpx.Response(201, json=AUTH_OK)
        return httpx.Response(503 if n == 2 else 200, json={"v": n})

    client, _, _ = make_client(handler)
    assert client.get("/v1/taxes") == {"v": 3}


def test_logs_never_contain_secrets():
    def handler(req, n):
        return httpx.Response(201, json=AUTH_OK) if req.url.path == "/auth" else httpx.Response(200, json={})

    client, _, logs = make_client(handler)
    client.get("/v1/taxes")
    dumped = repr(logs)
    assert "secret-key" not in dumped and "jwt-token-1" not in dumped
    assert "secret-key" not in repr(SiigoCredentials("u", "secret-key"))


def test_token_store_is_used():
    class Store:
        def __init__(self):
            self.saved = None

        def load(self):
            return CachedToken("stored-tok", datetime.now(UTC) + timedelta(hours=5))

        def save(self, t):
            self.saved = t

        def clear(self):
            pass

    def handler(req, n):
        return httpx.Response(200, json={})

    client, rec, _ = make_client(handler, token_store=Store())
    client.get("/v1/taxes")
    assert [r.url.path for r in rec.requests] == ["/v1/taxes"]
    assert rec.requests[0].headers["Authorization"] == "Bearer stored-tok"


def test_iter_pages_stops_at_total():
    pages = {
        1: [{"id": "a"}, {"id": "b"}],
        2: [{"id": "c"}],
    }

    def handler(req, n):
        if req.url.path == "/auth":
            return httpx.Response(201, json=AUTH_OK)
        page = int(req.url.params["page"])
        return httpx.Response(200, json={"pagination": {"page": page, "page_size": 2, "total_results": 3}, "results": pages.get(page, [])})

    client, rec, _ = make_client(handler)
    assert [r["id"] for r in client.iter_pages("/v1/products", page_size=2)] == ["a", "b", "c"]
    assert len(rec.requests) == 3


def test_invalid_partner_id_rejected():
    with pytest.raises(ValueError):
        SiigoClient(SiigoCredentials("u", "k"), "Stock Pilot")


def test_rate_limiter_waits_when_full():
    t = [0.0]
    sleeps = []

    def sleep(s):
        sleeps.append(s)
        t[0] += s

    lim = RateLimiter(2, clock=lambda: t[0], sleep=sleep)
    lim.acquire()
    lim.acquire()
    lim.acquire()
    assert sleeps and abs(sum(sleeps) - 60) < 0.1


# ------------------------------------------------------------- SiigoService

PRODUCT = {
    "id": "63f918c2-ca65-4edc-a7db-66bcdd5159fb",
    "code": "GLU-ACG-01",
    "name": "Glucómetro Accu-Chek Guide",
    "type": "Product",
    "active": True,
    "prices": [{"currency_code": "COP", "price_list": [{"position": 1, "name": "Precio de venta 1", "value": 98000}]}],
    "additional_fields": {"barcode": "4015630982707", "brand": "Accu-Chek", "tariff": None, "model": "Guide"},
    "available_quantity": 7,
    "warehouses": [{"id": 1, "name": "Principal", "quantity": 7}],
}


def test_service_products_and_suppliers():
    def handler(req, n):
        if req.url.path == "/auth":
            return httpx.Response(201, json=AUTH_OK)
        if req.url.path == "/v1/products":
            return httpx.Response(200, json={"pagination": {"page": 1, "page_size": 25, "total_results": 1}, "results": [PRODUCT]})
        if req.url.path == "/v1/customers":
            t = req.url.params.get("type")
            results = (
                [{"id": "s1", "type": "Supplier", "identification": "900123456", "name": ["Distribuidora Médica SAS"], "active": True}]
                if t == "Supplier"
                else []
            )
            return httpx.Response(200, json={"pagination": {"total_results": len(results)}, "results": results})
        return httpx.Response(404, json={})

    client, rec, _ = make_client(handler)
    svc = SiigoService(client)
    products, total = svc.list_products()
    assert total == 1
    p = products[0]
    assert p.barcode == "4015630982707" and p.brand == "Accu-Chek"
    assert p.sale_price() == 98000
    assert p.sale_price(position=2) is None

    suppliers = svc.find_supplier_by_nit("900.123.456-7")
    assert len(suppliers) == 1 and suppliers[0].display_name == "Distribuidora Médica SAS"
    sent_ids = {r.url.params.get("identification") for r in rec.requests if r.url.path == "/v1/customers"}
    assert sent_ids == {"900123456"}


def test_service_rejects_invalid_page_locally():
    client, rec, _ = make_client(lambda r, n: httpx.Response(200, json={}))
    with pytest.raises(ValueError):
        SiigoService(client).list_products(page_size=500)
    assert rec.requests == []


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("900.123.456-7", ("900123456", "7")),
        ("900123456", ("900123456", None)),
        (" NIT 800 200 300 - 1 ", ("800200300", "1")),
        ("", (None, None)),
        (None, (None, None)),
    ],
)
def test_normalize_nit(raw, expected):
    assert normalize_nit(raw) == expected
