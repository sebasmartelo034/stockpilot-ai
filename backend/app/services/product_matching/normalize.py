"""Normalización de nombres y extracción de atributos críticos de productos médicos.

Los atributos críticos son los que hacen que dos productos con nombre parecido sean DISTINTOS:
concentración (500 mg vs 325 mg), cantidad por empaque (x100 vs x50), talla (S vs M), medidas (10x10),
pulgadas (18 vs 20) y referencias o modelos (AS-35H vs AS-35W). Si difieren, la coincidencia nunca es
automática.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

_UNIT_ALIASES = {
    "mg": "mg", "mgs": "mg", "g": "g", "gr": "g", "grs": "g", "gramos": "g", "kg": "kg",
    "mcg": "mcg", "ug": "mcg", "ml": "ml", "cc": "ml", "l": "l", "lt": "l", "litro": "l", "litros": "l",
    "ui": "ui", "%": "%", "cm": "cm", "mm": "mm", "m": "m", "mts": "m", "metros": "m",
}
_CONC_UNITS = {"mg", "g", "mcg", "ml", "ui", "%", "l", "kg"}
_LEN_UNITS = {"cm", "mm", "m"}
_SIZES = {"xxs", "xs", "s", "m", "l", "xl", "xxl", "xxxl", "p", "g", "unica", "pediatrica", "adulto", "neonatal"}
_STOPWORDS = {"de", "del", "la", "el", "los", "las", "y", "para", "por", "en", "a", "un", "una", "lab", "laboratorio"}
_PACK_WORDS = r"(?:caja|cja|cj|cjx|pq|paquete|frasco|fco|bolsa|sobre|sob|tubo|blister|empaque)"
_UNIT_WORDS = r"(?:und|unds|unid|unidad|unidades|u|tab|tabs|tableta|tabletas|cap|caps|capsula|capsulas|sobres|pares|par|piezas|pz)"


def strip_accents(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))


def basic_normalize(text: str | None) -> str:
    t = strip_accents((text or "").lower())
    t = t.replace("*", "x").replace("×", "x")
    t = re.sub(r"(\d),(\d)", r"\1.\2", t)
    t = re.sub(r"[^\w%.\-/\" ]+", " ", t)
    return " ".join(t.split())


@dataclass
class Attributes:
    concentrations: set[str] = field(default_factory=set)  # "500mg", "0.9%"
    pack: set[int] = field(default_factory=set)  # unidades por empaque: 100, 50
    sizes: set[str] = field(default_factory=set)  # tallas
    dimensions: set[str] = field(default_factory=set)  # "10x10", "7.5x15cm"
    inches: set[str] = field(default_factory=set)
    models: set[str] = field(default_factory=set)  # tokens alfanuméricos tipo AS-35H

    def as_dict(self) -> dict[str, list]:
        return {k: sorted(v) for k, v in self.__dict__.items() if v}


_NUM = r"\d+(?:\.\d+)?"


def _num(s: str) -> str:
    s = s.rstrip("0").rstrip(".") if "." in s else s
    return s


def extract_attributes(text: str | None) -> Attributes:
    t = basic_normalize(text)
    a = Attributes()

    for m in re.finditer(rf"({_NUM})\s*x\s*({_NUM})(?:\s*x\s*({_NUM}))?\s*(cm|mm|m|mts)?\b", t):
        # Medidas tipo 10x10, 7.5 x 15 cm. Se excluye "x 100 und" (empaque), que tiene un solo número.
        parts = [_num(p) for p in m.groups()[:3] if p]
        unit = _UNIT_ALIASES.get(m.group(4) or "", "")
        a.dimensions.add("x".join(parts) + unit)

    # Quita las medidas ya leídas para que "10 x 10" no se confunda con "empaque x 10".
    t = re.sub(rf"{_NUM}\s*x\s*{_NUM}(?:\s*x\s*{_NUM})?\s*(?:cm|mm|m|mts)?\b", " ", t)

    for m in re.finditer(rf"({_NUM})\s*(mg|mgs|g|gr|grs|gramos|mcg|ug|ml|cc|ui|%|lt|l|kg)\b|({_NUM})\s*%", t):
        if m.group(3):
            a.concentrations.add(f"{_num(m.group(3))}%")
            continue
        num, unit = _num(m.group(1)), _UNIT_ALIASES[m.group(2)]
        # "x 50 g" puede ser contenido neto; igual es crítico para diferenciar presentaciones.
        a.concentrations.add(f"{num}{unit}")
    for m in re.finditer(rf"({_NUM})\s*(mg|g|mcg)\s*/\s*({_NUM})?\s*(ml|g)\b", t):
        a.concentrations.add(f"{_num(m.group(1))}{m.group(2)}/{_num(m.group(3) or '1')}{m.group(4)}")

    for m in re.finditer(rf"(?:\bx\s*|{_PACK_WORDS}\s*x?\s*)(\d+)\s*(?:{_UNIT_WORDS})?\b(?!\s*(?:x\s*\d|mg|g\b|gr|ml|cm|mm|%))", t):
        a.pack.add(int(m.group(1)))
    for m in re.finditer(rf"\b(\d+)\s*{_UNIT_WORDS}\b", t):
        a.pack.add(int(m.group(1)))

    for m in re.finditer(r"\btalla\s+([a-z]+|\d+)\b", t):
        a.sizes.add(m.group(1))
    for m in re.finditer(r"\b(xxs|xs|xxl|xxxl|xl)\b", t):
        a.sizes.add(m.group(1))
    for m in re.finditer(r"\b(adulto|pediatric[oa]|neonatal|infantil)\b", t):
        a.sizes.add(m.group(1).replace("pediatrico", "pediatrica"))

    for m in re.finditer(r"(\d+(?:\.\d+)?)\s*(?:pulgadas|pulg|\")", t):
        a.inches.add(_num(m.group(1)))

    for tok in re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)+|[a-z]+\d+[a-z0-9]*|\d+[a-z]+\d*[a-z]*", t):
        if re.fullmatch(rf"{_NUM}(mg|g|gr|grs|mcg|ml|cc|ui|cm|mm|m|mts|kg|lt|l|und|unds|tab|tabs|cap|caps)", tok):
            continue
        if re.fullmatch(r"\d+x\d+.*", tok):
            continue
        a.models.add(tok.replace("-", ""))
    return a


_SYNONYMS = {
    "tab": "tableta", "tabs": "tableta", "tabletas": "tableta", "tbl": "tableta",
    "cap": "capsula", "caps": "capsula", "capsulas": "capsula",
    "und": "unidad", "unds": "unidad", "unid": "unidad", "unidades": "unidad", "u": "unidad",
    "gr": "g", "grs": "g", "gramos": "g", "mgs": "mg", "cc": "ml",
    "pulg": "pulgadas", "pulgada": "pulgadas",
    "est": "esteril", "esteriles": "esteril",
    "guante": "guantes", "tira": "tiras", "jeringas": "jeringa", "agujas": "aguja",
    "ruedas": "rueda", "gasas": "gasa", "vendas": "venda", "sobres": "sobre",
    "cj": "caja", "cja": "caja", "cjx": "caja", "fco": "frasco",
}
# Palabras de empaque que no distinguen productos (la cantidad sí se compara como atributo).
_PACKAGING = {"caja", "x", "paquete", "pq", "empaque"}


def tokens(text: str | None) -> list[str]:
    t = basic_normalize(text)
    t = re.sub(r"(\d)([a-z%])", r"\1 \2", t)  # 500mg -> 500 mg
    t = re.sub(r"([a-z])(\d)", r"\1 \2", t)  # x100 -> x 100
    t = re.sub(r"[\-/\".]", " ", t)
    out = []
    for w in t.split():
        w = _SYNONYMS.get(w, w)
        if w in _STOPWORDS or w in _PACKAGING:
            continue
        out.append(w)
    return out


def normalized_key(text: str | None) -> str:
    """Clave estable para guardar correspondencias por descripción del proveedor."""
    return " ".join(tokens(text))


def head_word(token_list: list[str]) -> str | None:
    """Tipo de producto: primera palabra alfabética relevante (guantes, tiras, lancetas, silla...)."""
    for w in token_list:
        if w.isalpha() and len(w) >= 3:
            return w
    return None


def same_product_type(a_tokens: list[str], b_tokens: list[str]) -> bool:
    ha, hb = head_word(a_tokens), head_word(b_tokens)
    if not ha or not hb:
        return True
    return ha in b_tokens or hb in a_tokens


def compare_attributes(a: Attributes, b: Attributes) -> tuple[list[str], list[str]]:
    """Devuelve (conflictos, faltantes). Conflicto: ambos tienen el atributo y no coincide."""
    labels = {
        "concentrations": "concentración o contenido",
        "pack": "unidades por empaque",
        "sizes": "talla",
        "dimensions": "medidas",
        "inches": "medida en pulgadas",
        "models": "referencia o modelo",
    }
    conflicts, missing = [], []
    for key, label in labels.items():
        va, vb = getattr(a, key), getattr(b, key)
        if va and vb:
            if key == "models":
                if not (va & vb):
                    conflicts.append(f"{label}: {', '.join(sorted(map(str, va)))} vs {', '.join(sorted(map(str, vb)))}")
            elif va != vb:
                conflicts.append(f"{label}: {', '.join(sorted(map(str, va)))} vs {', '.join(sorted(map(str, vb)))}")
        elif va or vb:
            if key != "models":
                missing.append(label)
    return conflicts, missing
