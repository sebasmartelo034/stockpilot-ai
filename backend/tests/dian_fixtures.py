"""Factura electrónica DIAN de ejemplo (UBL 2.1) con la estructura real de AttachedDocument.
Datos ficticios, solo para pruebas."""

INVOICE = """<?xml version="1.0" encoding="UTF-8"?>
<Invoice xmlns="urn:oasis:names:specification:ubl:schema:xsd:Invoice-2"
 xmlns:cac="urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2"
 xmlns:cbc="urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2"
 xmlns:ext="urn:oasis:names:specification:ubl:schema:xsd:CommonExtensionComponents-2"
 xmlns:sts="dian:gov:co:facturaelectronica:Structures-2-1">
 <ext:UBLExtensions><ext:UBLExtension><ext:ExtensionContent><sts:DianExtensions>
  <sts:InvoiceControl><sts:AuthorizedInvoices><sts:Prefix>FEDM</sts:Prefix></sts:AuthorizedInvoices></sts:InvoiceControl>
 </sts:DianExtensions></ext:ExtensionContent></ext:UBLExtension></ext:UBLExtensions>
 <cbc:ID>FEDM4521</cbc:ID>
 <cbc:UUID schemeName="CUFE-SHA384">abc123cufe</cbc:UUID>
 <cbc:IssueDate>2026-10-28</cbc:IssueDate>
 <cbc:DueDate>2026-11-27</cbc:DueDate>
 <cbc:Note>Entrega en bodega principal</cbc:Note>
 <cbc:DocumentCurrencyCode>COP</cbc:DocumentCurrencyCode>
 <cac:AccountingSupplierParty><cac:Party>
  <cac:PartyName><cbc:Name>DISTRIMEDICA</cbc:Name></cac:PartyName>
  <cac:PartyTaxScheme>
   <cbc:RegistrationName>DISTRIBUIDORA MEDICA DEL CARIBE SAS</cbc:RegistrationName>
   <cbc:CompanyID schemeID="7" schemeName="31">900123456</cbc:CompanyID>
  </cac:PartyTaxScheme>
 </cac:Party></cac:AccountingSupplierParty>
 <cac:PaymentMeans><cbc:ID>2</cbc:ID><cbc:PaymentDueDate>2026-11-27</cbc:PaymentDueDate></cac:PaymentMeans>
 <cac:TaxTotal>
  <cbc:TaxAmount currencyID="COP">17100.00</cbc:TaxAmount>
  <cac:TaxSubtotal><cbc:TaxableAmount currencyID="COP">90000.00</cbc:TaxableAmount><cbc:TaxAmount currencyID="COP">17100.00</cbc:TaxAmount>
   <cac:TaxCategory><cbc:Percent>19.00</cbc:Percent><cac:TaxScheme><cbc:ID>01</cbc:ID><cbc:Name>IVA</cbc:Name></cac:TaxScheme></cac:TaxCategory></cac:TaxSubtotal>
 </cac:TaxTotal>
 <cac:WithholdingTaxTotal><cbc:TaxAmount currencyID="COP">2250.00</cbc:TaxAmount></cac:WithholdingTaxTotal>
 <cac:LegalMonetaryTotal>
  <cbc:LineExtensionAmount currencyID="COP">108000.00</cbc:LineExtensionAmount>
  <cbc:TaxExclusiveAmount currencyID="COP">90000.00</cbc:TaxExclusiveAmount>
  <cbc:TaxInclusiveAmount currencyID="COP">125100.00</cbc:TaxInclusiveAmount>
  <cbc:PayableAmount currencyID="COP">125100.00</cbc:PayableAmount>
 </cac:LegalMonetaryTotal>
 <cac:InvoiceLine>
  <cbc:ID>1</cbc:ID>
  <cbc:InvoicedQuantity unitCode="94">3</cbc:InvoicedQuantity>
  <cbc:LineExtensionAmount currencyID="COP">90000.00</cbc:LineExtensionAmount>
  <cac:AllowanceCharge><cbc:ChargeIndicator>false</cbc:ChargeIndicator><cbc:Amount currencyID="COP">6000.00</cbc:Amount></cac:AllowanceCharge>
  <cac:TaxTotal><cbc:TaxAmount currencyID="COP">17100.00</cbc:TaxAmount>
   <cac:TaxSubtotal><cbc:TaxAmount currencyID="COP">17100.00</cbc:TaxAmount>
    <cac:TaxCategory><cbc:Percent>19.00</cbc:Percent><cac:TaxScheme><cbc:ID>01</cbc:ID></cac:TaxScheme></cac:TaxCategory></cac:TaxSubtotal></cac:TaxTotal>
  <cac:Item>
   <cbc:Description>GUANTES NITRILO AZUL TALLA M CAJA X 100 UND</cbc:Description>
   <cbc:BrandName>SKINGUARD</cbc:BrandName>
   <cac:SellersItemIdentification><cbc:ID>GN-M100</cbc:ID></cac:SellersItemIdentification>
   <cac:StandardItemIdentification><cbc:ID schemeID="010">7701234567891</cbc:ID></cac:StandardItemIdentification>
  </cac:Item>
  <cac:Price><cbc:PriceAmount currencyID="COP">32000.00</cbc:PriceAmount><cbc:BaseQuantity unitCode="94">1</cbc:BaseQuantity></cac:Price>
 </cac:InvoiceLine>
 <cac:InvoiceLine>
  <cbc:ID>2</cbc:ID>
  <cbc:InvoicedQuantity unitCode="94">2</cbc:InvoicedQuantity>
  <cbc:LineExtensionAmount currencyID="COP">18000.00</cbc:LineExtensionAmount>
  <cac:Item>
   <cbc:Description>ACETAMINOFEN 500MG CAJA X 100 TAB</cbc:Description>
   <cac:SellersItemIdentification><cbc:ID>ACE500</cbc:ID></cac:SellersItemIdentification>
  </cac:Item>
  <cac:Price><cbc:PriceAmount currencyID="COP">9000.00</cbc:PriceAmount><cbc:BaseQuantity unitCode="94">1</cbc:BaseQuantity></cac:Price>
 </cac:InvoiceLine>
</Invoice>"""

ATTACHED = f"""<?xml version="1.0" encoding="UTF-8"?>
<AttachedDocument xmlns="urn:oasis:names:specification:ubl:schema:xsd:AttachedDocument-2"
 xmlns:cac="urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2"
 xmlns:cbc="urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2">
 <cbc:ID>AD-1</cbc:ID>
 <cac:Attachment><cac:ExternalReference><cbc:MimeCode>text/xml</cbc:MimeCode>
  <cbc:Description><![CDATA[{INVOICE}]]></cbc:Description>
 </cac:ExternalReference></cac:Attachment>
</AttachedDocument>"""
