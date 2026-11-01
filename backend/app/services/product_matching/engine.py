"""Motor de identificación de productos (determinista, sin IA).

Orden de estrategias:
1. Correspondencia confirmada antes por un usuario (product_mappings).
2. Código de barras / GTIN exacto (en tu catálogo muchos productos usan el código de barras como código).
3. Código del proveedor igual al código de Siigo (solo si el nombre también se parece).
4. Similitud de nombre con verificación de atributos críticos.

Niveles: exact (se propone directamente), high (se muestra para revisión), medium (exige confirmación),
low (no se asigna). Un conflicto de atributos críticos fuerza "low"; un atributo presente solo de un lado
limita a "medium". Los umbrales son configurables pero nunca saltan esas reglas.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from difflib import SequenceMatcher

from app.services.product_matching.normalize import (
    Attributes,
    basic_normalize,
    compare_attributes,
    extract_attributes,
    head_word,
    normalized_key,
    same_product_type,
    tokens,
)

LEVELS = ("low", "medium", "high", "exact")


@dataclass(frozen=True)
class Thresholds:
    high: float = 0.85
    medium: float = 0.65
    ambiguity_gap: float = 0.05  # si el 2.º candidato está tan cerca, no se asume el 1.º


@dataclass
class CatalogItem:
    code: str
    name: str
    barcode: str | None = None
    active: bool = True
    _tokens: list[str] = field(default_factory=list, repr=False)
    _attrs: Attributes | None = field(default=None, repr=False)

    def prepare(self) -> "CatalogItem":
        self._tokens = tokens(self.name)
        self._attrs = extract_attributes(self.name)
        return self


@dataclass
class Mapping:
    siigo_code: str
    supplier_nit: str
    supplier_code: str | None
    description_key: str


@dataclass
class LineInput:
    description: str
    supplier_nit: str | None = None
    supplier_code: str | None = None
    barcode: str | None = None
    brand: str | None = None


@dataclass
class Candidate:
    code: str
    name: str
    score: float
    level: str
    method: str
    conflicts: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)


@dataclass
class MatchResult:
    level: str  # exact | high | medium | low
    method: str | None
    best: Candidate | None
    candidates: list[Candidate]

    @property
    def needs_confirmation(self) -> bool:
        return self.level in ("medium", "low")


def _cap(level: str, cap: str) -> str:
    return LEVELS[min(LEVELS.index(level), LEVELS.index(cap))]


def name_similarity(a_tokens: list[str], b_tokens: list[str], a_text: str, b_text: str) -> float:
    if not a_tokens or not b_tokens:
        return 0.0
    sa, sb = set(a_tokens), set(b_tokens)
    inter = len(sa & sb)
    # Cobertura sobre el nombre más corto (los catálogos abrevian) + Jaccard + orden de caracteres.
    coverage = inter / min(len(sa), len(sb))
    jaccard = inter / len(sa | sb)
    seq = SequenceMatcher(None, basic_normalize(a_text), basic_normalize(b_text)).ratio()
    return round(0.45 * coverage + 0.25 * jaccard + 0.30 * seq, 4)


class Matcher:
    def __init__(self, catalog: list[CatalogItem], mappings: list[Mapping] | None = None, thresholds: Thresholds | None = None):
        self.items = [c.prepare() for c in catalog if c.active]
        self.by_code = {c.code: c for c in self.items}
        self.by_code_upper = {c.code.upper(): c for c in self.items}
        self.by_barcode: dict[str, CatalogItem] = {}
        for c in self.items:
            if c.barcode:
                self.by_barcode.setdefault(c.barcode.strip(), c)
            if c.code.isdigit() and len(c.code) >= 8:  # código del producto que es un GTIN/EAN
                self.by_barcode.setdefault(c.code, c)
        self.mappings = mappings or []
        self.t = thresholds or Thresholds()

    def match(self, line: LineInput, limit: int = 5) -> MatchResult:
        line_tokens = tokens(line.description)
        line_attrs = extract_attributes(line.description)

        # 1. Correspondencias confirmadas por el usuario
        if line.supplier_nit:
            key = normalized_key(line.description)
            for mp in self.mappings:
                if mp.supplier_nit != line.supplier_nit:
                    continue
                same_code = bool(line.supplier_code and mp.supplier_code and mp.supplier_code == line.supplier_code)
                if same_code or mp.description_key == key:
                    item = self.by_code.get(mp.siigo_code)
                    if item:
                        c = Candidate(item.code, item.name, 1.0, "exact", "mapping")
                        return MatchResult("exact", "mapping", c, [c])

        # 2. Código de barras exacto
        for code in filter(None, {line.barcode, line.supplier_code}):
            code = code.strip()
            if code.isdigit() and len(code) >= 8 and code in self.by_barcode:
                item = self.by_barcode[code]
                c = Candidate(item.code, item.name, 1.0, "exact", "barcode")
                return MatchResult("exact", "barcode", c, [c])

        scored: list[Candidate] = []
        for item in self.items:
            sim = name_similarity(line_tokens, item._tokens, line.description, item.name)
            method = "name"
            # 3. Mismo código en Siigo y en el proveedor: refuerza, pero no basta por sí solo.
            if line.supplier_code and item.code.upper() == line.supplier_code.strip().upper():
                sim = max(sim, min(1.0, sim + 0.25)) if sim >= 0.4 else sim
                method = "code"
            if sim < 0.3:
                continue
            assert item._attrs is not None
            conflicts, missing = compare_attributes(line_attrs, item._attrs)
            if not same_product_type(line_tokens, item._tokens):
                conflicts.append(f"tipo de producto: «{head_word(line_tokens)}» vs «{head_word(item._tokens)}»")
            if not conflicts and not missing and line_attrs.as_dict():
                # Todos los atributos críticos presentes coinciden: refuerzo moderado.
                sim = min(1.0, round(sim + 0.12, 4))
            level = "high" if sim >= self.t.high else "medium" if sim >= self.t.medium else "low"
            if method == "code" and sim >= self.t.high and not conflicts and not missing:
                level = "exact"
            if missing:
                level = _cap(level, "medium")
            if conflicts:
                level = "low"
            scored.append(Candidate(item.code, item.name, sim, level, method, conflicts, missing))

        scored.sort(key=lambda c: (LEVELS.index(c.level), c.score), reverse=True)
        top = scored[:limit]
        if not top:
            return MatchResult("low", None, None, [])
        best = top[0]
        level = best.level
        if len(top) > 1 and level in ("high", "exact") and top[1].level != "low" and best.score - top[1].score < self.t.ambiguity_gap:
            level = "medium"
        if level == "low":
            return MatchResult("low", None, None, top)
        return MatchResult(level, best.method, best, top)
