# ══════════════════════════════════════════════════════════════
# db_conn.py  —  الاتصال بالقاعدة + قراءة بنية الجداول + محرك الرفع من Excel
# ══════════════════════════════════════════════════════════════
"""
الاتصال: pool واحد للبرنامج كله، إعداداته من settings.db_connection().
كل اتصال جديد بياخد sql_mode صارم (القيمة الغلط بترفض بدل ما تتقص أو تبقى صفر)،
وكل مرة الاتصال يطلع من الـ pool متغيرات "مين الفاعل" (@app_user …) بتتصفّر عشان
سجل التعديلات مايتنسبش للمستخدم اللي قبله.

بنية الجداول: table_info() بتقرا information_schema مرة وتكاشها ثواني. لو القراءة فشلت
بترمي MetadataError — عمرها ما بترجع "مفيش أعمدة" كأنها إجابة، عشان القرار اللي مبني
عليها (مثلاً: حذف قابل للاسترجاع ولا نهائي) مايتاخدش على معلومة غلط.

مفتاح الصف: كل أعمدة الـ Primary Key (مش أول عمود بس). القيمة اللي بتتبعت للـ API
بتبقى قيمة واحدة لو المفتاح عمود واحد، أو {عمود: قيمة} لو المفتاح أكتر من عمود.

الرفع من Excel (إضافة/تعديل/حذف) بيشتغل بطريقتين:
    mode="all"         الكل أو لا شيء: لو صف واحد فيه مشكلة مفيش حاجة بتتحفظ،
                       والرد بيرجع كل الصفوف اللي فيها مشاكل بأسبابها (الافتراضي).
    mode="valid_only"  الصفوف السليمة بس بتتحفظ، والباقي يرجع بأسبابه.
في التعديل: الخلية الفاضية معناها "سيب القيمة القديمة"، والقيمة اللي مش مفهومة (تاريخ
أو رقم غلط) بتوقف الصف — عمرها ما بتتحفظ فاضية من غير ما حد يعرف.
"""
import json
import logging
import re
import threading
import time
import uuid
import urllib.parse

import numpy as np
import pandas as pd
from sqlalchemy import create_engine, event, text
from sqlalchemy.pool import QueuePool

try:
    import pymysql  # noqa: F401 — مطلوبة لـ SQLAlchemy dialect "mysql+pymysql"
    _PYMYSQL_AVAILABLE = True
except ImportError:
    _PYMYSQL_AVAILABLE = False

import settings

logger = logging.getLogger(__name__)
logger.addHandler(logging.NullHandler())

# جداول راصد نفسه (كلها بتبدأ بـ rasid_) — مش جداول الشركة
AUDIT_TABLE = "rasid_audit_log"

STRICT_SQL_MODE = ("STRICT_ALL_TABLES,NO_ZERO_IN_DATE,NO_ZERO_DATE,"
                   "ERROR_FOR_DIVISION_BY_ZERO,NO_ENGINE_SUBSTITUTION")


# ── إعدادات الاتصال: مصدر واحد هو settings.db_connection() ──
# (متغيرات البيئة RASID_DB_* أو config.json في مجلد البيانات). مفيش قيم افتراضية
# لسيرفر معيّن: لو مفيش إعداد، get_engine() بترجع None والبرنامج يشتغل "غير متصل".
def connection_params() -> dict | None:
    return settings.db_connection()


# ══════════════════════════════════════════════════════════════
# Engine
# ══════════════════════════════════════════════════════════════
_engines: dict = {}
_engines_lock = threading.Lock()
_CHUNK_SIZE = 500


def _build_engine(c: dict):
    if not _PYMYSQL_AVAILABLE:
        raise RuntimeError("pymysql غير متاح — لازم تتثبت عشان تتصل بـ MySQL.")
    usr = urllib.parse.quote_plus(c["user"] or "")
    pwd = urllib.parse.quote_plus(c["password"] or "")
    url = f"mysql+pymysql://{usr}:{pwd}@{c['host']}:{c['port']}/{c['database']}?charset=utf8mb4"
    # pool واحد للبرنامج كله — كفاية لـ 8 خيوط waitress
    engine = create_engine(url, poolclass=QueuePool, pool_size=10, max_overflow=10,
                           pool_timeout=20, pool_recycle=1800, pool_pre_ping=True)

    @event.listens_for(engine, "connect")
    def _strict_mode(dbapi_conn, _record):
        cur = dbapi_conn.cursor()
        try:
            cur.execute(f"SET SESSION sql_mode = '{STRICT_SQL_MODE}'")
        finally:
            cur.close()

    @event.listens_for(engine, "checkout")
    def _reset_actor(dbapi_conn, _record, _proxy):
        # الاتصال ده ممكن يكون اتستخدم قبل كده لمستخدم تاني: نصفّر "مين الفاعل"
        cur = dbapi_conn.cursor()
        try:
            cur.execute("SET @app_user = NULL, @app_user_id = NULL, @app_ip = NULL, @app_batch = NULL")
        finally:
            cur.close()

    return engine


def get_engine(*_ignored, **_ignored_kw):
    """الـ engine المشترك للقاعدة المُعدّة، أو None لو راصد لسه مش متوصّل بقاعدة.
    (الباراميترات القديمة server/database/user_id متجاهلة — للتوافق مع النداءات القديمة.)"""
    c = connection_params()
    if not c:
        return None
    key = (c["host"], c["port"], c["database"], c["user"])
    with _engines_lock:
        if key in _engines:
            return _engines[key]
        try:
            engine = _build_engine(c)
        except Exception as e:
            logger.error("ENGINE CREATION ERROR (%s:%s/%s): %s", c["host"], c["port"], c["database"], e)
            return None
        _engines[key] = engine
        return engine


def dispose_all_engines():
    """تصريف كل الـ engines (عند إغلاق البرنامج أو بعد تغيير إعدادات الاتصال)."""
    with _engines_lock:
        engines_copy = list(_engines.values())
        _engines.clear()
    for eng in engines_copy:
        try:
            eng.dispose()
        except Exception as e:
            logger.error("dispose_all_engines error: %s", e)
    invalidate_table_info()


def check_connection() -> None:
    """يتأكد إن القاعدة المُعدّة بترد فعلاً (اتصال جديد، من غير الـ pool). يرفع الخطأ الحقيقي."""
    c = connection_params()
    if not c:
        raise RuntimeError("راصد لسه مش متوصّل بقاعدة بيانات")
    test_connection(c["host"], c["database"], c["user"], c["password"], c["port"])


def test_connection(server: str, database: str, username: str = "", password: str = "", port=None) -> None:
    """يتحقق من الاتصال بسيرفر MySQL مباشرة، من غير ما يلوّث الـ pool. يرفع الخطأ بالسبب لو فشل."""
    if not _PYMYSQL_AVAILABLE:
        raise RuntimeError("pymysql غير متاح — لازم تتثبت عشان تتصل بـ MySQL.")
    conn = pymysql.connect(host=server, port=port or 3306, user=username, password=password,
                           database=database, connect_timeout=10)
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT 1")
    finally:
        conn.close()


def _set_audit_user(conn, user_id=None, username: str = None, ip=None, batch_id=None):
    """يبلّغ triggers الأوديت بسياق العملية على نفس الاتصال قبل تنفيذ الـ DML
    (@app_user / @app_user_id / @app_ip / @app_batch). لازم يتنادى جوّه نفس المعاملة."""
    who = username or (f"id:{user_id}" if user_id is not None else "app")
    conn.exec_driver_sql("SET @app_user = %s, @app_user_id = %s, @app_ip = %s, @app_batch = %s",
                         (who, user_id, ip, batch_id))


# ══════════════════════════════════════════════════════════════
# بنية الجداول (information_schema) — بترمي MetadataError عند أي فشل
# ══════════════════════════════════════════════════════════════
class MetadataError(RuntimeError):
    """تعذّر قراءة بنية الجدول من القاعدة — العملية لازم تقف."""


class InvalidTableError(ValueError):
    """اسم الجدول مش موجود فعلياً في القاعدة — يمنع حقن SQL عن طريق حقل الـ table."""


_INFO_TTL = 10.0
_info_cache: dict = {}
_info_lock = threading.Lock()

_NUMERIC_DB_TYPES = {"int", "bigint", "smallint", "tinyint", "mediumint", "decimal", "numeric", "float", "double"}
_INT_DB_TYPES = {"int", "bigint", "smallint", "tinyint", "mediumint"}
_DATE_DB_TYPES = {"date", "datetime", "timestamp"}

# أعمدة بيملاها البرنامج/القاعدة بنفسها — مش بتتاخد من ملف Excel أبداً
_SYSTEM_COLS = {"created_at", "updated_at", "created_by", "updated_by"}


def invalidate_table_info(table: str = None) -> None:
    with _info_lock:
        if table is None:
            _info_cache.clear()
        else:
            _info_cache.pop(table, None)


def table_info(table_name: str) -> dict:
    """{"columns": [أسماء بالترتيب], "meta": {اسم صغير: {...}}, "pk": [أعمدة المفتاح بالترتيب]}"""
    with _info_lock:
        hit = _info_cache.get(table_name)
        if hit and time.monotonic() - hit[0] < _INFO_TTL:
            return hit[1]
    engine = get_engine()
    if engine is None:
        raise MetadataError("لا يوجد اتصال بقاعدة البيانات")
    try:
        with engine.connect() as conn:
            rows = conn.execute(text(
                "SELECT COLUMN_NAME, DATA_TYPE, COLUMN_TYPE, IS_NULLABLE, COLUMN_DEFAULT, EXTRA "
                "FROM information_schema.COLUMNS WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = :t "
                "ORDER BY ORDINAL_POSITION"), {"t": table_name}).fetchall()
            pk = [r[0] for r in conn.execute(text(
                "SELECT COLUMN_NAME FROM information_schema.KEY_COLUMN_USAGE "
                "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = :t AND CONSTRAINT_NAME = 'PRIMARY' "
                "ORDER BY ORDINAL_POSITION"), {"t": table_name})]
    except Exception as e:
        logger.error("table_info(%s) failed: %s", table_name, e)
        raise MetadataError(f"تعذّر قراءة بنية الجدول «{table_name}» من القاعدة — جرّب تاني") from e
    if not rows:
        raise MetadataError(f"الجدول «{table_name}» مش موجود أو مالوش أعمدة")
    meta = {}
    for name, dtype, ctype, nullable, default, extra in rows:
        exu = (extra or "").upper()
        meta[name.lower()] = {
            "name": name, "type": (dtype or "").lower(), "column_type": (ctype or "").lower(),
            "nullable": nullable == "YES", "has_default": default is not None,
            "auto": "AUTO_INCREMENT" in exu, "generated": "GENERATED" in exu,
        }
    info = {"columns": [r[0] for r in rows], "meta": meta, "pk": pk}
    with _info_lock:
        _info_cache[table_name] = (time.monotonic(), info)
    return info


def get_table_columns(table_name: str) -> set:
    return set(table_info(table_name)["meta"])


def get_primary_key_columns(table_name: str) -> list:
    return list(table_info(table_name)["pk"])


def get_primary_key(table_name: str):
    """أول عمود في المفتاح — للعرض بس. لأي WHERE استخدم get_primary_key_columns + key_where."""
    pk = get_primary_key_columns(table_name)
    return pk[0] if pk else None


def _cols_where(table_name, pred) -> set:
    return {k for k, m in table_info(table_name)["meta"].items() if pred(m)}


def get_computed_columns(table_name: str) -> list:
    return sorted(_cols_where(table_name, lambda m: m["generated"]))


def get_numeric_columns(table_name: str) -> set:
    return _cols_where(table_name, lambda m: m["type"] in _NUMERIC_DB_TYPES)


def get_int_columns(table_name: str) -> set:
    return _cols_where(table_name, lambda m: m["type"] in _INT_DB_TYPES)


def get_bool_columns(table_name: str) -> set:
    return _cols_where(table_name, lambda m: m["column_type"].replace(" ", "") == "tinyint(1)")


def get_date_columns(table_name: str) -> set:
    return _cols_where(table_name, lambda m: m["type"] in _DATE_DB_TYPES)


def get_required_columns(table_name: str) -> set:
    """أعمدة NOT NULL لازم تتملّى: من غير قيمة افتراضية، مش تلقائية، مش محسوبة."""
    return _cols_where(table_name, lambda m: not m["nullable"] and not m["has_default"]
                       and not m["auto"] and not m["generated"])


def get_all_tables() -> list:
    """كل الجداول (BASE TABLE) في القاعدة — بدون فلتر صلاحيات. قائمة فاضية لو مفيش اتصال."""
    engine = get_engine()
    if engine is None:
        return []
    try:
        with engine.connect() as conn:
            return sorted(r[0] for r in conn.execute(text(
                "SELECT TABLE_NAME FROM information_schema.TABLES "
                "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_TYPE = 'BASE TABLE'")))
    except Exception as e:
        logger.error("get_all_tables error: %s", e)
        return []


def _assert_valid_table(table_name: str) -> str:
    """يتحقق إن الجدول موجود فعلاً (case-insensitive) قبل ما اسمه يدخل أي SQL، ويرجّع اسمه الحقيقي."""
    lookup = {t.lower(): t for t in get_all_tables()}
    key = (table_name or "").strip().lower()
    if key not in lookup:
        raise InvalidTableError("Invalid table.")
    return lookup[key]


def get_foreign_keys(table_name: str):
    """[(child_col, parent_table, parent_col)] لكل FK على الجدول."""
    engine = get_engine()
    if engine is None:
        return []
    try:
        with engine.connect() as conn:
            rows = conn.execute(text(
                "SELECT column_name, referenced_table_name, referenced_column_name "
                "FROM information_schema.key_column_usage "
                "WHERE table_schema = DATABASE() AND table_name = :t "
                "AND referenced_table_name IS NOT NULL"), {"t": table_name}).fetchall()
        return [(r[0], r[1], r[2]) for r in rows]
    except Exception as e:
        logger.error("get_foreign_keys error (%s): %s", table_name, e)
        return []


# ══════════════════════════════════════════════════════════════
# مفتاح الصف (كل أعمدة الـ Primary Key)
# ══════════════════════════════════════════════════════════════
class RowKeyError(ValueError):
    """قيمة المفتاح ناقصة أو مش مطابقة لأعمدة المفتاح."""


def _quote(_engine_or_none, name: str) -> str:
    """اسم identifier بين backticks (بنضاعف ` بس — الـ % بتفضل زي ما هي لأننا بنستخدم text() + bound params)."""
    return "`" + str(name).replace("`", "``") + "`"


def q(name: str) -> str:
    return _quote(None, name)


def key_where(pk_cols: list, key, prefix: str = "k") -> tuple[str, dict]:
    """(شرط WHERE, params) يحدّد صف واحد بكل أعمدة المفتاح.
    key: قيمة واحدة لو المفتاح عمود واحد، أو dict {عمود: قيمة} (أي مفتاح)."""
    if not pk_cols:
        raise RowKeyError("الجدول ده مفيهوش Primary Key")
    if isinstance(key, dict):
        lower = {str(k).lower(): v for k, v in key.items()}
        vals = []
        for c in pk_cols:
            if c.lower() not in lower or lower[c.lower()] in (None, ""):
                raise RowKeyError(f"مفتاح الصف ناقص: عمود «{c}»")
            vals.append(lower[c.lower()])
    else:
        if len(pk_cols) != 1:
            raise RowKeyError("مفتاح الجدول ده أكتر من عمود — لازم تبعت قيمة كل عمود")
        if key is None or key == "":
            raise RowKeyError("مفتاح الصف مطلوب")
        vals = [key]
    parts, params = [], {}
    for i, (c, v) in enumerate(zip(pk_cols, vals)):
        parts.append(f"{q(c)} = :{prefix}{i}")
        params[f"{prefix}{i}"] = v
    return " AND ".join(parts), params


def key_of(row: dict, pk_cols: list):
    """مفتاح صف (من dict القيم) بنفس الشكل اللي الـ API بيقبله."""
    if len(pk_cols) == 1:
        return _json_safe_val(row.get(pk_cols[0]))
    return {c: _json_safe_val(row.get(c)) for c in pk_cols}


def key_to_text(key, pk_cols: list) -> str:
    """المفتاح كنص لعمود pk_value في السجل: القيمة نفسها، أو JSON لو المفتاح مركّب."""
    if len(pk_cols) == 1:
        return str(key[pk_cols[0]] if isinstance(key, dict) else key)
    d = key if isinstance(key, dict) else {}
    return json.dumps({c: d.get(c) for c in pk_cols}, ensure_ascii=False, default=str)


def key_from_text(pk_value: str, pk_cols: list):
    """عكس key_to_text — ويفهم كمان صيغة triggers القديمة ('a||b') للمفاتيح المركّبة."""
    if len(pk_cols) == 1:
        return pk_value
    try:
        d = json.loads(pk_value)
        if isinstance(d, dict):
            return d
    except (TypeError, ValueError):
        pass
    parts = str(pk_value).split("||")
    if len(parts) != len(pk_cols):
        raise RowKeyError(f"مش قادر أفهم مفتاح الصف «{pk_value}»")
    return dict(zip(pk_cols, parts))


# ══════════════════════════════════════════════════════════════
# Value utilities
# ══════════════════════════════════════════════════════════════
def normalize_columns(columns) -> set:
    return {str(col).strip().lower() for col in columns}


def clean_value(val):
    """قيم NumPy/pandas → أنواع بايثون عادية. أي قيمة فاضية (None/NaN/NaT/pd.NA) → None."""
    if val is None:
        return None
    try:
        if pd.isna(val):
            return None
    except (TypeError, ValueError):
        pass
    if isinstance(val, pd.Timestamp):
        return val.to_pydatetime()
    if isinstance(val, np.integer):
        return int(val)
    if isinstance(val, np.floating):
        return float(val)
    if isinstance(val, np.bool_):
        return bool(val)
    if isinstance(val, np.ndarray):
        return val.item()
    return val


def _json_safe_val(v):
    """قيمة صالحة للـ JSON: رقم/نص/None، والتاريخ ISO."""
    import datetime as _dt
    import decimal as _dec
    v = clean_value(v)
    if v is None or isinstance(v, (int, float, str, bool)):
        return v
    if isinstance(v, _dec.Decimal):
        return float(v)
    if isinstance(v, (_dt.date, _dt.datetime)):
        return v.isoformat()
    return str(v)


def _friendly_row_error(e):
    """رسالة عربي مختصرة لسبب فشل الصف."""
    m = str(getattr(e, "orig", None) or e or "")
    low = m.lower()
    if "incorrect integer value" in low or ("truncated" in low and "integer" in low):
        return "قيمة مش رقم صحيح (فيها كسور أو نص) في عمود INT"
    if "incorrect decimal value" in low:
        return "قيمة رقمية غلط"
    if "incorrect date" in low or "incorrect datetime" in low:
        return "تاريخ غلط"
    if "cannot be null" in low or "doesn't have a default value" in low:
        mc = re.search(r"(?:column|field)\s+'([^']+)'", m, re.IGNORECASE)
        col = mc.group(1) if mc else ""
        return f"عمود «{col}» مطلوب وسايبه فاضي" if col else "عمود مطلوب سايبه فاضي"
    if "foreign key constraint fails" in low:
        fk = re.search(r"FOREIGN KEY \(`([^`]+)`\) REFERENCES `([^`]+)`", m)
        if fk:
            return (f"القيمة في «{fk.group(1)}» مش موجودة في جدول «{fk.group(2)}» — "
                    f"ارفع/راجع «{fk.group(2)}» الأول")
        return "قيمة بتشير لصف مش موجود في جدول مرتبط (Foreign Key)"
    if "duplicate entry" in low:
        mk = re.search(r"for key '([^']+)'", m)
        key = mk.group(1).split(".")[-1] if mk else ""
        if key.upper() == "PRIMARY":
            return "مفتاح Primary Key متكرر — الصف موجود قبل كده"
        return f"الصف موجود بالفعل (قيد فريد: {key}) — لو عايز تعدّله استخدم Update بدل Insert"
    if "data too long" in low:
        return "قيمة أطول من الطول المسموح للعمود"
    if "out of range" in low:
        return "قيمة خارج المدى المسموح"
    return m.split("\n")[0][:160]


def _is_blank(v) -> bool:
    if v is None:
        return True
    try:
        if pd.isna(v):
            return True
    except (TypeError, ValueError):
        pass
    return isinstance(v, str) and v.strip() == ""


def _date_blank(v) -> bool:
    """قيمة تاريخ فاضية؟ يشمل الفاضي و 0 (اللي بيتفسّر غلط 1970-01-01) و 0000-00-00."""
    if _is_blank(v):
        return True
    if isinstance(v, str) and v.strip() in ("0", "0000-00-00", "00/00/0000"):
        return True
    if isinstance(v, (int, float)) and not isinstance(v, bool) and v == 0:
        return True
    return False


def _convert_cell(v, meta):
    """(قيمة جاهزة للقاعدة, ok). ok=False لو الخلية فيها قيمة مش مفهومة لنوع العمود."""
    if _is_blank(v):
        return None, True
    dtype = meta["type"]
    if dtype in _DATE_DB_TYPES:
        if _date_blank(v):
            return None, True
        if isinstance(v, (pd.Timestamp,)) or hasattr(v, "year"):
            return clean_value(pd.Timestamp(v)), True
        ts = pd.to_datetime(str(v).strip(), errors="coerce", dayfirst=True)
        return (None, False) if pd.isna(ts) else (ts.to_pydatetime(), True)
    if dtype in _NUMERIC_DB_TYPES:
        if meta["column_type"].replace(" ", "") == "tinyint(1)" and isinstance(v, str):
            low = v.strip().lower()
            if low in ("true", "false"):
                return (1 if low == "true" else 0), True
        if isinstance(v, (bool, np.bool_)):
            return int(v), True
        if isinstance(v, (int, float, np.integer, np.floating)):
            num = clean_value(v)
        else:
            try:
                num = float(str(v).replace(",", "").strip())
            except ValueError:
                return None, False
        if dtype in _INT_DB_TYPES:
            if float(num) != int(float(num)):
                return None, False
            return int(float(num)), True
        return num, True
    return clean_value(v), True


def _excel_value_text(v) -> str:
    v = _json_safe_val(v)
    return "" if v is None else str(v)


# ══════════════════════════════════════════════════════════════
# سجل العمليات — صف ملخّص source='app' في rasid_audit_log
# ══════════════════════════════════════════════════════════════
def log_activity(user_id, username: str, table_name: str, operation: str,
                 rows_affected: int, status: str, error_msg: str = None, ip=None, batch_id=None):
    """يسجّل ملخّص العملية (حتى لو فشلت). batch_id بيربطه بتفاصيل الصفوف."""
    engine = get_engine()
    if engine is None:
        return
    try:
        with engine.begin() as conn:
            conn.execute(text(
                f"INSERT INTO {AUDIT_TABLE} "
                "(source, batch_id, table_name, operation, rows_affected, status, error_msg, "
                " user_id, changed_by, ip_address, changed_at) "
                "VALUES ('app', :batch_id, :table_name, :operation, :rows_affected, :status, "
                ":error_msg, :user_id, :changed_by, :ip, NOW())"
            ), {"batch_id": batch_id, "table_name": table_name,
                "operation": (operation or "").upper(), "rows_affected": rows_affected,
                "status": status, "error_msg": (error_msg or None) and str(error_msg)[:2000],
                "user_id": user_id, "changed_by": username or "", "ip": ip})
    except Exception as e:
        logger.error("log_activity error: %s", e)


def _has_triggers(table_name) -> bool:
    """هل الجدول عليه triggers أوديت؟ لو مفيش بنكتب تفاصيل الصفوف بنفسنا عشان التراجع يشتغل."""
    engine = get_engine()
    if engine is None:
        return True
    try:
        with engine.connect() as conn:
            n = conn.execute(text(
                "SELECT COUNT(*) FROM information_schema.TRIGGERS "
                "WHERE TRIGGER_SCHEMA = DATABASE() AND EVENT_OBJECT_TABLE = :t"), {"t": table_name}).scalar()
        return bool(n)
    except Exception:
        return True   # في الشك: نعتبر فيه triggers فما نكتبش تفاصيل مكررة


def _write_row_audits(conn, table_name, operation, records, batch_id, user_id, username, ip):
    """صف audit تفصيلي (pk_value + changes) لكل صف — عشان التراجع يعرف يعكس العملية."""
    for rec in records:
        conn.execute(text(
            f"INSERT INTO {AUDIT_TABLE} (table_name, operation, pk_value, changes, source, batch_id, "
            "rows_affected, status, changed_by, user_id, ip_address, changed_at) "
            "VALUES (:t, :op, :pk, :ch, 'app', :b, 1, 'success', :by, :uid, :ip, NOW())"
        ), {"t": table_name, "op": operation, "pk": rec.get("pk"),
            "ch": json.dumps(rec["changes"], ensure_ascii=False, default=str),
            "b": batch_id, "by": username, "uid": user_id, "ip": ip})


# ══════════════════════════════════════════════════════════════
# محرك الرفع من Excel
# ══════════════════════════════════════════════════════════════
MODES = ("all", "valid_only")
_MAX_FAILED_REPORT = 500   # سقف الصفوف الفاشلة المرجّعة عشان المتصفح مايعلّقش
_SYSTEMIC_ABORT = 300      # أول 300 صف كلهم فشلوا وصفر نجح = مشكلة عامة → نوقف بدري


def _result(ok, message, total, failed_rows=None, **counts):
    r = {"success": bool(ok), "message": message, "total": total, "failed": len(failed_rows or []),
         "failed_rows": (failed_rows or [])[:_MAX_FAILED_REPORT]}
    r.update(counts)
    return r


def _df_cols(df) -> dict:
    """{اسم صغير: اسم عمود الملف}"""
    return {str(c).strip().lower(): c for c in df.columns}


def _failed(row_src: dict, line: int, reason: str) -> dict:
    rec = {str(k): _json_safe_val(v) for k, v in row_src.items()}
    rec["سطر الإكسيل"] = line
    rec["سبب الفشل"] = reason
    return rec


def _prepare_rows(df, info, cols_lower, *, for_update: bool):
    """بيحوّل صفوف الملف لقيم القاعدة حسب نوع كل عمود.
    يرجّع [(line, src_row, {col_lower: value}, empty_cols, reason_or_None)]."""
    meta = info["meta"]
    fcols = _df_cols(df)
    out = []
    for pos, src in enumerate(df.to_dict("records")):
        line = pos + 2   # سطر الإكسيل (سطر 1 = العناوين)
        values, empty, bad = {}, set(), []
        for cl in cols_lower:
            raw = src.get(fcols[cl])
            if _is_blank(raw):
                empty.add(cl)
                values[cl] = None
                continue
            v, ok = _convert_cell(raw, meta[cl])
            if not ok:
                bad.append(f"«{_excel_value_text(raw)}» مش قيمة صالحة لعمود {meta[cl]['name']} ({meta[cl]['type']})")
            elif v is None and meta[cl]["type"] in _DATE_DB_TYPES:
                empty.add(cl)
                values[cl] = None
            else:
                values[cl] = v
        out.append((line, src, values, empty, "؛ ".join(bad) if bad else None))
    return out


def upload_dataframe_to_table(df, table_name: str, created_by=None, username: str = None,
                              progress_callback=None, log_callback=None, ip=None, mode: str = "all"):
    """إضافة صفوف الملف للجدول. mode: "all" (الكل أو لا شيء) أو "valid_only"."""
    _log = log_callback or (lambda m: None)
    _prog = progress_callback or (lambda v: None)
    if mode not in MODES:
        raise ValueError(f"mode غير معروف: {mode}")
    batch_id = str(uuid.uuid4())
    table_name = _assert_valid_table(table_name)
    engine = get_engine()
    if engine is None:
        return _result(False, "❌ فشل الرفع: لا يوجد اتصال بقاعدة البيانات", 0, inserted=0, skipped=0)
    if df is None or df.empty:
        return _result(False, f"❌ فشل الرفع لجدول {table_name}: الملف فارغ", 0, inserted=0, skipped=0)

    total = len(df)
    try:
        info = table_info(table_name)
    except MetadataError as e:
        return _result(False, f"❌ {e}", total, inserted=0, skipped=0)
    meta = info["meta"]
    fcols = _df_cols(df)
    cols = [c for c in fcols if c in meta and c not in _SYSTEM_COLS and not meta[c]["generated"]]
    ignored = [fcols[c] for c in fcols if c not in meta and c not in _SYSTEM_COLS]
    _log(f"🚀 بدء الرفع لجدول: [{table_name}] — {total} صف")
    _log(f"🔍 الأعمدة المرفوعة: {[meta[c]['name'] for c in cols]}")
    if ignored:
        _log(f"⚠️ أعمدة في الملف مش هتترفع (مش موجودة في الجدول): {ignored}")
    missing_required = sorted(c for c in get_required_columns(table_name)
                              if c not in cols and c != "created_by")
    if missing_required:
        msg = f"❌ أعمدة مطلوبة (NOT NULL) ناقصة من الملف: {[meta[c]['name'] for c in missing_required]}"
        _log(msg)
        log_activity(created_by, username, table_name, "Insert", 0, "fail", msg, ip=ip, batch_id=batch_id)
        return _result(False, msg, total, inserted=0, skipped=0)

    # created_by بييجي من الجلسة، عمره ما بيتاخد من الملف (محدش يقدر يزوّره)
    sql_cols = [meta[c]["name"] for c in cols]
    with_creator = "created_by" in meta
    if with_creator:
        sql_cols.append(meta["created_by"]["name"])
    sql = (f"INSERT INTO {q(table_name)} ({', '.join(q(c) for c in sql_cols)}) "
           f"VALUES ({', '.join(f':p{i}' for i in range(len(sql_cols)))})")

    prepared = _prepare_rows(df, info, cols, for_update=False)
    failed_rows, good = [], []
    for line, src, values, _empty, reason in prepared:
        if reason:
            failed_rows.append(_failed(src, line, reason))
            continue
        params = {f"p{i}": values[c] for i, c in enumerate(cols)}
        if with_creator:
            params[f"p{len(cols)}"] = created_by
        good.append((line, src, params))

    if failed_rows and mode == "all":
        msg = (f"❌ مفيش ولا صف اتضاف: {len(failed_rows)} صف فيهم قيم مش صالحة. "
               "صلّحهم في الملف وارفعه تاني، أو اختار «ارفع الصفوف السليمة بس».")
        _log(msg)
        log_activity(created_by, username, table_name, "Insert", 0, "fail", msg, ip=ip, batch_id=batch_id)
        return _result(False, msg, total, failed_rows, inserted=0, skipped=0)

    inserted = 0
    with engine.connect() as conn:
        # (1) محاولة سريعة: كل الصفوف السليمة في معاملة واحدة
        trans = conn.begin()
        try:
            _set_audit_user(conn, created_by, username, ip, batch_id)
            for start in range(0, len(good), _CHUNK_SIZE):
                chunk = [p for _l, _s, p in good[start:start + _CHUNK_SIZE]]
                if chunk:
                    conn.execute(text(sql), chunk)
                _prog(min(1.0, (start + _CHUNK_SIZE) / max(len(good), 1)))
            trans.commit()
            inserted = len(good)
        except Exception as e_bulk:
            trans.rollback()
            _log(f"⚠️ فيه صفوف القاعدة رفضتها — بنحدّدها صف صف… ({_friendly_row_error(e_bulk)})")
            # (2) صف صف بـ savepoints عشان نعرف مين اللي فشل وليه
            trans = conn.begin()
            try:
                _set_audit_user(conn, created_by, username, ip, batch_id)
                ok_count = 0
                for i, (line, src, params) in enumerate(good):
                    try:
                        with conn.begin_nested():
                            conn.execute(text(sql), params)
                        ok_count += 1
                    except Exception as re_:
                        failed_rows.append(_failed(src, line, _friendly_row_error(re_)))
                    _prog((i + 1) / max(len(good), 1))
                    if ok_count == 0 and len(failed_rows) >= _SYSTEMIC_ABORT:
                        _log(f"❌ أول {len(failed_rows)} صف كلهم فشلوا — وقفنا بدري. السبب: "
                             f"{failed_rows[-1]['سبب الفشل']}")
                        break
                if (mode == "valid_only" and ok_count) or (mode == "all" and not failed_rows):
                    trans.commit()
                    inserted = ok_count
                else:
                    trans.rollback()
                    inserted = 0
            except Exception as e2:
                trans.rollback()
                msg = f"❌ خطأ أثناء الرفع: {_friendly_row_error(e2)}"
                log_activity(created_by, username, table_name, "Insert", 0, "fail", msg, ip=ip, batch_id=batch_id)
                return _result(False, msg, total, failed_rows, inserted=0, skipped=0)

    if mode == "all" and failed_rows:
        msg = (f"❌ مفيش ولا صف اتضاف: {len(failed_rows)} صف القاعدة رفضتهم. "
               "صلّحهم في الملف وارفعه تاني، أو اختار «ارفع الصفوف السليمة بس».")
        status = "fail"
    elif failed_rows:
        msg = f"⚠️ جدول {table_name}: اتضاف {inserted} صف، واتساب {len(failed_rows)} صف فيهم مشاكل"
        status = "success" if inserted else "fail"
    else:
        msg = f"✅ جدول {table_name}: اتضاف {inserted} صف"
        status = "success" if inserted else "fail"
    _log(msg)
    log_activity(created_by, username, table_name, "Insert", inserted, status,
                 None if status == "success" and not failed_rows else msg, ip=ip, batch_id=batch_id)
    return _result(inserted > 0 and not (mode == "all" and failed_rows), msg, total, failed_rows,
                   inserted=inserted, skipped=0)


def _key_from_row(values_by_col: dict, pk_cols: list):
    return {c: values_by_col.get(c.lower()) for c in pk_cols}


def update_dataframe_to_table(df, table_name: str, updated_by=None, username: str = None,
                              progress_callback=None, log_callback=None, ip=None, mode: str = "all", **_kw):
    """تعديل صفوف موجودة بالمفتاح. الخلية الفاضية = سيب القيمة القديمة."""
    _log = log_callback or (lambda m: None)
    _prog = progress_callback or (lambda v: None)
    if mode not in MODES:
        raise ValueError(f"mode غير معروف: {mode}")
    batch_id = str(uuid.uuid4())
    table_name = _assert_valid_table(table_name)
    engine = get_engine()
    if engine is None:
        return _result(False, "❌ فشل التحديث: لا يوجد اتصال بقاعدة البيانات", 0, updated=0, skipped=0)
    if df is None or df.empty:
        return _result(False, "❌ فشل التحديث: الملف فارغ", 0, updated=0, skipped=0)
    total = len(df)
    try:
        info = table_info(table_name)
    except MetadataError as e:
        return _result(False, f"❌ {e}", total, updated=0, skipped=0)
    meta, pk = info["meta"], info["pk"]
    if not pk:
        return _result(False, f"❌ الجدول {table_name} مفيهوش Primary Key — التحديث مش ممكن", total, updated=0, skipped=0)
    fcols = _df_cols(df)
    missing_pk = [c for c in pk if c.lower() not in fcols]
    if missing_pk:
        return _result(False, f"❌ عمود المفتاح {missing_pk} مش موجود في الملف", total, updated=0, skipped=0)
    pk_lower = [c.lower() for c in pk]
    upd = [c for c in fcols if c in meta and c not in _SYSTEM_COLS and not meta[c]["generated"]
           and c not in pk_lower]
    if not upd:
        return _result(False, "❌ لا توجد أعمدة قابلة للتحديث في الملف", total, updated=0, skipped=0)
    _log(f"🔄 بدء التحديث لجدول: [{table_name}] — {total} صف (الخلايا الفاضية بتسيب القيمة القديمة)")

    prepared = _prepare_rows(df, info, pk_lower + upd, for_update=True)
    trg = _has_triggers(table_name)
    failed_rows, plan = [], []
    for line, src, values, empty, reason in prepared:
        if reason:
            failed_rows.append(_failed(src, line, reason))
            continue
        if any(values.get(c) is None for c in pk_lower):
            failed_rows.append(_failed(src, line, "مفتاح الصف فاضي"))
            continue
        sets = {meta[c]["name"]: values[c] for c in upd if c not in empty}
        plan.append((line, src, _key_from_row(values, pk), sets))

    if failed_rows and mode == "all":
        msg = f"❌ مفيش ولا صف اتعدّل: {len(failed_rows)} صف فيهم مشاكل. صلّحهم أو اختار «الصفوف السليمة بس»."
        log_activity(updated_by, username, table_name, "Update", 0, "fail", msg, ip=ip, batch_id=batch_id)
        return _result(False, msg, total, failed_rows, updated=0, skipped=0)

    has_updated_at, has_updated_by = "updated_at" in meta, "updated_by" in meta
    updated = skipped = 0
    records = []
    with engine.connect() as conn:
        trans = conn.begin()
        try:
            _set_audit_user(conn, updated_by, username, ip, batch_id)
            for i, (line, src, key, sets) in enumerate(plan):
                where, wparams = key_where(pk, key)
                if not sets:
                    skipped += 1   # كل خلايا الصف فاضية → مفيش حاجة تتغيّر
                    continue
                assigns = [f"{q(c)} = :s{j}" for j, c in enumerate(sets)]
                params = {f"s{j}": v for j, v in enumerate(sets.values())}
                if has_updated_at:
                    assigns.append(f"{q(meta['updated_at']['name'])} = NOW()")
                if has_updated_by:
                    assigns.append(f"{q(meta['updated_by']['name'])} = :ub")
                    params["ub"] = updated_by
                params.update(wparams)
                try:
                    with conn.begin_nested():
                        old = None
                        if not trg:
                            old = conn.execute(text(
                                f"SELECT {', '.join(q(c) for c in sets)} FROM {q(table_name)} WHERE {where}"),
                                wparams).mappings().fetchone()
                        res = conn.execute(text(f"UPDATE {q(table_name)} SET {', '.join(assigns)} WHERE {where}"), params)
                        if res.rowcount == 0:
                            raise LookupError("الصف ده مش موجود في الجدول (المفتاح مش لاقيه)")
                    updated += 1
                    if not trg and old is not None:
                        records.append({"pk": key_to_text(key, pk),
                                        "changes": {c: {"old": old.get(c), "new": v} for c, v in sets.items()}})
                except LookupError as le:
                    failed_rows.append(_failed(src, line, str(le)))
                except Exception as e:
                    failed_rows.append(_failed(src, line, _friendly_row_error(e)))
                _prog((i + 1) / max(len(plan), 1))
                if updated == 0 and len(failed_rows) >= _SYSTEMIC_ABORT:
                    _log(f"❌ أول {len(failed_rows)} صف كلهم فشلوا — وقفنا بدري.")
                    break
            if failed_rows and mode == "all":
                trans.rollback()
                updated = 0
            else:
                if records:
                    _write_row_audits(conn, table_name, "UPDATE", records, batch_id, updated_by, username, ip)
                trans.commit()
        except Exception as e:
            trans.rollback()
            msg = f"❌ خطأ أثناء التحديث: {_friendly_row_error(e)}"
            log_activity(updated_by, username, table_name, "Update", 0, "fail", msg, ip=ip, batch_id=batch_id)
            return _result(False, msg, total, failed_rows, updated=0, skipped=skipped)

    if failed_rows and mode == "all":
        msg = f"❌ مفيش ولا صف اتعدّل: {len(failed_rows)} صف فيهم مشاكل (مثلاً مفتاح مش موجود)."
        status = "fail"
    else:
        msg = f"✅ تم تعديل {updated} صف" + (f"، {skipped} صف كل خلاياه فاضية" if skipped else "") + \
              (f"، واتساب {len(failed_rows)} صف فيهم مشاكل" if failed_rows else "")
        status = "success" if updated else "fail"
    _log(msg)
    log_activity(updated_by, username, table_name, "Update", updated, status,
                 None if status == "success" and not failed_rows else msg, ip=ip, batch_id=batch_id)
    return _result(updated > 0 and not (mode == "all" and failed_rows), msg, total, failed_rows,
                   updated=updated, skipped=skipped)


def soft_delete_from_dataframe(df, table_name: str, updated_by=None, username: str = None,
                               progress_callback=None, log_callback=None, ip=None, mode: str = "all", **_kw):
    """حذف قابل للاسترجاع (is_deleted = 1) للصفوف اللي مفاتيحها في الملف."""
    _log = log_callback or (lambda m: None)
    _prog = progress_callback or (lambda v: None)
    if mode not in MODES:
        raise ValueError(f"mode غير معروف: {mode}")
    batch_id = str(uuid.uuid4())
    table_name = _assert_valid_table(table_name)
    engine = get_engine()
    if engine is None:
        return _result(False, "❌ فشل الحذف: لا يوجد اتصال بقاعدة البيانات", 0, deleted=0, not_found=0)
    if df is None or df.empty:
        return _result(False, "❌ فشل الحذف: الملف فارغ", 0, deleted=0, not_found=0)
    total = len(df)
    try:
        info = table_info(table_name)
    except MetadataError as e:
        return _result(False, f"❌ {e}", total, deleted=0, not_found=0)
    meta, pk = info["meta"], info["pk"]
    if "is_deleted" not in meta:
        return _result(False, f"❌ الحذف القابل للاسترجاع مش مفعّل على جدول {table_name}", total, deleted=0, not_found=0)
    if not pk:
        return _result(False, f"❌ لم يتم العثور على Primary Key لجدول {table_name}", total, deleted=0, not_found=0)
    fcols = _df_cols(df)
    missing_pk = [c for c in pk if c.lower() not in fcols]
    if missing_pk:
        return _result(False, f"❌ عمود المفتاح {missing_pk} غير موجود في الإكسيل", total, deleted=0, not_found=0)
    pk_lower = [c.lower() for c in pk]
    prepared = _prepare_rows(df, info, pk_lower, for_update=True)

    sets = [f"{q(meta['is_deleted']['name'])} = 1"]
    if "updated_by" in meta:
        sets.append(f"{q(meta['updated_by']['name'])} = :ub")
    if "updated_at" in meta:
        sets.append(f"{q(meta['updated_at']['name'])} = NOW()")
    trg = _has_triggers(table_name)
    failed_rows, records = [], []
    deleted = 0
    with engine.connect() as conn:
        trans = conn.begin()
        try:
            _set_audit_user(conn, updated_by, username, ip, batch_id)
            for i, (line, src, values, _empty, reason) in enumerate(prepared):
                if reason or any(values.get(c) is None for c in pk_lower):
                    failed_rows.append(_failed(src, line, reason or "مفتاح الصف فاضي"))
                    continue
                key = _key_from_row(values, pk)
                where, wparams = key_where(pk, key)
                res = conn.execute(text(
                    f"UPDATE {q(table_name)} SET {', '.join(sets)} WHERE {where} "
                    f"AND {q(meta['is_deleted']['name'])} = 0"), {**wparams, "ub": updated_by})
                if res.rowcount:
                    deleted += 1
                    if not trg:
                        records.append({"pk": key_to_text(key, pk), "changes": {"is_deleted": {"old": 0, "new": 1}}})
                else:
                    failed_rows.append(_failed(src, line, "الصف مش موجود أو محذوف قبل كده"))
                _prog((i + 1) / max(len(prepared), 1))
            if failed_rows and mode == "all":
                trans.rollback()
                deleted = 0
            else:
                if records:
                    _write_row_audits(conn, table_name, "UPDATE", records, batch_id, updated_by, username, ip)
                trans.commit()
        except Exception as e:
            trans.rollback()
            msg = f"❌ خطأ أثناء الحذف: {_friendly_row_error(e)}"
            log_activity(updated_by, username, table_name, "Delete", 0, "fail", msg, ip=ip, batch_id=batch_id)
            return _result(False, msg, total, failed_rows, deleted=0, not_found=0)

    if failed_rows and mode == "all":
        msg = f"❌ مفيش ولا صف اتحذف: {len(failed_rows)} صف مش موجودين أو فيهم مشاكل."
        status = "fail"
    else:
        msg = f"🗑️ تم إخفاء {deleted} صف (قابلين للاسترجاع)" + \
              (f"، واتساب {len(failed_rows)} صف" if failed_rows else "")
        status = "success" if deleted else "fail"
    _log(msg)
    log_activity(updated_by, username, table_name, "Delete", deleted, status,
                 None if status == "success" and not failed_rows else msg, ip=ip, batch_id=batch_id)
    return _result(deleted > 0 and not (mode == "all" and failed_rows), msg, total, failed_rows,
                   deleted=deleted, not_found=len(failed_rows))


# ══════════════════════════════════════════════════════════════
# المعاينة (dry-run) + مقارنة الأعمدة + التصدير
# ══════════════════════════════════════════════════════════════
def _preview_fk_issues(df, table_name):
    """أعمدة الـFK: هل الأب فاضي؟ فيه قيم مش موجودة في الأب (أيتام)؟ → رسائل تحذير."""
    warns = []
    engine = get_engine()
    if engine is None:
        return warns
    fcols = _df_cols(df)
    try:
        with engine.connect() as conn:
            for ccol, ptab, pcol in get_foreign_keys(table_name):
                dcol = fcols.get(ccol.lower())
                if dcol is None:
                    continue
                vals = df[dcol].dropna()
                if vals.empty:
                    continue
                if not (conn.execute(text(f"SELECT COUNT(*) FROM {q(ptab)}")).scalar() or 0):
                    warns.append(f"❌ جدول الأب «{ptab}» فاضي — ارفعه الأول (عمود {ccol})")
                    continue
                distinct = list(pd.Series(vals.unique()))
                found = set()
                for start in range(0, len(distinct), 1000):
                    chunk = distinct[start:start + 1000]
                    ph = ", ".join(f":v{j}" for j in range(len(chunk)))
                    rows = conn.execute(text(f"SELECT {q(pcol)} FROM {q(ptab)} WHERE {q(pcol)} IN ({ph})"),
                                        {f"v{j}": clean_value(v) for j, v in enumerate(chunk)}).fetchall()
                    found.update(str(r[0]) for r in rows)
                orphans = [v for v in distinct if str(clean_value(v)) not in found]
                if orphans:
                    sample = "، ".join(str(v) for v in orphans[:5])
                    warns.append(f"❌ عمود «{ccol}»: {len(orphans)} قيمة مش موجودة في «{ptab}» (مثال: {sample})")
    except Exception as e:
        logger.warning("_preview_fk_issues error (%s): %s", table_name, e)
    return warns


def preview_insert(df, table_name: str) -> dict:
    empty = {"total": 0, "dup_in_file": 0, "dup_in_db": 0, "null_pk": 0}
    if df is None or df.empty:
        return {"ok": False, "message": "الملف فارغ", **empty}
    table_name = _assert_valid_table(table_name)
    total = len(df)
    try:
        info = table_info(table_name)
    except MetadataError as e:
        return {"ok": False, "message": str(e), **empty, "total": total}
    pk = info["pk"]
    if not pk:
        return {"ok": False, "message": f"لا يوجد Primary Key لجدول {table_name}", **empty, "total": total}
    fcols = _df_cols(df)
    dup_in_file = dup_in_db = null_pk = 0
    if all(c.lower() in fcols for c in pk):
        keys_df = df[[fcols[c.lower()] for c in pk]]
        null_mask = keys_df.isna().any(axis=1)
        null_pk = int(null_mask.sum())
        keys = [tuple(clean_value(v) for v in row) for row in keys_df[~null_mask].itertuples(index=False)]
        dup_in_file = len(keys) - len(set(keys))
        engine = get_engine()
        if engine is not None and keys:
            try:
                uniq = list(set(keys))
                with engine.connect() as conn:
                    for start in range(0, len(uniq), 200):
                        chunk = uniq[start:start + 200]
                        conds, params = [], {}
                        for i, k in enumerate(chunk):
                            parts = []
                            for j, c in enumerate(pk):
                                parts.append(f"{q(c)} = :v{i}_{j}")
                                params[f"v{i}_{j}"] = k[j]
                            conds.append("(" + " AND ".join(parts) + ")")
                        dup_in_db += conn.execute(text(
                            f"SELECT COUNT(*) FROM {q(table_name)} WHERE {' OR '.join(conds)}"), params).scalar() or 0
            except Exception as e:
                logger.warning("preview dup check failed: %s", e)
    fk_warns = _preview_fk_issues(df, table_name)
    ok = (dup_in_file == 0 and dup_in_db == 0 and null_pk == 0 and not fk_warns)
    lines = [f"📊 Preview for [{table_name}]:", f"   Total rows        : {total}",
             f"   Null PK           : {null_pk}", f"   Duplicates in file: {dup_in_file}",
             f"   Duplicates in DB  : {dup_in_db}"]
    if null_pk:
        lines.append(f"❌ {null_pk} صف بمفتاح فارغ")
    if dup_in_file:
        lines.append(f"❌ {dup_in_file} مكرر في الملف")
    if dup_in_db:
        lines.append(f"❌ {dup_in_db} مكرر في قاعدة البيانات")
    lines.extend(fk_warns)
    if ok:
        lines.append("✅ الشكل سليم (مفاتيح/تكرار/روابط) — راجع نتيجة «فحص البيانات» فوق كمان")
    elif fk_warns:
        lines.append("⚠️ في مشاكل روابط — الرفع هيترفض. ارفع الجداول الأب الأول.")
    return {"ok": ok, "message": "\n".join(lines), "total": total, "dup_in_file": dup_in_file,
            "dup_in_db": dup_in_db, "null_pk": null_pk}


def compare_table_columns(db_table_name: str, excel_sheet_name: str, ex_source, with_debug: bool = False):
    """مقارنة أعمدة الجدول بأعمدة الشيت (ex_source: DataFrame أو مسار ملف)."""
    debug: list = []
    try:
        if isinstance(ex_source, pd.DataFrame):
            df_excel = ex_source
        elif ex_source:
            df_excel = pd.read_excel(ex_source, sheet_name=excel_sheet_name)
        else:
            return False, ["❌ Error: Excel path is missing."]
        excel_filtered = normalize_columns(df_excel.columns) - _SYSTEM_COLS
        db_table_name = _assert_valid_table(db_table_name)
        db_filtered = get_table_columns(db_table_name) - _SYSTEM_COLS
        debug.append("--- Comparison with Filter ---")
        debug.append("Excel set       : " + str(sorted(excel_filtered)))
        debug.append("DB set (Filtered): " + str(sorted(db_filtered)))
        missing = excel_filtered - db_filtered
        if not missing:
            debug.append("✅ Match Success (Ignored system columns)")
            match = True
        else:
            debug.append("❌ Missing in DB : " + str(missing))
            debug.append("⚠️ Extra in DB  : " + str(db_filtered - excel_filtered))
            match = False
        return match, (debug if with_debug else [])
    except Exception as e:
        logger.warning("compare_table_columns failed: %s", e)
        return False, ["❌ تعذّر مقارنة أعمدة الملف بالجدول"]


def export_table_to_dataframe(table_name: str) -> pd.DataFrame:
    """كل صفوف الجدول كـ DataFrame — لزرار تصدير البيانات."""
    table_name = _assert_valid_table(table_name)
    engine = get_engine()
    if engine is None:
        raise RuntimeError("لا يوجد اتصال بقاعدة البيانات")
    with engine.connect() as conn:
        return pd.read_sql(text(f"SELECT * FROM {q(table_name)}"), conn)
