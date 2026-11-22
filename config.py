"""
P Zone - إعدادات الاتصال بقاعدة البيانات (MySQL)
==================================================
"""
import json
import logging
import os
import sys
import urllib
from sqlalchemy import create_engine, text
from sqlalchemy.pool import QueuePool
import bcrypt

try:
    import pymysql  # noqa: F401 — مطلوبة لـ SQLAlchemy dialect "mysql+pymysql"
    _PYMYSQL_AVAILABLE = True
except ImportError:
    _PYMYSQL_AVAILABLE = False

# ملاحظة: إعداد اللوجات (console + ملف بيتدوّر) بيتعمل مرّة واحدة في core.py.
# مبنعملوش هنا عشان ميتكررش.
logger = logging.getLogger(__name__)

# ── إعدادات الاتصال: بتتقرا من نفس db_config.json اللي بيستخدمه db_conn.py
#    (مشروع الـ uploader) — مصدر واحد بس لبيانات الاتصال، عشان محدش يضطر
#    يكتبها مرتين في مكانين مختلفين ويحصل تعارض بينهم ──
_CONFIG_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "..", "excel_sqlserver-uploader", "db_config.json"
)

def _load_db_config() -> dict:
    try:
        if os.path.exists(_CONFIG_PATH):
            with open(_CONFIG_PATH, "r", encoding="utf-8") as f:
                return json.load(f)
    except Exception as e:
        logger.warning("_load_db_config error: %s", e)
    return {}

# ── مصدر واحد لإعدادات الاتصال ──
# بدل ما نكرّر منطق قراءة (متغيرات البيئة + الملف) هنا وفي db_conn.py، بنعيد استخدام
# قيم db_conn مباشرةً (هو بيقرا نفس الـ env vars + نفس db_config.json). لو db_conn مش
# متاح لأي سبب، بنرجع للقراءة المحلية كـ fallback.
_UPLOADER_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "excel_sqlserver-uploader"))
if _UPLOADER_DIR not in sys.path:
    sys.path.insert(0, _UPLOADER_DIR)
try:
    import db_conn as _dbc
    DEFAULT_SERVER_NAME   = _dbc.DEFAULT_SERVER_NAME
    DEFAULT_DATABASE_NAME = _dbc.DEFAULT_DATABASE_NAME
    DEFAULT_PORT          = _dbc.DEFAULT_PORT
    DEFAULT_USERNAME      = _dbc.DEFAULT_USERNAME
    DEFAULT_PASSWORD      = _dbc.DEFAULT_PASSWORD
except Exception as _e:  # fallback: قراءة محلية لو db_conn مش متاح
    logger.warning("config: could not reuse db_conn config (%s) — reading locally", _e)
    _cfg = _load_db_config()
    DEFAULT_SERVER_NAME   = os.environ.get("PZ_DB_SERVER")   or _cfg.get("server",   "pzsql")
    DEFAULT_DATABASE_NAME = os.environ.get("PZ_DB_DATABASE") or _cfg.get("database", "project_costing")
    DEFAULT_PORT          = int(os.environ.get("PZ_DB_PORT") or _cfg.get("port") or 3306)
    DEFAULT_USERNAME      = os.environ.get("PZ_DB_USERNAME") or _cfg.get("username", "")
    DEFAULT_PASSWORD      = os.environ.get("PZ_DB_PASSWORD") or _cfg.get("password", "")

USERS_TABLE     = "app_users"
USERNAME_COLUMN = "Username"
PASSWORD_COLUMN = "Password_Hash"

# ── قفل الحساب بعد محاولات دخول فاشلة (قابل للضبط من متغيرات البيئة) ──
LOCKOUT_THRESHOLD = int(os.environ.get("LOGIN_LOCKOUT_THRESHOLD", "5"))   # عدد المحاولات
LOCKOUT_MINUTES   = int(os.environ.get("LOGIN_LOCKOUT_MINUTES", "15"))    # مدة القفل بالدقايق

_engines: dict = {}

def _build_engine(srv: str, db: str):
    if not _PYMYSQL_AVAILABLE:
        raise RuntimeError("pymysql غير متاح — لازم تتثبت عشان تتصل بـ MySQL.")
    usr = urllib.parse.quote_plus(DEFAULT_USERNAME)
    pwd = urllib.parse.quote_plus(DEFAULT_PASSWORD)
    url = f"mysql+pymysql://{usr}:{pwd}@{srv}:{DEFAULT_PORT}/{db}?charset=utf8mb4"
    return create_engine(
        url,
        poolclass=QueuePool,
        pool_size=5,
        max_overflow=10,
        pool_timeout=30,
        pool_recycle=1800,
        pool_pre_ping=True,
    )

def get_engine(server: str = None, database: str = None, user_id=None):
    # user_id متجاهَل عمدًا: engine مشترك واحد لكل (server, database) — الـpool
    # بيتشارك بين كل المستخدمين بدل ما كل واحد ياخد pool صغير خاص بيهدر اتصالات.
    srv = (server or DEFAULT_SERVER_NAME).strip()
    db  = (database or DEFAULT_DATABASE_NAME).strip()
    key = ("db", srv.lower(), db.lower())

    if key not in _engines or _engines[key] is None:
        try:
            _engines[key] = _build_engine(srv, db)
        except RuntimeError as e:
            logger.error("ENGINE CREATION RuntimeError (key=%s): %s", key, e)
            _engines[key] = None
            return None
        except Exception as e:
            logger.error("ENGINE CREATION ERROR (key=%s): %s", key, e)
            _engines[key] = None
            return None

    return _engines.get(key)

def verify_user(Username: str, plain_password: str, ip: str = None) -> dict:
    """
    بترجّع dict:
      {"status": "ok", "user_id": ..., "name": ..., "permissions": ...}
      {"status": "bad_creds"}
      {"status": "locked", "locked_until": ...}   # الحساب متوقّف مؤقتاً
      {"status": "no_db"}
      {"status": "error"}

    قفل الحساب: بعد LOCKOUT_THRESHOLD محاولة فاشلة متتالية، الحساب بيتقفل
    LOCKOUT_MINUTES دقيقة. أول دخول ناجح بيصفّر العدّاد.
    """
    if not Username or not plain_password:
        return {"status": "bad_creds"}

    engine = get_engine()
    if engine is None:
        logger.error("verify_user: no engine.")
        return {"status": "no_db"}

    try:
        with engine.begin() as conn:
            row = conn.execute(text(
                "SELECT user_id, Password_Hash, Name, permissions, allowed_tables, "
                "failed_attempts, locked_until, "
                "(locked_until IS NOT NULL AND locked_until > NOW()) AS is_locked, "
                "last_login, last_login_ip, idle_exempt "
                f"FROM {USERS_TABLE} WHERE Username = :username"
            ), {"username": Username.strip()}).fetchone()

            if row is None:
                return {"status": "bad_creds"}                    # المستخدم مش موجود

            if row[7]:                                            # الحساب متوقّف حالياً
                return {"status": "locked",
                        "locked_until": row[6].isoformat() if row[6] else None}

            try:
                password_ok = bcrypt.checkpw(plain_password.encode(), row[1].encode())
            except Exception as e:
                logger.error("verify_user bcrypt error: %s", e)
                return {"status": "error"}

            if password_ok:
                prev_login    = row[8]   # آخر دخول سابق (قبل الحالي) — ده اللي بنعرضه للمستخدم
                prev_login_ip = row[9]
                # نسجّل الدخول الحالي (وقت + IP) ونصفّر عدّاد المحاولات
                conn.execute(text(
                    f"UPDATE {USERS_TABLE} SET last_login = NOW(), last_login_ip = :ip, "
                    "failed_attempts = 0, locked_until = NULL WHERE user_id = :id"
                ), {"ip": ip, "id": row[0]})
                return {"status": "ok", "user_id": row[0], "name": row[2],
                        "permissions": row[3], "allowed_tables": row[4],
                        "last_login": prev_login.strftime("%d/%m/%Y %H:%M") if prev_login else None,
                        "last_login_ip": prev_login_ip,
                        "idle_exempt": bool(row[10]) if len(row) > 10 else False}

            # باسورد غلط → نزوّد العدّاد، ونقفل لو وصل الحد
            attempts = (row[5] or 0) + 1
            if attempts >= LOCKOUT_THRESHOLD:
                conn.execute(text(
                    f"UPDATE {USERS_TABLE} SET failed_attempts = :a, "
                    "locked_until = DATE_ADD(NOW(), INTERVAL :m MINUTE) WHERE user_id = :id"
                ), {"a": attempts, "m": LOCKOUT_MINUTES, "id": row[0]})
                logger.warning("ACCOUNT_LOCKED user=%s after %s attempts", Username, attempts)
                return {"status": "locked", "locked_until": None}
            conn.execute(text(
                f"UPDATE {USERS_TABLE} SET failed_attempts = :a WHERE user_id = :id"
            ), {"a": attempts, "id": row[0]})
            return {"status": "bad_creds"}

    except Exception as e:
        logger.error("verify_user DB error: %s", e)
        return {"status": "no_db"}
