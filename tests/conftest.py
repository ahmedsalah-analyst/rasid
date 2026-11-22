"""
عزل التستات: قبل استيراد app بنبني قاعدة اختبار مؤقتة (project_costing_unittest)
بنسخ هياكل الجداول + triggers الإنتاج + بذرة صغيرة، ونوجّه PZ_DB_DATABASE ليها،
وبنمسحها آخر الجلسة. كده `pytest` آمن افتراضياً — مايلمسش الإنتاج ولا يحتاج أي env.

لو PZ_DB_DATABASE متظبّط مسبقاً (تشغيل يدوي على قاعدة معيّنة) بنحترمه ومنعملش عزل.
لو الاتصال بالسيرفر فشل بنكمّل بالإعداد الافتراضي (التستات اللي محتاجة DB بتتخطّى).
"""
import os
import sys
import json

import pytest

_WEB_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _WEB_DIR)

# كاش التستات في مجلد مؤقت — عشان التستات ماتكتبش أبدًا في كاش الإنتاج (.cache)
# (reports بيعمل cache.set للـpayload؛ من غير ده التست يلوّث لوحة الإنتاج بداتا فاضية)
import tempfile as _tempfile
os.environ.setdefault("PZ_CACHE_DIR", _tempfile.mkdtemp(prefix="pz_test_cache_"))

# باسورد أدمن ثابت للتست (في الذاكرة) — عشان استيراد admin_panel وقت الـimport ماياخدش
# ولا يكتب ملف باسورد الأدمن الإنتاجي (.admin_panel_password_hash) لو حصل واتمسح.
os.environ.setdefault("ADMIN_PANEL_PASSWORD", "pz-unit-test-admin-pw")

_TEST_DB = "project_costing_unittest"
# الجداول اللي التستات (تقارير/تكامل) بتقراها — ننسخ هياكلها لو موجودة في الأصل
_COPY_TABLES = [
    "app_users", "audit_log", "schema_migrations", "user_sessions",
    "dimdate", "المشاريع", "التحليل النهائي", "شجرة الحسابات",
    "المقاولين", "client_invoice",
]
_isolated = False
_conn_params = None


def _dummy(dtype, i):
    """قيمة وهمية مناسبة لنوع العمود (عشان نملأ الأعمدة NOT NULL بأمان).
    قيم رقمية صغيرة (i+1) عشان ماتتجاوزش مدى tinyint، ومتمايزة للمفاتيح."""
    d = (dtype or "").lower()
    if d == "year":
        return 2000 + i
    if any(x in d for x in ("int", "bit", "bool")):
        return i + 1
    if any(x in d for x in ("decimal", "double", "float", "numeric", "real")):
        return 10.0 + i
    if d == "date" or "datetime" in d or "timestamp" in d:
        return "2020-01-%02d" % (1 + (i % 28))
    if d == "time":
        return "00:00:00"
    return "x%d" % i


def _seed(cur, db, table, nrows, overrides_list):
    """بيدرج nrows صف ببيانات وهمية (بيتخطى الأعمدة المحسوبة/التلقائية)، مع overrides لكل صف."""
    cur.execute(
        "SELECT COLUMN_NAME, DATA_TYPE, EXTRA FROM information_schema.COLUMNS "
        "WHERE TABLE_SCHEMA=%s AND TABLE_NAME=%s ORDER BY ORDINAL_POSITION", (db, table))
    cols = cur.fetchall()
    insert_cols = [(n, dt) for (n, dt, extra) in cols
                   if "GENERATED" not in (extra or "").upper() and "auto_increment" not in (extra or "")]
    for i in range(nrows):
        vals = {n: _dummy(dt, i) for (n, dt) in insert_cols}
        if i < len(overrides_list):
            vals.update(overrides_list[i])
        cols_sql = ", ".join(f"`{k}`" for k in vals)
        ph = ", ".join(["%s"] * len(vals))
        try:
            cur.execute(f"INSERT INTO `{db}`.`{table}` ({cols_sql}) VALUES ({ph})", list(vals.values()))
        except Exception:
            pass   # قيد schema (unique/fk) رفض الصف الوهمي — نتخطاه بدون ما نكسر الإعداد


def _setup_test_db(conn, src_db, test_db):
    cur = conn.cursor()
    cur.execute(f"DROP DATABASE IF EXISTS `{test_db}`")
    cur.execute(f"CREATE DATABASE `{test_db}` CHARACTER SET utf8mb4")
    # 1) نسخ هياكل الجداول الموجودة
    copied = []
    for t in _COPY_TABLES:
        try:
            cur.execute(f"CREATE TABLE `{test_db}`.`{t}` LIKE `{src_db}`.`{t}`")
            copied.append(t)
        except Exception:
            pass   # الجدول مش موجود أو مش BASE TABLE (view) — نتعامل معاه تحت
    # «التحليل النهائي» في الإنتاج VIEW (مبنية من جداول تانية) — CREATE TABLE LIKE بيفشل عليها.
    # التستات محتاجاها كجدول فيه 4 أعمدة بس (اللي بيقراها reports) — نعمل stub بسيط.
    if "التحليل النهائي" not in copied:
        try:
            cur.execute(
                f"CREATE TABLE `{test_db}`.`التحليل النهائي` ("
                "`كود المشروع` VARCHAR(50) NULL, `اجمالي التكلفة` DECIMAL(18,2) NULL, "
                "`كود تفاصيل التكاليف` VARCHAR(50) NULL, `تاريخ القيد` DATE NULL, "
                "`is_deleted` TINYINT NOT NULL DEFAULT 0) CHARACTER SET utf8mb4")
            copied.append("التحليل النهائي")
        except Exception:
            pass
    conn.commit()
    # 2) نسخ triggers الإنتاج للجداول المنسوخة (كلها بتكتب audit_log فقط)
    try:
        cur.execute(
            "SELECT TRIGGER_NAME, EVENT_MANIPULATION, ACTION_TIMING, EVENT_OBJECT_TABLE, ACTION_STATEMENT "
            "FROM information_schema.TRIGGERS WHERE TRIGGER_SCHEMA=%s", (src_db,))
        for name, evt, timing, tbl, stmt in cur.fetchall():
            if tbl not in copied:
                continue
            try:
                cur.execute(f"DROP TRIGGER IF EXISTS `{test_db}`.`{name}`")
                cur.execute(f"CREATE TRIGGER `{test_db}`.`{name}` {timing} {evt} ON `{test_db}`.`{tbl}` FOR EACH ROW {stmt}")
                conn.commit()
            except Exception:
                conn.rollback()
    except Exception:
        pass
    # 3) بذرة صغيرة: «شجرة الحسابات» (فيها صف محذوف عشان اختبار soft-delete يفرق فعلاً) + dimdate
    if "شجرة الحسابات" in copied:
        _seed(cur, test_db, "شجرة الحسابات", 3,
              [{"is_deleted": 0}, {"is_deleted": 0}, {"is_deleted": 1}])
    if "dimdate" in copied:
        _seed(cur, test_db, "dimdate", 2, [{}, {}])
    conn.commit()
    cur.close()


# نعزل دايماً لتستات الـunit، ما عدا:
#   - تشغيل E2E=1 (اختبارات الفرونت بتدير قاعدتها بنفسها في tests/e2e/conftest.py)
#   - PZ_TEST_NO_ISOLATION=1 (مخرج طوارئ: شغّل على القاعدة اللي PZ_DB_DATABASE بيشاور ليها)
# ملاحظة: مصدر الـschema هو قاعدة الإنتاج من db_config.json (قراءة فقط)، حتى لو
# PZ_DB_DATABASE كان متظبّط لقاعدة تانية — بنبني نسخة اختبار مؤقتة ونشتغل عليها.
if os.environ.get("E2E") != "1" and os.environ.get("PZ_TEST_NO_ISOLATION") != "1":
    try:
        import pymysql
        _cfg_path = os.path.join(os.path.dirname(_WEB_DIR), "excel_sqlserver-uploader", "db_config.json")
        _c = json.load(open(_cfg_path, encoding="utf-8"))
        _conn_params = dict(host=_c.get("server", "pzsql"), user=_c.get("username", ""),
                            password=_c.get("password", ""), port=int(_c.get("port", 3306) or 3306))
        _src_db = _c.get("database", "project_costing")
        _conn = pymysql.connect(**_conn_params)
        _setup_test_db(_conn, _src_db, _TEST_DB)
        _conn.close()
        os.environ["PZ_DB_DATABASE"] = _TEST_DB
        os.environ.setdefault("RATELIMIT_STORAGE_URI", "memory://")
        _isolated = True
    except Exception as _e:
        print(f"[conftest] isolation setup skipped ({_e}) - tests use default DB", file=sys.stderr)

import app as app_module   # noqa: E402  (لازم بعد ضبط PZ_DB_DATABASE)


def pytest_sessionfinish(session, exitstatus):
    """مسح قاعدة الاختبار المؤقتة آخر الجلسة."""
    if not _isolated or _conn_params is None:
        return
    try:
        import pymysql
        conn = pymysql.connect(**_conn_params)
        conn.cursor().execute(f"DROP DATABASE IF EXISTS `{_TEST_DB}`")
        conn.commit()
        conn.close()
    except Exception:
        pass


@pytest.fixture
def app():
    app_module.app.config.update(TESTING=True)
    return app_module.app


@pytest.fixture(autouse=True)
def _reset_shared_state():
    """يمنع تسرّب rate-limit counters أو ملفات excel محفوظة بين الاختبارات."""
    app_module.limiter.reset()
    app_module._excel_cache.clear()
    yield
    app_module.limiter.reset()
    app_module._excel_cache.clear()


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def auth_client(client):
    """يوزر admin بشكل افتراضي — بيشوف كل الجداول وعنده كل الصلاحيات، عشان
    الاختبارات العامة (اللي مش بتختبر الصلاحيات نفسها) تفضل شغالة زي الأول."""
    with client.session_transaction() as sess:
        sess["username"] = "testuser"
        sess["user_id"] = 1
        sess["name"] = "Test User"
        sess["permissions"] = "admin"
    return client


@pytest.fixture
def viewer_client(client):
    with client.session_transaction() as sess:
        sess["username"] = "testviewer"
        sess["user_id"] = 2
        sess["name"] = "Test Viewer"
        sess["permissions"] = "viewer"
        sess["allowed_tables"] = "data, المشاريع"
    return client


@pytest.fixture
def editor_client(client):
    with client.session_transaction() as sess:
        sess["username"] = "testeditor"
        sess["user_id"] = 3
        sess["name"] = "Test Editor"
        sess["permissions"] = "editor"
        sess["allowed_tables"] = "data, المشاريع"
    return client
