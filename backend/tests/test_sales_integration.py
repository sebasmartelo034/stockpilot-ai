"""Ventas inteligentes de punta a punta contra PostgreSQL real (requiere TEST_DATABASE_URL).

    docker compose exec backend pytest tests/test_sales_integration.py -v
"""
import importlib.util
import io
import os
import pathlib
import uuid
from decimal import Decimal

import pytest

DB_URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DB_URL, reason="TEST_DATABASE_URL no definida")


def _migration(name):
    path = pathlib.Path(__file__).resolve().parents[1] / "migrations" / "versions" / name
    spec = importlib.util.spec_from_file_location(name.replace(".py", ""), path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def db():
    from sqlalchemy import create_engine, text
    from sqlalchemy.orm import sessionmaker

    import app.models  # noqa: F401

    m1, m2 = _migration("0001_initial.py"), _migration("0002_sales.py")
    engine = create_engine(DB_URL)
    with engine.begin() as c:
        c.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public;"))
        for sql in (m1.UPGRADE_SQL, m2.UPGRADE_SQL):
            for stmt in m1.split_sql(sql):
                c.exec_driver_sql(stmt)
    session = sessionmaker(bind=engine, autoflush=True, expire_on_commit=False)()
    yield session
    session.close()
    engine.dispose()


@pytest.fixture(scope="module")
def users(db):
    from app.models import User

    admin = User(email="admin@test.local", full_name="Admin", password_hash="x", role="admin", is_active=True)
    seller = User(email="caja@test.local", full_name="Caja", password_hash="x", role="operator", is_active=True)
    db.add_all([admin, seller])
    db.commit()
    from app.services import catalog_service
    from tests.siigo_fixtures import build_catalog_xlsx

    catalog_service.import_catalog(db, build_catalog_xlsx(), "catalogo.xlsx", admin.id)
    return admin, seller


def key():
    return uuid.uuid4().hex


def codes(found):
    return [i.code for i in found]


def test_text_sale_full_flow(db, users):
    from app.models import ProductMapping, Sale
    from app.services.sales_service import engine
    from app.services.sales_service.draft import parse_text

    admin, seller = users
    text = (
        "cliente CC 1067939941 Mary Cruz\n"
        "2 guantes nitrilo azul talla m caja x 100\n"
        "1 glucometro accu chek guide a 110.000\n"
        "gasa esteril 10x10\n"
        "pago efectivo 100.000, nequi"
    )
    k = key()
    sale, created = engine.create_sale(db, source="texto", draft=parse_text(text), idempotency_key=k, user=seller, raw_text=text)
    db.commit()
    assert created
    found = engine.recompute(db, sale)
    c = codes(found)
    assert sale.status == "pendiente_informacion"
    assert "customer_not_found" in c  # el cliente no existe todavía
    assert "quantity_missing" in c  # la gasa no tiene cantidad
    assert "price_differs" in c  # 110.000 escrito vs 120.000 del catálogo
    assert "payment_amount_missing" in c  # dos medios y uno sin monto
    gloves = sale.lines[0]
    assert gloves.siigo_code == "PD102170"  # talla M x 100, nunca la S ni la x 50
    assert gloves.vat_rate == Decimal(19) and gloves.unit_price == Decimal("38080.00")  # 32.000 + IVA

    # Idempotencia: la misma solicitud no crea otra venta.
    again, created2 = engine.create_sale(db, source="texto", draft=parse_text(text), idempotency_key=k, user=seller, raw_text=text)
    assert not created2 and again.id == sale.id

    # Resolver: crear cliente, cantidad, precio, pagos.
    engine.set_customer(db, sale, new={"id_type": "CC", "id_number": "1.067.939.941", "name": "Mary Cruz Estrada", "phone": "3001234567"}, user=seller)
    gauze = sale.lines[2]
    if gauze.match_status != "confirmed":
        engine.update_line(db, sale, gauze.id, {"code": "PD102162"}, seller)
    engine.update_line(db, sale, gauze.id, {"quantity": Decimal(3)}, seller)
    gluco = sale.lines[1]
    if gluco.match_status == "proposed":
        engine.update_line(db, sale, gluco.id, {"confirm": True}, seller)
    engine.update_line(db, sale, gluco.id, {"use_mentioned_price": True}, seller)
    for ln in sale.lines:
        if ln.match_status == "proposed":
            engine.update_line(db, sale, ln.id, {"confirm": True}, seller)
    found = engine.recompute(db, sale)
    # 2 × 38.080 + 110.000 + 3 × 900 = 188.860
    assert sale.total == Decimal("188860.00")
    assert sale.vat_total == Decimal("12160.00")
    engine.set_payments(db, sale, [{"method": "Efectivo", "amount": "100000"}, {"method": "Nequi", "amount": "88.860"}])
    found = engine.recompute(db, sale)
    assert not [i for i in found if i.blocking], codes(found)
    assert sale.status == "pendiente_aprobacion"
    assert engine.requires_admin(found)  # precio cambiado frente al catálogo

    # Un vendedor no puede aprobar un precio cambiado; un administrador sí.
    with pytest.raises(engine.SaleError) as e:
        engine.approve(db, sale, seller)
    assert e.value.status == 403
    engine.approve(db, sale, admin)
    db.commit()
    assert sale.status == "aprobada" and sale.customer_snapshot["id_number"] == "1067939941"

    # Ya no se edita.
    with pytest.raises(engine.SaleError):
        engine.update_line(db, sale, gauze.id, {"quantity": Decimal(1)}, seller)

    # Memoria de nombres: lo confirmado a mano se recuerda para la próxima venta.
    assert db.query(ProductMapping).filter(ProductMapping.supplier_nit == engine.SALES_NIT).count() >= 1

    # Registro con el número del POS.
    with pytest.raises(engine.SaleError):
        engine.register(db, sale, "117", seller)  # sin prefijo FV-4-
    engine.register(db, sale, " fv-4-118 ", seller)
    db.commit()
    assert sale.status == "registrada" and sale.pos_document_number == "FV-4-118"
    engine.register(db, sale, "FV-4-118", seller)  # repetir no falla
    with pytest.raises(engine.SaleError):
        engine.cancel(sale, "error")

    # El mismo número no se puede usar en otra venta.
    other, _ = engine.create_sale(db, source="texto", draft=parse_text("consumidor final\n1 gasa esteril 10x10\npago efectivo"), idempotency_key=key(), user=seller)
    for ln in other.lines:
        if ln.match_status == "proposed":
            engine.update_line(db, other, ln.id, {"confirm": True}, seller)
    engine.recompute(db, other)
    engine.approve(db, other, seller)
    with pytest.raises(engine.SaleError) as e:
        engine.register(db, other, "FV-4-118", seller)
    assert e.value.status == 409
    db.rollback()
    assert db.get(Sale, sale.id).status == "registrada"


def test_form_sale_final_consumer_and_change(db, users):
    from app.services.sales_service import engine
    from app.services.sales_service.draft import DraftLine, DraftPayment, SaleDraft

    admin, seller = users
    draft = SaleDraft(
        final_consumer=True,
        lines=[DraftLine(text="", code="PD102190", quantity=Decimal(2)), DraftLine(text="", code="7702208100508", quantity=Decimal(1), discount_pct=Decimal(5))],
        payments=[DraftPayment(method="Efectivo", amount=Decimal(30000))],
    )
    sale, _ = engine.create_sale(db, source="formulario", draft=draft, idempotency_key=key(), user=seller)
    found = engine.recompute(db, sale)
    # 2 × 9.000 (sin impuesto) + 4.000 × 1,19 = 4.760 − 5 % = 4.522
    assert sale.total == Decimal("22522.00")
    assert sale.change_due == Decimal("7478.00")
    assert not [i for i in found if i.blocking], codes(found)
    assert not engine.requires_admin(found)
    engine.approve(db, sale, seller)
    db.commit()
    assert sale.customer_snapshot["is_final_consumer"]


def test_discount_over_limit_needs_admin_and_ambiguity(db, users):
    from app.services.sales_service import engine
    from app.services.sales_service.draft import parse_text

    admin, seller = users
    sale, _ = engine.create_sale(db, source="texto", draft=parse_text("consumidor final\n1 silla de ruedas con 20% de descuento\n1 acetaminofen\npago tarjeta"), idempotency_key=key(), user=seller)
    found = engine.recompute(db, sale)
    c = codes(found)
    chair, aceta = sale.lines
    assert chair.siigo_code is None and chair.match_candidates  # 18 o 20 pulgadas: se pregunta
    assert aceta.siigo_code is None  # 500 o 325 mg: se pregunta
    assert "product_ambiguous" in c
    assert "payment_method_unknown" in c  # "tarjeta": ¿débito o crédito?
    assert "discount_over_limit" in c
    engine.update_line(db, sale, chair.id, {"code": "PD102201"}, seller)
    engine.update_line(db, sale, aceta.id, {"code": "PD102190"}, seller)
    engine.set_payments(db, sale, [{"method": "Tarjeta débito", "amount": None}])
    found = engine.recompute(db, sale)
    assert sale.total == Decimal("393000.00")  # 480.000 − 20 % + 9.000
    assert sale.payments[0]["amount"] == "393000.00"  # único medio: paga el total
    with pytest.raises(engine.SaleError) as e:
        engine.approve(db, sale, seller)
    assert e.value.status == 403
    engine.approve(db, sale, admin)
    engine.reopen(sale)
    assert sale.status == "pendiente_aprobacion"
    engine.cancel(sale, "El cliente desistió")
    db.commit()
    assert sale.status == "cancelada"


def test_customers_import_and_no_duplicates(db, users):
    from openpyxl import Workbook

    from app.models import Customer
    from app.services.sales_service import customers as cust

    admin, _ = users
    wb = Workbook()
    ws = wb.active
    ws.append(["Listado de terceros"])
    ws.append([])
    ws.append(["Tipo de identificación", "Identificación", "Dígito de verificación", "Nombre tercero", "Teléfono", "Correo electrónico", "Ciudad"])
    ws.append(["Cédula de ciudadanía", 1067939941, None, "MARY CRUZ ESTRADA CARDENAS", "3000000000", None, "Montería"])
    ws.append(["NIT", "900474965", "1", "MLS SAS GRUPO EMPRESARIAL", None, "compras@mls.test", "Montería"])
    ws.append(["Cédula de ciudadanía", "abc!", None, "Mal", None, None, None])
    ws.append(["", "222222222222", None, "Consumidor Final", None, None, None])
    buf = io.BytesIO()
    wb.save(buf)
    res = cust.import_customers(db, buf.getvalue(), admin.id)
    db.commit()
    assert res.created == 1  # Mary ya existía (creada en la prueba anterior); MLS es nuevo
    assert res.updated == 0 or res.updated == 1
    assert res.skipped == 1
    mls = db.query(Customer).filter(Customer.id_number == "900474965").one()
    assert mls.id_type == "NIT" and mls.check_digit == "1" and mls.source == "siigo"
    assert db.query(Customer).filter(Customer.id_number == "1067939941").count() == 1
    with pytest.raises(cust.CustomerError):
        cust.create(db, {"id_type": "CC", "id_number": "1067939941", "name": "Otra"}, admin.id)
    assert [c.name for c in cust.search(db, "mls")] == ["MLS SAS GRUPO EMPRESARIAL"]
    assert cust.search(db, None)[0].is_final_consumer
