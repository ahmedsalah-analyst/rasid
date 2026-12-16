"""
Fixtures لاختبارات الفرونت (E2E) — بتشغّل نسخة منفصلة من التطبيق على قاعدة اختبار
(rasid_e2e) جوّه سيرفر قاعدة البيانات المؤقت اللي tests/conftest.py بيشغّله على الجهاز نفسه.
مفيش أي اتصال بسيرفر خارجي: القاعدة الأصلية والمؤقتة الاتنين على 127.0.0.1 وبيتمسحوا آخر التشغيل.

بتتشغّل بس لما E2E=1 (عشان ماتبطّأش الـ pytest العادي)، ومحتاجة playwright متثبّت.

التشغيل:  E2E=1 pytest tests/e2e
"""
import os
import socket
import subprocess
import sys
import time

import pytest

WEB_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TEST_DB = "rasid_e2e"   # لازم يبدأ بـ rasid_ (صلاحيات يوزر الاختبار)
ADMIN_PANEL_PW = "e2eAdminPanel123"   # باسورد لوحة الأدمن في بيئة الاختبار
# جداول ننسخ هيكلها للـ test db (بدون بيانات) — كفاية للدخول وعرض الواجهات
_COPY_TABLES = ["units", "categories", "products", "calendar"]   # من tests/fixtures/demo_schema.sql


def _free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def _wait_until_up(url, timeout=40):
    import urllib.request
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=2) as r:
                if r.status == 200:
                    return True
        except Exception:
            time.sleep(0.5)
    return False


@pytest.fixture(scope="session")
def live_server():
    if os.environ.get("E2E") != "1":
        pytest.skip("اختبارات E2E متعطّلة — شغّلها بـ E2E=1")
    try:
        import playwright  # noqa: F401
    except ImportError:
        pytest.skip("playwright مش متثبّت")

    sys.path.insert(0, WEB_DIR)
    import config
    import db_conn
    engine = config.get_engine()
    if engine is None:
        pytest.skip("مفيش اتصال بقاعدة البيانات (متغيرات RASID_DB_* ناقصة؟)")

    src_db = db_conn.connection_params()["database"]
    import bcrypt
    admin_pass = "e2eTestPass123"
    pw_hash = bcrypt.hashpw(admin_pass.encode(), bcrypt.gensalt()).decode()

    # 1) إنشاء قاعدة اختبار نظيفة + نسخ هياكل الجداول + مستخدم اختبار
    with engine.begin() as c:
        c.exec_driver_sql(f"DROP DATABASE IF EXISTS `{TEST_DB}`")
        c.exec_driver_sql(f"CREATE DATABASE `{TEST_DB}` CHARACTER SET utf8mb4")
        for t in _COPY_TABLES:
            try:
                c.exec_driver_sql(f"CREATE TABLE `{TEST_DB}`.`{t}` LIKE `{src_db}`.`{t}`")
            except Exception:
                pass  # جدول مش موجود في الأصل — نتخطاه
        c.exec_driver_sql(
            f"CREATE TABLE `{TEST_DB}`.rasid_users LIKE `{src_db}`.rasid_users")
        # حسابات أدمن كتير: كل اختبار بيدخل بحساب جديد، عشان حد الدخول (10 في الدقيقة لكل حساب)
        # مايقفلش الاختبارات اللي بعده — الحد نفسه سلوك مقصود في البرنامج.
        for i in range(40):
            c.exec_driver_sql(
                f"INSERT INTO `{TEST_DB}`.rasid_users (username, name, password_hash, role, allowed_tables) "
                f"VALUES ('e2e_admin{'' if i == 0 else i}', 'E2E Admin', %s, 'admin', '')", (pw_hash,)
            )
        # جداول R2: مفتاح مركّب + حذف قابل للاسترجاع، وجدولين من غير is_deleted
        c.exec_driver_sql(
            f"CREATE TABLE `{TEST_DB}`.`e2e_pairs` (a INT NOT NULL, b INT NOT NULL, val VARCHAR(20), "
            "is_deleted TINYINT(1) NOT NULL DEFAULT 0, PRIMARY KEY (a, b)) CHARACTER SET utf8mb4")
        c.exec_driver_sql(f"INSERT INTO `{TEST_DB}`.`e2e_pairs` (a, b, val) VALUES (1,1,'x'), (1,2,'y'), (2,1,'z')")
        for t in ("e2e_plain", "e2e_plain2"):
            c.exec_driver_sql(f"CREATE TABLE `{TEST_DB}`.`{t}` (id INT PRIMARY KEY, name VARCHAR(20)) CHARACTER SET utf8mb4")
            c.exec_driver_sql(f"INSERT INTO `{TEST_DB}`.`{t}` VALUES (1, 'one'), (2, 'two')")
        # جدول رفع بسيط للاختبار الحقيقي (رفع→فحص→إدخال) + trigger يكتب audit_log بنفس نمط prod
        c.exec_driver_sql(f"DROP TABLE IF EXISTS `{TEST_DB}`.`_e2e_upload`")
        c.exec_driver_sql(
            f"CREATE TABLE `{TEST_DB}`.`_e2e_upload` ("
            "`code` VARCHAR(50) NOT NULL, `name` VARCHAR(200) NULL, "
            "`amount` DECIMAL(18,2) NULL, `is_deleted` TINYINT NOT NULL DEFAULT 0, "
            "PRIMARY KEY (`code`)) CHARACTER SET utf8mb4"
        )
    # الـ trigger محتاج SUPER (الـ binlog شغّال) — اليوزر المقفول من 2026-09 مالوش الصلاحية دي،
    # فبنتخطاه زي نسخ triggers الإنتاج تحت (الرفع نفسه بيكتب أوديت 'app' من غيره)
    try:
        with engine.begin() as c:
            c.exec_driver_sql(
                f"CREATE TRIGGER `{TEST_DB}`.`_e2e_upload_ins` AFTER INSERT ON `{TEST_DB}`.`_e2e_upload` "
                "FOR EACH ROW INSERT INTO rasid_audit_log "
                "(source, batch_id, table_name, operation, pk_value, changes, user_id, changed_by, ip_address, changed_at) "
                "VALUES ('trigger', @app_batch, '_e2e_upload', 'INSERT', CAST(NEW.`code` AS CHAR), "
                "JSON_OBJECT('code', JSON_OBJECT('old', NULL, 'new', NEW.`code`), "
                "'name', JSON_OBJECT('old', NULL, 'new', NEW.`name`), "
                "'amount', JSON_OBJECT('old', NULL, 'new', NEW.`amount`)), "
                "@app_user_id, COALESCE(@app_user, CONCAT('direct:', SUBSTRING_INDEX(CURRENT_USER(), '@', 1))), @app_ip, NOW())"
            )
    except Exception:
        pass

    # نسخ triggers الإنتاج للجداول المنسوخة (نفس سلوك prod تمامًا — كلها بتكتب audit_log) — (ب)
    try:
        with engine.connect() as cr:
            all_trg = cr.exec_driver_sql(
                "SELECT TRIGGER_NAME, EVENT_MANIPULATION, ACTION_TIMING, EVENT_OBJECT_TABLE, ACTION_STATEMENT "
                "FROM information_schema.TRIGGERS WHERE TRIGGER_SCHEMA = %s", (src_db,)
            ).fetchall()
        for name, evt, timing, tbl, stmt in all_trg:
            if tbl not in _COPY_TABLES:
                continue   # الجدول نفسه مش منسوخ للـtest DB
            try:
                with engine.begin() as ct:
                    ct.exec_driver_sql(f"DROP TRIGGER IF EXISTS `{TEST_DB}`.`{name}`")
                    ct.exec_driver_sql(
                        f"CREATE TRIGGER `{TEST_DB}`.`{name}` {timing} {evt} "
                        f"ON `{TEST_DB}`.`{tbl}` FOR EACH ROW {stmt}"
                    )
            except Exception:
                pass   # trigger مايتنسخش (تبعية ناقصة مثلاً) — نتخطاه بدون ما نكسر الجلسة
    except Exception:
        pass

    _pool = iter([f"e2e_admin{i}" for i in range(1, 40)])

    def _next_admin():
        return next(_pool)

    def _e2e_sql(sql):
        from sqlalchemy import text as _t
        with engine.begin() as c2:
            c2.exec_driver_sql(f"USE `{TEST_DB}`")
            res = c2.execute(_t(sql))
            return [tuple(r) for r in res] if res.returns_rows else res.rowcount

    # 2) تشغيل التطبيق على القاعدة الاختبارية في process منفصل
    port = _free_port()
    env = dict(os.environ)
    env["RASID_DB_NAME"] = TEST_DB
    env["PORT"] = str(port)
    env["FLASK_HTTPS"] = "0"          # عشان الكوكي تشتغل على http في الاختبار
    env["RATELIMIT_STORAGE_URI"] = "memory://"
    env["PYTHONIOENCODING"] = "utf-8"
    env["ADMIN_PANEL_PASSWORD"] = ADMIN_PANEL_PW   # باسورد لوحة الأدمن معروف للاختبار (بدل ملف الـhash المحلي)
    proc = subprocess.Popen(
        [sys.executable, "serve.py"], cwd=WEB_DIR, env=env,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    base_url = f"http://127.0.0.1:{port}"
    try:
        if not _wait_until_up(base_url + "/api/db-status", 40):
            raise RuntimeError("سيرفر الاختبار مقامش في الوقت المحدد")

        yield {
            "url": base_url,
            "admin_user": "e2e_admin",
            "admin_pass": admin_pass,
            "next_admin": _next_admin,   # () → اسم حساب أدمن لسه مااتستخدمش في التشغيل ده
            "sql": _e2e_sql,
            "shots": os.environ.get("RASID_E2E_SHOTS"),   # مجلد لصور الشاشة (اختياري)             # (sql) → صفوف، على قاعدة الاختبار rasid_e2e مباشرة
            "admin_panel_pw": ADMIN_PANEL_PW,
        }
    finally:
        # 3) تنظيف: إيقاف السيرفر + مسح قاعدة الاختبار
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
        with engine.begin() as c:
            c.exec_driver_sql(f"DROP DATABASE IF EXISTS `{TEST_DB}`")


@pytest.fixture()
def page(live_server):
    """صفحة Playwright جاهزة (context جديد لكل اختبار)."""
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        # Edge المثبّت على ويندوز (مش محتاج تنزيل متصفح) — غيّره بـ RASID_E2E_BROWSER=chrome مثلاً
        browser = pw.chromium.launch(channel=os.environ.get("RASID_E2E_BROWSER", "msedge"))
        ctx = browser.new_context()
        pg = ctx.new_page()
        yield pg
        browser.close()
