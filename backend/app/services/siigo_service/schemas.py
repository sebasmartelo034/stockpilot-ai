"""Representaciones normalizadas de los recursos de Siigo que usa StockPilot.

Los campos provienen de las respuestas documentadas en developers.siigo.com.
Se usa `extra="allow"` para no perder campos que Siigo agregue en el futuro.
"""
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class _Loose(BaseModel):
    model_config = ConfigDict(extra="allow", populate_by_name=True)


class SiigoPriceListItem(_Loose):
    position: int | None = None
    name: str | None = None
    value: Decimal | None = None


class SiigoPrice(_Loose):
    currency_code: str | None = None
    price_list: list[SiigoPriceListItem] = Field(default_factory=list)


class SiigoTax(_Loose):
    id: int | None = None
    name: str | None = None
    type: str | None = None
    percentage: Decimal | None = None


class SiigoWarehouse(_Loose):
    id: int | None = None
    name: str | None = None
    quantity: Decimal | None = None


class SiigoAdditionalFields(_Loose):
    barcode: str | None = None
    brand: str | None = None
    tariff: str | None = None
    model: str | None = None


class SiigoProduct(_Loose):
    id: str
    code: str
    name: str
    type: str | None = None
    reference: str | None = None
    description: str | None = None
    unit_label: str | None = None
    active: bool | None = None
    stock_control: bool | None = None
    tax_included: bool | None = None
    account_group: dict[str, Any] | None = None
    unit: dict[str, Any] | None = None
    taxes: list[SiigoTax] = Field(default_factory=list)
    prices: list[SiigoPrice] = Field(default_factory=list)
    additional_fields: SiigoAdditionalFields | None = None
    available_quantity: Decimal | None = None
    warehouses: list[SiigoWarehouse] = Field(default_factory=list)
    metadata: dict[str, Any] | None = None

    @property
    def barcode(self) -> str | None:
        return self.additional_fields.barcode if self.additional_fields else None

    @property
    def brand(self) -> str | None:
        return self.additional_fields.brand if self.additional_fields else None

    def sale_price(self, currency: str = "COP", position: int = 1) -> Decimal | None:
        """Precio de la lista `position` en la moneda indicada, si existe. Nunca se asume."""
        for p in self.prices:
            if (p.currency_code or "").upper() == currency.upper():
                for item in p.price_list:
                    if item.position == position:
                        return item.value
        return None


class SiigoIdType(_Loose):
    code: str | None = None
    name: str | None = None


class SiigoThirdParty(_Loose):
    """Tercero de Siigo (/v1/customers). `type` puede ser Customer, Supplier u Other."""

    id: str
    type: str | None = None
    person_type: str | None = None
    id_type: SiigoIdType | None = None
    identification: str
    check_digit: str | None = None
    branch_office: int | None = 0
    name: list[str] = Field(default_factory=list)
    commercial_name: str | None = None
    active: bool | None = None
    vat_responsible: bool | None = None

    @property
    def display_name(self) -> str:
        if self.commercial_name:
            return self.commercial_name
        return " ".join(n for n in self.name if n).strip() or self.identification


class SiigoPagination(_Loose):
    page: int | None = None
    page_size: int | None = None
    total_results: int | None = None


class SiigoPage(_Loose):
    pagination: SiigoPagination = Field(default_factory=SiigoPagination)
    results: list[dict[str, Any]] = Field(default_factory=list)
