"""R4 — معالج الإعداد: الحماية قبل الإعداد، الرحلة كاملة، والقاعدة المدمجة.

كل اختبار هنا بيمثّل «تثبيت جديد»: متغيرات RASID_DB_* بتتشال، ومفيش config.json، وبعد
الاختبار كل حاجة بترجع زي ما كانت.
"""
import json
import os
import uuid

import pytest
from sqlalchemy import text

import db_conn
import lookups
import settings
import setup_wizard


@pytest.fixture
def fresh_install(monkeypatch, db_server):
    saved = {k: os.environ[k] for k in list(os.environ) if k.startswith("RASID_DB_")}
    for k in saved:
        monkeypatch.delenv(k)
    for f in (settings.CONFIG_FILE, settings.data_path("setup_token")):
        if f.exists():
            f.unlink()
    db_conn.dispose_all_engines()
    settings.invalidate()
    name = "rasid_wiz_" + uuid.uuid4().hex[:8]
    root = db_server.root()
    root.cursor().execute(f"CREATE DATABASE `{name}` CHARACTER SET utf8mb4")
    yield {"db": name, "port": db_server.port, "user": saved["RASID_DB_USER"], "password": saved["RASID_DB_PASSWORD"]}
    for f in (settings.CONFIG_FILE, settings.data_path("setup_token")):
        if f.exists():
            f.unlink()
    db_conn.dispose_all_engines()
    for k, v in saved.items():
        os.environ[k] = v
    settings.invalidate()
    lookups.invalidate()
    root.cursor().execute(f"DROP DATABASE `{name}`")
    root.close()


def _enter(client):
    """زي ما المثبّت بيعمل: يفتح /setup/?token=… مرة، والرمز يتنقل لكوكي."""
    res = client.get(f"/setup/?token={setup_wizard.setup_token()}")
    assert res.status_code == 302 and res.headers["Location"].endswith("/setup/")
    return client


def _db_body(env, **kw):
    return {"host": "127.0.0.1", "port": env["port"], "database": env["db"], "user": env["user"],
            "password": env["password"], **kw}


def test_everything_points_to_setup_before_it_is_done(client, fresh_install):
    assert client.get("/").status_code == 302 and client.get("/").headers["Location"].endswith("/setup/")
    res = client.get("/api/me")
    assert res.status_code == 503 and res.get_json()["setup_required"] is True
    assert client.get("/data/").status_code == 302


def test_wizard_needs_the_token_and_this_computer(app, fresh_install):
    c = app.test_client()
    assert c.get("/setup/").status_code == 403                                  # من غير رمز
    assert c.get("/setup/?token=wrong").status_code == 404
    assert c.post("/setup/api/test-db", json={}).status_code == 404
    remote = app.test_client()
    remote.environ_base["REMOTE_ADDR"] = "10.0.0.5"                             # من جهاز تاني
    assert remote.get(f"/setup/?token={setup_wizard.setup_token()}").status_code == 404


def test_full_setup_journey(app, fresh_install):
    c = _enter(app.test_client())
    assert c.get("/setup/").status_code == 200
    bad = c.post("/setup/api/test-db", json=_db_body(fresh_install, password="wrong")).get_json()
    assert bad["success"] is False and "كلمة المرور" in bad["message"]
    good = c.post("/setup/api/test-db", json=_db_body(fresh_install)).get_json()
    assert good["success"] is True and good["tables"] == 0
    assert c.post("/setup/api/save-db", json=_db_body(fresh_install)).get_json()["success"] is True
    cfg = json.loads(settings.CONFIG_FILE.read_text(encoding="utf-8"))
    assert cfg["database"]["database"] == fresh_install["db"] and not cfg.get("setup_done")
    weak = c.post("/setup/api/admin", json={"username": "boss", "password": "123", "confirm": "123"})
    assert weak.status_code == 400
    ok = c.post("/setup/api/admin", json={"username": "boss", "name": "المدير",
                                          "password": "Boss-Pass-123!", "confirm": "Boss-Pass-123!"})
    assert ok.get_json()["success"] is True
    fin = c.post("/setup/api/finish", json={"lang": "en", "access_mode": "local", "brand_name_ar": "شركة الأمل",
                                            "color_primary": "#22AA55"})
    assert fin.get_json()["success"] is True
    assert settings.setup_done() and not settings.data_path("setup_token").exists()
    assert settings.get("brand_name_ar") == "شركة الأمل" and settings.get("default_lang") == "en"
    assert c.get("/setup/").status_code == 404                                  # المعالج اتقفل
    login = app.test_client().post("/api/login", json={"username": "boss", "password": "Boss-Pass-123!"})
    assert login.status_code == 200


def test_certificate_access_needs_both_files(app, fresh_install):
    c = _enter(app.test_client())
    c.post("/setup/api/save-db", json=_db_body(fresh_install))
    c.post("/setup/api/admin", json={"username": "boss", "password": "Boss-Pass-123!", "confirm": "Boss-Pass-123!"})
    res = c.post("/setup/api/finish", json={"access_mode": "certificate", "tls_cert_file": "C:\\c.pem"})
    assert res.status_code == 400 and not settings.setup_done()


def test_certificate_files_are_checked_before_anything_is_saved(app, fresh_install):
    c = _enter(app.test_client())
    c.post("/setup/api/save-db", json=_db_body(fresh_install))
    c.post("/setup/api/admin", json={"username": "boss", "password": "Boss-Pass-123!", "confirm": "Boss-Pass-123!"})
    res = c.post("/setup/api/finish", json={"lang": "en", "access_mode": "certificate",
                                            "tls_cert_file": "C:/nope/c.pem", "tls_key_file": "C:/nope/k.pem"})
    assert res.status_code == 400 and "مش موجود" in res.get_json()["message"]
    settings.invalidate()
    assert settings.get("default_lang") == "ar" and settings.get("access_mode") == "local"
    assert not settings.setup_done()


def test_finish_restarts_the_service_when_the_address_changes(app, fresh_install, monkeypatch):
    import access
    restarts = []
    monkeypatch.setattr(access, "request_restart", lambda delay=1.5: restarts.append(delay) or True)
    # the service was started in "this computer only" mode
    monkeypatch.setenv("RASID_ACCESS_RUNNING", access.signature(access.plan({})))
    c = _enter(app.test_client())
    c.post("/setup/api/save-db", json=_db_body(fresh_install))
    c.post("/setup/api/admin", json={"username": "boss", "password": "Boss-Pass-123!", "confirm": "Boss-Pass-123!"})
    d = c.post("/setup/api/finish", json={"access_mode": "tailscale"}).get_json()
    assert d["success"] and d["restarting"] is True and d["next_url"] == "http://127.0.0.1:5000/"
    assert restarts and json.loads(settings.CONFIG_FILE.read_text(encoding="utf-8"))["access_mode"] == "tailscale"


def test_finish_keeps_running_when_nothing_changes(app, fresh_install, monkeypatch):
    import access
    monkeypatch.setattr(access, "request_restart", lambda delay=1.5: pytest.fail("no restart expected"))
    monkeypatch.setenv("RASID_ACCESS_RUNNING", access.signature(access.plan({})))
    c = _enter(app.test_client())
    c.post("/setup/api/save-db", json=_db_body(fresh_install))
    c.post("/setup/api/admin", json={"username": "boss", "password": "Boss-Pass-123!", "confirm": "Boss-Pass-123!"})
    d = c.post("/setup/api/finish", json={"access_mode": "local"}).get_json()
    assert d["success"] and d["restarting"] is False and d["next_url"] == "/"


def test_finish_needs_an_admin(app, fresh_install):
    c = _enter(app.test_client())
    c.post("/setup/api/save-db", json=_db_body(fresh_install))
    assert c.post("/setup/api/finish", json={}).status_code == 400


def test_embedded_database_option(app, fresh_install):
    settings.update_config(embedded_database={"host": "127.0.0.1", "port": fresh_install["port"],
                                              "database": fresh_install["db"], "user": fresh_install["user"],
                                              "password": fresh_install["password"]})
    c = _enter(app.test_client())
    assert c.get("/setup/api/state").get_json()["embedded_available"] is True
    assert c.post("/setup/api/save-db", json={"embedded": True}).get_json()["success"] is True
    assert settings.get("backup_scope") == "all"
    with db_conn.get_engine().connect() as conn:
        assert "rasid_users" in {r[0] for r in conn.execute(text("SHOW TABLES"))}
