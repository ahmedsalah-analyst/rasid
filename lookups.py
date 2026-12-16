"""
lookups.py — columns whose values come from another table, and reference lists.

A "lookup" is a column like items.unit_id whose valid values are the ids of another
table (units.id); the user should see and type the readable label (units.name).
Rasid discovers them from the database's single-column foreign keys, then applies the
admin's adjustments from the setting "lookup_overrides":

    {"items.unit_id": {"table": "units", "id": "id", "label": "name"},   # add or change
     "items.legacy_code": null}                                           # ignore this FK

A "reference list" is a small table that other tables point to (units, currencies …).
They get their own management screen. The setting "reference_tables" can list them
explicitly; when it is null they are detected: every table that a foreign key points
to and that has at most three columns besides the audit columns.

All information comes from information_schema of the connected database and is
cached for a minute; settings changes take effect at the next refresh.
"""
from __future__ import annotations

import threading
import time

from sqlalchemy import text

import settings

_SYSTEM_COLS = {"created_at", "created_by", "updated_at", "updated_by", "is_deleted"}
_TEXT_TYPES = {"varchar", "char", "text", "tinytext", "mediumtext", "longtext", "enum"}
_MAX_REFERENCE_COLS = 3
_TTL = 60.0

_lock = threading.Lock()
_cache: dict = {}


def _engine():
    import db_conn
    return db_conn.get_engine()


def _cached(key, loader):
    with _lock:
        hit = _cache.get(key)
        if hit and time.monotonic() - hit[0] < _TTL:
            return hit[1]
    value = loader()
    with _lock:
        _cache[key] = (time.monotonic(), value)
    return value


def invalidate() -> None:
    with _lock:
        _cache.clear()


def _all_foreign_keys() -> list[tuple[str, str, str, str]]:
    """[(table, column, parent_table, parent_column)] for every single-column FK."""
    def load():
        engine = _engine()
        if engine is None:
            return []
        with engine.connect() as conn:
            rows = conn.execute(text(
                "SELECT TABLE_NAME, COLUMN_NAME, REFERENCED_TABLE_NAME, REFERENCED_COLUMN_NAME, CONSTRAINT_NAME "
                "FROM information_schema.KEY_COLUMN_USAGE "
                "WHERE TABLE_SCHEMA = DATABASE() AND REFERENCED_TABLE_NAME IS NOT NULL")).fetchall()
        by_constraint: dict = {}
        for t, c, pt, pc, name in rows:
            by_constraint.setdefault((t, name), []).append((t, c, pt, pc))
        return [cols[0] for cols in by_constraint.values() if len(cols) == 1]
    return _cached("fks", load)


def _columns(table: str) -> list[tuple[str, str]]:
    """[(column, data_type)] in table order."""
    def load():
        engine = _engine()
        if engine is None:
            return []
        with engine.connect() as conn:
            return [(r[0], (r[1] or "").lower()) for r in conn.execute(text(
                "SELECT COLUMN_NAME, DATA_TYPE FROM information_schema.COLUMNS "
                "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = :t ORDER BY ORDINAL_POSITION"),
                {"t": table})]
    return _cached(("cols", table), load)


def label_column(table: str, id_column: str) -> str:
    """The first text column of the table other than its id; the id itself if there is none."""
    for name, dtype in _columns(table):
        if name != id_column and name.lower() not in _SYSTEM_COLS and dtype in _TEXT_TYPES:
            return name
    return id_column


def _overrides() -> dict:
    try:
        return settings.get("lookup_overrides") or {}
    except Exception:
        return {}


def specs(table: str) -> list[dict]:
    """Lookup columns of one table: [{field, id, text, lk, lk_id, lk_label}].

    field/id = the column in this table, lk = the referenced table, lk_id its key column,
    lk_label the column shown to people. text is always None (kept for the callers that
    still understand the old "name stored next to the code" layout)."""
    found: dict = {}
    for t, col, pt, pc in _all_foreign_keys():
        if t == table:
            found[col] = {"table": pt, "id": pc, "label": None}
    for key, ov in _overrides().items():
        t, _, col = key.partition(".")
        if t != table or not col:
            continue
        if ov is None:
            found.pop(col, None)
        elif isinstance(ov, dict) and ov.get("table") and ov.get("id"):
            found[col] = {"table": ov["table"], "id": ov["id"], "label": ov.get("label")}
    out = []
    for col, ref in found.items():
        out.append({"field": col, "id": col, "text": None, "lk": ref["table"], "lk_id": ref["id"],
                    "lk_label": ref["label"] or label_column(ref["table"], ref["id"])})
    return out


def consumers(ref_table: str) -> list[dict]:
    """Every column that points at ref_table: [{main, id_col, text_col}]."""
    out, seen = [], set()
    tables = {t for t, *_ in _all_foreign_keys()} | {k.partition(".")[0] for k in _overrides()}
    for t in sorted(tables):
        for s in specs(t):
            if s["lk"] == ref_table and (t, s["id"]) not in seen:
                seen.add((t, s["id"]))
                out.append({"main": t, "id_col": s["id"], "text_col": None})
    return out


def reference_meta(ref_table: str) -> tuple[str | None, str | None]:
    """(id column, label column) of a reference list, from the lookups that point at it."""
    for c in consumers(ref_table):
        for s in specs(c["main"]):
            if s["id"] == c["id_col"]:
                return s["lk_id"], s["lk_label"]
    return None, None


def reference_tables() -> list[str]:
    explicit = None
    try:
        explicit = settings.get("reference_tables")
    except Exception:
        pass
    if isinstance(explicit, list):
        return sorted(str(t) for t in explicit)
    parents = {pt for _t, _c, pt, _pc in _all_foreign_keys()}
    small = []
    for t in parents:
        cols = [c for c, _ in _columns(t) if c.lower() not in _SYSTEM_COLS]
        if 0 < len(cols) <= _MAX_REFERENCE_COLS:
            small.append(t)
    return sorted(small)
