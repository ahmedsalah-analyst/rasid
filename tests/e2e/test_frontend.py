"""
اختبارات فرونت (E2E) بـ Playwright ضد سيرفر اختبار على قاعدة بيانات منفصلة.
شغّلها: E2E=1 pytest tests/e2e
"""
from core import ADMIN_PANEL_SLUG as SLUG  # نفس الـslug اللي سيرفر الاختبار بيقراه


def _login(page, srv):
    page.goto(srv["url"] + "/", wait_until="domcontentloaded")
    page.fill("#username", srv["admin_user"])
    page.fill("#password", srv["admin_pass"])
    page.click("#login-btn")
    page.wait_for_timeout(1500)


def _admin_login(page, srv):
    _login(page, srv)   # اللوحة محتاجة لوجين التطبيق الأول (تأمين 2026-09-07)
    page.goto(f"{srv['url']}/{SLUG}/", wait_until="domcontentloaded")
    page.fill("#gate-password", srv["admin_panel_pw"])
    page.click("#gate-btn")
    page.wait_for_timeout(1200)


# ── تسجيل الدخول ──────────────────────────────────────────────
def test_login_page_renders(page, live_server):
    page.goto(live_server["url"] + "/", wait_until="domcontentloaded")
    assert page.query_selector("#username")
    assert page.query_selector("#password")
    assert page.query_selector("#login-btn")


def test_login_shows_workspace(page, live_server):
    _login(page, live_server)
    # ننتظر انتقال ظهور الـ workspace (fade) بدل وقت ثابت
    page.wait_for_function(
        "!document.getElementById('workspace-section').classList.contains('hidden')",
        timeout=8000,
    )
    assert page.evaluate("document.querySelectorAll('#grid-container .grid-item').length") > 0


# ── i18n + تثبيت زر اللغة (Cost Entry) ────────────────────────
def test_cost_entry_i18n_and_pinned_button(page, live_server):
    _login(page, live_server)
    page.goto(live_server["url"] + "/cost-entry/", wait_until="domcontentloaded")
    page.evaluate("localStorage.setItem('pz_lang','en')")
    page.reload(wait_until="domcontentloaded")
    page.wait_for_timeout(700)
    # الاتجاه ثابت RTL (مرحلة 1 — التخطيط مايتقلبش)؛ اللغة بتبان في lang + النصوص
    assert page.evaluate("document.documentElement.lang") == "en"
    assert page.evaluate("document.documentElement.dir") == "rtl"
    en_h2 = page.evaluate("document.querySelector('.sidebar-header h2').textContent")
    en_pos = page.evaluate("Math.round(document.querySelector('#ce-lang-btn').getBoundingClientRect().left)")

    page.click("#ce-lang-btn")
    page.wait_for_timeout(500)
    assert page.evaluate("document.documentElement.lang") == "ar"
    assert page.evaluate("document.documentElement.dir") == "rtl"
    ar_h2 = page.evaluate("document.querySelector('.sidebar-header h2').textContent")
    ar_pos = page.evaluate("Math.round(document.querySelector('#ce-lang-btn').getBoundingClientRect().left)")

    assert en_h2 != ar_h2          # النص اتترجم
    assert en_pos == ar_pos        # زر اللغة ماتحركش


# ── pz-select: الفلتر الموحّد بالبحث يشتغل ويحدّث الـ<select> الأصلي ──
def test_pz_select_opens_and_updates_native(page, live_server):
    _login(page, live_server)
    page.goto(live_server["url"] + "/cost-entry/", wait_until="domcontentloaded")
    page.wait_for_timeout(800)
    # لازم يكون حوّل الـselect لـpz-select
    assert page.evaluate("!!document.querySelector('.pz-select .pz-sel-btn')")
    # نجيب أول pz-select فيه أكتر من خيار (عشان نقدر نغيّر)
    idx = page.evaluate("""() => {
        const wraps=[...document.querySelectorAll('.pz-select')];
        for(let i=0;i<wraps.length;i++){ if(wraps[i].querySelector('select').options.length>1) return i; }
        return -1; }""")
    assert idx >= 0, "مفيش pz-select فيه خيارات"
    sel = f"document.querySelectorAll('.pz-select')[{idx}]"
    # القايمة مقفولة في البداية
    assert page.evaluate(f"{sel}.querySelector('.pz-sel-btn').click(); true")
    page.wait_for_timeout(200)
    # اتفتحت قايمة (portal في body)
    assert page.evaluate("!!document.querySelector('.pz-menu.pz-open')")
    before = page.evaluate(f"{sel}.querySelector('select').value")
    # نختار خيار مختلف عن الحالي
    changed = page.evaluate("""() => {
        const menu=document.querySelector('.pz-menu.pz-open');
        const native=[...document.querySelectorAll('.pz-select')].find(w=>w.querySelector('.pz-menu')||true);
        const opts=[...menu.querySelectorAll('.pz-opt')];
        const cur=opts.findIndex(o=>o.classList.contains('sel'));
        const pick=opts[cur===0?1:0]; pick.click(); return true; }""")
    page.wait_for_timeout(200)
    after = page.evaluate(f"{sel}.querySelector('select').value")
    assert after != before          # الـselect الأصلي اتحدّث
    assert page.evaluate("!document.querySelector('.pz-menu.pz-open')")   # اتقفلت بعد الاختيار


# ── مودال التأكيد المخصّص (مش رسالة المتصفح) ───────────────────
def test_confirm_modal_is_custom_not_native(page, live_server):
    _login(page, live_server)
    page.goto(live_server["url"] + "/cost-entry/", wait_until="domcontentloaded")
    page.wait_for_timeout(500)
    page.evaluate("window.__c = pzConfirm({op:'delete', table:'x', sheet:'y'}); 0")
    page.wait_for_timeout(300)
    assert page.evaluate("!!document.querySelector('.pz-modal-overlay')")        # مودال مخصّص
    assert page.evaluate("!!document.querySelector('.pz-modal-card.danger')")    # نسخة الخطر (أحمر)
    page.click(".pz-modal-ok")
    page.wait_for_timeout(200)
    assert page.evaluate("window.__c") is True


# ── i18n + تثبيت زر اللغة (Admin) ─────────────────────────────
def test_admin_i18n_and_pinned_button(page, live_server):
    _admin_login(page, live_server)
    assert page.evaluate("document.documentElement.dir") == "rtl"   # افتراضي عربي
    lang_before = page.evaluate("document.documentElement.lang")
    sel = "#admin-lang-btn"
    ar_pos = page.evaluate(f"Math.round(document.querySelector('{sel}').getBoundingClientRect().left)")
    ar_h2 = page.evaluate("document.querySelector('.card h2').textContent")

    page.click(sel)
    page.wait_for_timeout(600)
    # الاتجاه ثابت RTL (مرحلة 1)؛ اللغة اتبدّلت في lang
    assert page.evaluate("document.documentElement.lang") != lang_before
    assert page.evaluate("document.documentElement.dir") == "rtl"
    en_pos = page.evaluate(f"Math.round(document.querySelector('{sel}').getBoundingClientRect().left)")
    en_h2 = page.evaluate("document.querySelector('.card h2').textContent")

    assert ar_h2 != en_h2              # اتترجم
    assert abs(ar_pos - en_pos) <= 2   # الزر ثابت (سماح بكسر بكسل بسيط)


# ── أمان XSS: اسم مستخدم فيه سكربت لازم يتعرض كنص مش ينفّذ ──────
def test_admin_users_render_is_xss_safe(page, live_server):
    _admin_login(page, live_server)
    page.evaluate("""async () => {
        window.__xss = false;
        await fetch(`${location.pathname}api/users`, {
            method: 'POST', headers: {'Content-Type':'application/json'},
            body: JSON.stringify({
                username: '<img src=x onerror="window.__xss=true">',
                name: 'x', password: 'XssTest12345', permissions: 'viewer', allowed_tables: 'شجرة الحسابات'
            })
        });
    }""")
    page.evaluate("loadUsers()")
    page.wait_for_timeout(800)
    assert page.evaluate("window.__xss") is False    # الـ payload ماتنفّذش
