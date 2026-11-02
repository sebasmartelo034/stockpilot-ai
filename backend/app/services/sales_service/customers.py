"""Clientes: búsqueda, creación sin duplicados (por número de documento) e importación desde Excel de Siigo.

La importación reconoce los encabezados por su texto (no por posición) porque el formato exacto del Excel
de terceros de Siigo puede variar; las columnas que no reconoce se reportan y no se adivinan.
"""
from __future__ import annotations

import io
import re
import uuid
from dataclasses import dataclass, field

from openpyxl import load_workbook
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models import Customer

FINAL_CONSUMER_ID = "222222222222"
ID_TYPES = ("CC", "NIT", "CE", "PP", "TI", "PEP", "NUIP", "CF")
MAX_IMPORT_BYTES = 10_000_000


class CustomerError(ValueError):
    pass


def normalize_id(number: str | None) -> str:
    """'1.067.939.941' -> '1067939941'; '900.474.965-1' -> '900474965' (el DV se guarda aparte)."""
    s = re.sub(r"[\s.]", "", number or "")
    s = s.split("-")[0]
    if not re.fullmatch(r"[0-9A-Za-z]{3,20}", s):
        raise CustomerError("El número de documento no es válido.")
    return s.upper()


def nit_check_digit(nit: str) -> str:
    """Dígito de verificación DIAN para un NIT."""
    weights = [3, 7, 13, 17, 19, 23, 29, 37, 41, 43, 47, 53, 59, 67, 71]
    digits = [int(c) for c in reversed(nit) if c.isdigit()]
    total = sum(d * w for d, w in zip(digits, weights, strict=False))
    r = total % 11
    return str(r if r < 2 else 11 - r)


def find_by_id(db: Session, number: str) -> Customer | None:
    return db.scalar(select(Customer).where(Customer.id_number == normalize_id(number)))


def final_consumer(db: Session) -> Customer:
    c = db.scalar(select(Customer).where(Customer.id_number == FINAL_CONSUMER_ID))
    if c is None:  # la migración lo crea; esto es solo una red de seguridad
        c = Customer(id_type="CF", id_number=FINAL_CONSUMER_ID, name="Consumidor Final", is_final_consumer=True, source="siigo", is_active=True)
        db.add(c)
        db.flush()
    return c


def search(db: Session, q: str | None, limit: int = 20) -> list[Customer]:
    query = select(Customer).where(Customer.is_active.is_(True))
    if q and q.strip():
        term = q.strip()
        digits = re.sub(r"\D", "", term)
        conds = [Customer.name.ilike(f"%{term}%")]
        if len(digits) >= 3:
            conds.append(Customer.id_number.like(f"{digits}%"))
        if "@" in term:
            conds.append(Customer.email.ilike(f"%{term}%"))
        query = query.where(or_(*conds))
    return list(db.scalars(query.order_by(Customer.is_final_consumer.desc(), Customer.name).limit(limit)))


def create(db: Session, data: dict, user_id: uuid.UUID | None, source: str = "local") -> Customer:
    id_type = (data.get("id_type") or "").upper().strip()
    if id_type not in ID_TYPES or id_type == "CF":
        raise CustomerError("Indica el tipo de documento: CC, NIT, CE, PP, TI, PEP o NUIP.")
    number = normalize_id(data.get("id_number"))
    name = re.sub(r"\s+", " ", (data.get("name") or "")).strip()
    if len(name) < 3:
        raise CustomerError("Escribe el nombre o razón social del cliente.")
    existing = db.scalar(select(Customer).where(Customer.id_number == number))
    if existing is not None:
        raise CustomerError(f"Ya existe un cliente con el documento {number}: {existing.name}.")
    email = (data.get("email") or "").strip() or None
    if email and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise CustomerError("El correo no es válido.")
    c = Customer(
        id_type=id_type,
        id_number=number,
        check_digit=nit_check_digit(number) if id_type == "NIT" and number.isdigit() else None,
        name=name[:300],
        phone=(data.get("phone") or "").strip()[:40] or None,
        email=email,
        address=(data.get("address") or "").strip()[:300] or None,
        city=(data.get("city") or "").strip()[:120] or None,
        is_final_consumer=False,
        source=source,
        is_active=True,
        created_by=user_id,
    )
    db.add(c)
    db.flush()
    return c


def update(c: Customer, data: dict) -> Customer:
    if c.is_final_consumer:
        raise CustomerError("Consumidor Final no se modifica.")
    for key in ("phone", "email", "address", "city"):
        if key in data:
            setattr(c, key, (data.get(key) or "").strip() or None)
    if data.get("name"):
        name = re.sub(r"\s+", " ", data["name"]).strip()
        if len(name) < 3:
            raise CustomerError("Escribe el nombre o razón social del cliente.")
        c.name = name[:300]
    if c.email and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", c.email):
        raise CustomerError("El correo no es válido.")
    return c


# ----------------------------------------------- Importación -----------------------------------------------

HEADER_PATTERNS = {
    "id_type": (r"tipo.*(identif|doc)",),
    "id_number": (r"^identificaci[oó]n$", r"n[uú]mero.*(identif|doc)", r"^(nit|c[eé]dula|documento)$", r"^identificaci[oó]n\b(?!.*tipo)"),
    "check_digit": (r"d[ií]gito.*verif", r"^dv$"),
    "name": (r"^nombre", r"raz[oó]n social", r"nombres? (comercial|completo)", r"^tercero$"),
    "first_name": (r"^nombres?$",),
    "last_name": (r"^apellidos?$",),
    "phone": (r"tel[eé]fono", r"celular", r"m[oó]vil"),
    "email": (r"correo", r"e-?mail"),
    "address": (r"direcci[oó]n",),
    "city": (r"ciudad", r"municipio"),
}
TYPE_WORDS = {
    "cedula de ciudadania": "CC", "cédula de ciudadanía": "CC", "cc": "CC", "13": "CC",
    "nit": "NIT", "31": "NIT", "cedula de extranjeria": "CE", "cédula de extranjería": "CE", "ce": "CE", "22": "CE",
    "pasaporte": "PP", "41": "PP", "tarjeta de identidad": "TI", "ti": "TI", "12": "TI",
    "pep": "PEP", "47": "PEP", "nuip": "NUIP",
}


@dataclass
class ImportResult:
    created: int = 0
    updated: int = 0
    skipped: int = 0
    columns: dict[str, str] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)


def _map_headers(headers: list[str]) -> dict[str, int]:
    found: dict[str, int] = {}
    for i, h in enumerate(headers):
        h_low = (h or "").strip().lower()
        if not h_low:
            continue
        for key, pats in HEADER_PATTERNS.items():
            if key in found:
                continue
            if any(re.search(p, h_low) for p in pats):
                # "Tipo de identificación" no debe tomarse como número.
                if key == "id_number" and "tipo" in h_low:
                    continue
                found[key] = i
                break
    return found


def _type_of(value: str | None, number: str) -> str:
    v = (value or "").strip().lower()
    for word, code in TYPE_WORDS.items():
        if v == word or v.startswith(word + " ") or v.startswith(word + "-") or v.endswith(" " + word):
            return code
    if "nit" in v:
        return "NIT"
    if "extranj" in v:
        return "CE"
    if "ciudad" in v:
        return "CC"
    return "NIT" if number.startswith(("8", "9")) and len(number) == 9 else "CC"


def import_customers(db: Session, content: bytes, user_id: uuid.UUID) -> ImportResult:
    if len(content) > MAX_IMPORT_BYTES:
        raise CustomerError("El archivo pesa más de 10 MB.")
    try:
        wb = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    except Exception as exc:  # archivo dañado o no es Excel
        raise CustomerError("No se pudo abrir el archivo. Debe ser un Excel (.xlsx).") from exc
    res = ImportResult()
    ws = wb.worksheets[0]
    rows = ws.iter_rows(values_only=True)
    header_row, cols, skipped_top = None, {}, 0
    for raw in rows:  # el encabezado puede no estar en la fila 1 (títulos del reporte)
        skipped_top += 1
        cols = _map_headers([str(c) if c is not None else "" for c in raw])
        if "id_number" in cols and ("name" in cols or "first_name" in cols):
            header_row = raw
            break
        if skipped_top > 15:
            break
    if header_row is None:
        raise CustomerError("No encontré las columnas de identificación y nombre en el archivo.")
    res.columns = {k: str(header_row[i]) for k, i in cols.items()}

    def cell(r, key):
        i = cols.get(key)
        if i is None or i >= len(r) or r[i] is None:
            return None
        v = r[i]
        if isinstance(v, float) and v.is_integer():
            v = int(v)
        return str(v).strip() or None

    existing = {c.id_number: c for c in db.scalars(select(Customer))}
    for n, r in enumerate(rows, start=skipped_top + 1):
        number_raw = cell(r, "id_number")
        if not number_raw:
            continue
        try:
            number = normalize_id(number_raw)
        except CustomerError:
            res.skipped += 1
            res.warnings.append(f"Fila {n}: documento no válido ({number_raw}).")
            continue
        name = cell(r, "name") or " ".join(filter(None, [cell(r, "first_name"), cell(r, "last_name")]))
        name = re.sub(r"\s+", " ", name or "").strip()
        if len(name) < 3:
            res.skipped += 1
            res.warnings.append(f"Fila {n}: sin nombre.")
            continue
        current = existing.get(number)
        if current is not None:
            if current.is_final_consumer:
                continue
            changed = False
            for key in ("phone", "email", "address", "city"):
                val = cell(r, key)
                if val and not getattr(current, key):
                    setattr(current, key, val[:300])
                    changed = True
            res.updated += int(changed)
            continue
        id_type = _type_of(cell(r, "id_type"), number)
        c = Customer(
            id_type=id_type,
            id_number=number,
            check_digit=(cell(r, "check_digit") or (nit_check_digit(number) if id_type == "NIT" and number.isdigit() else None)),
            name=name[:300],
            phone=(cell(r, "phone") or "")[:40] or None,
            email=(cell(r, "email") or "")[:200] or None,
            address=(cell(r, "address") or "")[:300] or None,
            city=(cell(r, "city") or "")[:120] or None,
            is_final_consumer=number == FINAL_CONSUMER_ID,
            source="siigo",
            is_active=True,
            created_by=user_id,
        )
        db.add(c)
        existing[number] = c
        res.created += 1
    missing = [k for k in ("id_type", "phone", "email") if k not in cols]
    if missing:
        names = {"id_type": "tipo de documento", "phone": "teléfono", "email": "correo"}
        res.warnings.insert(0, "No se encontraron estas columnas: " + ", ".join(names[m] for m in missing) + ".")
    db.flush()
    return res


def customer_out(c: Customer) -> dict:
    return {
        "id": str(c.id),
        "id_type": c.id_type,
        "id_number": c.id_number,
        "check_digit": c.check_digit,
        "name": c.name,
        "phone": c.phone,
        "email": c.email,
        "address": c.address,
        "city": c.city,
        "is_final_consumer": c.is_final_consumer,
        "source": c.source,
    }
