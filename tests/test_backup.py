"""R4 — النسخ الاحتياطي: أخد نسخة، استرجاعها، نسخة أمان قبل الاسترجاع، وملفات مش سليمة."""
import gzip
import uuid

import pytest
from sqlalchemy import create_engine, text

import backup
import db_conn
from conftest import login_as

A = "/admin/api/backups"


@pytest.fixture
def scratch(db_server):
    """قاعدة فاضية فيها جداول راصد + جدول شركة، عشان الاسترجاع مايلمسش قاعدة الاختبار."""
    import migrate
    name = "rasid_bk_" + uuid.uuid4().hex[:8]
    root = db_server.root()
    root.cursor().execute(f"CREATE DATABASE `{name}` CHARACTER SET utf8mb4")
    c = db_conn.connection_params()
    eng = create_engine(f"mysql+pymysql://{c['user']}:{c['password']}@127.0.0.1:{db_server.port}/{name}?charset=utf8mb4")
    migrate.upgrade(eng, log=lambda m: None)
    with eng.begin() as conn:
        conn.execute(text("CREATE TABLE items (id INT PRIMARY KEY, note TEXT)"))
        conn.execute(text("INSERT INTO items VALUES (1, :n)"), {"n": "سطر\nفيه ; و '-- rasid:end' و ' علامات"})
        conn.execute(text("INSERT INTO rasid_settings (k, v) VALUES ('brand_name_ar', '\"قبل\"')"))
    yield eng
    eng.dispose()
    root.cursor().execute(f"DROP DATABASE `{name}`")
    root.close()
    for b in backup.list_backups():
        (backup.backups_dir() / b["name"]).unlink()


def _setting(eng):
    with eng.connect() as c:
        return c.execute(text("SELECT v FROM rasid_settings WHERE k = 'brand_name_ar'")).scalar()


def test_rasid_scope_backup_and_restore_round_trip(scratch):
    name = backup.create_backup(scratch, scope="rasid")
    with scratch.begin() as c:
        c.execute(text("UPDATE rasid_settings SET v = '\"بعد\"' WHERE k = 'brand_name_ar'"))
        c.execute(text("UPDATE items SET note = 'company data changed'"))
    res = backup.restore_backup(scratch, name)
    assert _setting(scratch) == '"قبل"'
    with scratch.connect() as c:   # جدول الشركة مش جزء من نسخة "rasid" — مااتلمسش
        assert c.execute(text("SELECT note FROM items")).scalar() == "company data changed"
    assert res["safety_backup"] in [b["name"] for b in backup.list_backups()]


def test_all_scope_keeps_tricky_text_exactly(scratch):
    name = backup.create_backup(scratch, scope="all")
    with scratch.begin() as c:
        c.execute(text("DELETE FROM items"))
    backup.restore_backup(scratch, name)
    with scratch.connect() as c:
        assert c.execute(text("SELECT note FROM items WHERE id = 1")).scalar() == "سطر\nفيه ; و '-- rasid:end' و ' علامات"


def test_not_a_rasid_backup_is_refused(scratch):
    bad = backup.backups_dir() / "rasid-backup-20260101-000000-rasid.sql.gz"
    with gzip.open(bad, "wt", encoding="utf-8") as f:
        f.write("DROP DATABASE everything;\n")
    with pytest.raises(ValueError):
        backup.restore_backup(scratch, bad.name)
    assert len(backup.list_backups()) == 1          # ومفيش نسخة أمان اتعملت لأننا ما ابتديناش


@pytest.mark.parametrize("name", ["../config.json", "x.sql.gz", "rasid-backup-2026-rasid.sql.gz"])
def test_bad_names_are_refused(name):
    assert backup.valid_name(name) is False


def test_admin_backup_api(app):
    admin = login_as(app.test_client(), "bk.admin", "admin", reauth=True)
    created = admin.post(A).get_json()
    assert created["success"] is True
    listed = admin.get(A).get_json()
    assert created["name"] in [b["name"] for b in listed["backups"]] and listed["scope"] == "rasid"
    dl = admin.get(f"{A}/download/{created['name']}")
    assert dl.status_code == 200 and gzip.decompress(dl.data).startswith(b"-- rasid-backup v1")
    dl.close()   # ويندوز مايسمحش بمسح ملف لسه مفتوح
    res = admin.post(f"{A}/restore", json={"name": created["name"]})
    assert res.status_code == 409 and res.get_json()["needs_confirmation"] is True
    assert admin.post(f"{A}/delete", json={"name": created["name"]}).status_code == 200
    assert admin.get(f"{A}/download/..%2Fconfig.json").status_code in (404, 400)


def test_backups_need_admin(app):
    editor = login_as(app.test_client(), "bk.editor", "editor")
    assert editor.post(A).status_code == 403


def test_automatic_backups_keep_only_the_newest(scratch, monkeypatch):
    import time as _t
    names = []
    for i in range(4):
        names.append(backup.create_backup(scratch, scope="rasid", label="auto"))
        _t.sleep(1.1)   # اسم الملف فيه الثواني
    assert backup.prune(keep=2) == 2
    left = [b["name"] for b in backup.list_backups() if b["auto"]]
    assert left == sorted(names, reverse=True)[:2]
