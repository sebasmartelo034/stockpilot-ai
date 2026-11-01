"""Archivos que StockPilot entrega para importar en Siigo.

1. Productos nuevos y actualización de precios: plantilla oficial de productos (hoja "Datos" con 32
   columnas + hoja oculta "Listas"), dividida en archivos de máximo 500 filas.
2. Guía de asociación de una compra: tabla línea por línea con el producto de Siigo que se debe elegir en
   "Crear compra o gasto desde un XML o ZIP" (o en la compra manual cuando no hay XML).
"""
from __future__ import annotations

import io
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

from app.services.siigo_service.files.template import (
    BRAND_MODEL_MAX_LEN,
    CODE_MAX_LEN,
    COLUMNS,
    DATA_SHEET,
    HEADERS,
    KEYS,
    LIST_VALIDATIONS,
    LISTS_SHEET,
    MAX_ROWS_PER_FILE,
    column_letter,
)

HEADER_FILL = PatternFill("solid", fgColor="0E1B36")
HEADER_FONT = Font(bold=True, color="FFFFFF")


class ExportValidationError(ValueError):
    pass


def _fmt_number(v: object) -> object:
    """Los precios se escriben como número (Siigo los define como Number); vacío = no modificar."""
    if v in (None, ""):
        return None
    d = Decimal(str(v))
    if d < 0:
        raise ExportValidationError("Un precio no puede ser negativo.")
    return float(d.quantize(Decimal("0.01")))


def validate_product_row(row: dict[str, object], lists: dict[int, list[str]]) -> list[str]:
    """Validaciones locales equivalentes a las de Siigo, para que la importación no falle allá."""
    errors: list[str] = []
    code = str(row.get("code") or "")
    for col in COLUMNS:
        if col.required and not str(row.get(col.key) or "").strip():
            errors.append(f"Falta «{col.header}».")
    if code and (" " in code or len(code) > CODE_MAX_LEN):
        errors.append(f"El código «{code}» no puede tener espacios ni más de {CODE_MAX_LEN} caracteres.")
    for key in ("brand", "model"):
        val = str(row.get(key) or "")
        if val and (" " in val or len(val) > BRAND_MODEL_MAX_LEN):
            errors.append(f"«{key}» no admite espacios ni más de {BRAND_MODEL_MAX_LEN} caracteres (regla de Siigo).")
    tariff = str(row.get("tariff_code") or "")
    if tariff and (not tariff.isdigit() or len(tariff) > 10):
        errors.append("El código arancelario solo admite hasta 10 dígitos.")
    min_stock = str(row.get("minimum_stock") or "")
    if min_stock and len(min_stock) > 7:
        errors.append("El stock mínimo admite máximo 7 caracteres.")
    for letter, list_row in LIST_VALIDATIONS.items():
        idx = _letter_index(letter)
        key = KEYS[idx]
        val = str(row.get(key) or "")
        allowed = lists.get(list_row) or []
        if val and allowed and val not in allowed:
            errors.append(f"«{val}» no es un valor permitido para «{COLUMNS[idx].header}».")
    return errors


def _letter_index(letter: str) -> int:
    n = 0
    for ch in letter:
        n = n * 26 + (ord(ch) - 64)
    return n - 1


@dataclass
class ExportFile:
    filename: str
    content: bytes
    rows: int


def build_product_files(
    rows: Sequence[dict[str, object]],
    lists: dict[int, list[str]],
    base_filename: str,
) -> list[ExportFile]:
    """Genera uno o varios .xlsx (máx. 500 filas cada uno) con la plantilla de productos de Siigo.

    Cada fila debe traer TODAS las columnas: para actualizar un producto existente se parte de su fila
    del catálogo y solo se cambian los campos aprobados, así Siigo no altera nada más.
    """
    if not rows:
        raise ExportValidationError("No hay filas para exportar.")
    problems = []
    codes = [str(r.get("code")) for r in rows]
    dupes = {c for c in codes if codes.count(c) > 1}
    if dupes:
        problems.append(f"Códigos repetidos en el archivo: {', '.join(sorted(dupes))}.")
    for r in rows:
        for e in validate_product_row(r, lists):
            problems.append(f"{r.get('code')}: {e}")
    if problems:
        raise ExportValidationError("; ".join(problems))

    files: list[ExportFile] = []
    chunks = [rows[i : i + MAX_ROWS_PER_FILE] for i in range(0, len(rows), MAX_ROWS_PER_FILE)]
    for n, chunk in enumerate(chunks, start=1):
        wb = Workbook()
        ws = wb.active
        ws.title = DATA_SHEET
        ws.append(list(HEADERS))
        for cell in ws[1]:
            cell.fill, cell.font = HEADER_FILL, HEADER_FONT
            cell.alignment = Alignment(wrap_text=True, vertical="center")
        for r in chunk:
            out = []
            for col in COLUMNS:
                v = r.get(col.key)
                out.append(_fmt_number(v) if col.numeric else ("" if v is None else str(v)))
            ws.append(out)
        # Los códigos, barras y referencias van como texto ("001" ≠ "1").
        for key in ("code", "barcode", "factory_reference", "tariff_code", "minimum_stock"):
            letter = column_letter(KEYS.index(key))
            for cell in ws[letter][1:]:
                cell.number_format = "@"
        for i in range(len(COLUMNS)):
            ws.column_dimensions[column_letter(i)].width = 18
        ws.column_dimensions["D"].width = 48
        ws.freeze_panes = "A2"

        lists_ws = wb.create_sheet(LISTS_SHEET)
        for row_idx in range(1, max(lists) + 1):
            lists_ws.append(lists.get(row_idx, []))
        lists_ws.sheet_state = "hidden"
        for letter, list_row in LIST_VALIDATIONS.items():
            opts = lists.get(list_row) or []
            if not opts:
                continue
            last = column_letter(len(opts) - 1)
            dv = DataValidation(type="list", formula1=f"{LISTS_SHEET}!$A${list_row}:${last}${list_row}", allow_blank=True)
            dv.add(f"{letter}2:{letter}{MAX_ROWS_PER_FILE + 1}")
            ws.add_data_validation(dv)

        buf = io.BytesIO()
        wb.save(buf)
        suffix = f"-parte{n}de{len(chunks)}" if len(chunks) > 1 else ""
        files.append(ExportFile(f"{base_filename}{suffix}.xlsx", buf.getvalue(), len(chunk)))
    return files


@dataclass
class GuideLine:
    line_no: int
    xml_description: str
    quantity: Decimal | None
    unit_price: Decimal | None
    discount: Decimal | None
    vat_rate: Decimal | None
    total: Decimal | None
    siigo_code: str
    siigo_name: str
    note: str = ""


def build_association_guide(
    *,
    supplier_name: str,
    supplier_nit: str,
    invoice_number: str,
    issue_date: str,
    total: Decimal | None,
    source_kind: str,
    lines: Sequence[GuideLine],
    new_products_file: str | None,
) -> bytes:
    """Guía para registrar la compra en Siigo, en el mismo orden de líneas que muestra Siigo al importar el XML."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Guía de registro"
    how = (
        "Siigo → Inicio → «Importa una Compra o Gasto desde XML o ZIP» → selecciona el XML/ZIP de esta factura. "
        "En la tabla de ítems, asocia cada línea (N°) con el producto de Siigo indicado aquí."
        if source_kind in ("xml", "zip")
        else "Esta factura no tiene XML. En Siigo usa «Crear compra manual» y registra cada línea con el producto indicado."
    )
    meta = [
        ("Proveedor", supplier_name),
        ("NIT", supplier_nit),
        ("Factura", invoice_number),
        ("Fecha de emisión", issue_date),
        ("Total de la factura", float(total) if total is not None else ""),
        ("Cómo registrarla", how),
    ]
    if new_products_file:
        meta.append(("Antes de empezar", f"Importa primero los productos nuevos: {new_products_file}"))
    for k, v in meta:
        ws.append([k, v])
        ws.cell(ws.max_row, 1).font = Font(bold=True)
    ws.append([])
    head = ["N°", "Descripción en la factura", "Cantidad", "Valor unitario", "Descuento", "% IVA", "Valor total", "Código Siigo", "Producto en Siigo", "Nota"]
    ws.append(head)
    hr = ws.max_row
    for cell in ws[hr]:
        cell.fill, cell.font = HEADER_FILL, HEADER_FONT
    for ln in lines:
        ws.append([
            ln.line_no,
            ln.xml_description,
            float(ln.quantity) if ln.quantity is not None else None,
            float(ln.unit_price) if ln.unit_price is not None else None,
            float(ln.discount) if ln.discount is not None else None,
            float(ln.vat_rate) if ln.vat_rate is not None else None,
            float(ln.total) if ln.total is not None else None,
            ln.siigo_code,
            ln.siigo_name,
            ln.note,
        ])
        ws.cell(ws.max_row, 8).number_format = "@"
    for col, w in zip("ABCDEFGHIJ", (6, 48, 10, 14, 12, 8, 14, 16, 48, 36), strict=True):
        ws.column_dimensions[col].width = w
    ws.column_dimensions["B"].width = 48
    ws.freeze_panes = ws.cell(hr + 1, 1)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
