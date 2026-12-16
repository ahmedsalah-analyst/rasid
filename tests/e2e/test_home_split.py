"""
شبكة أمان لتفكيك home/index.js لموديولات ES (home/js/*.js).
بتتأكد إن الشِل بيحمّل بلا أخطاء JS (قبل وبعد الدخول)، إن اللغة/قائمة الحساب شغّالين،
وإن فتح/قفل الصفحات جوّه الـ frame ماتكسرش.
شغّلها: E2E=1 pytest tests/e2e/test_home_split.py
"""


def _poll(page, expr, timeout_ms=8000, step=200):
    waited = 0
    while waited < timeout_ms:
        if page.evaluate(expr):
            return True
        page.wait_for_timeout(step)
        waited += step
    return False


def _login(page, srv):
    page.fill("#username", srv["next_admin"]())
    page.fill("#password", srv["admin_pass"])
    page.click("#login-btn")


# ── (1) تحميل الشِل بلا أخطاء JS — قبل الدخول وبعده (يكشف أي import مكسور) ──
def test_home_loads_without_console_errors(page, live_server):
    errors = []
    page.on("console", lambda m: errors.append(m.text)
            if (m.type == "error" and "Failed to load resource" not in m.text) else None)
    page.on("pageerror", lambda e: errors.append("PAGEERROR: " + str(e)))
    page.goto(live_server["url"] + "/", wait_until="domcontentloaded")
    assert _poll(page, "() => !!document.getElementById('login-btn')"), "واجهة الدخول ماظهرتش"
    page.wait_for_timeout(600)
    _login(page, live_server)
    # الانتقال لمساحة العمل = إثبات إن checkSession/loadWorkspace/renderWorkspace اشتغلوا
    assert _poll(page, "() => { const w = document.getElementById('workspace-section'); return w && !w.classList.contains('hidden'); }", 9000), \
        "مساحة العمل ماظهرتش — الإقلاع اتكسر؟"
    assert page.evaluate("document.querySelectorAll('#grid-container .grid-item').length") > 0
    page.wait_for_timeout(500)
    assert errors == [], f"أخطاء JS في الكونسول: {errors}"


# ── (2) سموك: تبديل اللغة + فتح قائمة الحساب ──
def test_home_lang_and_menu_smoke(page, live_server):
    page.goto(live_server["url"] + "/", wait_until="domcontentloaded")
    page.wait_for_timeout(600)
    # تبديل اللغة (lang.applyLang عبر الموديول) — نقر عبر JS. الاتجاه ثابت RTL (مرحلة 1)،
    # فاللي بيتبدّل هو lang
    before = page.evaluate("document.documentElement.lang")
    page.evaluate("() => document.getElementById('lang-btn').click()")
    page.wait_for_timeout(300)
    after = page.evaluate("document.documentElement.lang")
    assert before != after, "زر اللغة مابدّلش اللغة"
    assert page.evaluate("document.documentElement.dir") == "rtl"
    # فتح قائمة الحساب (account.js)
    _login(page, live_server)
    assert _poll(page, "() => { const w = document.getElementById('workspace-section'); return w && !w.classList.contains('hidden'); }", 9000)
    page.click("#user-menu-btn")
    page.wait_for_timeout(200)
    assert page.evaluate("!document.getElementById('user-menu-dropdown').classList.contains('hidden')"), \
        "قائمة الحساب مافتحتش"


# ── (3) فتح/قفل صفحة جوّه الـ frame (frame.openFrame/closeFrame) ──
def test_home_open_close_frame(page, live_server):
    page.goto(live_server["url"] + "/", wait_until="domcontentloaded")
    page.wait_for_timeout(600)
    _login(page, live_server)
    assert _poll(page, "() => { const w = document.getElementById('workspace-section'); return w && !w.classList.contains('hidden'); }", 9000)
    # افتح أول قسم جاهز (فيه رابط) → الجسم لازم يبقى framed
    page.evaluate("() => { const a = document.querySelector('#grid-container .grid-item a[href]'); if (a) a.closest('.grid-item').click(); }")
    assert _poll(page, "() => document.body.classList.contains('framed')", 5000), "فتح الصفحة جوّه الفريم ماشتغلش"
    # اقفل الفريم → يرجع للـ workspace
    page.click("#frame-close-btn")
    assert _poll(page, "() => !document.body.classList.contains('framed')", 5000), "قفل الفريم ماشتغلش"
