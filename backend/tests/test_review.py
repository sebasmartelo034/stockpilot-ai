from decimal import Decimal

from app.services.invoice_service.dian_xml import parse_dian_invoice
from app.services.invoice_service.review import (
    invoice_status,
    is_medication,
    match_to_line_state,
    new_product_row,
    price_change_question,
    questions_for_issues,
    questions_for_line,
    regulatory_questions,
    suggest_next_code,
)
from app.services.invoice_service.validation import validate
from app.services.product_matching.engine import CatalogItem, LineInput, Matcher
from app.services.siigo_service.files.exporters import build_product_files
from app.services.siigo_service.files.template import DEFAULT_LISTS
from tests.dian_fixtures import INVOICE
from tests.test_matching import CATALOG


def matcher():
    return Matcher([CatalogItem(c.code, c.name, c.barcode, c.active) for c in CATALOG])


def test_end_to_end_xml_invoice_against_catalog():
    inv = parse_dian_invoice(INVOICE.encode())
    assert validate(inv).ok
    m = matcher()
    states = []
    questions = []
    for ln in inv.lines:
        r = m.match(LineInput(ln.description, "900123456", ln.supplier_code, ln.barcode))
        states.append(match_to_line_state(r))
        questions += questions_for_line(ln.line_no, ln.description, r)
    assert states[0]["match_status"] == "confirmed" and states[0]["siigo_code"] == "PD102170"  # por código de barras
    assert states[1]["match_status"] == "proposed" and states[1]["siigo_code"] == "PD102190"
    assert questions == []  # nada dudoso
    assert invoice_status([], [s["match_status"] for s in states]) == "ready"


def test_unknown_product_question_mentions_difference():
    r = matcher().match(LineInput("GUANTES DE NITRILO AZUL TALLA M CAJA X 200"))
    st = match_to_line_state(r)
    assert st["match_status"] == "unknown" and st["siigo_code"] is None
    (q,) = questions_for_line(4, "GUANTES DE NITRILO AZUL TALLA M CAJA X 200", r)
    assert q.kind == "unknown_product" and q.blocking
    assert "empaque" in q.question and "100" in q.question
    actions = [o["action"] for o in q.options]
    assert "create_new" in actions and "exclude" in actions


def test_totally_unknown_product_wording():
    r = matcher().match(LineInput("Bastón aluminio 4 apoyos regulable"))
    (q,) = questions_for_line(1, "Bastón aluminio 4 apoyos regulable", r)
    assert "No encuentro una coincidencia suficientemente confiable" in q.question


def test_math_and_missing_questions():
    inv = parse_dian_invoice(INVOICE.encode())
    inv.total = Decimal("1")
    inv.invoice_number = None
    qs = questions_for_issues(validate(inv).issues)
    kinds = {(q.kind, q.field) for q in qs}
    assert ("missing_data", "invoice_number") in kinds and ("math_mismatch", "total") in kinds
    assert all(q.blocking for q in qs)


def test_status_rules():
    assert invoice_status([{"blocking": True, "status": "open"}], ["confirmed"]) == "needs_review"
    assert invoice_status([{"blocking": True, "status": "postponed"}], ["confirmed"]) == "needs_review"
    assert invoice_status([{"blocking": False, "status": "open"}], ["confirmed"]) == "ready"
    assert invoice_status([], ["confirmed", "unknown"]) == "needs_review"
    assert invoice_status([], ["excluded"]) == "needs_review"
    assert invoice_status([], ["confirmed", "excluded", "create_new"]) == "ready"


def test_medication_regulatory_question_is_not_invented():
    assert is_medication("ACETAMINOFEN 500 MG X 100 TABLETAS")
    assert not is_medication("GUANTES DE NITRILO TALLA M")
    (q,) = regulatory_questions(2, "ACETAMINOFEN 500 MG X 100 TABLETAS", {})
    assert not q.blocking and "lote" in q.question
    assert regulatory_questions(2, "ACETAMINOFEN 500 MG X 100 TABLETAS", {"lot": "L1", "expiry_date": "2027-01-01"}) == []


def test_price_question():
    q = price_change_question(1, "GUANTES", Decimal("18.00"))
    assert "aumentó un 18.00 %" in q.question and not q.blocking


def test_next_code_and_new_product_row_is_importable():
    code = suggest_next_code("PD", ["PD102162", "PD004", "pd102155", "007", "PD"])
    assert code == "PD102163"
    assert suggest_next_code("PD", ["007"]) == "PD1"
    row = new_product_row(
        code=code, name="Bastón  aluminio 4 apoyos regulable", barcode=None, vat_rate=Decimal(19),
        lists=DEFAULT_LISTS, defaults={"category": "1 Productos", "inventory_control": "SI"}, price_1=Decimal("95000"),
    )
    assert row["charge_tax"] == "1-IVA 19%" and row["name"] == "BASTÓN ALUMINIO 4 APOYOS REGULABLE"
    files = build_product_files([row], DEFAULT_LISTS, "nuevos")  # pasa las validaciones de Siigo
    assert files[0].rows == 1
