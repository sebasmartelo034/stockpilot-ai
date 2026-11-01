"""Prueba de punta a punta contra PostgreSQL real.

Se ejecuta solo si existe TEST_DATABASE_URL (docker compose la define para el contenedor del backend):
    docker compose exec backend pytest tests/test_pipeline_integration.py -v

Recorre: catálogo → carga de XML DIAN → procesamiento → preguntas → producto nuevo → aprobación
(archivos para Siigo) → registro → historial de costos → segunda factura con costo distinto → cambio de
precio → exportación de precios. Usa una base de datos de pruebas que se vacía al empezar.
"""
import io
import os
import re
import uuid
from decimal import Decimal

import pytest

DB_URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DB_URL, reason="TEST_DATABASE_URL no definida")


@pytest.fixture(scope="module")
def db():
    from sqlalchemy import create_engine, text
    from sqlalchemy.orm import sessionmaker

    import importlib.util
    import pathlib

    import app.models  # noqa: F401

    path = pathlib.Path(__file__).resolve().parents[1] / "migrations" / "versions" / "0001_initial.py"
    spec = importlib.util.spec_from_file_location("mig0001", path)
    mig = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mig)

    engine = create_engine(DB_URL)
    with engine.begin() as c:
        c.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public;"))
        for stmt in mig.split_sql(mig.UPGRADE_SQL):
            c.exec_driver_sql(stmt)
    session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)()
    yield session
    session.close()
    engine.dispose()


@pytest.fixture(scope="module")
def user(db):
    from app.models import User

    u = User(email="admin@test.local", full_name="Admin", password_hash="x", role="admin", is_active=True)
    db.add(u)
    db.commit()
    return u


@pytest.fixture(scope="module")
def storage(tmp_path_factory):
    from app.core.storage import LocalStorage

    return LocalStorage(str(tmp_path_factory.mktemp("files")))


def no_ai():
    raise AssertionError("Un XML no debe usar IA")


def test_full_flow(db, user, storage):
    from openpyxl import load_workbook
    from sqlalchemy import select

    from app.models import AuditLog, ClarificationQuestion, CostRecord, PriceChange, PricingRule, ProductMapping, SiigoExport
    from app.services import catalog_service
    from app.services.invoice_service import pipeline
    from app.services.siigo_service.files.catalog import parse_catalog
    from tests.dian_fixtures import ATTACHED, INVOICE
    from tests.siigo_fixtures import build_catalog_xlsx

    # 1. Catálogo
    imp, parsed = catalog_service.import_catalog(db, build_catalog_xlsx(), "catalogo.xlsx", user.id)
    assert imp.product_count == len(parsed.rows)

    # Regla de precios: margen 30 %, redondeo 100, alerta >10 %
    db.add(PricingRule(scope="global", target_gross_margin=Decimal("0.30"), rounding_step=Decimal(100), max_cost_variation=Decimal("0.10"), is_active=True))
    db.commit()

    # 2. Carga (no procesa sola)
    inv = pipeline.register_upload(db, storage, ATTACHED.encode(), "factura.xml", user.id)
    assert inv.status == "uploaded" and inv.lines == []
    with pytest.raises(pipeline.DuplicateDocument):
        pipeline.register_upload(db, storage, ATTACHED.encode(), "otra-vez.xml", user.id)

    # 3. Procesamiento
    pipeline.process(db, storage, inv, user.id, no_ai)
    assert inv.supplier_nit == "900123456" and len(inv.lines) == 2
    l1, l2 = inv.lines
    assert l1.match_status == "confirmed" and l1.siigo_code == "PD102170"  # código de barras
    assert l2.siigo_code == "PD102190"
    assert l1.unit_cost == Decimal("30000.00")  # (3×32.000 − 6.000)/3, sin IVA
    qs = list(db.scalars(select(ClarificationQuestion).where(ClarificationQuestion.invoice_id == inv.id)))
    # El medicamento sin lote genera una pregunta NO bloqueante
    assert any(q.kind == "regulatory" and not q.blocking for q in qs)
    assert inv.status == "ready"

    # 4. Corrección manual con trazabilidad y recálculo
    pipeline.edit_line(db, inv, l2, {"lot": "L2026-09", "expiry_date": "2028-01-31"}, user.id)
    assert inv.lines[1].attributes["lot"] == "L2026-09"

    # 5. Aprobación -> guía de registro
    summary = pipeline.approval_summary(db, inv)
    assert summary["lines_to_register"] == 2
    exports = pipeline.approve(db, storage, inv, user.id)
    assert inv.status == "approved" and [e.kind for e in exports] == ["association_guide"]
    guide = load_workbook(io.BytesIO(storage.get(exports[0].storage_key))).active
    codes = [row[7] for row in guide.iter_rows(values_only=True) if isinstance(row[0], int)]
    assert codes == ["PD102170", "PD102190"]
    assert db.scalar(select(ProductMapping).where(ProductMapping.supplier_code == "ACE500")).siigo_product_code == "PD102190"

    # 6. Registro en Siigo (manual por el usuario) -> historial de costos
    with pytest.raises(pipeline.PipelineError):
        pipeline.mark_registered(db, inv, "  ", user.id)
    pipeline.mark_registered(db, inv, "FC-1-73", user.id)
    assert inv.status == "registered"
    assert len(list(db.scalars(select(CostRecord).where(CostRecord.invoice_id == inv.id)))) == 2

    # 7. Segunda factura del mismo proveedor: guantes más caros + un producto desconocido
    second = (
        INVOICE.replace("FEDM4521", "FEDM4600")
        .replace("<cbc:PriceAmount currencyID=\"COP\">32000.00", "<cbc:PriceAmount currencyID=\"COP\">36000.00")
        .replace("<cbc:LineExtensionAmount currencyID=\"COP\">90000.00</cbc:LineExtensionAmount>\n  <cac:AllowanceCharge>", "<cbc:LineExtensionAmount currencyID=\"COP\">102000.00</cbc:LineExtensionAmount>\n  <cac:AllowanceCharge>")
        .replace("ACETAMINOFEN 500MG CAJA X 100 TAB", "BASTON ALUMINIO 4 APOYOS REGULABLE")
        .replace("<cbc:ID>ACE500</cbc:ID>", "<cbc:ID>BA4</cbc:ID>")
    )
    inv2 = pipeline.register_upload(db, storage, second.encode(), "f2.xml", user.id)
    pipeline.process(db, storage, inv2, user.id, no_ai)
    g, b = inv2.lines
    assert g.previous_cost == Decimal("30000.00") and g.unit_cost == Decimal("34000.00")
    assert b.match_status == "unknown"
    assert inv2.status == "needs_review"
    open_qs = list(db.scalars(select(ClarificationQuestion).where(ClarificationQuestion.invoice_id == inv2.id, ClarificationQuestion.status == "open")))
    kinds = {q.kind for q in open_qs}
    assert "unknown_product" in kinds and "price_change" in kinds  # +13,33 % > 10 %
    with pytest.raises(pipeline.PipelineError):
        pipeline.approve(db, storage, inv2, user.id)  # dudas pendientes

    # 8. El usuario decide: producto nuevo (código sugerido) y conservar? no -> calcular nuevo precio
    unknown_q = next(q for q in open_qs if q.kind == "unknown_product")
    pipeline.answer_question(db, inv2, unknown_q, "create_new", user.id)
    b = inv2.lines[1]
    assert b.match_status == "create_new" and re.fullmatch(r"PD\d+", b.siigo_code)
    assert b.siigo_code == "PD102202"  # siguiente al mayor PD del catálogo
    price_q = next(q for q in open_qs if q.kind == "price_change")
    pipeline.answer_question(db, inv2, price_q, "new_price", user.id)
    # Cambié el precio sin ajustar el IVA del XML: StockPilot lo detecta y el usuario confirma.
    math_qs = list(db.scalars(select(ClarificationQuestion).where(ClarificationQuestion.invoice_id == inv2.id, ClarificationQuestion.kind == "math_mismatch", ClarificationQuestion.status == "open")))
    assert math_qs, "debió detectar el IVA inconsistente"
    for q in math_qs:
        pipeline.answer_question(db, inv2, q, "accept", user.id)
    assert inv2.status == "ready"

    exports2 = pipeline.approve(db, storage, inv2, user.id)
    kinds2 = sorted(e.kind for e in exports2)
    assert kinds2 == ["association_guide", "new_products"]
    new_file = next(e for e in exports2 if e.kind == "new_products")
    new_rows = parse_catalog(storage.get(new_file.storage_key)).rows
    assert new_rows[0].code == "PD102202" and new_rows[0].name.startswith("BASTON")

    pipeline.mark_registered(db, inv2, "FC-1-74", user.id)
    change = db.scalar(select(PriceChange).where(PriceChange.siigo_code == "PD102170"))
    assert change.status == "suggested"
    assert change.suggested_price == Decimal("48600.00")  # 34.000 / 0,70 = 48.571,43 -> 48.600
    assert change.current_price == Decimal("32000.00")

    # 9. El mismo comprobante de Siigo no se puede reutilizar
    inv3 = pipeline.register_upload(db, storage, INVOICE.replace("FEDM4521", "FEDM4700").encode(), "f3.xml", user.id)
    pipeline.process(db, storage, inv3, user.id, no_ai)
    for q in db.scalars(select(ClarificationQuestion).where(ClarificationQuestion.invoice_id == inv3.id, ClarificationQuestion.status == "open", ClarificationQuestion.blocking.is_(True))):
        pipeline.answer_question(db, inv3, q, "accept", user.id)
    pipeline.approve(db, storage, inv3, user.id)
    with pytest.raises(pipeline.PipelineError, match="FC-1-73"):
        pipeline.mark_registered(db, inv3, "FC-1-73", user.id)

    # 10. Duplicado por NIT + número (archivo distinto, misma factura)
    dup = pipeline.register_upload(db, storage, INVOICE.encode(), "misma-factura.xml", user.id)
    pipeline.process(db, storage, dup, user.id, no_ai)
    assert dup.status == "rejected" and "Duplicada" in dup.rejected_reason

    # 11. Auditoría inmutable
    assert db.scalar(select(AuditLog).where(AuditLog.action == "invoice.approved")) is not None
    from sqlalchemy import text
    from sqlalchemy.exc import DBAPIError

    with pytest.raises(DBAPIError, match="solo inserción"):
        db.execute(text("UPDATE audit_logs SET action = 'x'"))
    db.rollback()
    assert uuid.UUID(str(inv.id))
    assert db.scalar(select(SiigoExport).where(SiigoExport.kind == "new_products")) is not None
