"""Catálogo de Siigo dentro de StockPilot: importación de la plantilla y construcción del motor de coincidencia."""
from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import CatalogImport, CatalogProduct, ProductMapping
from app.repositories.settings import thresholds
from app.services.ocr_service.files import sha256
from app.services.product_matching.engine import CatalogItem, Mapping, Matcher
from app.services.siigo_service.files.catalog import CatalogParseResult, parse_catalog
from app.services.siigo_service.files.template import vat_rate_from_charge_tax

MAX_CATALOG_BYTES = 10_000_000


def import_catalog(db: Session, content: bytes, filename: str, user_id: uuid.UUID) -> tuple[CatalogImport, CatalogParseResult]:
    if len(content) > MAX_CATALOG_BYTES:
        raise ValueError("El archivo del catálogo pesa más de 10 MB.")
    parsed = parse_catalog(content)
    imp = CatalogImport(
        filename=filename[:255],
        sha256=sha256(content),
        product_count=len(parsed.rows),
        lists={str(k): v for k, v in parsed.lists.items()},
        warnings=parsed.warnings[:200],
        imported_by=user_id,
    )
    db.add(imp)
    db.flush()
    for r in parsed.rows:
        db.add(
            CatalogProduct(
                import_id=imp.id,
                code=r.code[:30],
                name=r.name[:500],
                barcode=(r.barcode or None),
                active=r.is_active,
                sale_price_1=r.prices.get("price_1"),
                charge_tax=r.values.get("charge_tax") or None,
                price_includes_vat=(r.values.get("price_includes_vat") or "").upper() == "SI",
                row=r.values,
            )
        )
    db.commit()
    return imp, parsed


def current_import(db: Session) -> CatalogImport | None:
    return db.scalar(select(CatalogImport).order_by(CatalogImport.created_at.desc()).limit(1))


def lists_of(imp: CatalogImport) -> dict[int, list[str]]:
    return {int(k): v for k, v in (imp.lists or {}).items()}


def current_products(db: Session) -> list[CatalogProduct]:
    imp = current_import(db)
    if imp is None:
        return []
    return list(db.scalars(select(CatalogProduct).where(CatalogProduct.import_id == imp.id)))


def product_by_code(db: Session, code: str) -> CatalogProduct | None:
    imp = current_import(db)
    if imp is None:
        return None
    return db.scalar(select(CatalogProduct).where(CatalogProduct.import_id == imp.id, CatalogProduct.code == code))


def build_matcher(db: Session) -> Matcher:
    items = [CatalogItem(p.code, p.name, p.barcode, p.active) for p in current_products(db)]
    mappings = [
        Mapping(m.siigo_product_code, m.supplier_nit, m.supplier_code, m.supplier_description_normalized)
        for m in db.scalars(select(ProductMapping).where(ProductMapping.is_active.is_(True)))
    ]
    return Matcher(items, mappings, thresholds(db))


def vat_rate_of(p: CatalogProduct):
    rate = vat_rate_from_charge_tax(p.charge_tax)
    return rate
