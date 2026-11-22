# ══════════════════════════════════════════════════════════════
# db_conn.py  —  Database Connection & Operations Layer (MySQL)
# ══════════════════════════════════════════════════════════════
import os
import sys
import json
import logging
import threading
import datetime
import uuid
import urllib.parse

import numpy as np
import dateutil.parser
import bcrypt
import pandas as pd
from sqlalchemy import (
    create_engine, text, inspect as sa_inspect,
    MetaData, Table, Column, Integer, String, DateTime, Text,
)
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.pool import QueuePool

try:
    import pymysql  # noqa: F401 — مطلوبة لـ SQLAlchemy dialect "mysql+pymysql"
    _PYMYSQL_AVAILABLE = True
except ImportError:
    _PYMYSQL_AVAILABLE = False

ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

logger = logging.getLogger(__name__)
logger.addHandler(logging.NullHandler())

# ── Power BI URL ───────────────────────────────────────────────
POWER_BI_URL = (
    "https://app.fabric.microsoft.com/reportEmbed"
    "?reportId=85ef0449-bb2b-4747-87bc-fa568cf1f4f7"
    "&autoAuth=true&ctid=1158e2d5-dc24-41ad-abce-62841076dbde"
)

# ── Config persistence ─────────────────────────────────────────
_CONFIG_PATH = os.path.join(ROOT_DIR, "db_config.json")

def _load_config() -> dict:
    try:
        if os.path.exists(_CONFIG_PATH):
            with open(_CONFIG_PATH, "r", encoding="utf-8") as f:
                return json.load(f)
    except Exception as e:
        logger.warning("_load_config error: %s", e)
    return {}

def update_db_config(server: str, database: str,
                     username: str = "", password: str = "",
                     port=None) -> None:
    global DEFAULT_SERVER_NAME, DEFAULT_DATABASE_NAME, DEFAULT_USERNAME, DEFAULT_PASSWORD
    global DEFAULT_PORT
    cfg = _load_config()
    cfg["server"]   = server
    cfg["database"] = database
    cfg["username"] = username
    cfg["password"] = password
    if port is not None:
        cfg["port"] = port
    DEFAULT_SERVER_NAME   = server
    DEFAULT_DATABASE_NAME = database
    DEFAULT_USERNAME      = username
    DEFAULT_PASSWORD      = password
    DEFAULT_PORT          = cfg.get("port", DEFAULT_PORT)
    with open(_CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2, ensure_ascii=False)

_cfg = _load_config()
# الأولوية لمتغيرات البيئة (أأمن من الملف plaintext)، وإلا db_config.json كـ fallback:
#   PZ_DB_SERVER / PZ_DB_DATABASE / PZ_DB_PORT / PZ_DB_USERNAME / PZ_DB_PASSWORD
DEFAULT_SERVER_NAME   = os.environ.get("PZ_DB_SERVER")   or _cfg.get("server",   "26.1.4.164")
DEFAULT_DATABASE_NAME = os.environ.get("PZ_DB_DATABASE") or _cfg.get("database", "project_costing")
DEFAULT_USERNAME      = os.environ.get("PZ_DB_USERNAME") or _cfg.get("username", "")
DEFAULT_PASSWORD      = os.environ.get("PZ_DB_PASSWORD") or _cfg.get("password", "")
DEFAULT_PORT          = int(os.environ.get("PZ_DB_PORT") or _cfg.get("port") or 3306)

# ── Engine cache ───────────────────────────────────────────────
_engines: dict = {}
_engines_lock = threading.Lock()
_CHUNK_SIZE = 500

_activity_log_lock        = threading.Lock()
_activity_log_initialized = False


def _now_egypt() -> datetime.datetime:
    """
    توقيت مصر الصحيح (+02:00 ثابت، من غير توقيت صيفي) — بديل عن
    datetime.datetime.now() اللي بترجع وقت غلط بساعة زيادة (+03:00) على
    أجهزة Windows فيها قاعدة توقيت صيفي قديمة/غلط لمنطقة "Egypt Standard
    Time" (مصر ألغت التوقيت الصيفي فعلياً، لكن بعض نسخ Windows لسه فاكرة
    قاعدة قديمة بتفعّله). بنحسبه من UTC (مش متأثر بالمشكلة دي) + ساعتين
    ثابتين، بالظبط زي إعداد MySQL (SET GLOBAL time_zone = '+02:00').
    """
    return datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None) + datetime.timedelta(hours=2)


def _set_audit_user(conn, user_id=None, username: str = None, ip=None, batch_id=None):
    """
    يبلّغ triggers الأوديت بسياق العملية على نفس الاتصال قبل تنفيذ الـ DML —
    الـ trigger بيقرا @app_user / @app_user_id / @app_ip / @app_batch. لازم يتنادى
    جوّه نفس الـ engine.begin() بتاع الـ DML عشان يبقى على نفس الـ connection.
    لو ماتنادىش، الـ trigger بيسجّل 'direct:<db_user>' والباقي NULL.
    بنصفّر كل المتغيرات صراحةً عشان مايتسربش سياق عملية سابقة على نفس الـ connection.
    """
    who = username or (f"id:{user_id}" if user_id is not None else "app")
    try:
        conn.exec_driver_sql(
            "SET @app_user = %s, @app_user_id = %s, @app_ip = %s, @app_batch = %s",
            (who, user_id, ip, batch_id),
        )
    except Exception as e:
        logger.warning("could not set audit session vars: %s", e)


def normalize_columns(columns) -> set:
    return {str(col).strip().lower() for col in columns}

# System / computed columns never written by the uploader
_SYSTEM_COLS = {
    "created_at", "updated_at", "created_by", "updated_by", "مسلسل"
}
# ملاحظة: is_deleted مش نظامي هنا عن قصد — بيظهر في ربط الأعمدة ويترفع عشان اليوزر
# يتحكّم في الحذف الناعم من الملف. لو الملف مفيهوش العمود، الـDB بيحط 0 افتراضي.


# ══════════════════════════════════════════════════════════════
# Engine helpers
# ══════════════════════════════════════════════════════════════
def _build_engine(srv, db):
    if not _PYMYSQL_AVAILABLE:
        raise RuntimeError("pymysql غير متاح — لازم تتثبت عشان تتصل بـ MySQL.")
    port = DEFAULT_PORT or 3306
    usr  = urllib.parse.quote_plus(DEFAULT_USERNAME or "")
    pwd  = urllib.parse.quote_plus(DEFAULT_PASSWORD or "")
    url  = f"mysql+pymysql://{usr}:{pwd}@{srv}:{port}/{db}?charset=utf8mb4"
    return create_engine(
        url,
        poolclass=QueuePool,
        pool_size=2,
        max_overflow=3,
        pool_timeout=20,
        pool_pre_ping=True,
    )


def get_engine(server=None, database=None, user_id=None):
    """إرجاع SQLAlchemy engine مشترك (cached per db key).

    ملاحظة: user_id مبقاش بيعمل pool منفصل لكل مستخدم — كان بيهدر اتصالات
    (كل مستخدم pool صغير خاص بدل ما الكل يشارك pool واحد متظبّط)، ومتغيّرات
    الأوديت (@app_user) بتتظبط per-transaction مش per-engine فالمشاركة آمنة.
    الباراميتر باقٍ للتوافق مع النداءات القديمة بس."""
    srv = server or DEFAULT_SERVER_NAME
    db  = database or DEFAULT_DATABASE_NAME
    key = (srv, db)
    with _engines_lock:
        if key in _engines:
            return _engines[key]
        try:
            engine = _build_engine(srv, db)
            _engines[key] = engine
            return engine
        except RuntimeError as e:
            logger.error("ENGINE CREATION RuntimeError (key=%s): %s", key, e)
            return None
        except Exception as e:
            logger.error("ENGINE CREATION ERROR (key=%s): %s", key, e)
            return None


def dispose_engine(user_id=None, server=None, database=None):
    """تصريف وإزالة الـ engine المشترك من الـ cache (user_id متجاهَل — بقى pool واحد)."""
    srv = server or DEFAULT_SERVER_NAME
    db  = database or DEFAULT_DATABASE_NAME
    key = (srv, db)
    with _engines_lock:
        eng = _engines.pop(key, None)
    if eng:
        try:
            eng.dispose()
            logger.info("Engine disposed for key: %s", key)
        except Exception as e:
            logger.error("Engine dispose error: %s", e)


def dispose_all_engines():
    """تصريف جميع الـ engines — يُستدعى عند إغلاق التطبيق."""
    with _engines_lock:
        engines_copy = list(_engines.items())
        _engines.clear()
    for key, eng in engines_copy:
        try:
            eng.dispose()
        except Exception as e:
            logger.error("dispose_all_engines error (key=%s): %s", key, e)
    logger.info("All DB engines disposed.")


def test_connection(server: str, database: str,
                    username: str = "", password: str = "",
                    port=None) -> None:
    """
    يتحقق من الاتصال بسيرفر MySQL مباشرة، من غير ما يلوّث cache الـ engines.
    يرفع exception بالسبب لو فشل.
    """
    if not _PYMYSQL_AVAILABLE:
        raise RuntimeError("pymysql غير متاح — لازم تتثبت عشان تتصل بـ MySQL.")
    conn = pymysql.connect(
        host=server, port=port or 3306, user=username, password=password,
        database=database, connect_timeout=10,
    )
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT 1")
    finally:
        conn.close()


# ══════════════════════════════════════════════════════════════
# Value utilities
# ══════════════════════════════════════════════════════════════
def _quote(engine, name: str) -> str:
    """يرجّع اسم الـ identifier متنصّص بالـ backticks بتاعة MySQL.

    ملاحظة: بنهرّب الـ backticks بس (بمضاعفتها) — مش بنستخدم
    identifier_preparer.quote_identifier لأنه بيضاعف الـ % كمان (%→%%) على أساس
    إنها هتتحط في سياق %-format، وده بيكسر الأعمدة اللي اسمها فيه % لأننا بننفّذ
    عبر text() + bound params (اللي عايز % واحدة مش مضاعفة). راجع bug العمود «...1%».
    """
    return "`" + str(name).replace("`", "``") + "`"


def clean_value(val):
    """تحويل قيم NumPy إلى أنواع بايثون العادية لمنع أخطاء الـ SQL.
    أي قيمة فاضية (None / NaN / NaT / pd.NA) بترجع None عشان توصل MySQL كـNULL."""
    if val is None:
        return None
    # يشمل NaN و NaT و pd.NA (النوع الجديد اللي بيطلع من الأعمدة الـnullable)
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
    if isinstance(val, np.ndarray):
        return val.item()
    return val


def _json_safe_val(v):
    """قيمة صالحة للـ JSON (للتقارير): رقم/نص/None، والتاريخ يبقى ISO."""
    v = clean_value(v)
    if v is None or isinstance(v, (int, float, str, bool)):
        return v
    if isinstance(v, (datetime.date, datetime.datetime)):
        return v.isoformat()
    return str(v)


def _friendly_row_error(e):
    """رسالة عربي مختصرة لسبب فشل الصف."""
    m = str(e or ""); low = m.lower()
    if "incorrect integer value" in low or ("truncated" in low and "integer" in low):
        return "قيمة مش رقم صحيح (فيها كسور أو نص) في عمود INT"
    if "incorrect decimal value" in low:
        return "قيمة رقمية غلط"
    if "incorrect date" in low or "incorrect datetime" in low:
        return "تاريخ غلط"
    if "cannot be null" in low or "doesn't have a default value" in low:
        import re
        mc = re.search(r"(?:column|field)\s+'([^']+)'", m, re.IGNORECASE)
        col = mc.group(1) if mc else ""
        return f"عمود «{col}» مطلوب وسايبه فاضي" if col else "عمود مطلوب سايبه فاضي"
    if "foreign key constraint fails" in low:
        import re
        fk = re.search(r"FOREIGN KEY \(`([^`]+)`\) REFERENCES `([^`]+)`", m)
        if fk:
            return (f"القيمة في «{fk.group(1)}» مش موجودة في جدول «{fk.group(2)}» — "
                    f"ارفع/راجع «{fk.group(2)}» الأول")
        return "قيمة بتشير لصف مش موجود في جدول مرتبط (Foreign Key)"
    if "duplicate entry" in low:
        import re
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


def _is_date_col(col_name: str) -> bool:
    lower = col_name.lower()
    if "تاريخ" in lower:
        return True
    parts = lower.replace("-", "_").split("_")
    return "date" in parts


def _coerce_value(col_name: str, val):
    val = clean_value(val)
    if val is None:
        return None
    if _is_date_col(col_name) and isinstance(val, str):
        try:
            return dateutil.parser.parse(val, dayfirst=True)
        except Exception:
            return None
    return val


# ══════════════════════════════════════════════════════════════
# Read operations
# ══════════════════════════════════════════════════════════════
def get_db_connection(query: str, params=None, user_id=None) -> pd.DataFrame:
    """
    تنفيذ استعلام SELECT وإرجاع DataFrame.
    عند الفشل: يُسجَّل الخطأ في app.log ويُرجَع DataFrame فارغ.
    """
    engine = get_engine(user_id=user_id)
    if engine is None:
        logger.error("get_db_connection: no engine available.")
        return pd.DataFrame()
    try:
        with engine.connect() as conn:
            return pd.read_sql(text(query), conn, params=params)
    except OperationalError as e:
        logger.error("get_db_connection OperationalError: %s", e)
        return pd.DataFrame()
    except Exception as e:
        logger.error("get_db_connection Error: %s", e)
        return pd.DataFrame()


def verify_user(Username: str, plain_password: str) -> bool:
    engine = get_engine()
    if engine is None:
        logger.error("verify_user: no engine.")
        return False
    try:
        with engine.connect() as conn:
            row = conn.execute(
                text("SELECT Password_Hash FROM app_users WHERE Username = :username"),
                {"username": Username},
            ).fetchone()
        if row is None:
            return False
        stored = row[0]
        if isinstance(stored, str):
            stored = stored.encode("utf-8")
        return bcrypt.checkpw(plain_password.encode("utf-8"), stored)
    except Exception as e:
        logger.error("verify_user error: %s", e)
        return False


def get_table_columns(table_name: str) -> set:
    """أعمدة الجدول — عن طريق SQLAlchemy Inspector."""
    engine = get_engine()
    if engine is None:
        return set()
    try:
        cols = sa_inspect(engine).get_columns(table_name)
        return {c["name"].lower() for c in cols}
    except Exception as e:
        logger.error("get_table_columns error (%s): %s", table_name, e)
        return set()


def get_primary_key(table_name: str):
    """أول عمود Primary Key للجدول — عن طريق SQLAlchemy Inspector."""
    engine = get_engine()
    if engine is None:
        return None
    try:
        pk = sa_inspect(engine).get_pk_constraint(table_name)
        cols = pk.get("constrained_columns") or []
        return cols[0] if cols else None
    except Exception as e:
        logger.error("get_primary_key error (%s): %s", table_name, e)
        return None


def get_computed_columns(table_name: str) -> list:
    """الأعمدة المحسوبة (computed/generated) — عن طريق SQLAlchemy Inspector."""
    engine = get_engine()
    if engine is None:
        return []
    try:
        cols = sa_inspect(engine).get_columns(table_name)
        return [c["name"].lower() for c in cols if c.get("computed") is not None]
    except Exception as e:
        logger.error("get_computed_columns error (%s): %s", table_name, e)
        return []


_NUMERIC_DB_TYPES = {"int", "bigint", "smallint", "tinyint", "mediumint",
                     "decimal", "numeric", "float", "double"}
_INT_DB_TYPES = {"int", "bigint", "smallint", "tinyint", "mediumint"}
_DATE_DB_TYPES = {"date", "datetime", "timestamp"}


def get_numeric_columns(table_name: str) -> set:
    """أعمدة الأرقام (عشان ننضّف فواصل الآلاف قبل الإدراج)."""
    engine = get_engine()
    if engine is None:
        return set()
    try:
        with engine.connect() as conn:
            rows = conn.execute(text(
                "SELECT column_name, data_type FROM information_schema.columns "
                "WHERE table_schema = DATABASE() AND table_name = :t"
            ), {"t": table_name}).fetchall()
        return {r[0].lower() for r in rows if (r[1] or "").lower() in _NUMERIC_DB_TYPES}
    except Exception as e:
        logger.error("get_numeric_columns error (%s): %s", table_name, e)
        return set()


def get_bool_columns(table_name: str) -> set:
    """أعمدة tinyint(1) — المنطقية (boolean) اللي بتقبل true/false أو 0/1."""
    engine = get_engine()
    if engine is None:
        return set()
    try:
        with engine.connect() as conn:
            rows = conn.execute(text(
                "SELECT column_name, column_type FROM information_schema.columns "
                "WHERE table_schema = DATABASE() AND table_name = :t"
            ), {"t": table_name}).fetchall()
        return {r[0].lower() for r in rows if (r[1] or "").lower().replace(" ", "") == "tinyint(1)"}
    except Exception as e:
        logger.error("get_bool_columns error (%s): %s", table_name, e)
        return set()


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


def _preview_fk_issues(df, table_name):
    """يفحص أعمدة الـFK: هل الأب فاضي؟ فيه قيم مش موجودة في الأب (أيتام)؟
    يرجّع list رسائل تحذير (فاضي = مفيش مشاكل)."""
    warns = []
    engine = get_engine()
    if engine is None:
        return warns
    df_cols = {str(c).lower(): c for c in df.columns}
    try:
        with engine.connect() as conn:
            for ccol, ptab, pcol in get_foreign_keys(table_name):
                dcol = df_cols.get(ccol.lower())
                if dcol is None:
                    continue
                vals = df[dcol].dropna()
                if vals.empty:
                    continue
                pcount = conn.execute(text(f"SELECT COUNT(*) FROM {_quote(engine, ptab)}")).scalar() or 0
                if pcount == 0:
                    warns.append(f"❌ جدول الأب «{ptab}» فاضي — ارفعه الأول (عمود {ccol})")
                    continue
                distinct = list(pd.Series(vals.unique()))
                found = set()
                for start in range(0, len(distinct), 1000):
                    chunk = distinct[start:start + 1000]
                    ph = ", ".join(f":v{j}" for j in range(len(chunk)))
                    params = {f"v{j}": v for j, v in enumerate(chunk)}
                    rows = conn.execute(text(
                        f"SELECT {_quote(engine, pcol)} FROM {_quote(engine, ptab)} "
                        f"WHERE {_quote(engine, pcol)} IN ({ph})"), params).fetchall()
                    found.update(str(r[0]) for r in rows)
                orphans = [v for v in distinct if str(v) not in found]
                if orphans:
                    sample = "، ".join(str(v) for v in orphans[:5])
                    warns.append(f"❌ عمود «{ccol}»: {len(orphans)} قيمة مش موجودة في «{ptab}» (مثال: {sample})")
    except Exception as e:
        logger.warning("_preview_fk_issues error (%s): %s", table_name, e)
    return warns


def get_required_columns(table_name: str) -> set:
    """أعمدة NOT NULL اللي لازم تتملّى: بدون default، مش auto_increment، مش generated."""
    engine = get_engine()
    if engine is None:
        return set()
    try:
        with engine.connect() as conn:
            rows = conn.execute(text(
                "SELECT column_name, is_nullable, column_default, extra "
                "FROM information_schema.columns "
                "WHERE table_schema = DATABASE() AND table_name = :t"
            ), {"t": table_name}).fetchall()
        req = set()
        for cn, nl, dflt, extra in rows:
            exu = (extra or "").upper()
            if nl == "NO" and dflt is None and "AUTO_INCREMENT" not in exu and "GENERATED" not in exu:
                req.add(cn.lower())
        return req
    except Exception as e:
        logger.error("get_required_columns error (%s): %s", table_name, e)
        return set()


def _clean_numeric_columns(df, cols, numeric_cols, bool_cols=None):
    """يشيل فواصل الآلاف والمسافات ويحوّل لرقم للأعمدة الرقمية (in-place).
    أعمدة tinyint(1) بس: true/false تتحوّل 1/0 (عشان تقبل الشكلين)."""
    bool_cols = bool_cols or set()
    for col in cols:
        if col.lower() not in numeric_cols:
            continue
        try:
            s = df[col].astype("string").str.replace(",", "", regex=False).str.strip()
            s = s.replace({"": pd.NA, "nan": pd.NA, "NaN": pd.NA, "None": pd.NA})
            # tinyint(1) فقط: true/false → 1/0 (بدون yes/no) عشان يقبل true/false أو 0/1
            if col.lower() in bool_cols:
                low = s.str.lower()
                s = s.mask(low == "true", "1")
                s = s.mask(low == "false", "0")
            df[col] = pd.to_numeric(s, errors="coerce")
        except Exception as e:
            logger.warning("clean numeric col %s failed: %s", col, e)


def _split_site_location(df, table_name, log=None):
    """لو الجدول فيه Site_Location + Latitude + Longitude: يقسّم النص «خط عرض, خط طول»
    على العمودين الرقميين لما القيمة رقمين صالحين (مش 0,0). النص يفضل زي ما هو.
    بيملأ Latitude/Longitude بس لو فاضيين (مبيدوسش على قيم موجودة)."""
    db_cols = {c.lower() for c in get_table_columns(table_name)}
    if not {"site_location", "latitude", "longitude"}.issubset(db_cols):
        return
    # نلاقي اسم عمود Site_Location في الملف (case-insensitive)
    src = next((c for c in df.columns if str(c).lower() == "site_location"), None)
    if src is None:
        return
    lat_name = next((c for c in df.columns if str(c).lower() == "latitude"), "Latitude")
    lng_name = next((c for c in df.columns if str(c).lower() == "longitude"), "Longitude")
    if lat_name not in df.columns:
        df[lat_name] = pd.NA
    if lng_name not in df.columns:
        df[lng_name] = pd.NA

    def parse(v):
        if v is None or (isinstance(v, float) and pd.isna(v)):
            return (None, None)
        parts = str(v).replace("،", ",").split(",")
        if len(parts) != 2:
            return (None, None)
        try:
            la = float(parts[0].strip()); lo = float(parts[1].strip())
        except (ValueError, TypeError):
            return (None, None)
        if la == 0 and lo == 0:
            return (None, None)   # 0,0 اعتبرناها غير صالحة
        return (la, lo)

    filled = 0
    for idx in df.index:
        la, lo = parse(df.at[idx, src])
        if la is None:
            continue
        if pd.isna(df.at[idx, lat_name]):
            df.at[idx, lat_name] = la
        if pd.isna(df.at[idx, lng_name]):
            df.at[idx, lng_name] = lo
        filled += 1
    if filled and log:
        log(f"🧭 اتقسم Site_Location لـ Latitude/Longitude في {filled} صف")


def _clean_and_track(df, cols, numeric_cols, date_cols, log=None, bool_cols=None):
    """ينظّف الأرقام والتواريخ ويتتبّع الخلايا اللي بقت NULL.
    بيرجّع list سجلات: {row, col, old, kind} — kind = 'empty' (كانت فاضية) أو 'lost' (قيمة اتفقدت)."""
    affected = [c for c in cols if c.lower() in numeric_cols or c.lower() in date_cols]
    orig = {c: df[c].tolist() for c in affected}
    _clean_numeric_columns(df, cols, numeric_cols, bool_cols)
    _clean_date_columns(df, cols, date_cols)
    records = []
    def is_null(v):
        if v is None:
            return True
        try:
            return bool(pd.isna(v))
        except (TypeError, ValueError):
            return False
    def is_empty(v):
        if is_null(v):
            return True
        return isinstance(v, str) and v.strip() == ""
    for c in affected:
        new = df[c].tolist()
        for i, (o, nv) in enumerate(zip(orig[c], new)):
            if not is_null(nv):
                continue
            empty = is_empty(o)
            records.append({"row": i + 2, "col": c,
                            "old": ("" if empty else str(o)),
                            "kind": "empty" if empty else "lost"})
    return records


def get_int_columns(table_name: str) -> set:
    """أعمدة الأرقام الصحيحة (INT) — عشان نمسك القيم اللي فيها كسور قبل الرفع."""
    engine = get_engine()
    if engine is None:
        return set()
    try:
        with engine.connect() as conn:
            rows = conn.execute(text(
                "SELECT column_name, data_type FROM information_schema.columns "
                "WHERE table_schema = DATABASE() AND table_name = :t"
            ), {"t": table_name}).fetchall()
        return {r[0].lower() for r in rows if (r[1] or "").lower() in _INT_DB_TYPES}
    except Exception as e:
        logger.error("get_int_columns error (%s): %s", table_name, e)
        return set()


def get_date_columns(table_name: str) -> set:
    """أعمدة التاريخ من نوع العمود في الـDB (date/datetime/timestamp) — أدق من الاسم."""
    engine = get_engine()
    if engine is None:
        return set()
    try:
        with engine.connect() as conn:
            rows = conn.execute(text(
                "SELECT column_name, data_type FROM information_schema.columns "
                "WHERE table_schema = DATABASE() AND table_name = :t"
            ), {"t": table_name}).fetchall()
        return {r[0].lower() for r in rows if (r[1] or "").lower() in _DATE_DB_TYPES}
    except Exception as e:
        logger.error("get_date_columns error (%s): %s", table_name, e)
        return set()


def _date_blank(v):
    """قيمة تاريخ فاضية؟ يشمل None/NaN/'' و الرقم 0 (اللي بيتفسّر غلط كـ1970-01-01) و 0000-00-00."""
    if v is None:
        return True
    try:
        if pd.isna(v):
            return True
    except (TypeError, ValueError):
        pass
    if isinstance(v, str) and v.strip() in ("", "0", "0000-00-00", "00/00/0000"):
        return True
    if isinstance(v, (int, float)) and not isinstance(v, bool) and v == 0:
        return True   # صفر رقمي = فاضي (يمنع pd.to_datetime(0) → 1970-01-01)
    return False


def _clean_date_columns(df, cols, date_cols):
    """يحوّل أعمدة التاريخ لـ datetime، والفاضي/الغلط/الصفر → NULL (in-place)."""
    epoch = pd.Timestamp("1970-01-01 00:00:00")
    for col in cols:
        if col.lower() not in date_cols:
            continue
        try:
            s = df[col].apply(lambda v: None if _date_blank(v) else v)
            s = pd.to_datetime(s, errors="coerce", dayfirst=True)
            # حماية إضافية: أي 1970-01-01 (ناتج عن صفر) → NULL (مش تاريخ حقيقي في السياق ده)
            s = s.where(s != epoch, other=pd.NaT)
            df[col] = s
        except Exception as e:
            logger.warning("clean date col %s failed: %s", col, e)
            df[col] = df[col].apply(lambda v: None if _date_blank(v) else v)



def compare_table_columns(db_table_name: str, excel_sheet_name: str,
                           ex_source, with_debug: bool = False):
    """
    مقارنة أعمدة الجدول بأعمدة الشيت.
    ex_source: إما DataFrame محمل مسبقاً، أو مسار ملف Excel.
    هذا يمنع إعادة فتح الملف من الـ disk إذا كان محمولاً في الذاكرة.
    """
    debug: list = []
    try:
        if isinstance(ex_source, pd.DataFrame):
            df_excel = ex_source
        elif ex_source:
            df_excel = pd.read_excel(ex_source, sheet_name=excel_sheet_name)
        else:
            return False, ["❌ Error: Excel path is missing."]

        excel_cols     = normalize_columns(df_excel.columns)
        excel_filtered = excel_cols - _SYSTEM_COLS

        db_table_name = _assert_valid_table(db_table_name)

        engine = get_engine()
        if engine is None:
            return False, ["❌ لا يوجد اتصال بقاعدة البيانات"]

        db_cols = normalize_columns(get_table_columns(db_table_name))
        if not db_cols:
            return False, [f"❌ لم يتم العثور على أعمدة لجدول {db_table_name}"]

        db_filtered = db_cols - _SYSTEM_COLS

        debug.append("--- Comparison with Filter ---")
        debug.append("Excel set       : " + str(sorted(excel_filtered)))
        debug.append("DB set (Filtered): " + str(sorted(db_filtered)))

        missing = excel_filtered - db_filtered
        extra   = db_filtered - excel_filtered

        if not missing:
            debug.append("✅ Match Success (Ignored system columns)")
            match = True
        else:
            debug.append("❌ Missing in DB : " + str(missing))
            debug.append("⚠️ Extra in DB  : " + str(extra))
            match = False

        return match, (debug if with_debug else [])
    except Exception as e:
        return False, ["❌ compare_table_columns Error: " + str(e)]


class InvalidTableError(ValueError):
    """يُرفع لو اسم الجدول مش موجود فعلياً في القاعدة — يمنع حقن SQL عن طريق حقل الـ table."""
    pass


def _assert_valid_table(table_name: str) -> str:
    """
    يتحقق إن اسم الجدول موجود فعلاً في INFORMATION_SCHEMA (case-insensitive)
    قبل ما يتحط جوه أي SQL خام كـ identifier. يرجّع الاسم بحروفه الحقيقية في القاعدة.
    """
    real_tables = get_all_tables()
    lookup = {t.lower(): t for t in real_tables}
    key = (table_name or "").strip().lower()
    if key not in lookup:
        raise InvalidTableError("Invalid table.")
    return lookup[key]


def get_all_tables() -> list:
    """كل الجداول في قاعدة البيانات — عن طريق SQLAlchemy Inspector (بدون فلتر صلاحيات)."""
    engine = get_engine()
    if engine is None:
        return []
    try:
        return sorted(sa_inspect(engine).get_table_names())
    except Exception as e:
        logger.error("get_all_tables error: %s", e)
        return []


def export_table_to_dataframe(table_name: str) -> pd.DataFrame:
    """يرجّع كل صفوف الجدول كـ DataFrame — لزرار تحميل/تصدير البيانات."""
    table_name = _assert_valid_table(table_name)
    engine = get_engine()
    if engine is None:
        raise RuntimeError("لا يوجد اتصال بقاعدة البيانات")
    return pd.read_sql(f"SELECT * FROM {_quote(engine, table_name)}", engine)


def get_available_tables_for_user(appuser, user_id) -> list:
    if appuser is None or user_id is None:
        return ["Select table"]
    try:
        row = appuser[appuser["user_id"] == user_id]
        if row.empty:
            return ["Select table"]
        permissions = str(row.iloc[0]["permissions"]).strip()
        if not permissions or permissions.lower() in ("nan", "none", ""):
            return ["Select table"]
        tables = [t.strip() for t in permissions.split(",") if t.strip()]
        try:
            existing = set(get_all_tables())
            valid = [t for t in tables if t in existing]
            return valid if valid else ["No tables found"]
        except Exception as e:
            logger.error("get_available_tables_for_user error: %s", e)
            return tables if tables else ["No tables found"]
    except Exception:
        return ["Select table"]


# ══════════════════════════════════════════════════════════════
# Activity log — بيتكتب في audit_log الموحّد كصف source='app'
# ══════════════════════════════════════════════════════════════
def log_activity(user_id, username: str, table_name: str, operation: str,
                 rows_affected: int, status: str, error_msg: str = None,
                 ip=None, batch_id=None):
    """
    يسجّل ملخّص كل عملية (Insert/Update/Delete) في audit_log كصف source='app'.
    ده بيكمّل صفوف الـ trigger (source='trigger') — وأهم فايدة إنه بيسجّل العمليات
    الفاشلة كمان (اللي الـ trigger مبيمسكهاش لأنه بيشتغل بس على التعديلات اللي نجحت).
    batch_id بيربط الملخّص ده بصفوف تفاصيله من الـ triggers.
    """
    engine = get_engine(user_id=user_id)
    if engine is None:
        return
    try:
        with engine.begin() as conn:
            conn.execute(text(
                "INSERT INTO audit_log "
                "(source, batch_id, table_name, operation, rows_affected, status, error_msg, "
                " user_id, changed_by, ip_address, changed_at) "
                "VALUES ('app', :batch_id, :table_name, :operation, :rows_affected, :status, "
                ":error_msg, :user_id, :changed_by, :ip, :changed_at)"
            ), {
                "batch_id": batch_id, "table_name": table_name,
                "operation": (operation or "").upper(), "rows_affected": rows_affected,
                "status": status, "error_msg": error_msg, "user_id": user_id,
                "changed_by": username or "", "ip": ip, "changed_at": _now_egypt(),
            })
    except Exception as e:
        logger.error("log_activity error: %s", e)


# ══════════════════════════════════════════════════════════════
# DML — INSERT  (all-or-nothing per chunk)
# ══════════════════════════════════════════════════════════════
def upload_dataframe_to_table(df, table_name: str, created_by=None,
                               username: str = None,
                               progress_callback=None, log_callback=None, ip=None):
    """
    إدراج DataFrame في الجدول صف بصف.

    Returns:
        {
          "success" : bool,
          "message" : str,
          "total"   : int,
          "inserted": int,
          "skipped" : int,
          "failed"  : int,
        }

    progress_callback(float 0→1): يُستدعى بعد كل صف لتحديث الـ Progress Bar.
    """
    _log  = log_callback      or (lambda m: None)
    _prog = progress_callback or (lambda v: None)
    batch_id = str(uuid.uuid4())  # يربط ملخّص العملية بصفوف تفاصيلها في الأوديت

    table_name = _assert_valid_table(table_name)

    engine = get_engine(user_id=created_by)
    if engine is None:
        return {"success": False,
                "message": "❌ فشل الرفع: لا يوجد اتصال بقاعدة البيانات",
                "total": 0, "inserted": 0, "skipped": 0, "failed": 0}

    if df is None or df.empty:
        return {"success": False,
                "message": f"❌ فشل الرفع لجدول {table_name}: الملف فارغ",
                "total": 0, "inserted": 0, "skipped": 0, "failed": 0}

    total = len(df)
    _log(f"🚀 بدء الرفع لجدول: [{table_name}] — {total} صف")

    # تقسيم Site_Location «عرض, طول» على Latitude/Longitude (لو الجدول بيدعمهم)
    try:
        _split_site_location(df, table_name, log=_log)
    except Exception as e:
        _log(f"⚠️ تعذّر تقسيم Site_Location: {e}")

    # كشف أعمدة التاريخ من نوع العمود في الـDB (أدق من الاسم) + بالاسم كمان احتياطي
    date_cols = get_date_columns(table_name)
    for col in df.columns:
        if col.lower() in date_cols or _is_date_col(col):
            try:
                df[col] = pd.to_datetime(df[col], dayfirst=True, errors="coerce")
            except Exception as e:
                _log(f"خطأ في تحويل التواريخ: {e}")

    db_cols  = get_table_columns(table_name)
    computed = set(get_computed_columns(table_name))

    try:
        valid_cols = [c for c in df.columns
                      if c.lower() in db_cols
                      and c.lower() not in _SYSTEM_COLS
                      and c.lower() not in computed]
        _log(f"🔍 الأعمدة المرفوعة: {valid_cols}")

        # تنظيف الأرقام والتواريخ + تتبّع الخلايا اللي بقت NULL (فاضية أصلاً / قيمة اتفقدت)
        numeric_cols = get_numeric_columns(table_name)
        coerced = _clean_and_track(df, valid_cols, numeric_cols, date_cols, log=_log,
                                   bool_cols=get_bool_columns(table_name))
        lost = [r for r in coerced if r["kind"] == "lost"]
        empt = [r for r in coerced if r["kind"] == "empty"]
        if lost:
            _log(f"⚠️ {len(lost)} خلية كان فيها قيمة واتحوّلت NULL (قيمة غلط) — من ضمنها:")
            for r in lost[:15]:
                _log(f"   • سطر {r['row']} — {r['col']}: «{r['old']}»")
        if empt:
            _log(f"ℹ️ {len(empt)} خلية فاضية اتحوّلت NULL (طبيعي)")

        # تحذير صريح: أعمدة في الملف مش هتترفع (مش مطابقة للجدول) — بدل التجاهل الصامت
        ignored = [c for c in df.columns
                   if c.lower() not in db_cols and c.lower() not in _SYSTEM_COLS]
        if ignored:
            _log(f"⚠️ أعمدة في الملف مش هتترفع (مش موجودة في الجدول): {ignored}")

        # تحذير: أعمدة NOT NULL مطلوبة وناقصة من الملف
        required = get_required_columns(table_name)
        valid_lower = {c.lower() for c in valid_cols}
        missing_required = [c for c in required if c not in valid_lower and c != "created_by"]
        if missing_required:
            _log(f"❌ أعمدة مطلوبة (NOT NULL) ناقصة من الملف: {missing_required}")
    except Exception as e:
        msg = "❌ خطأ في فلترة الأعمدة: " + str(e)
        _log(msg)
        return {"success": False, "message": msg,
                "total": total, "inserted": 0, "skipped": 0, "failed": 0}

    # created_by متستبعدش من valid_cols عشان محدش يقدر يبعتها في ملف الإكسيل
    # نفسه ويزوّرها — لازم تتضاف هنا صراحةً بقيمة اليوزر الحقيقي اللي عامل
    # الرفع (created_by جاي من الـ session مش من الإكسيل).
    sql_cols = list(valid_cols)
    if "created_by" in db_cols:
        sql_cols.append("created_by")

    col_sql    = ", ".join(_quote(engine, c) for c in sql_cols)
    param_sql  = ", ".join(f":p{i}" for i in range(len(sql_cols)))
    sql        = f"INSERT INTO {_quote(engine, table_name)} ({col_sql}) VALUES ({param_sql})"

    inserted = skipped = failed = 0
    failed_rows = []

    # ── فحص مسبق: أعمدة INT فيها كسور → الصف يفشل (متترفعش) عشان تشوفه وتصلّحه ──
    int_valid = [c for c in valid_cols if c.lower() in get_int_columns(table_name)]
    src_all = df[valid_cols].to_dict("records")
    rows_data, positions, good_src = [], [], []
    for i, row in enumerate(src_all):
        bad_int = None
        for c in int_valid:
            v = clean_value(row.get(c))
            if v is None:
                continue
            try:
                if float(v) != int(float(v)):
                    bad_int = (c, v); break
            except (ValueError, TypeError):
                pass
        if bad_int is not None:
            rec = {c: _json_safe_val(row.get(c)) for c in valid_cols}
            rec["سطر الإكسيل"] = i + 2
            rec["سبب الفشل"] = f"قيمة بكسور «{_json_safe_val(bad_int[1])}» في عمود رقم صحيح ({bad_int[0]})"
            failed_rows.append(rec); failed += 1
            continue
        params = {f"p{j}": clean_value(row[c]) for j, c in enumerate(valid_cols)}
        if "created_by" in db_cols:
            params[f"p{len(valid_cols)}"] = created_by
        rows_data.append(params); positions.append(i + 2); good_src.append(row)
    if failed:
        _log(f"⚠️ {failed} صف فيه قيمة بكسور في عمود رقم صحيح — اتفصلوا للتصدير")
    ngood = len(rows_data)

    # ── Hybrid: bulk سريع الأول؛ لو فشل نرجع صف-صف نعزل الغلط ──
    try:
        with engine.begin() as conn:
            _set_audit_user(conn, created_by, username, ip, batch_id)
            for start in range(0, ngood, _CHUNK_SIZE):
                chunk = rows_data[start : start + _CHUNK_SIZE]
                conn.execute(text(sql), chunk)
                inserted += len(chunk)
                _prog((start + len(chunk)) / max(ngood, 1))
    except Exception as e_bulk:
        inserted = 0
        _log(f"⚠️ الرفع الجماعي فشل — بنعزل الصفوف الغلط صف-صف… ({str(e_bulk)[:120]})")
        _MAX_FAILED_REPORT = 500    # سقف الصفوف المرجّعة عشان المتصفح مايعلّقش
        _SYSTEMIC_ABORT = 300       # لو أول 300 صف كلهم فشلوا وصفر نجح = مشكلة عامة (جدول أب ناقص)
        last_reason = ""
        try:
            with engine.begin() as conn:
                _set_audit_user(conn, created_by, username, ip, batch_id)
                for i, params in enumerate(rows_data):
                    try:
                        with conn.begin_nested():
                            conn.execute(text(sql), params)
                        inserted += 1
                    except Exception as re:
                        failed += 1
                        last_reason = _friendly_row_error(re)
                        if len(failed_rows) < _MAX_FAILED_REPORT:
                            rec = {c: _json_safe_val(good_src[i].get(c)) for c in valid_cols}
                            rec["سطر الإكسيل"] = positions[i]
                            rec["سبب الفشل"] = last_reason
                            failed_rows.append(rec)
                    if ngood:
                        _prog((i + 1) / ngood)
                    # وقف بدري لو كله فاشل لنفس السبب (بدل ما نطحن 30 ألف صف)
                    if inserted == 0 and failed >= _SYSTEMIC_ABORT:
                        _log(f"❌ أول {failed} صف كلهم فشلوا لنفس السبب — وقفنا بدري. "
                             f"السبب: {last_reason}")
                        break
        except Exception as e2:
            _log(f"❌ خطأ حرج أثناء الإدراج صف-صف: {e2}")
            log_activity(created_by, username, table_name, "Insert", inserted, "fail", str(e2), ip=ip, batch_id=batch_id)
            return {"success": inserted > 0, "message": str(e2),
                    "total": total, "inserted": inserted, "skipped": skipped,
                    "failed": total - inserted, "failed_rows": failed_rows,
                    "coerced": coerced}
        if failed:
            _log(f"⚠️ {failed} صف فشل ومتّرفعش — تقدر تصدّرهم بأسبابهم")

    msg = (f"✅ جدول {table_name}: تم إدراج {inserted}"
           f", تخطي {skipped}, فشل {failed}")
    log_activity(created_by, username, table_name, "Insert", inserted,
                 "success" if inserted > 0 else "fail", ip=ip, batch_id=batch_id)
    return {"success": inserted > 0, "message": msg,
            "total": total, "inserted": inserted, "skipped": skipped, "failed": failed,
            "failed_rows": failed_rows, "coerced": coerced}


# ══════════════════════════════════════════════════════════════
# تسجيل ذاتي لتفاصيل الصفوف (للجداول من غير triggers) — عشان زر التراجع يشتغل عليها
# ══════════════════════════════════════════════════════════════
def _has_triggers(table_name):
    """هل الجدول عليه audit triggers؟ لو مفيش بنكتب تفاصيل الصفوف يدوي عشان الـUndo."""
    engine = get_engine()
    if engine is None:
        return True
    try:
        with engine.connect() as conn:
            n = conn.execute(text(
                "SELECT COUNT(*) FROM information_schema.TRIGGERS "
                "WHERE TRIGGER_SCHEMA = DATABASE() AND EVENT_OBJECT_TABLE = :t"
            ), {"t": table_name}).scalar()
        return bool(n)
    except Exception:
        return True   # في الشك: نعتبر فيه triggers فما نكتبش تفاصيل مكررة


def _write_row_audits(conn, table_name, operation, records, batch_id, user_id, username, ip):
    """يكتب صف audit تفصيلي (source='app', pk_value, changes) لكل صف —
    يخلّي زر التراجع يعرف يعكس العملية حتى لو الجدول مالوش triggers."""
    for rec in records:
        conn.execute(text(
            "INSERT INTO audit_log (table_name, operation, pk_value, changes, source, batch_id, "
            "rows_affected, status, changed_by, user_id, ip_address, changed_at) "
            "VALUES (:t, :op, :pk, :ch, 'app', :b, 1, 'success', :by, :uid, :ip, NOW())"
        ), {"t": table_name, "op": operation,
            "pk": (str(rec["pk"]) if rec.get("pk") is not None else None),
            "ch": json.dumps(rec["changes"], ensure_ascii=False, default=str),
            "b": batch_id, "by": username, "uid": user_id, "ip": ip})


# ══════════════════════════════════════════════════════════════
# DML — SOFT DELETE
# ══════════════════════════════════════════════════════════════
def soft_delete_from_dataframe(df, table_name: str, updated_by=None,
                                username: str = None,
                                progress_callback=None, log_callback=None, ip=None, **_kw):
    """
    Soft delete (is_deleted=1) للصفوف المحددة بالـ PK.

    Returns:
        {
          "success"   : bool,
          "message"   : str,
          "total"     : int,
          "deleted"   : int,
          "not_found" : int,
          "failed"    : int,
        }
    """
    _log  = log_callback      or (lambda m: None)
    _prog = progress_callback or (lambda v: None)
    batch_id = str(uuid.uuid4())  # يربط ملخّص العملية بصفوف تفاصيلها في الأوديت

    table_name = _assert_valid_table(table_name)

    engine = get_engine(user_id=updated_by)
    if engine is None:
        return {"success": False,
                "message": "❌ فشل الحذف: لا يوجد اتصال بقاعدة البيانات",
                "total": 0, "deleted": 0, "not_found": 0, "failed": 0}

    if df is None or df.empty:
        return {"success": False,
                "message": "❌ فشل الحذف: الملف فارغ",
                "total": 0, "deleted": 0, "not_found": 0, "failed": 0}

    pk = get_primary_key(table_name)
    if not pk:
        return {"success": False,
                "message": f"❌ لم يتم العثور على Primary Key لجدول {table_name}",
                "total": 0, "deleted": 0, "not_found": 0, "failed": 0}

    pk_lower    = pk.lower()
    excel_lower = [c.lower() for c in df.columns]
    if pk_lower not in excel_lower:
        return {"success": False,
                "message": f"❌ عمود الـ PK [{pk}] غير موجود في الإكسيل",
                "total": 0, "deleted": 0, "not_found": 0, "failed": 0}

    pk_col = next(c for c in df.columns if c.lower() == pk_lower)
    total  = len(df)
    deleted = not_found = failed = 0

    # updated_by/updated_at اختياريين — بعض الجداول (زي client_invoice) مفيهاش
    _dcols = get_table_columns(table_name)
    _sets = ["is_deleted = 1"]
    if "updated_by" in _dcols:
        _sets.append(f"{_quote(engine, 'updated_by')} = :user_id")
    if "updated_at" in _dcols:
        _sets.append(f"{_quote(engine, 'updated_at')} = :updated_at")
    sql = text(f"UPDATE {_quote(engine, table_name)} SET {', '.join(_sets)} "
               f"WHERE {_quote(engine, pk)} = :pk_val")

    # الجداول من غير triggers: نسجّل تفاصيل كل صف يدوي عشان زر التراجع يشتغل
    _trg = _has_triggers(table_name)
    del_records = []
    try:
        with engine.begin() as conn:
            _set_audit_user(conn, updated_by, username, ip, batch_id)
            for i, (_, row) in enumerate(df.iterrows()):
                pk_val = clean_value(row[pk_col])
                try:
                    result = conn.execute(sql, {
                        "user_id": updated_by, "pk_val": pk_val,
                        "updated_at": _now_egypt(),
                    })
                    if result.rowcount > 0:
                        deleted += 1
                        if not _trg:
                            # نسجّله كـUPDATE على is_deleted عشان التراجع يرجّعه لـ0
                            del_records.append({"pk": pk_val, "changes": {"is_deleted": {"old": 0, "new": 1}}})
                    else:
                        not_found += 1
                except Exception as e:
                    failed += 1
                    _log(f"❌ فشل حذف الصف {i} (pk={pk_val}): {e}")
                _prog((i + 1) / total)
            if del_records:
                _write_row_audits(conn, table_name, "UPDATE", del_records, batch_id, updated_by, username, ip)
    except Exception as e:
        _log(f"❌ خطأ حرج أثناء الحذف: {e}")
        log_activity(updated_by, username, table_name, "Delete", deleted, "fail", str(e), ip=ip, batch_id=batch_id)
        return {"success": False, "message": str(e),
                "total": total, "deleted": deleted, "not_found": not_found, "failed": failed}

    msg = f"🗑️ تم إخفاء {deleted} سجل بنجاح."
    if not_found:
        msg += f" (تجاهل {not_found} غير موجود)"
    if failed:
        msg += f" (فشل {failed})"
    logger.info("✅ عملية حذف [%s]: %s", table_name, msg)
    log_activity(updated_by, username, table_name, "Delete", deleted,
                 "success" if deleted > 0 else "fail",
                 f"not_found={not_found}, failed={failed}" if (not_found or failed) else None, ip=ip, batch_id=batch_id)
    return {"success": deleted > 0, "message": msg,
            "total": total, "deleted": deleted, "not_found": not_found, "failed": failed}


# ══════════════════════════════════════════════════════════════
# DML — UPDATE
# ══════════════════════════════════════════════════════════════
def update_dataframe_to_table(df, table_name: str, updated_by=None,
                               username: str = None,
                               progress_callback=None, log_callback=None, ip=None, **_kw):
    """ تحديث صفوف موجودة في الجدول بناءً على الـ PK """
    _log  = log_callback      or (lambda m: None)
    _prog = progress_callback or (lambda v: None)
    batch_id = str(uuid.uuid4())  # يربط ملخّص العملية بصفوف تفاصيلها في الأوديت

    table_name = _assert_valid_table(table_name)

    engine = get_engine(user_id=updated_by)
    if engine is None:
        return {"success": False,
                "message": "❌ فشل التحديث: لا يوجد اتصال بقاعدة البيانات",
                "total": 0, "updated": 0, "skipped": 0, "failed": 0}

    if df is None or df.empty:
        return {"success": False,
                "message": "❌ فشل التحديث: الملف فارغ",
                "total": 0, "updated": 0, "skipped": 0, "failed": 0}

    total = len(df)
    _log(f"🔄 بدء التحديث لجدول: [{table_name}] — {total} صف")

    pk = get_primary_key(table_name)
    if not pk:
        return {"success": False,
                "message": f"❌ لم يتم العثور على Primary Key لجدول {table_name}",
                "total": total, "updated": 0, "skipped": 0, "failed": 0}

    db_cols  = get_table_columns(table_name)
    computed = set(get_computed_columns(table_name))
    pk_lower = pk.lower()

    updatable = [c for c in df.columns
                 if c.lower() in db_cols
                 and c.lower() not in _SYSTEM_COLS
                 and c.lower() not in computed
                 and c.lower() != pk_lower]

    if not updatable:
        return {"success": False,
                "message": "❌ لا توجد أعمدة قابلة للتحديث في الملف",
                "total": total, "updated": 0, "skipped": 0, "failed": 0}

    date_cols = get_date_columns(table_name)
    for col in updatable:
        if col.lower() in date_cols or _is_date_col(col):
            try:
                df[col] = pd.to_datetime(df[col], dayfirst=True, errors="coerce")
            except Exception:
                pass

    # تنظيف الأرقام: يشيل فواصل الآلاف (1,285.00) قبل التحديث
    _clean_numeric_columns(df, updatable, get_numeric_columns(table_name), get_bool_columns(table_name))
    # تنظيف التواريخ: الفاضي → NULL
    _clean_date_columns(df, updatable, date_cols)

    pk_col     = next(c for c in df.columns if c.lower() == pk_lower)
    set_clause = ", ".join(f"{_quote(engine, c)} = :p{i}" for i, c in enumerate(updatable))
    # updated_by/updated_at اختياريين — بعض الجداول (زي client_invoice) مفيهاش
    _dcols = get_table_columns(table_name)
    if "updated_at" in _dcols:
        set_clause += f", {_quote(engine, 'updated_at')} = :updated_at_val"
    if "updated_by" in _dcols:
        set_clause += f", {_quote(engine, 'updated_by')} = :user_id"
    sql = text(f"UPDATE {_quote(engine, table_name)} SET {set_clause} WHERE {_quote(engine, pk)} = :pk_val")

    updated = skipped = failed = 0

    # الجداول من غير triggers: نسجّل القيم القديمة عشان زر التراجع يرجّعها
    _trg = _has_triggers(table_name)
    upd_records = []
    old_sql = text(f"SELECT {', '.join(_quote(engine, c) for c in updatable)} "
                   f"FROM {_quote(engine, table_name)} WHERE {_quote(engine, pk)} = :v") if not _trg else None

    try:
        _MAX_FAIL_LOG = 50          # سقف رسائل الفشل عشان مايغرقش اللوج
        _SYSTEMIC_ABORT = 300       # كله فاشل وصفر اتحدّث = مشكلة عامة → نوقف بدري
        last_reason = ""
        with engine.begin() as conn:
            _set_audit_user(conn, updated_by, username, ip, batch_id)
            for i, (_, row) in enumerate(df.iterrows()):
                pk_val = clean_value(row[pk_col])
                params = {f"p{j}": _coerce_value(c, row[c]) for j, c in enumerate(updatable)}
                params["pk_val"] = pk_val
                params["user_id"] = updated_by
                params["updated_at_val"] = _now_egypt()
                old_row = None
                if not _trg:
                    old_row = conn.execute(old_sql, {"v": pk_val}).mappings().fetchone()
                try:
                    result = conn.execute(sql, params)
                    if result.rowcount > 0:
                        updated += 1
                        if not _trg and old_row is not None:
                            changes = {c: {"old": old_row.get(c), "new": params[f"p{j}"]}
                                       for j, c in enumerate(updatable)}
                            upd_records.append({"pk": pk_val, "changes": changes})
                    else:
                        skipped += 1
                except Exception as e:
                    failed += 1
                    last_reason = _friendly_row_error(e)
                    if failed <= _MAX_FAIL_LOG:
                        _log(f"❌ فشل تحديث الصف {i} (PK={pk_val}): {last_reason}")
                _prog((i + 1) / total)
                if updated == 0 and failed >= _SYSTEMIC_ABORT:
                    _log(f"❌ أول {failed} صف كلهم فشلوا لنفس السبب — وقفنا بدري. السبب: {last_reason}")
                    break
            if upd_records:
                _write_row_audits(conn, table_name, "UPDATE", upd_records, batch_id, updated_by, username, ip)
    except Exception as e:
        _log(f"❌ خطأ حرج أثناء التحديث: {e}")
        log_activity(updated_by, username, table_name, "Update", updated, "fail", str(e), ip=ip, batch_id=batch_id)
        return {"success": False, "message": str(e),
                "total": total, "updated": updated, "skipped": skipped, "failed": failed}

    msg = f"✅ تم تحديث {updated} صف, تخطي {skipped}, فشل {failed}"
    log_activity(updated_by, username, table_name, "Update", updated,
                 "success" if updated > 0 else "fail",
                 f"skipped={skipped}, failed={failed}" if (skipped or failed) else None, ip=ip, batch_id=batch_id)
    return {"success": updated > 0, "message": msg,
            "total": total, "updated": updated, "skipped": skipped, "failed": failed}


# ══════════════════════════════════════════════════════════════
# DML — PREVIEW (dry-run)
# ══════════════════════════════════════════════════════════════
def preview_insert(df, table_name: str) -> dict:
    if df is None or df.empty:
        return {"ok": False, "message": "الملف فارغ",
                "total": 0, "dup_in_file": 0, "dup_in_db": 0, "null_pk": 0}

    table_name = _assert_valid_table(table_name)

    pk = get_primary_key(table_name)
    if not pk:
        return {"ok": False,
                "message": f"لا يوجد Primary Key لجدول {table_name}",
                "total": len(df), "dup_in_file": 0, "dup_in_db": 0, "null_pk": 0}

    pk_col = next((c for c in df.columns if c.lower() == pk.lower()), None)
    total  = len(df)
    dup_in_file = dup_in_db = null_pk = 0

    if pk_col:
        pk_series   = df[pk_col]
        null_pk     = int(pk_series.isna().sum())
        pk_vals     = pk_series.dropna()
        dup_in_file = int(len(pk_vals) - len(pk_vals.unique()))

        engine = get_engine()
        if engine and not pk_vals.empty:
            try:
                with engine.connect() as conn:
                    existing = 0
                    pk_list = list(pk_vals)
                    for start in range(0, len(pk_list), 1000):
                        chunk = pk_list[start:start + 1000]
                        ph    = ", ".join(f":v{j}" for j in range(len(chunk)))
                        params = {f"v{j}": v for j, v in enumerate(chunk)}
                        r = conn.execute(
                            text(f"SELECT COUNT(*) FROM {_quote(engine, table_name)} "
                                 f"WHERE {_quote(engine, pk)} IN ({ph})"),
                            params,
                        ).scalar()
                        existing += r or 0
                    dup_in_db = existing
            except Exception:
                dup_in_db = 0

    fk_warns = _preview_fk_issues(df, table_name)   # فحص الآباء (FK) قبل الرفع
    ok    = (dup_in_file == 0 and dup_in_db == 0 and null_pk == 0 and not fk_warns)
    lines = [
        f"📊 Preview for [{table_name}]:",
        f"   Total rows        : {total}",
        f"   Null PK           : {null_pk}",
        f"   Duplicates in file: {dup_in_file}",
        f"   Duplicates in DB  : {dup_in_db}",
    ]
    if null_pk:
        lines.append(f"❌ {null_pk} صف بمفتاح فارغ")
    if dup_in_file:
        lines.append(f"❌ {dup_in_file} مكرر في الملف")
    if dup_in_db:
        lines.append(f"❌ {dup_in_db} مكرر في قاعدة البيانات")
    lines.extend(fk_warns)   # تحذيرات الآباء الفاضية / القيم اليتيمة
    if ok:
        lines.append("✅ الشكل سليم (مفاتيح/تكرار/روابط) — راجع نتيجة «فحص البيانات» فوق كمان")
    elif fk_warns:
        lines.append("⚠️ في مشاكل روابط — الرفع هيترفض. ارفع الجداول الأب الأول.")

    return {"ok": ok, "message": "\n".join(lines),
            "total": total, "dup_in_file": dup_in_file,
            "dup_in_db": dup_in_db, "null_pk": null_pk}
