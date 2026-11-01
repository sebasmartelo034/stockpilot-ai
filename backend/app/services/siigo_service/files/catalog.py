"""Lectura del catálogo de productos exportado desde Siigo.

Archivo de entrada: la plantilla que Siigo genera en
Productos → Crear / Importar → Importación de productos y servicios →
"Descargar plantilla para modificar los productos existentes" (grupo "Todos", todos los campos).

El archivo es un dato no confiable: solo se leen celdas como texto o número, nunca fórmulas ni macros.
"""
from __future__ import annotations

import io
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

from openpyxl import load_workbook

from app.services.siigo_service.files.template import (
    COLUMNS,
    DATA_SHEET,
    DEFAULT_LISTS,
    HEADERS,
    LISTS_SHEET,
    PRICE_KEYS,
)


class CatalogFormatError(ValueError):
    """El archivo no tiene la estructura de la plantilla de productos de Siigo."""


@dataclass
class CatalogRow:
    row_number: int  # fila en Excel (2 = primera fila de datos)
    values: dict[str, str]  # todas las columnas, como texto exactamente como se deben devolver a Siigo
    prices: dict[str, Decimal | None]

    @property
    def code(self) -> str:
        return self.values["code"]

    @property
    def name(self) -> str:
        return self.values["name"]

    @property
    def barcode(self) -> str | None:
        return self.values.get("barcode") or None

    @property
    def is_active(self) -> bool:
        return (self.values.get("active") or "SI").strip().upper() != "NO"


@dataclass
class CatalogParseResult:
    rows: list[CatalogRow]
    lists: dict[int, list[str]]
    warnings: list[str] = field(default_factory=list)


def _norm_header(h: object) -> str:
    return " ".join(str(h or "").split()).strip().lower()


def _cell_text(value: object) -> str:
    """Convierte el valor de una celda en el texto que Siigo espera, sin perder información."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "SI" if value else "NO"
    if isinstance(value, float):
        if value.is_integer():
            return str(int(value))
        return repr(value)
    return str(value).strip()


def _decimal(text: str) -> Decimal | None:
    if text == "":
        return None
    try:
        return Decimal(text.replace(",", ""))
    except InvalidOperation:
        return None


def parse_catalog(content: bytes) -> CatalogParseResult:
    try:
        wb = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    except Exception as exc:  # zip corrupto, no es xlsx, etc.
        raise CatalogFormatError("El archivo no es un Excel (.xlsx) válido.") from exc

    if DATA_SHEET not in wb.sheetnames:
        raise CatalogFormatError(f'El archivo no tiene la hoja "{DATA_SHEET}" de la plantilla de productos de Siigo.')
    ws = wb[DATA_SHEET]

    rows_iter = ws.iter_rows(values_only=True)
    try:
        header = next(rows_iter)
    except StopIteration:
        raise CatalogFormatError("La hoja Datos está vacía.") from None

    found = [_norm_header(h) for h in header]
    expected = [_norm_header(h) for h in HEADERS]
    # Siigo permite elegir columnas: exigimos las obligatorias y ubicamos cada una por su encabezado.
    index: dict[str, int] = {}
    for col, exp in zip(COLUMNS, expected, strict=True):
        if exp in found:
            index[col.key] = found.index(exp)
        elif col.required:
            raise CatalogFormatError(f'Falta la columna obligatoria "{col.header}".')
    warnings: list[str] = []
    missing = [c.header for c in COLUMNS if c.key not in index]
    if missing:
        warnings.append(
            "El archivo no trae todas las columnas. Descárgalo con todos los campos marcados para que los archivos "
            f"de actualización conserven tus datos. Faltan: {', '.join(missing)}."
        )

    rows: list[CatalogRow] = []
    seen: dict[str, int] = {}
    for excel_row, raw in enumerate(rows_iter, start=2):
        if raw is None or all(v in (None, "") for v in raw):
            continue
        values = {}
        for col in COLUMNS:
            i = index.get(col.key)
            values[col.key] = _cell_text(raw[i]) if i is not None and i < len(raw) else ""
        code_cell = raw[index["code"]] if index["code"] < len(raw) else None
        if isinstance(code_cell, (int, float)) and not isinstance(code_cell, bool):
            warnings.append(
                f"Fila {excel_row}: el código {values['code']} está guardado como número en Excel; "
                "si originalmente tenía ceros a la izquierda, se perdieron. Verifícalo en Siigo."
            )
        if not values["code"] or not values["name"]:
            warnings.append(f"Fila {excel_row}: sin código o sin nombre; se omitió.")
            continue
        if values["code"] in seen:
            warnings.append(f"Fila {excel_row}: el código {values['code']} se repite (también en la fila {seen[values['code']]}).")
            continue
        seen[values["code"]] = excel_row
        prices = {k: _decimal(values[k]) for k in PRICE_KEYS}
        rows.append(CatalogRow(row_number=excel_row, values=values, prices=prices))

    lists = dict(DEFAULT_LISTS)
    if LISTS_SHEET in wb.sheetnames:
        for i, raw in enumerate(wb[LISTS_SHEET].iter_rows(values_only=True), start=1):
            opts = [_cell_text(v) for v in raw if v not in (None, "")]
            if opts:
                lists[i] = opts
    else:
        warnings.append('El archivo no trae la hoja "Listas"; se usarán las listas estándar de Siigo.')

    wb.close()
    if not rows:
        raise CatalogFormatError("El archivo no contiene productos.")
    return CatalogParseResult(rows=rows, lists=lists, warnings=warnings)
