"""R3 — الأمان. كل اختبار هنا بيقفل ثغرة اتأكدت بالتشغيل في تقرير التقييم (P3–P10)."""
import io
import time

import openpyxl
import pytest
from sqlalchemy import text

import auth
import core
import db_conn
from conftest import TEST_PASSWORD, ensure_user, login_as

ADMIN = core.ADMIN_URL_PREFIX


def _sql(sql, **params):
    with db_conn.get_engine().begin() as c:
        res = c.execute(text(sql), params)
        return res.fetchall() if res.returns_rows else res.rowcount


def _real_login(client, username, password=TEST_PASSWORD, **headers):
    return client.post("/api/login", json={"username": username, "password": password}, headers=headers)


@pytest.fixture
def fresh_user():
    """حساب جديد لكل اختبار (اسم فريد) عشان القفل والعدّادات مايأثروش على بعض."""
    name = f"u{time.time_ns() % 10**12}"
    ensure_user(name, "admin")
    yield name
    _sql("DELETE FROM rasid_users WHERE username = :u", u=name)


# ── P3: الخروج بيقفل الجلسة فعلاً ─────────────────────────────────────────────
def test_copied_cookie_is_dead_after_logout(app, fresh_user):
    c = app.test_client()
    assert _real_login(c, fresh_user).status_code == 200
    cookie = c.get_cookie("session").value
    c.post("/api/logout")
    thief = app.test_client()
    thief.set_cookie("session", cookie)
    assert thief.get("/api/my-activity").status_code == 401


# ── P6: تغيير الأدمن لكلمة المرور بيطرد الجلسات القديمة ──────────────────────
def test_admin_password_reset_kills_existing_sessions(app, fresh_user):
    victim = app.test_client()
    assert _real_login(victim, fresh_user).status_code == 200
    admin = login_as(app.test_client(), "boss", "admin", reauth=True)
    uid = _sql("SELECT user_id FROM rasid_users WHERE username = :u", u=fresh_user)[0][0]
    res = admin.post(f"{ADMIN}/api/users/{uid}/password", json={"password": "New-Pass-456!"})
    assert res.status_code == 200
    assert victim.get("/api/my-activity").status_code == 401


# ── الجلسة: عمر أقصى، وفشل القاعدة = رفض ─────────────────────────────────────
def test_session_has_a_maximum_age(auth_client):
    with auth_client.session_transaction() as s:
        s["login_at"] = int(time.time()) - core.SESSION_MAX_SECONDS - 10
    res = auth_client.get("/api/my-activity")
    assert res.status_code == 401 and res.get_json()["expired"] is True


def test_session_check_fails_closed_when_database_is_down(auth_client, monkeypatch):
    import config

    def down(*_a, **_k):
        raise RuntimeError("database down")
    monkeypatch.setattr(config, "get_engine", down)
    assert auth_client.get("/api/my-activity").status_code == 503


def test_role_change_applies_without_new_login(app, fresh_user):
    c = app.test_client()
    _real_login(c, fresh_user)
    _sql("UPDATE rasid_users SET role = 'viewer' WHERE username = :u", u=fresh_user)
    assert c.get("/api/me").get_json()["permissions"] == "viewer"


def test_admin_is_not_idle_exempt_by_default(app, fresh_user):
    c = app.test_client()
    _real_login(c, fresh_user)
    assert c.get("/api/me").get_json()["idle_exempt"] is False
    with c.session_transaction() as s:
        s["last_seen"] = int(time.time()) - core.IDLE_TIMEOUT_SECONDS - 5
    assert c.get("/api/my-activity").status_code == 401


# ── P4: X-Forwarded-For مايتصدقش ────────────────────────────────────────────
def test_forwarded_for_is_ignored_by_default(app, fresh_user):
    c = app.test_client()
    _real_login(c, fresh_user, **{"X-Forwarded-For": "203.0.113.77"})
    ip = _sql("SELECT last_login_ip FROM rasid_users WHERE username = :u", u=fresh_user)[0][0]
    assert ip == "127.0.0.1"


def test_trusted_proxy_uses_the_address_the_proxy_added(monkeypatch):
    monkeypatch.setattr(core, "TRUST_PROXY_HEADER", True)
    seen = {}
    fix = core.LoopbackProxyFix(lambda env, sr: seen.update(ip=env["REMOTE_ADDR"]))
    fix({"REMOTE_ADDR": "127.0.0.1", "HTTP_X_FORWARDED_FOR": "6.6.6.6, 198.51.100.7"}, None)
    assert seen["ip"] == "198.51.100.7"          # آخر عنوان = اللي الـ proxy ضافه، مش اللي العميل كتبه
    fix({"REMOTE_ADDR": "10.0.0.9", "HTTP_X_FORWARDED_FOR": "6.6.6.6"}, None)
    assert seen["ip"] == "10.0.0.9"              # مش جاي من الـ proxy → الهيدر متجاهَل


# ── P8: محدش من برّه يقدر يقفل الحساب على صاحبه ──────────────────────────────
def test_strangers_cannot_lock_the_owner_out(app, fresh_user):
    owner = app.test_client()
    assert _real_login(owner, fresh_user).status_code == 200      # جهازه بقى موثوق
    owner.post("/api/logout")
    attacker = app.test_client()
    for _ in range(6):
        _real_login(attacker, fresh_user, password="wrong")
    assert _real_login(attacker, fresh_user).status_code == 403   # الأجهزة الغريبة مقفولة
    assert _real_login(owner, fresh_user).status_code == 200      # صاحب الحساب لأ


def test_trusted_devices_skip_the_global_login_cap(app, fresh_user):
    owner = app.test_client()
    _real_login(owner, fresh_user)
    owner.post("/api/logout")
    spray = app.test_client()
    for i in range(61):
        spray.post("/api/login", json={"username": f"spray{i}", "password": "x"})
    assert _real_login(owner, fresh_user).status_code == 200


def test_forged_device_cookie_is_ignored(app, fresh_user):
    c = app.test_client()
    c.set_cookie(core.DEVICE_COOKIE, "made-up-token")
    for _ in range(5):
        _real_login(c, fresh_user, password="wrong")
    assert _real_login(c, fresh_user).status_code == 403


# ── P5: التصدير ────────────────────────────────────────────────────────────
def test_exported_formula_text_stays_text(auth_client, db_server):
    root = db_server.root()
    cur = root.cursor()
    cur.execute("USE rasid_test")
    cur.execute("INSERT INTO products (id, name) VALUES (90, %s)", ('=HYPERLINK("http://example.invalid","اضغط")',))
    try:
        res = auth_client.get("/api/export-table?table=products")
        ws = openpyxl.load_workbook(io.BytesIO(res.data)).active
        cells = [c for row in ws.iter_rows() for c in row if isinstance(c.value, str) and c.value.startswith("=")]
        assert cells and all(c.data_type == "s" for c in cells)
        assert cells[0].value.startswith('=HYPERLINK(')      # القيمة نفسها ما اتغيّرتش
    finally:
        cur.execute("DELETE FROM products WHERE id = 90")
        root.close()


def test_sheet_names_are_made_valid():
    assert core.safe_sheet_name("a[b]:c*d?e/f\\g" * 3) == core.safe_sheet_name("a[b]:c*d?e/f\\g" * 3)[:31]
    assert not any(ch in core.safe_sheet_name("x[]:*?/\\y") for ch in "[]:*?/\\")


# ── P10: صفحة حالة القاعدة مش بتغرق القاعدة ─────────────────────────────────
def test_db_status_does_not_open_a_connection_per_request(client, db_server):
    auth._db_status_cache["at"] = 0.0
    root = db_server.root()
    cur = root.cursor()
    cur.execute("SHOW GLOBAL STATUS LIKE 'Connections'")
    before = int(cur.fetchone()[1])
    for _ in range(20):
        client.get("/api/db-status")
    cur.execute("SHOW GLOBAL STATUS LIKE 'Connections'")
    after = int(cur.fetchone()[1])
    root.close()
    assert after - before <= 2


# ── الأخطاء الداخلية ────────────────────────────────────────────────────────
def test_unexpected_errors_hide_internal_details(auth_client, monkeypatch):
    def boom(*_a, **_k):
        raise RuntimeError("SELECT secret_column FROM internal_table — C:\\path\\to\\file.py")
    monkeypatch.setattr(db_conn, "export_table_to_dataframe", boom)
    body = auth_client.get("/api/export-table?table=products").get_json()
    assert "secret_column" not in body["message"] and "file.py" not in body["message"]
    assert body["error_ref"] and body["error_ref"] in body["message"]


# ── لوحة الأدمن: /admin/ + تأكيد كلمة المرور ─────────────────────────────────
def test_old_secret_admin_link_is_gone(auth_client):
    assert auth_client.get("/n51ils5kxn/").status_code == 404


def test_admin_api_needs_password_confirmation(app, fresh_user):
    c = app.test_client()
    _real_login(c, fresh_user)
    res = c.get(f"{ADMIN}/api/users")
    assert res.status_code == 401 and res.get_json()["reauth"] is True
    assert c.post(f"{ADMIN}/api/login", json={"password": "wrong"}).status_code == 401
    assert c.post(f"{ADMIN}/api/login", json={"password": TEST_PASSWORD}).status_code == 200
    assert c.get(f"{ADMIN}/api/users").status_code == 200


def test_admin_confirmation_expires(app, fresh_user):
    c = login_as(app.test_client(), fresh_user, "admin", reauth=True)
    with c.session_transaction() as s:
        s["reauth_at"] = time.time() - core.REAUTH_WINDOW_SECONDS - 5
    assert c.get(f"{ADMIN}/api/users").get_json()["reauth"] is True


def test_non_admin_cannot_confirm_into_the_panel(app):
    c = login_as(app.test_client(), "plain.editor", "editor")
    assert c.post(f"{ADMIN}/api/login", json={"password": TEST_PASSWORD}).status_code == 401


# ── إدارة المستخدمين ─────────────────────────────────────────────────────────
def test_admin_cannot_delete_self_or_the_last_admin(app):
    admin = login_as(app.test_client(), "only.admin.check", "admin", reauth=True)
    with admin.session_transaction() as s:
        me = s["user_id"]
    assert admin.delete(f"{ADMIN}/api/users/{me}").status_code == 400
    others = [r[0] for r in _sql("SELECT user_id FROM rasid_users WHERE role = 'admin' AND user_id <> :i", i=me)]
    _sql("UPDATE rasid_users SET role = 'viewer' WHERE user_id IN :ids".replace(":ids", "(" + ",".join(map(str, others or [0])) + ")"))
    try:
        res = admin.post(f"{ADMIN}/api/users/{me}/role", json={"role": "viewer"})
        assert res.status_code == 400                                   # آخر أدمن
    finally:
        if others:
            _sql("UPDATE rasid_users SET role = 'admin' WHERE user_id IN (" + ",".join(map(str, others)) + ")")


def test_admin_can_change_a_role(app, fresh_user):
    admin = login_as(app.test_client(), "role.admin", "admin", reauth=True)
    uid = _sql("SELECT user_id FROM rasid_users WHERE username = :u", u=fresh_user)[0][0]
    assert admin.post(f"{ADMIN}/api/users/{uid}/role", json={"role": "editor"}).status_code == 200
    assert _sql("SELECT role FROM rasid_users WHERE user_id = :i", i=uid)[0][0] == "editor"


# ── متفرقات ──────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("path", ["/frontend/admin/js/core.js", "/app.py", "/tests/conftest.py", "/CLAUDE.md"])
def test_no_catch_all_file_route(client, path):
    assert client.get(path).status_code == 404


def test_admin_assets_need_admin(client):
    assert client.get("/admin/js/core.js").status_code == 401


def test_password_longer_than_bcrypt_limit_is_refused():
    ok, msg = core.validate_password_strength("Aa1!" + "x" * 80)
    assert ok is False and "طويلة" in msg
