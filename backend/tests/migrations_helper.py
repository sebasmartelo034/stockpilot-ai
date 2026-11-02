"""Aplica todas las migraciones SQL en orden (para las pruebas contra PostgreSQL)."""
import importlib.util
import pathlib

VERSIONS = pathlib.Path(__file__).resolve().parents[1] / "migrations" / "versions"


def _load(path: pathlib.Path):
    spec = importlib.util.spec_from_file_location(f"mig_{path.stem}", path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader
    spec.loader.exec_module(mod)
    return mod


def all_upgrade_statements() -> list[str]:
    files = sorted(p for p in VERSIONS.glob("[0-9][0-9][0-9][0-9]_*.py"))
    first = _load(files[0])
    out: list[str] = []
    for f in files:
        out.extend(first.split_sql(_load(f).UPGRADE_SQL))
    return out
