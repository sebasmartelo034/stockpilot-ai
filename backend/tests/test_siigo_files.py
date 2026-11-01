import io
from decimal import Decimal

import pytest
from openpyxl import Workbook, load_workbook

from app.services.siigo_service.files.catalog import CatalogFormatError, parse_catalog
from app.services.siigo_service.files.exporters import (
    ExportValidationError,
    GuideLine,
    build_association_guide,
    build_product_files,
)
from app.services.siigo_service.files.template import COLUMNS, HEADERS, KEYS, vat_rate_from_charge_tax
from tests.siigo_fixtures import ROWS, build_catalog_xlsx


def test_template_has_32_columns_a_to_af():
    assert len(COLUMNS) == 32
    assert HEADERS[2] == "Código del Producto (obligatorio)"
    assert HEADERS[-1] == "Activo / Inactivo"


def test_parse_catalog_reads_all_rows_as_text():
    res = parse_catalog(build_catalog_xlsx())
    assert len(res.rows) == len(ROWS)
    by_code = {r.code: r for r in res.rows}
    assert by_code["007"].name.startswith("CUCHILLA")  # ceros a la izquierda conservados
    assert by_code["007"].prices["price_1"] == Decimal("1000")
    assert by_code["7702208100508"].prices["price_2"] == Decimal("3700")
    assert by_code["RegistroManual"].is_active is False
    assert by_code["PD102170"].barcode == "7701234567891"
    assert res.lists[6][0] == "1-IVA 19%"
    assert res.warnings == []


def test_numeric_codes_produce_warning():
    res = parse_catalog(build_catalog_xlsx(code_as_number=True))
    assert any("guardado como número" in w for w in res.warnings)


def test_rejects_non_siigo_files():
    with pytest.raises(CatalogFormatError):
        parse_catalog(b"no es un excel")
    wb = Workbook()
    wb.active.title = "Hoja1"
    buf = io.BytesIO()
    wb.save(buf)
    with pytest.raises(CatalogFormatError):
        parse_catalog(buf.getvalue())


def test_missing_required_column_is_rejected():
    wb = Workbook()
    ws = wb.active
    ws.title = "Datos"
    ws.append(["Tipo de Producto (obligatorio)", "Nombre del Producto / Servicio (obligatorio)"])
    buf = io.BytesIO()
    wb.save(buf)
    with pytest.raises(CatalogFormatError, match="Categoría"):
        parse_catalog(buf.getvalue())


def test_price_update_roundtrip_only_changes_price():
    cat = parse_catalog(build_catalog_xlsx())
    row = next(r for r in cat.rows if r.code == "PD102170")
    updated = dict(row.values)
    updated["price_1"] = "34500"
    files = build_product_files([updated], cat.lists, "precios")
    assert len(files) == 1
    again = parse_catalog(files[0].content)
    out = again.rows[0]
    assert out.prices["price_1"] == Decimal("34500")
    for k in KEYS:
        if k != "price_1":
            assert out.values[k] == row.values[k], k
    # El código se escribe como texto y la hoja Listas va oculta.
    wb = load_workbook(io.BytesIO(files[0].content))
    assert wb["Datos"]["C2"].data_type == "s"
    assert wb["Listas"].sheet_state == "hidden"


def test_leading_zero_code_survives_export():
    cat = parse_catalog(build_catalog_xlsx())
    row = next(r for r in cat.rows if r.code == "007")
    files = build_product_files([dict(row.values)], cat.lists, "x")
    assert parse_catalog(files[0].content).rows[0].code == "007"


def test_export_splits_in_500_row_files():
    cat = parse_catalog(build_catalog_xlsx())
    base = dict(cat.rows[3].values)
    rows = [{**base, "code": f"PD9{i:05d}", "name": f"Producto {i}"} for i in range(1001)]
    files = build_product_files(rows, cat.lists, "nuevos")
    assert [f.rows for f in files] == [500, 500, 1]
    assert files[0].filename == "nuevos-parte1de3.xlsx"


def test_export_validates_like_siigo():
    cat = parse_catalog(build_catalog_xlsx())
    base = dict(cat.rows[3].values)
    with pytest.raises(ExportValidationError, match="espacios"):
        build_product_files([{**base, "code": "PD 1"}], cat.lists, "x")
    with pytest.raises(ExportValidationError, match="no es un valor permitido"):
        build_product_files([{**base, "charge_tax": "IVA 19"}], cat.lists, "x")
    with pytest.raises(ExportValidationError, match="repetidos"):
        build_product_files([base, base], cat.lists, "x")
    with pytest.raises(ExportValidationError, match="Falta"):
        build_product_files([{**base, "name": ""}], cat.lists, "x")


def test_association_guide():
    content = build_association_guide(
        supplier_name="Distribuidora Médica SAS",
        supplier_nit="900123456",
        invoice_number="FE-123",
        issue_date="2026-10-30",
        total=Decimal("119000"),
        source_kind="xml",
        lines=[GuideLine(1, "Guantes nitrilo M x100", Decimal(2), Decimal(50000), None, Decimal(19), Decimal(119000), "PD102170", "GUANTES DE NITRILO AZUL TALLA M CAJA X 100")],
        new_products_file=None,
    )
    ws = load_workbook(io.BytesIO(content)).active
    values = [[c.value for c in row] for row in ws.iter_rows()]
    assert any(r[0] == 1 and r[7] == "PD102170" for r in values)
    assert any("Importa una Compra" in str(r[1]) for r in values)


def test_vat_rate_from_charge_tax():
    assert vat_rate_from_charge_tax("1-IVA 19%") == 19.0
    assert vat_rate_from_charge_tax("22-IVA 0%") == 0.0
    assert vat_rate_from_charge_tax("16-Impoconsumo 8%") is None
    assert vat_rate_from_charge_tax("") is None
