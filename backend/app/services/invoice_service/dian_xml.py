"""Lectura determinista de la factura electrónica DIAN (UBL 2.1).

Acepta:
- AttachedDocument (contenedor que envían los proveedores): la factura viene embebida como texto en
  cac:Attachment/cac:ExternalReference/cbc:Description.
- Invoice directa.
- ZIP con uno o varios XML (y normalmente el PDF): se toma el XML que contenga la factura.

Seguridad: el XML es dato no confiable. Se parsea sin entidades externas, sin red y sin DTD (XXE).
"""
from __future__ import annotations

import io
import zipfile
from datetime import date
from decimal import Decimal, InvalidOperation

from lxml import etree

from app.services.invoice_service.extracted import ExtractedInvoice, ExtractedLine

NS = {
    "cac": "urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2",
    "cbc": "urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2",
    "ext": "urn:oasis:names:specification:ubl:schema:xsd:CommonExtensionComponents-2",
    "sts": "dian:gov:co:facturaelectronica:Structures-2-1",
}
INVOICE_NS = "urn:oasis:names:specification:ubl:schema:xsd:Invoice-2"
ATTACHED_NS = "urn:oasis:names:specification:ubl:schema:xsd:AttachedDocument-2"
CREDIT_NS = "urn:oasis:names:specification:ubl:schema:xsd:CreditNote-2"

MAX_XML_BYTES = 5_000_000
MAX_ZIP_ENTRIES = 20
MAX_ZIP_UNCOMPRESSED = 20_000_000

_PARSER = etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False, huge_tree=False, remove_blank_text=True)


class DianXmlError(ValueError):
    pass


def _parse(content: bytes) -> etree._Element:
    if len(content) > MAX_XML_BYTES:
        raise DianXmlError("El XML supera el tamaño máximo permitido.")
    if b"<!DOCTYPE" in content[:2000] or b"<!ENTITY" in content[:5000]:
        raise DianXmlError("El XML contiene declaraciones DOCTYPE/ENTITY, no permitidas en una factura DIAN.")
    try:
        return etree.fromstring(content, _PARSER)
    except etree.XMLSyntaxError as exc:
        raise DianXmlError(f"El XML está mal formado: {exc.msg}") from exc


def _text(el: etree._Element, path: str) -> str | None:
    found = el.find(path, NS)
    if found is None or found.text is None:
        return None
    return found.text.strip() or None


def _dec(el: etree._Element, path: str) -> Decimal | None:
    t = _text(el, path)
    if t is None:
        return None
    try:
        return Decimal(t)
    except InvalidOperation:
        return None


def _date(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(value[:10])
    except ValueError:
        return None


def _find_invoice(root: etree._Element) -> etree._Element:
    ns = etree.QName(root).namespace
    if ns == INVOICE_NS:
        return root
    if ns == CREDIT_NS:
        raise DianXmlError("El archivo es una nota crédito, no una factura de compra.")
    if ns == ATTACHED_NS:
        for desc in root.iterfind(".//cac:Attachment/cac:ExternalReference/cbc:Description", NS):
            if desc.text and "Invoice" in desc.text:
                inner = _parse(desc.text.strip().encode("utf-8"))
                return _find_invoice(inner)
        raise DianXmlError("El AttachedDocument no contiene una factura electrónica.")
    raise DianXmlError("El XML no es una factura electrónica DIAN (UBL 2.1).")


def read_zip(content: bytes) -> tuple[bytes, list[str]]:
    """Devuelve el XML de la factura dentro del ZIP y la lista de archivos que traía."""
    try:
        zf = zipfile.ZipFile(io.BytesIO(content))
    except zipfile.BadZipFile as exc:
        raise DianXmlError("El ZIP está dañado o no es un ZIP.") from exc
    infos = zf.infolist()
    if len(infos) > MAX_ZIP_ENTRIES or sum(i.file_size for i in infos) > MAX_ZIP_UNCOMPRESSED:
        raise DianXmlError("El ZIP es demasiado grande o tiene demasiados archivos.")
    names = [i.filename for i in infos]
    for info in infos:
        if info.filename.lower().endswith(".xml") and not info.is_dir():
            data = zf.read(info)
            try:
                _find_invoice(_parse(data))
                return data, names
            except DianXmlError:
                continue
    raise DianXmlError("El ZIP no contiene el XML de una factura electrónica.")


def parse_dian_invoice(content: bytes) -> ExtractedInvoice:
    inv = _find_invoice(_parse(content))
    out = ExtractedInvoice(source="xml")

    party = inv.find("cac:AccountingSupplierParty/cac:Party", NS)
    if party is not None:
        out.supplier_name = _text(party, "cac:PartyTaxScheme/cbc:RegistrationName") or _text(
            party, "cac:PartyLegalEntity/cbc:RegistrationName"
        ) or _text(party, "cac:PartyName/cbc:Name")
        company = party.find("cac:PartyTaxScheme/cbc:CompanyID", NS)
        if company is None:
            company = party.find("cac:PartyLegalEntity/cbc:CompanyID", NS)
        if company is not None and company.text:
            out.supplier_nit = company.text.strip()
            out.supplier_dv = company.get("schemeID")

    out.invoice_number = _text(inv, "cbc:ID")
    out.invoice_prefix = _text(inv, "ext:UBLExtensions/ext:UBLExtension/ext:ExtensionContent/sts:DianExtensions/sts:InvoiceControl/sts:AuthorizedInvoices/sts:Prefix")
    out.cufe = _text(inv, "cbc:UUID")
    out.issue_date = _date(_text(inv, "cbc:IssueDate"))
    out.due_date = _date(_text(inv, "cbc:DueDate") or _text(inv, "cac:PaymentMeans/cbc:PaymentDueDate"))
    out.currency = _text(inv, "cbc:DocumentCurrencyCode")
    means = _text(inv, "cac:PaymentMeans/cbc:ID")
    out.payment_form = {"1": "Contado", "2": "Crédito"}.get(means or "", means)
    notes = [n.text.strip() for n in inv.iterfind("cbc:Note", NS) if n.text and n.text.strip()]
    out.observations = "\n".join(notes)[:4000] or None

    total = inv.find("cac:LegalMonetaryTotal", NS)
    if total is not None:
        out.subtotal = _dec(total, "cbc:LineExtensionAmount")
        out.tax_base = _dec(total, "cbc:TaxExclusiveAmount")
        out.discount_total = _dec(total, "cbc:AllowanceTotalAmount")
        out.total = _dec(total, "cbc:PayableAmount")

    vat = Decimal(0)
    other = Decimal(0)
    any_tax = False
    for tt in inv.iterfind("cac:TaxTotal", NS):
        for sub in tt.iterfind("cac:TaxSubtotal", NS):
            amount = _dec(sub, "cbc:TaxAmount") or Decimal(0)
            scheme = _text(sub, "cac:TaxCategory/cac:TaxScheme/cbc:ID")
            any_tax = True
            if scheme == "01":
                vat += amount
            else:
                other += amount
    if any_tax:
        out.vat_total, out.other_taxes_total = vat, other
    wh = Decimal(0)
    any_wh = False
    for tt in inv.iterfind("cac:WithholdingTaxTotal", NS):
        wh += _dec(tt, "cbc:TaxAmount") or Decimal(0)
        any_wh = True
    if any_wh:
        out.withholdings_total = wh

    for n, ln in enumerate(inv.iterfind("cac:InvoiceLine", NS), start=1):
        item = ln.find("cac:Item", NS)
        qty_el = ln.find("cbc:InvoicedQuantity", NS)
        qty = _dec(ln, "cbc:InvoicedQuantity")
        price = _dec(ln, "cac:Price/cbc:PriceAmount")
        base_qty = _dec(ln, "cac:Price/cbc:BaseQuantity")
        unit_price = price / base_qty if (price is not None and base_qty not in (None, Decimal(0)) and base_qty != 1) else price
        discount = Decimal(0)
        has_discount = False
        for ac in ln.iterfind("cac:AllowanceCharge", NS):
            if (_text(ac, "cbc:ChargeIndicator") or "").lower() == "false":
                discount += _dec(ac, "cbc:Amount") or Decimal(0)
                has_discount = True
        vat_amount = None
        vat_rate = None
        other_tax = Decimal(0)
        for sub in ln.iterfind("cac:TaxTotal/cac:TaxSubtotal", NS):
            scheme = _text(sub, "cac:TaxCategory/cac:TaxScheme/cbc:ID")
            if scheme == "01":
                vat_amount = (vat_amount or Decimal(0)) + (_dec(sub, "cbc:TaxAmount") or Decimal(0))
                vat_rate = _dec(sub, "cac:TaxCategory/cbc:Percent") or _dec(sub, "cbc:Percent")
            else:
                other_tax += _dec(sub, "cbc:TaxAmount") or Decimal(0)
        subtotal = _dec(ln, "cbc:LineExtensionAmount")
        barcode = None
        std = item.find("cac:StandardItemIdentification/cbc:ID", NS) if item is not None else None
        if std is not None and std.text:
            barcode = std.text.strip()
        description = (_text(item, "cbc:Description") if item is not None else None) or ""
        out.lines.append(
            ExtractedLine(
                line_no=n,
                description=description,
                supplier_code=_text(item, "cac:SellersItemIdentification/cbc:ID") if item is not None else None,
                barcode=barcode if barcode and barcode.isdigit() else None,
                brand=_text(item, "cbc:BrandName") if item is not None else None,
                model=_text(item, "cbc:ModelName") if item is not None else None,
                unit=qty_el.get("unitCode") if qty_el is not None else None,
                quantity=qty,
                unit_price=unit_price,
                discount=discount if has_discount else None,
                vat_rate=vat_rate,
                vat_amount=vat_amount,
                other_tax_amount=other_tax or None,
                subtotal=subtotal,
                total=(subtotal + (vat_amount or 0) + other_tax) if subtotal is not None else None,
            )
        )
        if not description:
            out.warnings.append(f"La línea {n} no trae descripción en el XML.")
    if not out.lines:
        out.warnings.append("El XML no contiene líneas de productos.")
    return out
