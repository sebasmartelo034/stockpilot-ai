import io
import zipfile
from datetime import date
from decimal import Decimal

import pytest

from app.services.invoice_service.dian_xml import DianXmlError, parse_dian_invoice, read_zip
from app.services.invoice_service.extracted import ExtractedInvoice, ExtractedLine
from app.services.invoice_service.validation import validate
from tests.dian_fixtures import ATTACHED, INVOICE


def test_parse_attached_document():
    inv = parse_dian_invoice(ATTACHED.encode())
    assert inv.supplier_name == "DISTRIBUIDORA MEDICA DEL CARIBE SAS"
    assert inv.supplier_nit == "900123456" and inv.supplier_dv == "7"
    assert inv.invoice_number == "FEDM4521" and inv.invoice_prefix == "FEDM"
    assert inv.issue_date == date(2026, 10, 28) and inv.due_date == date(2026, 11, 27)
    assert inv.payment_form == "Crédito" and inv.currency == "COP"
    assert inv.total == Decimal("125100.00") and inv.vat_total == Decimal("17100.00")
    assert inv.withholdings_total == Decimal("2250.00")
    l1, l2 = inv.lines
    assert l1.barcode == "7701234567891" and l1.supplier_code == "GN-M100" and l1.brand == "SKINGUARD"
    assert l1.quantity == 3 and l1.unit_price == Decimal("32000.00") and l1.discount == Decimal("6000.00")
    assert l1.vat_rate == Decimal("19.00") and l1.total == Decimal("107100.00")
    assert l2.vat_rate is None and l2.barcode is None


def test_parse_plain_invoice_and_validate_ok():
    inv = parse_dian_invoice(INVOICE.encode())
    assert validate(inv).ok, validate(inv).to_json()


def test_zip_with_xml_and_pdf():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("ad0900123456.pdf", b"%PDF-1.4 fake")
        z.writestr("ad0900123456.xml", ATTACHED)
    xml, names = read_zip(buf.getvalue())
    assert parse_dian_invoice(xml).invoice_number == "FEDM4521"
    assert len(names) == 2


def test_xxe_is_rejected():
    evil = b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY e SYSTEM "file:///etc/passwd">]><Invoice>&e;</Invoice>'
    with pytest.raises(DianXmlError):
        parse_dian_invoice(evil)


def test_non_invoice_rejected():
    with pytest.raises(DianXmlError):
        parse_dian_invoice(b"<root/>")
    with pytest.raises(DianXmlError):
        parse_dian_invoice(b"<<<no xml")


def test_validation_detects_line_error():
    inv = parse_dian_invoice(INVOICE.encode())
    inv.lines[1].unit_price = Decimal("9500")
    rep = validate(inv)
    assert not rep.ok
    issue = next(i for i in rep.issues if i.code == "math_line")
    assert issue.line_no == 2 and "19,000.00" in issue.message and "18,000.00" in issue.message


def test_validation_detects_total_difference():
    inv = parse_dian_invoice(INVOICE.encode())
    inv.total = Decimal("130000")
    rep = validate(inv)
    assert any(i.code == "math_total" for i in rep.issues)


def test_validation_reports_missing_without_inventing():
    inv = ExtractedInvoice(source="ai", lines=[ExtractedLine(1, "Gasa", quantity=None, unit_price=Decimal(100))])
    rep = validate(inv)
    codes = [i.field for i in rep.issues]
    assert "supplier_nit" in codes and "invoice_number" in codes and "quantity" in codes
