def test_security_headers_present_on_every_response(client):
    res = client.get("/api/me")
    assert res.headers["X-Content-Type-Options"] == "nosniff"
    assert res.headers["X-Frame-Options"] == "SAMEORIGIN"
    assert res.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
    assert "default-src 'self'" in res.headers["Content-Security-Policy"]


def test_csp_dashboard_allows_map_tiles_only(client):
    # المكتبات بقت محلية (frontend/vendor) — الداشبورد محتاج بس بلاطات الخريطة من openstreetmap
    res = client.get("/dashboard/")
    csp = res.headers["Content-Security-Policy"]
    assert "tile.openstreetmap.org" in csp
    assert "unpkg.com" not in csp
    assert "cdn.jsdelivr.net" not in csp


def test_csp_is_strict_outside_dashboard(client):
    res = client.get("/api/me")
    csp = res.headers["Content-Security-Policy"]
    assert "unpkg.com" not in csp
    assert "cdn.jsdelivr.net" not in csp


def test_dashboard_redirects_without_trailing_slash(client):
    res = client.get("/dashboard", follow_redirects=False)
    assert res.status_code in (301, 308)
    assert res.headers["Location"].endswith("/dashboard/")


def test_dashboard_serves_index_when_logged_in(auth_client):
    res = auth_client.get("/dashboard/")
    assert res.status_code == 200
    assert b"<html" in res.data.lower()


def test_dashboard_assets_require_login(client):
    res = client.get("/dashboard/assets/css/style.css")
    assert res.status_code == 401


def test_dashboard_assets_served_when_logged_in(auth_client):
    res = auth_client.get("/dashboard/assets/css/style.css")
    assert res.status_code == 200


def test_static_route_blocks_python_source(client):
    """يمنع تسريب كود السيرفر — .py مش ضمن الامتدادات المسموحة."""
    res = client.get("/app.py")
    assert res.status_code == 404


def test_static_route_blocks_env_and_config_files(client):
    res = client.get("/.secret_key")
    assert res.status_code == 404


def test_static_route_serves_allowed_extension(client):
    res = client.get("/img/logo.PNG")
    assert res.status_code == 200


def test_cost_entry_requires_login(client):
    res = client.get("/cost-entry/")
    assert res.status_code == 401


def test_cost_entry_serves_page_when_logged_in(auth_client):
    res = auth_client.get("/cost-entry/")
    assert res.status_code == 200
    assert b"<html" in res.data.lower()


def test_csrf_blocks_unsafe_request_without_token(auth_client):
    """طلب بيغيّر بيانات من غير توكن CSRF لازم يترفض (403)."""
    import app as app_module
    app_module.app.config["TESTING"] = False   # الحماية بتتقفل في وضع الاختبار افتراضياً
    try:
        res = auth_client.post("/api/logout")
        assert res.status_code == 403
    finally:
        app_module.app.config["TESTING"] = True


def test_csrf_allows_unsafe_request_with_valid_token(auth_client):
    """نفس الطلب بتوكن صحيح لازم يعدّي عادي."""
    import app as app_module
    app_module.app.config["TESTING"] = False
    try:
        auth_client.get("/api/me")                       # السيرفر بيزرع التوكن في الـ session
        with auth_client.session_transaction() as sess:
            token = sess.get("csrf_token")
        assert token
        res = auth_client.post("/api/logout", headers={"X-CSRF-Token": token})
        assert res.status_code == 200
    finally:
        app_module.app.config["TESTING"] = True


def test_csrf_safe_methods_never_blocked(auth_client):
    """الطلبات الآمنة (GET) مش محتاجة توكن حتى لو الحماية شغّالة."""
    import app as app_module
    app_module.app.config["TESTING"] = False
    try:
        res = auth_client.get("/api/me")
        assert res.status_code == 200
    finally:
        app_module.app.config["TESTING"] = True


def _as_user(client, name, perm="admin"):
    with client.session_transaction() as sess:
        sess.update({"username": name, "user_id": 1, "name": name, "permissions": perm})
    return client


def test_login_rate_limit_is_per_account_not_shared_ip(app):
    """خلف Funnel الكل جاي من 127.0.0.1 — حد الدخول لازم يبقى لكل حساب مش للشركة كلها."""
    c = app.test_client()
    codes = [c.post("/api/login", json={"username": "rl_a", "password": "x"}).status_code for _ in range(11)]
    assert 429 not in codes[:10] and codes[10] == 429          # الحساب ده اتقفل بعد 10
    other = c.post("/api/login", json={"username": "rl_b", "password": "x"}).status_code
    assert other != 429                                         # حساب تاني من نفس الـIP لسه شغال


def test_login_has_global_cap_against_spraying(app):
    """سقف عام 60/دقيقة على كل محاولات الدخول (ضد تجربة باسورد على حسابات كتير)."""
    c = app.test_client()
    codes = [c.post("/api/login", json={"username": f"spray_{i}", "password": "x"}).status_code for i in range(61)]
    assert 429 not in codes[:60] and codes[60] == 429


def test_rate_limit_is_per_logged_in_user(app):
    """حدود الـendpoints بتتعد لكل يوزر — يوزر استهلك حصته مايقفلش على غيره."""
    a, b = _as_user(app.test_client(), "rl_user_a"), _as_user(app.test_client(), "rl_user_b")
    codes = [a.post("/api/profile", json={}).status_code for _ in range(21)]   # 20 per minute (الاسم فاضي → 400)
    assert 429 not in codes[:20] and codes[20] == 429
    assert b.post("/api/profile", json={}).status_code != 429


def test_admin_panel_lockout_is_per_user(app):
    """5 محاولات غلط على باسورد اللوحة بتقفل اليوزر ده بس، مش كل الأدمنز (نفس الـIP)."""
    from admin_panel import _shared as adm
    import core
    adm._admin_login_fails.clear(); adm._admin_global_fails.clear()
    url = f"/{core.ADMIN_PANEL_SLUG}/api/login"
    try:
        a, b = _as_user(app.test_client(), "adm_a"), _as_user(app.test_client(), "adm_b")
        codes = [a.post(url, json={"password": "wrong"}).status_code for _ in range(6)]
        assert codes[:5] == [401] * 5 and codes[5] == 429           # adm_a اتقفل
        assert b.post(url, json={"password": "pz-unit-test-admin-pw"}).status_code == 200   # adm_b لأ
    finally:
        adm._admin_login_fails.clear(); adm._admin_global_fails.clear()


def test_static_assets_are_exempt_from_rate_limit(client):
    """
    صفحة فيها فيديو + خطوط + iframe لصفحة تانية بسهولة تعدّي حد الـ 50 طلب/ساعة
    الافتراضي لمستخدم واحد شغال عادي — الأصول الثابتة والصفحات لازم تكون معفيّة.
    """
    for _ in range(60):
        res = client.get("/img/logo.PNG")
        assert res.status_code == 200
