"""
table_builder.py — جدول جديد من ملف Excel (للأدمن بس).

1) analyze(df): بيقرا الشيت ويقترح لكل عمود: اسم، نوع، هل هو مطلوب، وهل يتربط بجدول موجود.
   الربط بيتلقّى بطريقتين:
     • بالاسم  — العمود فيه أسماء موجودة في جدول تاني (مثلاً «كيلو» في جدول الوحدات)؛
                 راصد بيحوّل كل اسم للكود بتاعه ويخزّن الكود، فيبقى ربط حقيقي (Foreign Key).
     • بالكود  — العمود فيه أكواد جدول تاني بالظبط.
   الاقتراح بيتعلّم عليه لوحده بس لما يكون مؤكد: كل القيم موجودة، وبالاسم أو بأكواد نصية.
   أرقام صغيرة زي 1 و2 و3 ممكن تطابق أكواد بالصدفة، فبتتعرض كاحتمال من غير علامة.

2) create(df, spec): بيعمل الجدول وبيرفع الصفوف بنفس محرك الرفع (الكل أو لا شيء).
   لو أي صف فشل، الجدول الجديد بيتشال تاني ومفيش حاجة بتتساب نص نص.
"""
from __future__ import annotations

import datetime
import decimal
import hashlib
import math
import re

import pandas as pd
from sqlalchemy import text

import core
import db_conn
import lookups
from db_conn import q

KINDS = ("int", "decimal", "date", "datetime", "bool", "text", "longtext")
SYSTEM_COLUMNS = ("created_at", "created_by", "updated_at", "updated_by", "is_deleted")
MAX_COLUMNS = 200
_MAX_DISTINCT = 5000            # أعمدة فيها قيم مختلفة أكتر من كده مش بتتفحص للربط
_MAX_TARGET_ROWS = 100_000      # جداول أكبر من كده مش بتتقارن
_KEYISH = re.compile(r"(^id$|_id$|^code|code$|كود|الرقم|^رقم|^م$|serial|^no$|^sku)", re.IGNORECASE)
_TRUE = {"true", "yes", "y", "1", "نعم", "اه", "أه", "آه", "صح", "✓", "✔"}
_FALSE = {"false", "no", "n", "0", "لا", "لأ", "خطأ", "✗", "✘"}


class BuildError(ValueError):
    """غلط في اختيارات الأدمن — الرسالة بتتعرض له زي ما هي."""


# ── أسماء ─────────────────────────────────────────────────────────────────
def clean_name(header) -> str:
    """عنوان عمود/شيت → اسم صالح: حروف (عربي أو إنجليزي) وأرقام و _ ."""
    s = str(header or "").strip()
    s = re.sub(r"[\s\-./\\]+", "_", s)
    s = re.sub(r"[^\w]", "", s)
    s = re.sub(r"_+", "_", s).strip("_")
    if s and s[0].isdigit():
        s = "c_" + s
    return s[:64]


_NAME_RE = re.compile(r"^[^\W\d]\w{0,63}$")


def name_problem(name: str, kind: str = "column") -> str | None:
    if not name:
        return "الاسم فاضي"
    if not _NAME_RE.match(name):
        return (f"«{name}» مش اسم صالح — استخدم حروف وأرقام و _ بس، ويبدأ بحرف، "
                "ومن غير مسافات (64 حرف بالكتير)")
    if kind == "table":
        if core.is_system_table(name):
            return f"«{name}» اسم محجوز لراصد"
    elif name.lower() in SYSTEM_COLUMNS:
        return f"«{name}» اسم محجوز (راصد بيستخدمه لوحده) — غيّر اسم العمود"
    return None


# ── القيم ─────────────────────────────────────────────────────────────────
def _value(v):
    """قيمة الخلية بعد التنضيف، أو None لو فاضية."""
    v = db_conn.clean_value(v)
    if v is None or (isinstance(v, str) and not v.strip()):
        return None
    if isinstance(v, str):
        return v.strip()
    return v


def _norm(v) -> str:
    """شكل واحد للمقارنة: 12.0 = 12 = "12"، والإنجليزي من غير فرق كابيتال."""
    if isinstance(v, bool):
        return str(int(v))
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    if isinstance(v, decimal.Decimal) and v == v.to_integral_value():
        v = int(v)
    return str(v).strip().casefold()


def _as_text(v) -> str:
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    if isinstance(v, datetime.datetime):
        return v.strftime("%Y-%m-%d %H:%M:%S") if (v.hour or v.minute or v.second) else v.strftime("%Y-%m-%d")
    if isinstance(v, datetime.date):
        return v.strftime("%Y-%m-%d")
    return str(v)


def _is_num(v) -> bool:
    return isinstance(v, (int, float, decimal.Decimal)) and not isinstance(v, bool)


def detect_kind(values: list) -> str:
    if not values:
        return "text"
    if all(isinstance(v, bool) for v in values):
        return "bool"
    if all(_is_num(v) for v in values):
        if all(float(v).is_integer() for v in values if not (isinstance(v, float) and math.isnan(v))):
            return "int"
        return "decimal"
    if all(isinstance(v, (datetime.datetime, datetime.date)) for v in values):
        if all(not isinstance(v, datetime.datetime) or (v.hour, v.minute, v.second) == (0, 0, 0) for v in values):
            return "date"
        return "datetime"
    if all(isinstance(v, str) for v in values) and all(v.casefold() in _TRUE | _FALSE for v in values) \
            and len({v.casefold() for v in values}) <= 2 and not all(v in ("0", "1") for v in values):
        return "bool"
    longest = max(len(_as_text(v)) for v in values)
    return "longtext" if longest > 1000 else "text"


def sql_type(kind: str, values: list) -> str:
    """نوع العمود في القاعدة من النوع المختار + القيم (مساحة كفاية مع هامش)."""
    if kind == "int":
        nums = [int(float(v)) for v in values if _is_num(v)]
        big = any(abs(n) > 2_147_483_647 for n in nums)
        return "BIGINT" if big else "INT"
    if kind == "decimal":
        scale, digits = 2, 1
        for v in values:
            if not _is_num(v):
                continue
            d = decimal.Decimal(str(round(float(v), 6))).normalize()
            _sign, ds, exp = d.as_tuple()
            frac = max(0, -exp) if isinstance(exp, int) else 0
            scale = max(scale, min(frac, 6))
            digits = max(digits, len(ds) - frac if isinstance(exp, int) else len(ds))
        precision = min(38, max(18, digits + scale))
        return f"DECIMAL({precision},{scale})"
    if kind == "date":
        return "DATE"
    if kind == "datetime":
        return "DATETIME"
    if kind == "bool":
        return "TINYINT(1)"
    if kind == "longtext":
        return "TEXT"
    longest = max((len(_as_text(v)) for v in values), default=0)
    if longest > 1000:
        return "TEXT"
    size = max(50, int(math.ceil(longest * 1.5 / 10.0)) * 10)
    return f"VARCHAR({min(size, 1000)})"


# ── الجداول الموجودة (للربط) ──────────────────────────────────────────────
def _targets(conn) -> list[dict]:
    """الجداول اللي ممكن نربط بيها: مفتاح من عمود واحد، مش جداول راصد ولا مخفية، ومش ضخمة."""
    hidden = {t.lower() for t in core.hidden_tables()}
    rows = conn.execute(text(
        "SELECT t.TABLE_NAME, t.TABLE_ROWS, c.COLUMN_NAME, c.COLUMN_TYPE, c.CHARACTER_SET_NAME, c.COLLATION_NAME "
        "FROM information_schema.TABLES t "
        "JOIN information_schema.KEY_COLUMN_USAGE k ON k.TABLE_SCHEMA = t.TABLE_SCHEMA AND k.TABLE_NAME = t.TABLE_NAME "
        "  AND k.CONSTRAINT_NAME = 'PRIMARY' "
        "JOIN information_schema.COLUMNS c ON c.TABLE_SCHEMA = t.TABLE_SCHEMA AND c.TABLE_NAME = t.TABLE_NAME "
        "  AND c.COLUMN_NAME = k.COLUMN_NAME "
        "WHERE t.TABLE_SCHEMA = DATABASE() AND t.TABLE_TYPE = 'BASE TABLE'")).fetchall()
    by_table: dict = {}
    for t, nrows, col, ctype, cs, coll in rows:
        by_table.setdefault(t, []).append((nrows, col, ctype, cs, coll))
    out = []
    for t, cols in sorted(by_table.items()):
        if len(cols) != 1 or core.is_system_table(t) or t.lower() in hidden:
            continue
        nrows, col, ctype, cs, coll = cols[0]
        if (nrows or 0) > _MAX_TARGET_ROWS:
            continue
        label = lookups.label_column(t, col)
        out.append({"table": t, "key": col, "column_type": ctype, "charset": cs, "collation": coll,
                    "label": label if label != col else None})
    return out


def _target_values(conn, target: dict, cache: dict) -> dict:
    """{"keys": {norm: key}, "labels": {norm: key} — الأسماء المكررة بتتشال (مش هنعرف نختار)}"""
    t = target["table"]
    if t in cache:
        return cache[t]
    keys, labels, dup = {}, {}, set()
    cols = q(target["key"]) + (", " + q(target["label"]) if target["label"] else "")
    for row in conn.execute(text(f"SELECT {cols} FROM {q(t)} LIMIT {_MAX_TARGET_ROWS + 1}")):
        k = row[0]
        if k is None:
            continue
        keys[_norm(k)] = k
        if target["label"] and row[1] is not None and str(row[1]).strip():
            n = _norm(row[1])
            if n in labels and labels[n] != k:
                dup.add(n)
            labels[n] = k
    for n in dup:
        labels.pop(n, None)
    cache[t] = {"keys": keys, "labels": labels}
    return cache[t]


def _links_for(values: list, kind: str, targets: list, conn, cache: dict) -> list[dict]:
    distinct = {_norm(v) for v in values}
    if not distinct or len(distinct) > _MAX_DISTINCT or kind in ("date", "datetime", "bool", "decimal", "longtext"):
        return []
    found = []
    for tg in targets:
        tv = _target_values(conn, tg, cache)
        for by, pool in (("key", tv["keys"]), ("label", tv["labels"])):
            if not pool:
                continue
            hit = distinct & pool.keys()
            if not hit:
                continue
            coverage = len(hit) / len(distinct)
            # أرقام زي الكمية بتطابق جزء من أكواد أي جدول بالصدفة — للأرقام بنعرض التطابق الكامل بس
            if coverage < (1.0 if kind == "int" else 0.5):
                continue
            originals = {}
            for v in values:
                originals.setdefault(_norm(v), _as_text(v))
            missing = sorted(originals[n] for n in distinct - pool.keys())
            found.append({"table": tg["table"], "by": by, "key": tg["key"], "label": tg["label"],
                          "coverage": round(coverage, 3), "matched": len(hit), "distinct": len(distinct),
                          "missing": missing[:8], "missing_count": len(missing),
                          "sure": coverage == 1 and (by == "label" or kind == "text")})
    found.sort(key=lambda f: (-f["coverage"], f["by"] != "label", f["table"]))
    return found[:4]


# ── 1) التحليل ────────────────────────────────────────────────────────────
def _columns_of(df: pd.DataFrame) -> list[tuple[int, str, list]]:
    """[(index, header, non-blank values)] — بنشيل الأعمدة الفاضية تماماً اللي من غير عنوان."""
    out = []
    for i, col in enumerate(df.columns):
        header = "" if str(col).startswith("Unnamed:") else str(col).strip()
        vals = [x for x in (_value(v) for v in df.iloc[:, i].tolist()) if x is not None]
        if not header and not vals:
            continue
        out.append((i, header, vals))
    return out


def _clean_rows(df: pd.DataFrame) -> pd.DataFrame:
    return df.dropna(how="all").reset_index(drop=True)


def analyze(df: pd.DataFrame, sheet: str = "", existing: set | None = None) -> dict:
    df = _clean_rows(df)
    engine = db_conn.get_engine()
    if engine is None:
        raise BuildError("راصد مش متوصّل بقاعدة البيانات")
    cols = _columns_of(df)
    if not cols:
        raise BuildError("الشيت ده فاضي — اختار شيت فيه عناوين في أول صف وبيانات تحتها")
    if len(cols) > MAX_COLUMNS:
        raise BuildError(f"الشيت فيه {len(cols)} عمود — الحد الأقصى {MAX_COLUMNS}")
    existing = {t.lower() for t in (existing if existing is not None else db_conn.get_all_tables())}
    used, columns = set(), []
    with engine.connect() as conn:
        targets = _targets(conn)
        cache: dict = {}
        for i, header, vals in cols:
            kind = detect_kind(vals)
            name = clean_name(header) or f"column_{i + 1}"
            if name.lower() in SYSTEM_COLUMNS:
                name = name + "_1"
            base, n = name, 2
            while name.lower() in used:
                name = f"{base}_{n}"[:64]
                n += 1
            used.add(name.lower())
            blanks = len(df) - len(vals)
            distinct = {_norm(v) for v in vals}
            samples = []
            for v in vals:
                tv = _as_text(v)
                if tv not in samples:
                    samples.append(tv)
                if len(samples) == 3:
                    break
            columns.append({"index": i, "header": header or f"({i + 1})", "name": name, "kind": kind,
                            "blanks": blanks, "unique": blanks == 0 and len(distinct) == len(vals) and len(vals) > 0,
                            "samples": samples, "links": _links_for(vals, kind, targets, conn, cache)})
    pk = None
    for c in columns:
        if c["unique"] and c["kind"] in ("int", "text") and _KEYISH.search(c["header"] or c["name"]):
            pk = c["index"]
            break
    for c in columns:
        c["links"] = [] if c["index"] == pk else c["links"]
        c["required"] = c["index"] == pk
        c["link"] = next(({"table": l["table"], "by": l["by"]} for l in c["links"] if l["sure"]), None)
    suggestion = clean_name(sheet)
    if not suggestion or name_problem(suggestion, "table") or suggestion.lower() in existing:
        suggestion = ""
    return {"rows": len(df), "columns": columns, "pk": pk if pk is not None else "auto",
            "table": suggestion, "kinds": list(KINDS)}


# ── 2) الإنشاء ────────────────────────────────────────────────────────────
def _fk_name(table: str, column: str) -> str:
    return "rasid_fk_" + hashlib.sha1(f"{table}.{column}".encode("utf-8")).hexdigest()[:16]


def _to_bool(v):
    if isinstance(v, bool):
        return int(v)
    if _is_num(v) and float(v) in (0.0, 1.0):
        return int(float(v))
    s = str(v).strip().casefold()
    if s in _TRUE:
        return 1
    if s in _FALSE:
        return 0
    return v       # محرك الرفع هيقول إن القيمة مش صالحة


def plan(df: pd.DataFrame, spec: dict) -> dict:
    """يتحقق من اختيارات الأدمن ويجهّز {sql, data, table, rows} — من غير ما يغيّر أي حاجة."""
    df = _clean_rows(df)
    table = str(spec.get("table") or "").strip()
    problem = name_problem(table, "table")
    if problem:
        raise BuildError(problem)
    if table.lower() in {t.lower() for t in db_conn.get_all_tables()}:
        raise BuildError(f"فيه جدول اسمه «{table}» بالفعل — اختار اسم تاني")
    by_index = {i: (header, vals) for i, header, vals in _columns_of(df)}
    chosen = [c for c in (spec.get("columns") or []) if not c.get("skip")]
    if not chosen:
        raise BuildError("اختار عمود واحد على الأقل")
    pk_spec = spec.get("pk", "auto")
    names, defs, fks, rename, converters = set(), [], [], {}, {}
    pk_name = None
    engine = db_conn.get_engine()
    with engine.connect() as conn:
        targets = {t["table"]: t for t in _targets(conn)}
        cache: dict = {}
        for c in chosen:
            try:
                idx = int(c.get("index"))
            except (TypeError, ValueError):
                raise BuildError("عمود مش معروف") from None
            if idx not in by_index:
                raise BuildError("عمود مش موجود في الشيت")
            header, vals = by_index[idx]
            name = str(c.get("name") or "").strip()
            problem = name_problem(name)
            if problem:
                raise BuildError(problem)
            if name.lower() in names:
                raise BuildError(f"الاسم «{name}» متكرر — كل عمود لازم يبقى ليه اسم مختلف")
            names.add(name.lower())
            kind = c.get("kind") if c.get("kind") in KINDS else "text"
            is_pk = pk_spec != "auto" and str(pk_spec) == str(idx)
            required = bool(c.get("required")) or is_pk
            label = header or name
            if required and len(vals) < len(df):
                raise BuildError(f"العمود «{label}» فيه {len(df) - len(vals)} خانة فاضية — "
                                 "املاهم في الملف، أو شيل علامة «لازم يتملى»")
            if is_pk:
                seen, dups = set(), []
                for v in vals:
                    n = _norm(v)
                    if n in seen and len(dups) < 5:
                        dups.append(_as_text(v))
                    seen.add(n)
                if dups:
                    raise BuildError(f"العمود «{label}» فيه قيم متكررة ({'، '.join(dups)}) — "
                                     "مينفعش يبقى هو اللي بيميّز كل صف")
                pk_name = name
            link = c.get("link") or None
            if link:
                tg = targets.get(link.get("table"))
                if not tg:
                    raise BuildError(f"الجدول «{link.get('table')}» مش متاح للربط")
                by = "label" if link.get("by") == "label" and tg["label"] else "key"
                pool = _target_values(conn, tg, cache)["keys" if by == "key" else "labels"]
                missing = sorted({_as_text(v) for v in vals if _norm(v) not in pool})
                if missing:
                    raise BuildError(f"العمود «{label}» فيه قيم مش موجودة في جدول «{tg['table']}»: "
                                     f"{'، '.join(missing[:10])}{' …' if len(missing) > 10 else ''} — "
                                     f"ضيفهم في «{tg['table']}» الأول، أو شيل الربط")
                col_sql = tg["column_type"].upper()
                if tg["charset"]:
                    col_sql += f" CHARACTER SET {tg['charset']} COLLATE {tg['collation']}"
                converters[name] = ("map", pool)
                fks.append(f"CONSTRAINT {q(_fk_name(table, name))} FOREIGN KEY ({q(name)}) "
                           f"REFERENCES {q(tg['table'])} ({q(tg['key'])}) ON UPDATE CASCADE ON DELETE RESTRICT")
            else:
                col_sql = sql_type(kind, vals)
                if kind in ("text", "longtext"):
                    converters[name] = ("text", None)
                elif kind == "bool":
                    converters[name] = ("bool", None)
            defs.append(f"{q(name)} {col_sql} {'NOT NULL' if required else 'NULL'}")
            rename[idx] = name
        if pk_spec != "auto" and pk_name is None:
            raise BuildError("العمود اللي بيميّز كل صف لازم يكون من الأعمدة اللي هتتعمل")
    if pk_name is None:
        pk_name = next(n for n in ("id", "row_id", "rasid_row_id") if n not in names)
        defs.insert(0, f"{q(pk_name)} INT NOT NULL AUTO_INCREMENT")
    defs += ["`created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP", "`created_by` INT NULL",
             "`updated_at` DATETIME NULL", "`updated_by` INT NULL", f"PRIMARY KEY ({q(pk_name)})"] + fks
    sql = f"CREATE TABLE {q(table)} (\n  " + ",\n  ".join(defs) + "\n) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4"

    data = pd.DataFrame({name: df.iloc[:, idx].tolist() for idx, name in rename.items()})
    for name, (how, pool) in converters.items():
        def conv(v, how=how, pool=pool):
            v = _value(v)
            if v is None:
                return None
            if how == "map":
                return pool.get(_norm(v), v)
            if how == "bool":
                return _to_bool(v)
            return _as_text(v)
        data[name] = data[name].map(conv).astype(object)
    return {"table": table, "sql": sql, "data": data, "rows": len(data), "pk": pk_name}


def create(df: pd.DataFrame, spec: dict, user_id=None, username: str = "", ip=None) -> dict:
    """يعمل الجدول ويرفع الصفوف. لو الرفع فشل الجدول بيتشال، والنتيجة فيها الصفوف اللي فشلت."""
    p = plan(df, spec)
    table, engine = p["table"], db_conn.get_engine()
    try:
        with engine.begin() as conn:
            conn.execute(text(p["sql"]))
    except Exception as e:
        core.logger.warning("create table %s failed: %s", table, e)
        raise BuildError(f"القاعدة رفضت عمل الجدول: {db_conn._friendly_row_error(e)}") from e
    db_conn.invalidate_table_info()
    lookups.invalidate()
    try:
        if p["rows"]:
            res = db_conn.upload_dataframe_to_table(p["data"], table, created_by=user_id, username=username,
                                                    ip=ip, mode="all")
        else:
            res = {"success": True, "inserted": 0}
    except Exception:
        _drop(table)
        raise
    if not res.get("success"):
        _drop(table)
        return {"success": False, "message": res.get("message") or "الرفع فشل",
                "failed_rows": (res.get("failed_rows") or [])[:50], "table": table}
    db_conn.log_activity(user_id, username, table, "CREATE", int(res.get("inserted") or 0), "success",
                         f"جدول جديد من ملف Excel ({p['rows']} صف)", ip=ip)
    core.logger.info("TABLE_CREATED %s rows=%s by=%s", table, res.get("inserted"), username)
    return {"success": True, "table": table, "rows": int(res.get("inserted") or 0), "pk": p["pk"]}


def _drop(table: str) -> None:
    try:
        with db_conn.get_engine().begin() as conn:
            conn.execute(text(f"DROP TABLE IF EXISTS {q(table)}"))
    except Exception as e:      # noqa: BLE001
        core.logger.error("could not remove the half-made table %s: %s", table, e)
    db_conn.invalidate_table_info()
    lookups.invalidate()
