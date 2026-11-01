"""Plantilla de importación de productos de Siigo Nube (Colombia).

Estructura tomada directamente de la cuenta (Productos → Crear / Importar → Importación de productos y
servicios), endpoint interno `importProduct/GetColumnsList`, el 1 de noviembre de 2026:

- Libro con hoja visible "Datos" (encabezados en la fila 1, datos desde la fila 2) y hoja oculta
  "Listas" con los valores permitidos de cada lista desplegable.
- 32 columnas, de A a AF, en el orden de COLUMNS.
- Máximo 500 registros por archivo y 1 MB.
- Para MODIFICAR un producto, el código debe ser idéntico al existente; si no, Siigo crea un duplicado.
  "001" y "1" son códigos distintos: los códigos se escriben siempre como texto.
- Precios: una celda vacía NO modifica el precio existente; "0.00" lo pone en cero.
- "Valor Impuesto Cargo Dos": vacío no modifica; "0.00" lo pone en cero.
"""
from dataclasses import dataclass

MAX_ROWS_PER_FILE = 500
MAX_FILE_BYTES = 1_000_000
DATA_SHEET = "Datos"
LISTS_SHEET = "Listas"


@dataclass(frozen=True)
class Column:
    key: str
    header: str
    required: bool = False
    numeric: bool = False


COLUMNS: tuple[Column, ...] = (
    Column("type", "Tipo de Producto (obligatorio)", required=True),  # A
    Column("category", "Categoría de Inventarios / Servicios (obligatorio)", required=True),  # B
    Column("code", "Código del Producto (obligatorio)", required=True),  # C
    Column("name", "Nombre del Producto / Servicio (obligatorio)", required=True),  # D
    Column("inventory_control", "¿Inventariable? (obligatorio)", required=True),  # E
    Column("visible_in_sales", "Visible en facturas de venta"),  # F
    Column("minimum_stock", "Stock mínimo"),  # G
    Column("dian_unit_code", "Código Unidad de medida DIAN"),  # H
    Column("print_unit", "Unidad de Medida Impresión Factura"),  # I
    Column("factory_reference", "Referencia de Fábrica"),  # J
    Column("barcode", "Código de Barras"),  # K
    Column("long_description", "Descripción Larga"),  # L
    Column("withholding_tax", "Código Impuesto Retención"),  # M
    Column("charge_tax", "Código Impuesto Cargo"),  # N
    Column("charge_tax_two_value", "Valor Impuesto Cargo Dos", numeric=True),  # O
    Column("price_includes_vat", "¿Incluye IVA en Precio de Venta?"),  # P
    *(Column(f"price_{i}", f"Precio de venta {i}", numeric=True) for i in range(1, 13)),  # Q..AB
    Column("tariff_code", "Código Arancelario"),  # AC
    Column("brand", "Marca"),  # AD
    Column("model", "Modelo"),  # AE
    Column("active", "Activo / Inactivo"),  # AF
)
assert len(COLUMNS) == 32
KEYS = tuple(c.key for c in COLUMNS)
HEADERS = tuple(c.header for c in COLUMNS)
PRICE_KEYS = tuple(f"price_{i}" for i in range(1, 13))

# Columna (letra) -> fila de la hoja "Listas" con sus opciones, según las validaciones de la plantilla.
LIST_VALIDATIONS = {"A": 1, "B": 2, "E": 3, "F": 4, "M": 5, "N": 6, "P": 7, "AF": 8}

# Valores observados en la hoja "Listas" de la cuenta. Se usan solo si un archivo no trae la hoja.
DEFAULT_LISTS: dict[int, list[str]] = {
    1: ["P-Producto", "S-Servicio"],
    2: ["1 Productos"],
    3: ["SI", "NO"],
    4: ["SI", "NO"],
    5: [
        "3-Retefuente 11%", "4-Retefuente 10%", "5-Retefuente 6%", "6-Retefuente 4%", "7-Retefuente 2.5%",
        "18-Retefuente 3.5%", "19-Retefuente 7%", "20-Retefuente 2%", "21-Retefuente 1%", "90-Retefuente 1.5%",
        "91-Retefuente 0.10%", "92-Retefuente 0.50%", "93-Retefuente 20%",
    ],
    6: ["1-IVA 19%", "2-IVA 5%", "16-Impoconsumo 8%", "17-Impoconsumo por valor", "22-IVA 0%", "23-IVA 16%"],
    7: ["SI", "NO"],
    8: ["SI", "NO"],
}

CODE_MAX_LEN = 30
BRAND_MODEL_MAX_LEN = 50


def column_letter(index: int) -> str:
    """0 -> A, 25 -> Z, 26 -> AA."""
    s = ""
    n = index + 1
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


def vat_rate_from_charge_tax(value: str | None) -> float | None:
    """'1-IVA 19%' -> 19.0; '22-IVA 0%' -> 0.0; otro impuesto o vacío -> None (no se asume)."""
    if not value or "IVA" not in value.upper():
        return None
    try:
        return float(value.rsplit(" ", 1)[-1].rstrip("%").replace(",", "."))
    except ValueError:
        return None
