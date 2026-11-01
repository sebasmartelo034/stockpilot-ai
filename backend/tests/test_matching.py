import pytest

from app.services.product_matching.engine import CatalogItem, LineInput, Mapping, Matcher
from app.services.product_matching.normalize import compare_attributes, extract_attributes, normalized_key

CATALOG = [
    CatalogItem("PD102170", "GUANTES DE NITRILO AZUL TALLA M CAJA X 100", "7701234567891"),
    CatalogItem("PD102171", "GUANTES DE NITRILO AZUL TALLA S CAJA X 100"),
    CatalogItem("PD102172", "GUANTES DE NITRILO AZUL TALLA M CAJA X 50"),
    CatalogItem("PD102180", "TIRAS REACTIVAS ACCU-CHEK GUIDE X 50"),
    CatalogItem("PD102181", "GLUCOMETRO ACCU-CHEK GUIDE"),
    CatalogItem("PD102190", "ACETAMINOFEN 500 MG X 100 TABLETAS"),
    CatalogItem("PD102191", "ACETAMINOFEN 325 MG X 100 TABLETAS"),
    CatalogItem("PD102200", "SILLA DE RUEDAS ESTANDAR 18 PULGADAS"),
    CatalogItem("PD102201", "SILLA DE RUEDAS ESTANDAR 20 PULGADAS"),
    CatalogItem("PD102159", "TENSIOMETRO DE BRAZO AS-35H CON LATAVOZ"),
    CatalogItem("PD102158", "TENSIOMETRO DE BRAZO AS-35W SIN ALTAVOZ"),
    CatalogItem("PD102162", "GASA ESTERIL NO TEJIDA 10X10 LAB VITALMEDIC"),
    CatalogItem("7702208100508", "Algodón zig zag higietex 50grs"),
    CatalogItem("PD999", "PRODUCTO INACTIVO", active=False),
]


@pytest.fixture(scope="module")
def matcher():
    return Matcher([CatalogItem(c.code, c.name, c.barcode, c.active) for c in CATALOG])


def test_attributes():
    a = extract_attributes("Guantes nitrilo talla M caja x100 und")
    assert a.sizes == {"m"} and a.pack == {100}
    b = extract_attributes("ACETAMINOFEN 500 MG X 100 TABLETAS")
    assert "500mg" in b.concentrations and 100 in b.pack
    c = extract_attributes("GASA ESTERIL 7,5 x 15 cm")
    assert "7.5x15cm" in c.dimensions
    d = extract_attributes('Silla de ruedas 18"')
    assert d.inches == {"18"}
    e = extract_attributes("TENSIOMETRO AS-35H")
    assert "as35h" in e.models


def test_barcode_is_exact(matcher):
    r = matcher.match(LineInput("Guante nitrilo", barcode="7701234567891"))
    assert r.level == "exact" and r.best.code == "PD102170" and r.method == "barcode"


def test_code_that_is_a_barcode(matcher):
    r = matcher.match(LineInput("ALGODON ZIGZAG 50G", supplier_code="7702208100508"))
    assert r.level == "exact" and r.best.code == "7702208100508"


def test_good_name_match_is_proposed(matcher):
    r = matcher.match(LineInput("GUANTES NITRILO AZUL TALLA M CAJA X 100"))
    assert r.best.code == "PD102170"
    assert r.level in ("high", "exact")


def test_different_pack_size_is_never_auto(matcher):
    # El proveedor vende caja x 200: existe x100 y x50 en Siigo, ninguno es el mismo producto.
    r = matcher.match(LineInput("GUANTES DE NITRILO AZUL TALLA M CAJA X 200"))
    assert r.level == "low" and r.best is None
    assert any("empaque" in c for cand in r.candidates for c in cand.conflicts)


def test_different_size_is_never_auto(matcher):
    r = matcher.match(LineInput("GUANTES DE NITRILO AZUL TALLA L CAJA X 100"))
    assert r.level == "low"


def test_medication_concentration_blocks(matcher):
    r = matcher.match(LineInput("ACETAMINOFEN 650 MG X 100 TABLETAS"))
    assert r.level == "low" and r.best is None
    r2 = matcher.match(LineInput("ACETAMINOFEN 500MG CAJA X 100 TAB"))
    assert r2.best.code == "PD102190" and r2.level in ("high", "medium")


def test_related_but_different_products(matcher):
    r = matcher.match(LineInput("LANCETAS ACCU-CHEK GUIDE X 50"))
    assert r.best is None or r.best.code not in ("PD102181",) or r.level != "exact"
    assert r.level in ("low", "medium")
    r2 = matcher.match(LineInput("TIRAS ACCU-CHEK GUIDE X 50"))
    assert r2.best and r2.best.code == "PD102180"


def test_wheelchair_sizes(matcher):
    r = matcher.match(LineInput("SILLA DE RUEDAS ESTANDAR 22 PULGADAS"))
    assert r.level == "low"
    r2 = matcher.match(LineInput("SILLA RUEDAS ESTANDAR 20 PULG"))
    assert r2.best.code == "PD102201"


def test_model_reference_blocks(matcher):
    r = matcher.match(LineInput("TENSIOMETRO DE BRAZO AS-35W SIN ALTAVOZ"))
    assert r.best.code == "PD102158"
    r2 = matcher.match(LineInput("TENSIOMETRO DE BRAZO AS-40 CON ALTAVOZ"))
    assert r2.level == "low"


def test_missing_attribute_caps_at_medium(matcher):
    r = matcher.match(LineInput("ACETAMINOFEN X 100 TABLETAS"))  # sin concentración
    assert r.level in ("medium", "low")


def test_inactive_products_are_ignored(matcher):
    r = matcher.match(LineInput("PRODUCTO INACTIVO"))
    assert r.best is None or r.best.code != "PD999"


def test_confirmed_mapping_wins():
    m = Matcher(
        [CatalogItem("PD102170", "GUANTES DE NITRILO AZUL TALLA M CAJA X 100")],
        [Mapping("PD102170", "900123456", "GN-M100", normalized_key("Guante nitr M x100"))],
    )
    r = m.match(LineInput("cualquier texto", supplier_nit="900123456", supplier_code="GN-M100"))
    assert r.level == "exact" and r.method == "mapping"
    r2 = m.match(LineInput("Guante  nitr. M  x100", supplier_nit="900123456"))
    assert r2.method == "mapping"
    r3 = m.match(LineInput("Guante nitr M x100", supplier_nit="800000000"))  # otro proveedor
    assert r3.method != "mapping"


def test_compare_attributes_labels():
    conflicts, missing = compare_attributes(extract_attributes("talla s"), extract_attributes("talla m x 50"))
    assert conflicts and missing == ["unidades por empaque"]
