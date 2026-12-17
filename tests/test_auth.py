import pytest


@pytest.mark.parametrize("method,path", [
    ("get", "/api/me"),
    ("get", "/api/workspace"),
    ("get", "/api/tables"),
    ("post", "/api/upload-excel"),
    ("post", "/api/db-check"),
    ("post", "/api/preview"),
    ("post", "/api/insert"),
    ("post", "/api/update"),
    ("post", "/api/delete"),
    ("get", "/data/"),
])
def test_protected_endpoints_require_login(client, method, path):
    res = getattr(client, method)(path, json={} if method == "post" else None)
    assert res.status_code == 401


def test_me_when_logged_in(auth_client):
    res = auth_client.get("/api/me")
    assert res.status_code == 200
    body = res.get_json()
    assert body["logged_in"] is True
    assert body["name"] == "testuser"


def test_workspace_has_only_generic_items(auth_client):
    items = auth_client.get("/api/workspace").get_json()["items"]
    assert [i["url"] for i in items] == ["/data/", "/admin/"]        # لوحة الأدمن للأدمن بس


def test_workspace_returns_cost_entry_link(auth_client):
    res = auth_client.get("/api/workspace")
    assert res.status_code == 200
    items = res.get_json()["items"]
    cost_entry_item = next(i for i in items if i["label"] == "Data Manager")
    assert cost_entry_item["url"] == "/data/"
    assert cost_entry_item["ready"] is True


def test_no_test_account_when_db_unavailable(client, mocker):
    # الحساب التجريبي (test/1234) اتشال من المنتج — من غير قاعدة مفيش دخول خالص
    mocker.patch("app.config.verify_user", return_value={"status": "no_db"})
    res = client.post("/api/login", json={"username": "test", "password": "1234"})
    assert res.status_code == 503


def test_login_wrong_creds_when_db_unavailable(client, mocker):
    mocker.patch("app.config.verify_user", return_value={"status": "no_db"})
    res = client.post("/api/login", json={"username": "wrong", "password": "wrong"})
    assert res.status_code == 503
    assert res.get_json()["success"] is False


def test_login_success_real_db(client, mocker):
    from conftest import ensure_user
    uid = ensure_user("ahmed", "viewer")
    mocker.patch("app.config.verify_user", return_value={
        "status": "ok", "user_id": uid, "name": "Ahmed", "permissions": "viewer",
    })
    res = client.post("/api/login", json={"username": "ahmed", "password": "x"})
    assert res.status_code == 200
    assert res.get_json()["name"] == "Ahmed"


def test_login_bad_credentials(client, mocker):
    mocker.patch("app.config.verify_user", return_value={"status": "bad_creds"})
    res = client.post("/api/login", json={"username": "x", "password": "y"})
    assert res.status_code == 401
    assert res.get_json()["success"] is False


def test_login_rate_limited_after_10_attempts(client, mocker):
    mocker.patch("app.config.verify_user", return_value={"status": "bad_creds"})
    for _ in range(10):
        res = client.post("/api/login", json={"username": "x", "password": "y"})
        assert res.status_code == 401
    res = client.post("/api/login", json={"username": "x", "password": "y"})
    assert res.status_code == 429


def test_logout_clears_session(auth_client):
    res = auth_client.post("/api/logout")
    assert res.status_code == 200
    res2 = auth_client.get("/api/me")
    assert res2.status_code == 401


def test_logout_deletes_cached_excel_file(auth_client, tmp_path):
    import app as app_module
    fake_path = tmp_path / "cached.xlsx"
    fake_path.write_bytes(b"fake")
    app_module._excel_cache["testuser"] = {"path": str(fake_path), "filename": "cached.xlsx"}

    res = auth_client.post("/api/logout")
    assert res.status_code == 200
    assert not fake_path.exists()
    assert "testuser" not in app_module._excel_cache
