"""
شبكة أمان لتفكيك code.js لموديولات ES (js/*.js).
بتتأكد إن الصفحة بتحمّل بلا أخطاء JS، إن اللوحة والأزرار متوصّلين، وإن رحلة الرفع
الحقيقية (رفع→اختيار→إدخال) بتكتب فعلاً في القاعدة والـtrigger بيشتغل.
شغّلها: E2E=1 pytest tests/e2e/test_data_entry_split.py
"""


def _poll(page, expr, timeout_ms=10000, step=200):
    """بديل wait_for_function — الصفحة CSP بتمنع eval، لكن page.evaluate بيشتغل عبر CDP.
    بنستنى لحد ما expr يرجّع قيمة صادقة أو ينتهي الوقت."""
    waited = 0
    while waited < timeout_ms:
        if page.evaluate(expr):
            return True
        page.wait_for_timeout(step)
        waited += step
    return False


def _login(page, srv):
    page.goto(srv["url"] + "/", wait_until="domcontentloaded")
    page.fill("#username", srv["admin_user"])
    page.fill("#password", srv["admin_pass"])
    page.click("#login-btn")
    page.wait_for_timeout(1500)


def _open_cost_entry(page, srv):
    _login(page, srv)
    page.goto(srv["url"] + "/cost-entry/", wait_until="domcontentloaded")
    # تحميل الجداول = إثبات إن سلسلة الإقلاع (main→core→upload→ceLoadTables) اشتغلت
    assert _poll(page, "() => { const s = document.getElementById('ce-table'); return !!s && s.options.length > 1; }", 10000), \
        "قائمة الجداول ماتملتش — الإقلاع (main.js) اتكسر؟"


# ── (1) تحميل الموديولات بلا أخطاء JS (بيكشف أي import مكسور/رمز ناقص) ──
def test_loads_without_console_errors(page, live_server):
    errors = []
    page.on("console", lambda m: errors.append(m.text)
            if (m.type == "error" and "Failed to load resource" not in m.text) else None)
    page.on("pageerror", lambda e: errors.append("PAGEERROR: " + str(e)))
    _open_cost_entry(page, live_server)
    page.wait_for_timeout(800)
    assert errors == [], f"أخطاء JS في الكونسول: {errors}"


# ── (2) سموك تفاعلي: dropdown يتملّى، الأزرار مقفولة، اللوحة بتتبدّل ──
def test_smoke_dropdown_tabs_buttons(page, live_server):
    _open_cost_entry(page, live_server)
    # dropdown الجداول اتملى (upload.ceLoadTables)
    assert page.evaluate("document.getElementById('ce-table').options.length") > 1
    # الأزرار الخطيرة مقفولة قبل اختيار جدول+شيت (حُرّاس upload/operations)
    assert page.evaluate("document.getElementById('ce-insert-btn').disabled") is True
    # فتح كارت المراجعة يبدّل اللوحة (panels.setActive/renderPanels ماشيين عبر state)
    page.click("#ce-revcard .ce-card-head")
    page.wait_for_timeout(300)
    assert page.evaluate("!document.getElementById('ce-review').classList.contains('hidden')")
    assert page.evaluate("document.querySelectorAll('#ce-review .rev-tab').length") >= 2


# ── (3) رحلة رفع حقيقية على DB النسخة: رفع→اختيار→إدخال→تأكيد الكتابة + الـtrigger ──
def test_real_upload_insert(page, live_server, tmp_path):
    import pandas as pd
    _open_cost_entry(page, live_server)

    # ولّد xlsx بأعمدة تطابق جدول _e2e_upload
    xlsx = tmp_path / "e2e_upload.xlsx"
    pd.DataFrame({
        "code": ["E1", "E2", "E3"],
        "name": ["بند أول", "بند تاني", "بند تالت"],
        "amount": [10.5, 20, 30.25],
    }).to_excel(xlsx, index=False, sheet_name="Sheet1")

    # افتح كارت «رفع إكسيل» (أكورديون) عشان أزرار العمليات تبقى ظاهرة
    page.click('.ce-card[data-sec="excel"] .ce-card-head')
    page.wait_for_timeout(300)

    # ارفع الملف (يشغّل upload.ceUploadFile عبر #ce-file-input)
    page.set_input_files("#ce-file-input", str(xlsx))
    assert _poll(page, "() => document.getElementById('ce-sheet').options.length > 1", 8000), \
        "الشيتات ماظهرتش بعد الرفع"

    # اختر الجدول والشيت (بنفس حدث change اللي بيطلقه المستخدم)
    page.evaluate("() => { const s = document.getElementById('ce-table'); s.value = '_e2e_upload'; s.dispatchEvent(new Event('change', {bubbles:true})); }")
    page.evaluate("() => { const s = document.getElementById('ce-sheet'); s.value = 'Sheet1'; s.dispatchEvent(new Event('change', {bubbles:true})); }")
    page.wait_for_timeout(500)

    # زر الإضافة اتفعّل بعد اختيار جدول+شيت (حارس ready)
    assert page.evaluate("document.getElementById('ce-insert-btn').disabled") is False

    # اضغط إضافة → مودال تأكيد مخصّص → موافقة (operations.ceConfirmRun → ceRun)
    page.click("#ce-insert-btn")
    page.wait_for_selector(".pz-modal-ok", timeout=4000)
    page.click(".pz-modal-ok")
    page.wait_for_timeout(1800)

    # تأكيد الكتابة الفعلية في القاعدة (عبر API القراءة)
    total = page.evaluate(
        "async () => { const r = await fetch('/api/table-rows?table=_e2e_upload&page=1'); "
        "const d = await r.json(); return d.total != null ? d.total : (d.rows ? d.rows.length : 0); }"
    )
    assert total == 3, f"المتوقّع 3 صفوف، اللي اتكتب {total}"

    # تأكيد إن الـtrigger كتب في audit_log (نشاط الجدول) — الرفع بيشتغل زي prod
    acted = page.evaluate(
        "async () => { const r = await fetch('/api/table-activity?table=_e2e_upload'); "
        "const d = await r.json(); return (d.items || []).length; }"
    )
    assert acted >= 1, "سجل النشاط (audit_log) فاضي — الـtrigger ماشتغلش"
