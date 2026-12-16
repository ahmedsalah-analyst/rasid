"""R2 في المتصفح الحقيقي: تعديل بمفتاح مركّب، رفض التعديل المتزامن، تأكيد الحذف النهائي،
وتفعيل الحذف القابل للاسترجاع من لوحة الأدمن.   شغّلها: E2E=1 pytest tests/e2e"""
import json

from core import ADMIN_URL_PREFIX
SLUG = ADMIN_URL_PREFIX.strip("/")   # لوحة الأدمن على /admin/


def _poll(page, expr, timeout_ms=10000, step=200):
    waited = 0
    while waited < timeout_ms:
        if page.evaluate(expr):
            return True
        page.wait_for_timeout(step)
        waited += step
    return False


def _login(page, srv):
    page.goto(srv["url"] + "/", wait_until="domcontentloaded")
    page.fill("#username", srv["next_admin"]())
    page.fill("#password", srv["admin_pass"])
    page.click("#login-btn")
    page.wait_for_timeout(1500)


def _open_edit(page, srv, table):
    _login(page, srv)
    page.goto(srv["url"] + "/data/", wait_until="domcontentloaded")
    assert _poll(page, "() => document.getElementById('ce-edit-table').options.length > 1")
    page.click("#ce-editcard .ce-card-head")
    page.select_option("#ce-edit-table", table)
    page.evaluate("document.getElementById('ce-edit-table').dispatchEvent(new Event('change'))")
    assert _poll(page, "() => document.querySelectorAll('#ce-te-content tr[data-pk]').length > 0")


def _row(page, key):
    return page.locator(f"#ce-te-content tr[data-pk='{json.dumps(key, separators=(',', ':'))}']")


def test_edit_row_with_composite_key(page, live_server):
    _open_edit(page, live_server, "e2e_pairs")
    row = _row(page, {"a": 1, "b": 2})
    row.locator(".te-cell[data-col='val']").fill("EDITED")
    row.locator(".te-save").click()
    page.wait_for_timeout(1000)
    vals = live_server["sql"]("SELECT a, b, val FROM e2e_pairs ORDER BY a, b")
    assert vals == [(1, 1, "x"), (1, 2, "EDITED"), (2, 1, "z")]
    page.screenshot(path=str(live_server.get("shots", ".")) + "/r2-edit-composite.png") if live_server.get("shots") else None


def test_edit_refused_when_someone_else_changed_the_row(page, live_server):
    _open_edit(page, live_server, "e2e_plain")
    live_server["sql"]("UPDATE e2e_plain SET name = 'other person' WHERE id = 2")
    row = _row(page, 2)
    row.locator(".te-cell[data-col='name']").fill("mine")
    row.locator(".te-save").click()
    assert _poll(page, "() => !!document.querySelector('#ce-te-content tr.te-conflict')")
    assert live_server["sql"]("SELECT name FROM e2e_plain WHERE id = 2") == [("other person",)]


def test_permanent_delete_asks_clearly(page, live_server):
    _open_edit(page, live_server, "e2e_plain")
    _row(page, 1).locator(".te-del").click()
    assert _poll(page, "() => !!document.querySelector('.pz-confirm-msg')")
    msg = page.inner_text(".pz-confirm-msg")
    assert "نهائي" in msg or "for good" in msg
    page.click(".pz-modal-ok")
    page.wait_for_timeout(1000)
    assert live_server["sql"]("SELECT id FROM e2e_plain ORDER BY id") == [(2,)]


def test_admin_enables_recoverable_delete(page, live_server):
    _login(page, live_server)
    page.goto(f"{live_server['url']}/{SLUG}/", wait_until="domcontentloaded")
    page.fill("#gate-password", live_server["admin_pass"])
    page.click("#gate-btn")
    assert _poll(page, "() => document.querySelectorAll('#prot-tbody tr').length > 0")
    page.locator(".card:has(#prot-table) > h2").click()        # الكارت مقفول افتراضياً
    page.wait_for_timeout(300)
    page.screenshot(path=live_server["shots"] + "/r2-admin-protection.png") if live_server.get("shots") else None
    btn = page.locator("#prot-tbody button[data-table='e2e_plain2']")
    btn.click()
    assert _poll(page, "() => !!document.querySelector('.pz-confirm-msg')")
    assert "ADD COLUMN `is_deleted`" in page.inner_text(".pz-confirm-msg")
    page.click(".pz-modal-ok")
    page.wait_for_timeout(1500)
    cols = [r[0] for r in live_server["sql"](
        "SELECT COLUMN_NAME FROM information_schema.COLUMNS WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'e2e_plain2'")]
    assert "is_deleted" in cols
    backups = live_server["sql"]("SELECT TABLE_NAME FROM information_schema.TABLES "
                                 "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME LIKE 'rasid\\_bak\\_%'")
    assert len(backups) == 1
