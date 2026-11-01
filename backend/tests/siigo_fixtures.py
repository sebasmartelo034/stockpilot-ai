"""Archivo de prueba con la misma estructura que la plantilla real exportada por Siigo (hoja Datos con 32
columnas, hoja Listas oculta). Los productos son de ejemplo, solo para pruebas."""
import io

from openpyxl import Workbook

from app.services.siigo_service.files.template import DEFAULT_LISTS, HEADERS

ROWS = [
    # tipo, categoría, código, nombre, inventariable, visible, stock min, ..., impuesto cargo, ..., precio1, precio2
    ["P-Producto", "1 Productos", "RegistroManual", "Registro manual", "NO", "SI", "0", "", "", "", "", "", "", "", None, "NO", None, None] + [None] * 10 + ["", "", "", "NO"],
    ["P-Producto", "1 Productos", "7702208100508", "Algodón zig zag higietex 50grs", "NO", "SI", "0", "", "", "", "", "", "", "1-IVA 19%", 0, "NO", 4000, 3700] + [None] * 10 + ["", "", "", "SI"],
    ["P-Producto", "1 Productos", "007", "CUCHILLA PARA BISTURÍ No. 15 CJ X100 - PARAMOUNT", "NO", "SI", "0", "", "", "", "", "", "", "", 0, "NO", 1000.0, None] + [None] * 10 + ["", "", "", "SI"],
    ["P-Producto", "1 Productos", "PD102162", "GASA ESTERIL NO TEJIDA 10X10 LAB VITALMEDIC", "SI", "SI", "0", "", "", "", "", "", "", "", 0, "NO", 900, None] + [None] * 10 + ["", "", "", "SI"],
    ["P-Producto", "1 Productos", "PD102159", "TENSIOMETRO DE BRAZO AS-35H CON LATAVOZ", "SI", "SI", "0", "", "", "", "", "", "", "", 0, "NO", 115000, None] + [None] * 10 + ["", "", "", "SI"],
    ["P-Producto", "1 Productos", "PD102158", "TENSIOMETRO DE BRAZO AS-35W SIN ALTAVOZ", "SI", "SI", "0", "", "", "", "", "", "", "", 0, "NO", 92000, None] + [None] * 10 + ["", "", "", "SI"],
    ["P-Producto", "1 Productos", "PD102170", "GUANTES DE NITRILO AZUL TALLA M CAJA X 100", "SI", "SI", "0", "", "", "", "7701234567891", "", "", "1-IVA 19%", 0, "NO", 32000, None] + [None] * 10 + ["", "", "", "SI"],
    ["P-Producto", "1 Productos", "PD102171", "GUANTES DE NITRILO AZUL TALLA S CAJA X 100", "SI", "SI", "0", "", "", "", "", "", "", "1-IVA 19%", 0, "NO", 32000, None] + [None] * 10 + ["", "", "", "SI"],
    ["P-Producto", "1 Productos", "PD102172", "GUANTES DE NITRILO AZUL TALLA M CAJA X 50", "SI", "SI", "0", "", "", "", "", "", "", "1-IVA 19%", 0, "NO", 18000, None] + [None] * 10 + ["", "", "", "SI"],
    ["P-Producto", "1 Productos", "PD102180", "TIRAS REACTIVAS ACCU-CHEK GUIDE X 50", "SI", "SI", "0", "", "", "", "", "", "", "", 0, "NO", 98000, None] + [None] * 10 + ["", "", "", "SI"],
    ["P-Producto", "1 Productos", "PD102181", "GLUCOMETRO ACCU-CHEK GUIDE", "SI", "SI", "0", "", "", "", "", "", "", "", 0, "NO", 120000, None] + [None] * 10 + ["", "", "", "SI"],
    ["P-Producto", "1 Productos", "PD102190", "ACETAMINOFEN 500 MG X 100 TABLETAS", "SI", "SI", "0", "", "", "", "", "", "", "", 0, "NO", 9000, None] + [None] * 10 + ["", "", "", "SI"],
    ["P-Producto", "1 Productos", "PD102191", "ACETAMINOFEN 325 MG X 100 TABLETAS", "SI", "SI", "0", "", "", "", "", "", "", "", 0, "NO", 8000, None] + [None] * 10 + ["", "", "", "SI"],
    ["P-Producto", "1 Productos", "PD102200", "SILLA DE RUEDAS ESTANDAR 18 PULGADAS", "SI", "SI", "0", "", "", "", "", "", "", "", 0, "NO", 450000, None] + [None] * 10 + ["", "", "", "SI"],
    ["P-Producto", "1 Productos", "PD102201", "SILLA DE RUEDAS ESTANDAR 20 PULGADAS", "SI", "SI", "0", "", "", "", "", "", "", "", 0, "NO", 480000, None] + [None] * 10 + ["", "", "", "SI"],
]


def build_catalog_xlsx(rows=ROWS, with_lists=True, code_as_number=False) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Datos"
    ws.append(list(HEADERS))
    for r in rows:
        r = list(r)
        if code_as_number and r[2].isdigit():
            r[2] = int(r[2])
        ws.append(r)
    if with_lists:
        ls = wb.create_sheet("Listas")
        for i in range(1, 9):
            ls.append(DEFAULT_LISTS[i])
        ls.sheet_state = "hidden"
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
