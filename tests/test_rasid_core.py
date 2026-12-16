"""R1: Rasid stands on its own — no P-Zone leftovers, its own tables, settings and lookups."""
import re
import uuid
from pathlib import Path

import bcrypt
import pytest
from sqlalchemy import create_engine, text

import db_conn
import lookups
import migrate
import settings

ROOT = Path(__file__).resolve().parents[1]

# names that only made sense in the P-Zone company version
_PZONE_MARKERS = [
    "P.Zone", "P-Zone", "PZone", "pzone", "Cost Control", "التحكم في التكاليف",
    "المشاريع", "تحليل التكاليف", "مركز التكلفة", "شجرة الحسابات", "مقاولات الباطن", "المقاولين",
    "التحليل النهائي", "نوع اليومية", "client_invoice", "dimdate", "Site_Location", "مسلسل",
    "26.1.4.164", "pzsql", "project_costing", "excel_sqlserver-uploader", "ahmedsalahfarah733",
]
_CODE_SUFFIXES = {".py", ".js", ".html", ".css", ".webmanifest", ".sql", ".bat", ".txt", ".ini"}
_SKIP_DIRS = {".git", ".venv", "tests", "vendor", "docs", "instance", "__pycache__"}


def _code_files():
    for p in ROOT.rglob("*"):
        if p.is_file() and p.suffix.lower() in _CODE_SUFFIXES and not (_SKIP_DIRS & set(p.relative_to(ROOT).parts)):
            yield p


def test_no_pzone_leftovers_in_code():
    hits = []
    for p in _code_files():
        text_ = p.read_text(encoding="utf-8", errors="ignore")
        for m in _PZONE_MARKERS:
            if m in text_:
                hits.append(f"{p.relative_to(ROOT)}: {m}")
    assert not hits, "\n".join(hits)


# ── fresh install / upgrade ──────────────────────────────────────────────────
@pytest.fixture
def scratch_db(db_server):
    """An empty database next to the test one, reachable with the app's credentials."""
    name = "rasid_scratch_" + uuid.uuid4().hex[:8]
    root = db_server.root()
    root.cursor().execute(f"CREATE DATABASE `{name}` CHARACTER SET utf8mb4")
    c = db_conn.connection_params()
    engine = create_engine(f"mysql+pymysql://{c['user']}:{c['password']}@127.0.0.1:{db_server.port}/{name}?charset=utf8mb4")
    yield engine, root, name
    engine.dispose()
    root.cursor().execute(f"DROP DATABASE `{name}`")
    root.close()


def _tables(engine):
    with engine.connect() as conn:
        return {r[0] for r in conn.execute(text("SHOW TABLES"))}


def test_fresh_database_gets_rasid_tables_and_nothing_else(scratch_db):
    engine, _root, _name = scratch_db
    assert migrate.upgrade(engine, log=lambda m: None) == ["0001_core", "0002_undo_of"]
    assert _tables(engine) == {"rasid_users", "rasid_sessions", "rasid_audit_log", "rasid_settings",
                               "rasid_schema_migrations"}
    assert migrate.upgrade(engine, log=lambda m: None) == []          # second start: nothing to do


def test_create_admin_and_password_rules(scratch_db):
    engine, _root, _name = scratch_db
    migrate.upgrade(engine, log=lambda m: None)
    with pytest.raises(ValueError):
        migrate.create_admin(engine, "boss", "short")
    uid = migrate.create_admin(engine, "boss", "Boss-Pass-123!")
    with engine.connect() as conn:
        role, h = conn.execute(text("SELECT role, password_hash FROM rasid_users WHERE user_id = :i"), {"i": uid}).one()
    assert role == "admin" and bcrypt.checkpw(b"Boss-Pass-123!", h.encode())
    with pytest.raises(ValueError):
        migrate.create_admin(engine, "boss", "Boss-Pass-123!")


def test_pzone_accounts_and_history_are_copied_once_and_old_tables_kept(scratch_db):
    engine, root, name = scratch_db
    cur = root.cursor()
    cur.execute(f"USE `{name}`")
    cur.execute("CREATE TABLE app_users (user_id INT AUTO_INCREMENT PRIMARY KEY, Username VARCHAR(100), "
                "Name VARCHAR(100), Password_Hash VARCHAR(100), permissions VARCHAR(20), allowed_tables TEXT)")
    h = bcrypt.hashpw(b"Old-Pass-1!", bcrypt.gensalt()).decode()
    cur.execute("INSERT INTO app_users (user_id, Username, Name, Password_Hash, permissions, allowed_tables) "
                "VALUES (7, 'old.admin', 'مدير قديم', %s, 'admin', ''), (8, 'old.viewer', 'مشاهد', %s, 'viewer', 'a, b')",
                (h, h))
    cur.execute("CREATE TABLE audit_log (id BIGINT AUTO_INCREMENT PRIMARY KEY, table_name VARCHAR(200), "
                "operation VARCHAR(10), changed_by VARCHAR(190), changed_at DATETIME)")
    cur.execute("INSERT INTO audit_log (table_name, operation, changed_by, changed_at) VALUES ('t', 'INSERT', 'old.admin', NOW())")

    migrate.upgrade(engine, log=lambda m: None)
    with engine.connect() as conn:
        users = conn.execute(text("SELECT user_id, username, role, allowed_tables FROM rasid_users ORDER BY user_id")).fetchall()
        audit = conn.execute(text("SELECT COUNT(*) FROM rasid_audit_log")).scalar()
        old_users = conn.execute(text("SELECT COUNT(*) FROM app_users")).scalar()
    assert [tuple(u) for u in users] == [(7, "old.admin", "admin", ""), (8, "old.viewer", "viewer", "a, b")]
    assert audit == 1 and old_users == 2


def test_login_with_a_real_account(client, db_server):
    engine = db_conn.get_engine()
    uid = migrate.create_admin(engine, "real.admin", "Real-Admin-1!")
    try:
        res = client.post("/api/login", json={"username": "real.admin", "password": "Real-Admin-1!"})
        assert res.status_code == 200 and res.get_json()["success"] is True
        assert client.get("/api/me").get_json()["permissions"] == "admin"
        stats = client.get("/api/home-stats").get_json()
        assert stats["success"] is True and stats["stats"]["users"] >= 1
    finally:
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM rasid_users WHERE user_id = :i"), {"i": uid})


# ── settings and branding ────────────────────────────────────────────────────
@pytest.fixture
def restore_settings():
    yield
    with db_conn.get_engine().begin() as conn:
        conn.execute(text("DELETE FROM rasid_settings"))
    settings.invalidate()
    lookups.invalidate()


def test_settings_defaults_and_saving(restore_settings):
    assert settings.get("brand_name_ar") == "راصد"
    settings.set("brand_name_ar", "شركة النور")
    assert settings.get("brand_name_ar") == "شركة النور"
    with pytest.raises(KeyError):
        settings.get("no_such_setting")


def test_brand_name_reaches_the_pages(client, restore_settings):
    settings.set("brand_name_ar", "شركة النور")
    settings.set("color_theme", "#123456")
    js = client.get("/shared/brand.js").get_data(as_text=True)
    assert "شركة النور" in js and "#123456" in js
    manifest = client.get("/manifest.webmanifest").get_json()
    assert manifest["name"] == "شركة النور" and manifest["theme_color"] == "#123456"


def test_brand_name_cannot_break_out_of_the_script(client, restore_settings):
    settings.set("brand_name_ar", '</script><script>alert(1)</script>')
    js = client.get("/shared/brand.js").get_data(as_text=True)
    assert "</script>" not in js


# ── lookups from foreign keys ────────────────────────────────────────────────
def test_lookups_come_from_foreign_keys():
    specs = {s["field"]: s for s in lookups.specs("products")}
    assert specs["unit_id"]["lk"] == "units" and specs["unit_id"]["lk_label"] == "name"
    assert specs["category_id"]["lk"] == "categories"


def test_admin_can_add_and_remove_lookups(restore_settings):
    settings.set("lookup_overrides", {"products.category_id": None,
                                      "calendar.date_key": {"table": "units", "id": "id", "label": "name"}})
    lookups.invalidate()
    assert "category_id" not in {s["field"] for s in lookups.specs("products")}
    assert [s["lk"] for s in lookups.specs("calendar")] == ["units"]


def test_reference_tables_can_be_listed_explicitly(restore_settings):
    settings.set("reference_tables", ["calendar"])
    lookups.invalidate()
    assert lookups.reference_tables() == ["calendar"]


# ── the real pages render with the Rasid identity ────────────────────────────
def test_login_page_renders_with_rasid_identity(client):
    html = client.get("/").get_data(as_text=True)
    assert "/img/logo.png" in html and "راصد" in html
    assert "background.mp4" not in html and "splash" not in html


@pytest.mark.parametrize("path", ["/img/logo.png", "/img/icon-192.png", "/img/icon-512.png",
                                  "/img/apple-touch-icon.png", "/service-worker.js"])
def test_identity_assets_exist(client, path):
    assert client.get(path).status_code == 200


def test_data_manager_page_renders(auth_client):
    res = auth_client.get("/data/")
    assert res.status_code == 200 and b"<html" in res.data.lower()
