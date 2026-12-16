"""
شبكة أمان لتفكيك admin/panel.js لسكربتات كلاسيكية مرتّبة (admin/js/*.js).
بتتأكد إن اللوحة بتحمّل بلا أخطاء JS (البوابة + بعد الدخول)، وإن قائمة المستخدمين بترسم.
شغّلها: E2E=1 pytest tests/e2e/test_admin_split.py
"""
from core import ADMIN_URL_PREFIX
SLUG = ADMIN_URL_PREFIX.strip("/")   # لوحة الأدمن على /admin/


def _poll(page, expr, timeout_ms=8000, step=200):
    waited = 0
    while waited < timeout_ms:
        if page.evaluate(expr):
            return True
        page.wait_for_timeout(step)
        waited += step
    return False


def _app_login(page, srv):
    """اللوحة محتاجة لوجين التطبيق الأول (تأمين 2026-09-07) — بعدين باسورد اللوحة."""
    page.goto(srv["url"] + "/", wait_until="domcontentloaded")
    page.fill("#username", srv["next_admin"]())
    page.fill("#password", srv["admin_pass"])
    page.click("#login-btn")
    page.wait_for_timeout(1500)


def test_admin_loads_without_console_errors(page, live_server):
    errors = []
    page.on("console", lambda m: errors.append(m.text)
            if (m.type == "error" and "Failed to load resource" not in m.text) else None)
    page.on("pageerror", lambda e: errors.append("PAGEERROR: " + str(e)))
    # البوابة (بعد لوجين التطبيق)
    _app_login(page, live_server)
    page.goto(f"{live_server['url']}/{SLUG}/", wait_until="domcontentloaded")
    assert _poll(page, "() => !!document.getElementById('gate-btn')"), "بوابة الأدمن ماظهرتش"
    # الدخول
    page.fill("#gate-password", live_server["admin_pass"])
    page.click("#gate-btn")
    # اللوحة تظهر = إثبات إن core→...→audit اشتغلوا وcheckSession/showPanel ماشيين
    assert _poll(page, "() => document.getElementById('panel').style.display === 'block'", 9000), \
        "لوحة الأدمن ماظهرتش — الإقلاع اتكسر؟"
    # قائمة المستخدمين اترسمت (loadUsers من الملف المقسّم) — فيها صف admin على الأقل
    assert _poll(page, "() => document.querySelectorAll('#users-tbody tr').length > 0", 6000), \
        "قائمة المستخدمين مااترسمتش"
    page.wait_for_timeout(400)
    assert errors == [], f"أخطاء JS في الكونسول: {errors}"


def test_admin_loadusers_is_still_global(page, live_server):
    # loadUsers لازم تفضل global (function declaration) عشان التوافق مع أدوات الاختبار
    _app_login(page, live_server)
    page.goto(f"{live_server['url']}/{SLUG}/", wait_until="domcontentloaded")
    page.fill("#gate-password", live_server["admin_pass"])
    page.click("#gate-btn")
    assert _poll(page, "() => document.getElementById('panel').style.display === 'block'", 9000)
    assert page.evaluate("typeof window.loadUsers === 'function'"), "loadUsers مابقتش global"
