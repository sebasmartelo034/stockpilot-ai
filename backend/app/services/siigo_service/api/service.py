"""Operaciones de negocio sobre Siigo. Único punto del sistema que habla con Siigo.

Estado de verificación de cada recurso (ver docs/siigo-integration.md):
- /auth, /v1/products, /v1/products/{id}, /v1/customers: verificados en la documentación oficial.
- /v1/purchases (POST, PUT /{id}): verificados. GET /v1/purchases y /{id}: la funcionalidad está
  documentada ("Crear, editar, eliminar y consultar"); los filtros exactos del listado se confirman
  contra la cuenta real en la prueba de conexión.
- /v1/document-types, /v1/payment-types (filtro FC), /v1/taxes: referenciados por la documentación de compras.
"""
from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

from app.services.siigo_service.api.client import SiigoClient
from app.services.siigo_service.api.schemas import SiigoPage, SiigoProduct, SiigoThirdParty

_NIT_CLEAN = re.compile(r"[^0-9\-]")


def normalize_nit(raw: str | None) -> tuple[str | None, str | None]:
    """'900.123.456-7' -> ('900123456', '7'). Siigo guarda la identificación sin dígito de verificación.

    Solo separa el DV cuando viene explícito con guion; nunca lo calcula ni lo adivina.
    """
    if not raw:
        return None, None
    cleaned = _NIT_CLEAN.sub("", raw.strip())
    if "-" in cleaned:
        number, _, dv = cleaned.partition("-")
        number = number.replace("-", "")
        dv = dv.replace("-", "")
        return (number or None), (dv if len(dv) == 1 else None)
    return (cleaned or None), None


@dataclass
class ConnectionTestResult:
    ok: bool
    products_total: int | None
    suppliers_total: int | None
    message: str


class SiigoService:
    def __init__(self, client: SiigoClient):
        self.client = client

    # ---------------------------------------------------------- conexión
    def test_connection(self) -> ConnectionTestResult:
        """Autentica y hace dos consultas mínimas de solo lectura (1 resultado cada una)."""
        self.client.authenticate(force=True)
        products = SiigoPage.model_validate(self.client.get("/v1/products", {"page": 1, "page_size": 1}) or {})
        suppliers = SiigoPage.model_validate(
            self.client.get("/v1/customers", {"type": "Supplier", "page": 1, "page_size": 1}) or {}
        )
        return ConnectionTestResult(
            ok=True,
            products_total=products.pagination.total_results,
            suppliers_total=suppliers.pagination.total_results,
            message="Conexión con Siigo verificada.",
        )

    # ---------------------------------------------------------- productos
    def list_products(self, page: int = 1, page_size: int = 25, **filters: Any) -> tuple[list[SiigoProduct], int | None]:
        _check_page(page, page_size)
        body = SiigoPage.model_validate(self.client.get("/v1/products", {**filters, "page": page, "page_size": page_size}) or {})
        return [SiigoProduct.model_validate(r) for r in body.results], body.pagination.total_results

    def iter_all_products(self, include_inactive: bool = False) -> Iterator[SiigoProduct]:
        params = {} if include_inactive else {"active": "true"}
        for raw in self.client.iter_pages("/v1/products", params):
            yield SiigoProduct.model_validate(raw)

    def get_product(self, product_id: str) -> SiigoProduct:
        return SiigoProduct.model_validate(self.client.get(f"/v1/products/{product_id}"))

    def find_product_by_code(self, code: str) -> SiigoProduct | None:
        """Búsqueda exacta por código (filtro `code` oficial). Devuelve None si no existe."""
        products, _ = self.list_products(page=1, page_size=5, code=code)
        exact = [p for p in products if p.code == code]
        return exact[0] if exact else None

    # ---------------------------------------------------------- terceros / proveedores
    def list_suppliers(self, page: int = 1, page_size: int = 25, identification: str | None = None) -> tuple[list[SiigoThirdParty], int | None]:
        _check_page(page, page_size)
        params = {"type": "Supplier", "page": page, "page_size": page_size, "identification": identification}
        body = SiigoPage.model_validate(self.client.get("/v1/customers", params) or {})
        return [SiigoThirdParty.model_validate(r) for r in body.results], body.pagination.total_results

    def find_supplier_by_nit(self, nit: str) -> list[SiigoThirdParty]:
        """Busca el tercero por identificación SIN filtrar por tipo: en Siigo un proveedor
        puede estar creado como 'Customer' u 'Other'. Devuelve todas las sucursales encontradas."""
        number, _ = normalize_nit(nit)
        if not number:
            return []
        found: dict[str, SiigoThirdParty] = {}
        for third_type in ("Supplier", "Customer", "Other"):
            body = SiigoPage.model_validate(
                self.client.get("/v1/customers", {"identification": number, "type": third_type, "page": 1, "page_size": 25}) or {}
            )
            for raw in body.results:
                tp = SiigoThirdParty.model_validate(raw)
                if tp.identification == number:
                    found[tp.id] = tp
        return list(found.values())

    # ---------------------------------------------------------- compras (lectura)
    def list_purchases(self, page: int = 1, page_size: int = 25, **filters: Any) -> tuple[list[dict], int | None]:
        _check_page(page, page_size)
        body = SiigoPage.model_validate(self.client.get("/v1/purchases", {**filters, "page": page, "page_size": page_size}) or {})
        return body.results, body.pagination.total_results

    def get_purchase(self, purchase_id: str) -> dict:
        return self.client.get(f"/v1/purchases/{purchase_id}")

    # ---------------------------------------------------------- catálogos auxiliares
    def purchase_document_types(self) -> list[dict]:
        """Tipos de comprobante de factura de compra (type=FC)."""
        return self.client.get("/v1/document-types", {"type": "FC"}) or []

    def purchase_payment_types(self) -> list[dict]:
        """Medios de pago habilitados para facturas de compra (filtro FC)."""
        return self.client.get("/v1/payment-types", {"document_type": "FC"}) or []

    def taxes(self) -> list[dict]:
        return self.client.get("/v1/taxes") or []


def _check_page(page: int, page_size: int) -> None:
    # Validación local para no generar errores evitables en Siigo (cuentan para el bloqueo del 80 %).
    if page < 1:
        raise ValueError("page debe ser >= 1")
    if not 1 <= page_size <= 100:
        raise ValueError("page_size debe estar entre 1 y 100")
