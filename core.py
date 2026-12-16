"""
core.py — الأساس المشترك لكل أجزاء التطبيق (foundation module).

بيحتوي على: الاتصال بالداتابيز (_db)، الثوابت، الـ limiter، مخزّن ملفات الإكسل
المؤقت، دوال الصلاحيات، الـ decorators، وإعدادات الأمان (CSRF + الهيدرز + ProxyFix).

مهم: الموديول ده مبيستوردش أي blueprint — عشان نتجنّب الـ circular imports.
كل الـ blueprints بتستورد منه، والـ app factory (app.py) بيجمّع كله مع بعض.
"""
import datetime
import functools
import hashlib
import logging
import os
import re
import secrets
import tempfile
import threading
import time
from logging.handlers import RotatingFileHandler

from flask import request, jsonify, session, g, Response
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_caching import Cache

# ── إعداد اللوجات: console + ملف بيتدوّر تلقائياً (5MB × 10 ملفات = 50MB كحد أقصى) ──
# بدل ما اللوجات تروح للـ console بس وتضيع مع قفل التيرمنال — دلوقتي بتتحفظ في
# logs/app.log وبتتقطّع لما توصل 5MB (app.log.1, app.log.2, ...) عشان متكبرش لا نهائي.
_LOG_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logs")
os.makedirs(_LOG_DIR, exist_ok=True)
_LOG_LEVEL = getattr(logging, os.environ.get("LOG_LEVEL", "INFO").upper(), logging.INFO)
_log_formatter = logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")

_root_logger = logging.getLogger()
_root_logger.setLevel(_LOG_LEVEL)
if not any(isinstance(h, RotatingFileHandler) for h in _root_logger.handlers):
    _console_handler = logging.StreamHandler()
    _console_handler.setFormatter(_log_formatter)
    _file_handler = RotatingFileHandler(
        os.path.join(_LOG_DIR, "app.log"),
        maxBytes=5 * 1024 * 1024, backupCount=10, encoding="utf-8",
    )
    _file_handler.setFormatter(_log_formatter)
    _root_logger.addHandler(_console_handler)
    _root_logger.addHandler(_file_handler)

logger = logging.getLogger("app")

# ── db_conn: ملف المشروع نفسه فقط (الاستيراد من مجلد الـ uploader المجاور اتشال في R0) ──
try:
    import db_conn as _db
    import pandas as pd
    _DB_READY = True
except Exception:
    _db = None
    pd = None
    _DB_READY = False

# ── مسارات ──
# كل الواجهات اتنظّمت تحت frontend/ (الروابط/URLs فضلت زيّها بالظبط — الديسك بس اتنظّم)
BASE_DIR      = os.path.dirname(os.path.abspath(__file__))
FRONTEND_DIR  = os.path.join(BASE_DIR, "frontend")
DASHBOARD_DIR = os.path.join(FRONTEND_DIR, "cost")
CUSTOMER_DIR  = os.path.join(FRONTEND_DIR, "customer")
COST_ENTRY_DIR = os.path.join(FRONTEND_DIR, "data-entry")
CRM_DIR       = os.path.join(FRONTEND_DIR, "crm")
SUBCONTRACT_DIR = os.path.join(FRONTEND_DIR, "subcontract")
RECONCILE_DIR = os.path.join(FRONTEND_DIR, "reconcile")
ADMIN_DIR     = os.path.join(FRONTEND_DIR, "admin")
HOME_DIR      = os.path.join(FRONTEND_DIR, "home")
SHARED_DIR    = os.path.join(FRONTEND_DIR, "shared")
IMG_DIR       = os.path.join(FRONTEND_DIR, "img")
VENDOR_DIR    = os.path.join(FRONTEND_DIR, "vendor")

# ── ثوابت ──
ADMIN_PANEL_SLUG   = os.environ.get("ADMIN_PANEL_SLUG", "n51ils5kxn")
APP_VERSION        = os.environ.get("APP_VERSION", "1.0.0")
ADMIN_PERMISSIONS  = {"admin", "editor", "viewer"}
MIN_PASSWORD_LENGTH = 8
# مهلة الخمول: خروج تلقائي بعد كام ثانية من غير أي نشاط حقيقي (30 دقيقة)
IDLE_TIMEOUT_SECONDS = int(os.environ.get("IDLE_TIMEOUT_SECONDS", 30 * 60))
_SYSTEM_TABLES     = {"app_users", "audit_log", "schema_migrations", "user_sessions"}
# جداول القوائم المرجعية الصغيرة — بتتشال من قوايم اختيار الجداول في data-entry
# وتتدار من شاشة «إدارة القوائم المرجعية» المستقلة (مش بتختفي من منطق الصلاحيات).
REFERENCE_TABLES   = {"العملة", "حالة الاعتماد", "حاله المشروع", "نوع اليومية",
                      "الوحدة", "النشاط", "pzone_role", "المناطق"}
# جداول مخفية تماماً من كل قوايم المستخدم (أبعاد — المستخدم مالهوش دعوة بيها):
# dimdate جدول تقويم بيغذّي تقارير Cost (مايتمسحش)
HIDDEN_TABLES      = {"dimdate"}


def validate_password_strength(pw: str):
    """
    يتحقّق من قوة كلمة المرور. بيرجّع (ok: bool, message: str).
    القواعد: 8+ حرف مع حرف كبير + حرف صغير + رقم + رمز.
    """
    pw = pw or ""
    if len(pw) < MIN_PASSWORD_LENGTH:
        return False, f"كلمة المرور لازم تكون {MIN_PASSWORD_LENGTH} أحرف على الأقل"
    import re as _re
    if not _re.search(r"[A-Z]", pw):
        return False, "كلمة المرور لازم تحتوي حرف إنجليزي كبير (A-Z) على الأقل"
    if not _re.search(r"[a-z]", pw):
        return False, "كلمة المرور لازم تحتوي حرف إنجليزي صغير (a-z) على الأقل"
    if not _re.search(r"[0-9]", pw):
        return False, "كلمة المرور لازم تحتوي رقم (0-9) على الأقل"
    if not _re.search(r"[^A-Za-z0-9]", pw):
        return False, "كلمة المرور لازم تحتوي رمز (مثل !@#$%) على الأقل"
    return True, ""


def restrict_file_perms(path):
    """يقيّد صلاحيات ملف سرّي (secret_key / هاش باسورد الأدمن) على المستخدم الحالي فقط.
    best-effort: أي فشل بيتجاهل من غير ما يكسر التشغيل."""
    try:
        if not os.path.exists(path):
            return
        if os.name == "nt":
            import subprocess
            import getpass
            user = os.environ.get("USERNAME") or getpass.getuser()
            # يشيل الوراثة ويدّي المستخدم الحالي بس تحكم كامل
            subprocess.run(["icacls", path, "/inheritance:r", "/grant:r", f"{user}:F"],
                           capture_output=True, timeout=10)
        else:
            os.chmod(path, 0o600)
    except Exception:
        pass

# ── تخزين مؤقت لملفات Excel المرفوعة: {username: {"path": str, "filename": str}} ──
_excel_cache: dict = {}

# ── مجلد مخصص لملفات الإكسل المرفوعة مؤقتاً ──
_UPLOAD_TMP_DIR = os.path.join(tempfile.gettempdir(), "pzone_cost_control_uploads")
os.makedirs(_UPLOAD_TMP_DIR, exist_ok=True)
_UPLOAD_MAX_AGE_SECONDS = 2 * 60 * 60
_UPLOAD_CLEANUP_INTERVAL_SECONDS = 30 * 60

def _cleanup_stale_uploads():
    while True:
        time.sleep(_UPLOAD_CLEANUP_INTERVAL_SECONDS)
        try:
            now = time.time()
            for fname in os.listdir(_UPLOAD_TMP_DIR):
                fpath = os.path.join(_UPLOAD_TMP_DIR, fname)
                try:
                    if now - os.path.getmtime(fpath) > _UPLOAD_MAX_AGE_SECONDS:
                        os.unlink(fpath)
                        logger.info("Cleaned up stale upload: %s", fname)
                except OSError as e:
                    logger.warning("cleanup: failed to delete %s: %s", fpath, e)
            for username, entry in list(_excel_cache.items()):
                if not os.path.exists(entry.get("path", "")):
                    _excel_cache.pop(username, None)
        except Exception:
            logger.exception("Upload cleanup thread failed")

def start_cleanup_job():
    threading.Thread(target=_cleanup_stale_uploads, daemon=True).start()

# ── حساب تجريبي للتطوير المحلي فقط (مقفول افتراضياً — يتفعّل بـ ENABLE_TEST_USER=1) ──
_TEST_USER_ENABLED = os.environ.get("ENABLE_TEST_USER", "0") == "1"
TEST_USER = {
    "username": os.environ.get("TEST_USER_NAME", "test"),
    "password": os.environ.get("TEST_USER_PASSWORD", "1234"),
    "name": "مستخدم تجريبي",
    "permissions": "viewer",
}

# ── عناصر الـ Workspace (على السيرفر عشان محدش يشوفها إلا لو مسجّل دخول) ──
WORKSPACE_ITEMS = [
    {"label": "Cost",         "label_ar": "التكاليف",       "icon": "fa-solid fa-chart-pie",      "url": "/dashboard/",  "ready": True},
    {"label": "Customer",     "label_ar": "العملاء",         "icon": "fa-solid fa-users",          "url": "/customer/", "ready": True},
    {"label": "Sub Contract", "label_ar": "مقاولات الباطن",  "icon": "fa-solid fa-file-signature", "url": "/subcontract/", "ready": True},
    {"label": "Data Manager", "label_ar": "إدارة البيانات",  "icon": "fa-solid fa-database",       "url": "/cost-entry/", "ready": True},
    {"label": "All",          "label_ar": "الكل",            "icon": "fa-solid fa-border-all",     "url": None, "ready": False},
    {"label": "CRM",          "label_ar": "علاقات العملاء",  "icon": "fa-solid fa-handshake",      "url": "/crm/", "ready": True},
    {"label": "Reconcile",    "label_ar": "مطابقة القيود",   "icon": "fa-solid fa-scale-balanced", "url": "/reconcile/", "ready": True, "gate": "reconcile"},
]

# ── اسم الشركة (البراند) — المصدر الوحيد لكل النصوص الظاهرة (فرونت + manifest) ──
# غيّره هنا بس → يتغيّر في كل مكان (brand.js يتولّد منه، manifest يتحقن منه).
BRAND = "P.Zone"
# الاسم الكامل للتطبيق (اسم الشركة + المنتج) — يظهر في manifest/الفوتر/كارت الحساب
APP_NAME = BRAND + " Cost Control"
# إيميل الدعم الفني (ظاهر للمستخدم في كارت الحساب) — مصدر واحد
IT_SUPPORT_EMAIL = os.environ.get("IT_SUPPORT_EMAIL", "ahmedsalahfarah733@gmail.com")

# ── ألوان تصدير Excel (openpyxl hex بلا #) — مصدر واحد لكل ملفات التصدير ──
# (الفرونت ألوانه من tokens.css؛ دي نظيرها للباك-إند. غيّرهم لتبديل هوية التصدير.)
EXPORT_GREEN = "074237"        # = --primary-green
EXPORT_GREEN_TEXT = "FFFFFF"
EXPORT_RED_FILL = "FDECEC"
EXPORT_RED_TEXT = "C0392B"

# ── ألوان الـPWA (manifest: شريط الحالة + خلفية شاشة البداية) — مصدر واحد ──
PWA_THEME_COLOR = "#022c22"   # theme_color (شريط حالة التطبيق المثبّت)
PWA_BG_COLOR    = "#0e1613"   # background_color (خلفية splash)

# ── تنسيق التواريخ الموحّد للباك-إند (نظير PZFmt في الفرونت) ──
# العرض دايمًا يوم/شهر/سنة. أي endpoint بيطلّع تاريخ للواجهة يستخدم دول بدل .isoformat().
DATE_FMT = "%d/%m/%Y"          # تاريخ بحت
DATETIME_FMT = "%d/%m/%Y %H:%M"  # تاريخ + وقت للـtimestamp

def fmt_date(v):
    """datetime/date -> 'dd/mm/yyyy' أو None. بيسيب النص زي ما هو لو مش تاريخ."""
    if v is None:
        return None
    if isinstance(v, (datetime.datetime, datetime.date)):
        return v.strftime(DATE_FMT)
    return str(v)

def fmt_dt(v):
    """datetime -> 'dd/mm/yyyy HH:MM' أو None."""
    if v is None:
        return None
    if isinstance(v, (datetime.datetime, datetime.date)):
        return v.strftime(DATETIME_FMT)
    return str(v)

# ── الـ Rate Limiter (بيتربط بالـ app في الـ factory عن طريق init_app) ──
#   المفتاح = اليوزر لو داخل، وإلا الـIP. خلف Tailscale Funnel كل الطلبات جاية من 127.0.0.1
#   (الفَنل مابيبعتش IP العميل — اتأكد 2026-10-29)، فالمفتاح بالـIP كان بيخلّي الشركة كلها
#   حصة واحدة (مثلاً 10 دخول في الدقيقة للكل).
def _rate_limit_key():
    u = session.get("username")
    return f"user:{u}" if u else get_remote_address()

def login_rate_key():
    """/api/login: الحد لكل حساب بيتجرّب عليه (ضد تخمين باسورد حساب معيّن)."""
    name = str((request.get_json(silent=True) or {}).get("username") or "").strip().lower()
    return f"login:{name}" if name else get_remote_address()

_RATELIMIT_STORAGE_URI = os.environ.get("RATELIMIT_STORAGE_URI", "memory://")
limiter = Limiter(
    key_func=_rate_limit_key,
    default_limits=["200 per day", "50 per hour"],
    storage_uri=_RATELIMIT_STORAGE_URI,
)

# ── كاش مشترك (يتربط بالـ app في الـ factory عن طريق init_app) ──
# FileSystemCache: يفضل بعد إعادة التشغيل زي ملف الكاش القديم. timeout=0 = بلا انتهاء
# (بنتحكّم في الحداثة بأنفسنا عبر cached_at + التحديث الدوري في الخلفية).
cache = Cache(config={
    "CACHE_TYPE": "FileSystemCache",
    # قابل للتوجيه بـ PZ_CACHE_DIR عشان التستات ماتلوّثش كاش الإنتاج (بيتظبّط في conftest)
    "CACHE_DIR": os.environ.get("PZ_CACHE_DIR") or os.path.join(BASE_DIR, ".cache"),
    "CACHE_DEFAULT_TIMEOUT": 0,
})

# ════════════════════════════════════════
#   ردود الأخطاء الموحّدة
# ════════════════════════════════════════
def _ce_error(msg, code=400):
    return jsonify({"success": False, "message": msg}), code

def _admin_error(msg, code=400):
    return jsonify({"success": False, "message": msg}), code

# ════════════════════════════════════════
#   مساعدات داتابيز مشتركة
# ════════════════════════════════════════
def set_audit_actor(conn, user, user_id=None, ip=None, batch=None, strict=False):
    """يعرّف الـtriggers بفاعل العملية (@app_user/@app_user_id/@app_ip/@app_batch).
    الافتراضي best-effort: لو فشل بنكمّل. strict=True: الخطأ بيطلع للي نادى."""
    from sqlalchemy import text
    try:
        conn.execute(text("SET @app_user = :u, @app_user_id = :uid, @app_ip = :ip, @app_batch = :b"),
                     {"u": user, "uid": user_id, "ip": ip, "b": batch})
    except Exception:
        if strict:
            raise

def parse_pks(data, limit=500):
    """مفاتيح الصفوف من جسم الطلب: pks (مصفوفة) أو pk (واحد) — من غير فاضي/تكرار، بحد أقصى limit."""
    pks = data.get("pks")
    if pks is None:
        single = data.get("pk")
        pks = [single] if single is not None and single != "" else []
    return list(dict.fromkeys([p for p in pks if p is not None and p != ""]))[:limit]

def json_errors(fn):
    """يلفّ endpoint: أي استثناء غير متوقّع → لوج + ردّ JSON موحّد 500.
    بيشيل تكرار `try/except Exception → jsonify(500)` من نهاية كل endpoint.
    بيتحطّ أقرب للدالة (تحت login_required) عشان يمسك أخطاء جسم الدالة بس."""
    @functools.wraps(fn)
    def _wrapped(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except Exception as e:
            logger.exception("خطأ غير متوقّع في %s", fn.__name__)
            return jsonify({"success": False, "message": str(e)}), 500
    return _wrapped

# ════════════════════════════════════════
#   المصادقة والصلاحيات
# ════════════════════════════════════════
def is_logged_in():
    return session.get("username") is not None

def _admin_authed() -> bool:
    return session.get("admin_authenticated") is True

def _filter_allowed_tables(all_tables):
    """يفلتر قائمة جداول خام حسب صلاحيات المستخدم الحالي (بعد استبعاد جداول النظام)."""
    all_tables = [t for t in all_tables if t not in _SYSTEM_TABLES and t not in HIDDEN_TABLES]
    if session.get("permissions") == "admin":
        return all_tables
    raw = (session.get("allowed_tables") or "").strip()
    if not raw:
        return []
    wanted = {t.strip().lower() for t in raw.split(",") if t.strip()}
    return [t for t in all_tables if t.lower() in wanted]

def _user_allowed_tables():
    """الجداول اللي المستخدم الحالي مسموحله يشتغل عليها — fail-closed."""
    if not _DB_READY:
        return []
    try:
        all_tables = _db.get_all_tables()
    except Exception:
        return []
    return _filter_allowed_tables(all_tables)

def _table_permitted(table_name: str) -> bool:
    if not table_name or table_name in _SYSTEM_TABLES:
        return False
    return table_name in _user_allowed_tables()

def _can_see_reconcile() -> bool:
    """شاشة مطابقة القيود: أدمن أو editor أو مسموح له جدول «تحليل التكاليف»."""
    if session.get("permissions") in ("admin", "editor"):
        return True
    return _table_permitted("تحليل التكاليف")

def _role_can(action: str) -> bool:
    """action: 'view' (تصفح/Preview/تحميل) | 'write' (Insert/Update) | 'delete'"""
    role = session.get("permissions")
    if role == "admin":
        return True
    if role == "editor":
        return action in ("view", "write")
    if role == "viewer":
        return action == "view"
    return False

def _table_supports_delete(table_name: str) -> bool:
    """بعض الجداول (زي data) معندهاش عمود is_deleted فمينفعش يتعمل عليها Delete."""
    try:
        cols = _db.get_table_columns(table_name)
        return "is_deleted" in cols
    except Exception:
        return False

# ════════════════════════════════════════
#   Cache-busting: نضيف ?v=<هاش المحتوى> لروابط الأصول عند تقديم الصفحة
#   عشان أي تعديل في CSS/JS يوصل للمتصفح فورًا من غير ما يعلّق على الكاش القديم.
# ════════════════════════════════════════
_asset_version_cache: dict = {}
_ASSET_LINK_RE = re.compile(r'(href|src)="(?!https?://)([^"?]+\.(?:css|js))"')

def _asset_version(abs_path: str) -> str:
    try:
        mtime = os.stat(abs_path).st_mtime_ns
    except OSError:
        return "0"
    cached = _asset_version_cache.get(abs_path)
    if cached and cached[0] == mtime:
        return cached[1]
    try:
        with open(abs_path, "rb") as f:
            ver = hashlib.md5(f.read()).hexdigest()[:8]
    except OSError:
        return "0"
    _asset_version_cache[abs_path] = (mtime, ver)
    return ver

# ════════════════════════════════════════
#   Jinja: الصفحات بتتعرض كقوالب عشان نختصر التكرار بينها.
#   {{ css("pz-btn", "pz-table") }}  -> سطر <link> لكل اسم (بنفس الترتيب)
#   {{ js(...) }} / {{ jsd(...) }}    -> <script> عادي / defer
#   اسم مجرد = /shared/<الاسم>.css|js ، واسم فيه "/" أو امتداد = مسار زي ما هو (مطلق أو نسبي).
#   الأجزاء المشتركة في frontend/_partials (مش متاحة كملفات ثابتة).
# ════════════════════════════════════════
import jinja2

def _asset_url(name: str, ext: str) -> str:
    return name if ("/" in name or name.endswith("." + ext)) else f"/shared/{name}.{ext}"

def _css(*names):
    return "\n".join(f'<link rel="stylesheet" href="{_asset_url(n, "css")}">' for n in names)

def _js(*names):
    return "\n".join(f'<script src="{_asset_url(n, "js")}"></script>' for n in names)

def _jsd(*names):
    return "\n".join(f'<script src="{_asset_url(n, "js")}" defer></script>' for n in names)

_JINJA = jinja2.Environment(
    loader=jinja2.FileSystemLoader(FRONTEND_DIR),
    autoescape=False,                 # قوالبنا ثابتة — مفيش بيانات مستخدم بتتحقن فيها
    keep_trailing_newline=True,
    undefined=jinja2.StrictUndefined,
)
_JINJA.globals.update(css=_css, js=_js, jsd=_jsd)


def render_versioned_page(directory: str, filename: str):
    """يقدّم صفحة HTML بعد:
       - تشغيلها كقالب Jinja (css/js/include — شوف فوق).
       - إضافة ?v=<هاش> لروابط الأصول المحلية (.css/.js) لكسر الكاش.
       - حقن nonce عشوائي في كل <script> (عشان CSP القائم على nonce بدل unsafe-inline).
         الـnonce بيتخزّن في g.csp_nonce ويستخدمه after_request في هيدر الـCSP."""
    path = os.path.join(directory, filename)
    try:
        with open(path, encoding="utf-8") as f:
            html = f.read()
    except OSError:
        return jsonify({"message": "Not found"}), 404

    html = _JINJA.from_string(html).render()

    def _sub(m):
        attr, url = m.group(1), m.group(2)
        if url.startswith("/"):
            # الأصول العامة (/shared /img /vendor /home) اتنقلت تحت frontend/ —
            # نجرّب الجذر الأول وإلا frontend/ عشان الـ hash يتحسب صح
            abs_asset = os.path.join(BASE_DIR, url.lstrip("/"))
            if not os.path.exists(abs_asset):
                alt = os.path.join(FRONTEND_DIR, url.lstrip("/"))
                if os.path.exists(alt):
                    abs_asset = alt
        else:
            abs_asset = os.path.join(directory, url)
        return f'{attr}="{url}?v={_asset_version(abs_asset)}"'

    html = _ASSET_LINK_RE.sub(_sub, html)

    # nonce لكل <script> (inline + external) — لدعم CSP الصارم
    nonce = secrets.token_urlsafe(16)
    g.csp_nonce = nonce
    html = re.sub(r'<script\b(?![^>]*\snonce=)', f'<script nonce="{nonce}"', html)

    return Response(html, mimetype="text/html")

def _load_sheet(username, sheet):
    """يحمّل الشيت من ملف Excel المخزّن مؤقتاً للمستخدم."""
    cache = _excel_cache.get(username)
    if not cache:
        return None, "No Excel file uploaded. Open a file first."
    try:
        xf = pd.ExcelFile(cache["path"])
        try:
            df = xf.parse(sheet)
        finally:
            xf.close()
        return df, None
    except Exception as e:
        return None, str(e)

# ════════════════════════════════════════
#   Decorators — بتشيل التكرار من بداية كل route
# ════════════════════════════════════════
def login_required(fn):
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        if not is_logged_in():
            return _ce_error("غير مصرّح", 401)
        return fn(*args, **kwargs)
    return wrapper

def db_required(fn):
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        if not _DB_READY:
            return _ce_error("DB module not ready", 503)
        return fn(*args, **kwargs)
    return wrapper

def admin_required(fn):
    """للوحة إدارة اليوزرات — دفاع بالعمق: لوجين التطبيق + صلاحية admin +
    باسورد اللوحة (session key منفصل: admin_authenticated). التلاتة مطلوبين."""
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        if not is_logged_in():
            return _admin_error("غير مصرّح", 401)
        if session.get("permissions") != "admin":
            return _admin_error("غير مصرّح", 403)
        if not _admin_authed():
            return _admin_error("غير مصرّح", 401)
        return fn(*args, **kwargs)
    return wrapper

def require_table_action(action, source="json", need_sheet=True,
                         check_delete=False, deny_msg="مش مسموحلك تتعامل مع الجدول ده"):
    """
    بتتحقق من: وجود table (و sheet لو مطلوب) + صلاحية الرتبة على الحركة (action)
    + إن الجدول ضمن المسموح للمستخدم. وبتحطّ table/sheet في g عشان الـ route يستخدمهم.
      action: 'view' | 'write' | 'delete'
      source: 'json' (POST body) أو 'args' (query string)
    """
    def deco(fn):
        @functools.wraps(fn)
        def wrapper(*args, **kwargs):
            if source == "args":
                table = (request.args.get("table") or "").strip()
                sheet = ""
            else:
                data  = request.get_json(silent=True) or {}
                table = (data.get("table") or "").strip()
                sheet = (data.get("sheet") or "").strip()
            if not table or (need_sheet and not sheet):
                return _ce_error("table and sheet are required" if need_sheet else "table is required")
            if not _role_can(action) or not _table_permitted(table):
                return _ce_error(deny_msg, 403)
            if check_delete and not _table_supports_delete(table):
                return _ce_error(f"جدول [{table}] معندوش عمود is_deleted — الحذف مش مدعوم عليه", 400)
            g.ce_table = table
            g.ce_sheet = sheet
            return fn(*args, **kwargs)
        return wrapper
    return deco

# ════════════════════════════════════════
#   الأمان: ProxyFix + CSRF + الهيدرز + IP whitelist
# ════════════════════════════════════════
class LoopbackProxyFix:
    """
    تصحيح الـ IP الحقيقي خلف Tailscale Funnel: Funnel بيوصل كل الترافيك لـ
    127.0.0.1:5000، فبنثق في X-Forwarded-For بس لو الاتصال جاي من localhost
    (يعني Funnel نفسه) — عشان حد ميقدرش يزوّر الهيدر لو دخل مباشرة من الشبكة.
    """
    def __init__(self, wsgi_app):
        self.wsgi_app = wsgi_app

    def __call__(self, environ, start_response):
        if environ.get("REMOTE_ADDR") in ("127.0.0.1", "::1"):
            forwarded = environ.get("HTTP_X_FORWARDED_FOR", "")
            real_ip = forwarded.split(",")[0].strip()
            if real_ip:
                environ["REMOTE_ADDR"] = real_ip
        return self.wsgi_app(environ, start_response)

# قائمة الأجهزة المسموح لها (الفلتر نفسه معطّل حالياً — شوف install_security)
ALLOWED_IPS = {
    "26.255.248.184", "127.0.0.1", "::1", "26.177.156.115", "10.0.0.115",
}

_CSRF_COOKIE_NAME = "csrf_token"
_CSRF_HEADER_NAME = "X-CSRF-Token"
_CSRF_SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}

def install_security(app):
    """بيسجّل حماية الـ CSRF + الهيدرز الأمنية + فلتر الـ IP على الـ app."""

    def _csrf_enabled():
        return app.config.get("CSRF_ENABLED", True) and not app.config.get("TESTING", False)

    @app.before_request
    def csrf_protect():
        if "csrf_token" not in session:
            session["csrf_token"] = secrets.token_urlsafe(32)
        if not _csrf_enabled():
            return
        if request.method in _CSRF_SAFE_METHODS:
            return
        sent = request.headers.get(_CSRF_HEADER_NAME, "")
        if not sent or not secrets.compare_digest(sent, session.get("csrf_token", "")):
            return jsonify({"success": False, "message": "طلب مرفوض: توكن الحماية (CSRF) غير صحيح"}), 403

    @app.before_request
    def ip_whitelist():
        pass  # معطّل مؤقتاً — فعّله بعد حل مشكلة الـ Firewall مع IT
        # real_ip = request.headers.get("X-Forwarded-For", request.remote_addr).split(",")[0].strip()
        # if real_ip not in ALLOWED_IPS:
        #     return jsonify({"message": "Access denied"}), 403

    @app.after_request
    def set_security_headers(response):
        token = session.get("csrf_token")
        if token:
            response.set_cookie(
                _CSRF_COOKIE_NAME, token,
                secure=app.config.get("SESSION_COOKIE_SECURE", False),
                httponly=False, samesite="Lax", path="/",
            )
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "SAMEORIGIN"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        # HSTS: الموقع HTTPS-only (Tailscale Funnel) → نجبر المتصفح يفضل HTTPS دايمًا
        # (يمنع downgrade/stripping). بنبعتها بس في وضع الإنتاج الآمن (مش تطوير http).
        if app.config.get("SESSION_COOKIE_SECURE"):
            response.headers["Strict-Transport-Security"] = "max-age=15552000; includeSubDomains"
        # تعطيل صلاحيات المتصفح اللي التطبيق مش محتاجها (تقليل سطح الهجوم)
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=(), payment=()"
        # CSP قائم على nonce: السكربتات inline لازم تحمل الـnonce المحقون في الصفحة —
        # unsafe-inline اتشال (أي سكربت محقون XSS مش هيشتغل). كل الأصول محلية (مفيش CDN).
        nonce = getattr(g, "csp_nonce", "")
        script_src = "script-src 'self'" + (f" 'nonce-{nonce}'" if nonce else "")
        # الخريطة (dashboard) بتجيب بلاطات من openstreetmap — بس دي اللي محتاجة img خارجي
        img_extra = " https://*.tile.openstreetmap.org" if request.path.startswith("/dashboard") else ""
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; "
            + script_src + "; "
            "style-src 'self' 'unsafe-inline'; "   # style="" inline كتير — منخفض الخطورة
            "font-src 'self'; "
            "img-src 'self' data:" + img_extra + "; "
            "media-src 'self'; "
            "connect-src 'self'; "
            "object-src 'none'; "
            "base-uri 'self'; "
            "frame-ancestors 'self'; "
            "form-action 'self';"
        )
        return response
