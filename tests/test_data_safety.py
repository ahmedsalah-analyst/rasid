"""R2 — سلامة البيانات، على القاعدة المؤقتة الحقيقية.

كل اختبار بيعمل جداول خاصة بيه (أسماء عشوائية) وبيمسحها في الآخر.
المرجع: مشاكل P1 و P2 و P9 و P11 في تقرير التقييم.
"""
import uuid

import pandas as pd
import pytest
from sqlalchemy import text

import db_conn


def _rows(table, order="1"):
    with db_conn.get_engine().connect() as c:
        return [dict(r) for r in c.execute(text(f"SELECT * FROM `{table}` ORDER BY {order}")).mappings()]


@pytest.fixture
def make_table(db_server):
    """make_table(ddl_body, rows_sql=None) → اسم جدول جديد في rasid_test."""
    created = []
    root = db_server.root()
    root.cursor().execute("USE rasid_test")

    def make(body, *inserts):
        name = "t_" + uuid.uuid4().hex[:10]
        cur = root.cursor()
        cur.execute(f"CREATE TABLE `{name}` ({body}) CHARACTER SET utf8mb4")
        for sql in inserts:
            cur.execute(sql.replace("{t}", f"`{name}`"))
        created.append(name)
        db_conn.invalidate_table_info()
        return name

    yield make
    cur = root.cursor()
    for name in created:
        cur.execute(f"DROP TABLE IF EXISTS `{name}`")
    root.close()


def _admin(client, uid=1):
    with client.session_transaction() as s:
        s.update({"username": "tester", "user_id": uid, "name": "T", "permissions": "admin"})
    return client


# ── رفع Excel: الكل أو لا شيء ────────────────────────────────────────────────
def test_insert_all_or_nothing_when_a_cell_is_invalid(make_table):
    t = make_table("id INT PRIMARY KEY, qty INT NULL, note VARCHAR(50) NULL")
    df = pd.DataFrame({"id": [1, 2, 3], "qty": [5, "خمسة", 7], "note": ["a", "b", "c"]})
    r = db_conn.upload_dataframe_to_table(df, t, created_by=1, username="tester")
    assert r["success"] is False and r["inserted"] == 0
    assert [f["سطر الإكسيل"] for f in r["failed_rows"]] == [3]
    assert _rows(t) == []


def test_insert_valid_only_keeps_the_good_rows(make_table):
    t = make_table("id INT PRIMARY KEY, qty INT NULL")
    df = pd.DataFrame({"id": [1, 2, 3], "qty": [5, "x", 7]})
    r = db_conn.upload_dataframe_to_table(df, t, username="tester", mode="valid_only")
    assert r["inserted"] == 2 and len(r["failed_rows"]) == 1
    assert [row["id"] for row in _rows(t)] == [1, 3]


def test_insert_rejected_by_database_is_all_or_nothing(make_table):
    t = make_table("id INT PRIMARY KEY, name VARCHAR(20) NOT NULL", "INSERT INTO {t} VALUES (2, 'old')")
    df = pd.DataFrame({"id": [1, 2, 3], "name": ["a", "dup", "c"]})
    r = db_conn.upload_dataframe_to_table(df, t, username="tester")
    assert r["inserted"] == 0 and "Primary Key" in r["failed_rows"][0]["سبب الفشل"]
    assert [row["id"] for row in _rows(t)] == [2]
    r = db_conn.upload_dataframe_to_table(df, t, username="tester", mode="valid_only")
    assert r["inserted"] == 2 and [row["id"] for row in _rows(t)] == [1, 2, 3]


def test_text_column_named_date_keeps_its_text(make_table):
    t = make_table("id INT PRIMARY KEY, date_note VARCHAR(50) NULL, `تاريخ ملاحظة` VARCHAR(50) NULL")
    df = pd.DataFrame({"id": [1], "date_note": ["بعد العيد"], "تاريخ ملاحظة": ["قريب"]})
    assert db_conn.upload_dataframe_to_table(df, t, username="tester")["inserted"] == 1
    row = _rows(t)[0]
    assert row["date_note"] == "بعد العيد" and row["تاريخ ملاحظة"] == "قريب"


def test_strict_mode_refuses_garbage_instead_of_saving_zero(make_table):
    t = make_table("id INT PRIMARY KEY, amount DECIMAL(10,2) NULL")
    with db_conn.get_engine().connect() as c:
        mode = c.execute(text("SELECT @@SESSION.sql_mode")).scalar()
        assert "STRICT_ALL_TABLES" in mode
        with pytest.raises(Exception):
            c.execute(text(f"INSERT INTO `{t}` VALUES (1, 'abc')"))


# ── تعديل من Excel: الخلية الفاضية تسيب القديم ───────────────────────────────
def test_update_blank_cell_keeps_old_value(make_table):
    t = make_table("id INT PRIMARY KEY, name VARCHAR(20), price DECIMAL(8,2), due DATE",
                   "INSERT INTO {t} VALUES (1, 'old', 10.50, '2026-01-01'), (2, 'two', 20, '2026-02-02')")
    df = pd.DataFrame({"id": [1, 2], "name": ["new", None], "price": [None, 25], "due": [None, None]})
    r = db_conn.update_dataframe_to_table(df, t, username="tester")
    assert r["success"] is True and r["updated"] == 2
    rows = {row["id"]: row for row in _rows(t)}
    assert rows[1]["name"] == "new" and float(rows[1]["price"]) == 10.50 and str(rows[1]["due"]) == "2026-01-01"
    assert rows[2]["name"] == "two" and float(rows[2]["price"]) == 25


def test_update_invalid_date_stops_instead_of_blanking(make_table):
    t = make_table("id INT PRIMARY KEY, due DATE", "INSERT INTO {t} VALUES (1, '2026-01-01'), (2, '2026-02-02')")
    df = pd.DataFrame({"id": [1, 2], "due": ["2026-03-03", "مش تاريخ"]})
    r = db_conn.update_dataframe_to_table(df, t, username="tester")
    assert r["success"] is False and r["updated"] == 0 and r["failed_rows"][0]["سطر الإكسيل"] == 3
    assert [str(row["due"]) for row in _rows(t)] == ["2026-01-01", "2026-02-02"]


def test_update_unknown_key_fails_whole_file(make_table):
    t = make_table("id INT PRIMARY KEY, name VARCHAR(20)", "INSERT INTO {t} VALUES (1, 'a')")
    df = pd.DataFrame({"id": [1, 99], "name": ["b", "c"]})
    r = db_conn.update_dataframe_to_table(df, t, username="tester")
    assert r["success"] is False and _rows(t)[0]["name"] == "a"
    r = db_conn.update_dataframe_to_table(df, t, username="tester", mode="valid_only")
    assert r["updated"] == 1 and _rows(t)[0]["name"] == "b"


# ── المفتاح المركّب (P1) ─────────────────────────────────────────────────────
@pytest.fixture
def pairs(make_table):
    return make_table("a INT NOT NULL, b INT NOT NULL, val VARCHAR(20), is_deleted TINYINT(1) NOT NULL DEFAULT 0, "
                      "PRIMARY KEY (a, b)",
                      "INSERT INTO {t} (a, b, val) VALUES (1, 1, 'x'), (1, 2, 'y'), (2, 1, 'z')")


def test_excel_update_with_composite_key_touches_one_row(pairs):
    df = pd.DataFrame({"a": [1], "b": [2], "val": ["EDITED"]})
    assert db_conn.update_dataframe_to_table(df, pairs, username="tester")["updated"] == 1
    assert [r["val"] for r in _rows(pairs, "a, b")] == ["x", "EDITED", "z"]


def test_update_row_api_with_composite_key(client, pairs):
    _admin(client)
    res = client.post("/api/update-row", json={"table": pairs, "pk": {"a": 1, "b": 1}, "values": {"val": "ONE"}})
    assert res.status_code == 200 and res.get_json()["updated"] == 1
    assert [r["val"] for r in _rows(pairs, "a, b")] == ["ONE", "y", "z"]


def test_partial_composite_key_is_refused(client, pairs):
    _admin(client)
    res = client.post("/api/update-row", json={"table": pairs, "pk": 1, "values": {"val": "BAD"}})
    assert res.status_code == 400
    assert [r["val"] for r in _rows(pairs, "a, b")] == ["x", "y", "z"]


def test_rows_api_returns_full_keys_and_soft_delete_restore(client, pairs):
    _admin(client)
    body = client.get(f"/api/table-rows?table={pairs}").get_json()
    assert body["pk_cols"] == ["a", "b"] and {"a": 1, "b": 2} in [r["_key"] for r in body["rows"]]
    assert client.post("/api/delete-row", json={"table": pairs, "pk": {"a": 1, "b": 2}}).get_json()["soft"] is True
    deleted = client.get(f"/api/table-deleted?table={pairs}").get_json()["items"]
    assert [d["pk"] for d in deleted] == [{"a": 1, "b": 2}]
    assert client.post("/api/table-restore", json={"table": pairs, "pks": [{"a": 1, "b": 2}]}).get_json()["restored"] == 1
    assert [r["is_deleted"] for r in _rows(pairs, "a, b")] == [0, 0, 0]


# ── الحذف (P2) ───────────────────────────────────────────────────────────────
def test_metadata_failure_never_turns_into_hard_delete(client, make_table, monkeypatch):
    t = make_table("id INT PRIMARY KEY, is_deleted TINYINT(1) NOT NULL DEFAULT 0", "INSERT INTO {t} (id) VALUES (1)")
    _admin(client)

    def broken(_table):
        raise db_conn.MetadataError("Lost connection to MySQL server during query (injected)")
    monkeypatch.setattr(db_conn, "table_info", broken)
    res = client.post("/api/delete-row", json={"table": t, "pk": 1})
    monkeypatch.undo()
    assert res.status_code == 503
    assert _rows(t) == [{"id": 1, "is_deleted": 0}]


def test_hard_delete_needs_explicit_confirmation(client, make_table):
    t = make_table("id INT PRIMARY KEY, name VARCHAR(10)", "INSERT INTO {t} VALUES (1, 'a'), (2, 'b')")
    _admin(client)
    res = client.post("/api/delete-row", json={"table": t, "pk": 1})
    assert res.status_code == 409 and res.get_json()["needs_confirmation"] is True
    assert len(_rows(t)) == 2
    res = client.post("/api/delete-row", json={"table": t, "pk": 1, "permanent": True})
    assert res.get_json()["deleted"] == 1 and [r["id"] for r in _rows(t)] == [2]


# ── التعديل المتزامن ─────────────────────────────────────────────────────────
def test_edit_is_refused_if_someone_changed_the_row(client, make_table):
    t = make_table("id INT PRIMARY KEY, name VARCHAR(20), qty INT", "INSERT INTO {t} VALUES (1, 'a', 5)")
    _admin(client)
    with db_conn.get_engine().begin() as c:      # حد تاني عدّل بعد ما فتحنا الصف
        c.execute(text(f"UPDATE `{t}` SET name = 'someone else' WHERE id = 1"))
    res = client.post("/api/update-row", json={"table": t, "pk": 1, "values": {"name": "mine"},
                                               "original": {"id": 1, "name": "a", "qty": 5}})
    assert res.status_code == 409 and res.get_json()["conflict"] is True
    assert _rows(t)[0]["name"] == "someone else"
    res = client.post("/api/update-row", json={"table": t, "pk": 1, "values": {"qty": "6"},
                                               "original": {"id": 1, "name": "someone else", "qty": 5}})
    assert res.status_code == 200 and _rows(t)[0]["qty"] == 6


# ── التراجع ──────────────────────────────────────────────────────────────────
def _session_after_login(client, uid=1):
    with db_conn.get_engine().connect() as c:
        last = c.execute(text("SELECT COALESCE(MAX(id), 0) FROM rasid_audit_log")).scalar()
    with client.session_transaction() as s:
        s.update({"username": "tester", "user_id": uid, "name": "T", "permissions": "admin", "login_audit_id": int(last)})
    return client


def test_undo_reverts_own_edit(client, make_table):
    t = make_table("id INT PRIMARY KEY, name VARCHAR(20)", "INSERT INTO {t} VALUES (1, 'a')")
    _session_after_login(client)
    client.post("/api/update-row", json={"table": t, "pk": 1, "values": {"name": "b"}})
    res = client.post("/api/undo-last", json={"table": t}).get_json()
    assert res["success"] is True and _rows(t)[0]["name"] == "a"
    assert client.post("/api/undo-last", json={"table": t}).get_json()["success"] is False   # مفيش تاني


def test_undo_refuses_when_row_changed_afterwards(client, make_table):
    t = make_table("id INT PRIMARY KEY, name VARCHAR(20)", "INSERT INTO {t} VALUES (1, 'a')")
    _session_after_login(client)
    client.post("/api/update-row", json={"table": t, "pk": 1, "values": {"name": "b"}})
    with db_conn.get_engine().begin() as c:      # تعديل من برّه راصد بعد العملية
        c.execute(text(f"UPDATE `{t}` SET name = 'outside' WHERE id = 1"))
    res = client.post("/api/undo-last", json={"table": t}).get_json()
    assert res["success"] is False and res["conflict"] is True
    assert _rows(t)[0]["name"] == "outside"


# ── سجل العمليات ─────────────────────────────────────────────────────────────
def test_failed_operation_is_logged_with_database_time(make_table):
    t = make_table("id INT PRIMARY KEY, qty INT")
    db_conn.upload_dataframe_to_table(pd.DataFrame({"id": [1], "qty": ["x"]}), t, created_by=1, username="tester")
    with db_conn.get_engine().connect() as c:
        status, drift = c.execute(text(
            "SELECT status, ABS(TIMESTAMPDIFF(SECOND, changed_at, NOW())) FROM rasid_audit_log "
            "WHERE table_name = :t ORDER BY id DESC LIMIT 1"), {"t": t}).one()
    assert status == "fail" and drift < 60


def test_failure_shows_up_in_notifications(client, make_table):
    t = make_table("id INT PRIMARY KEY, qty INT")
    _admin(client, uid=4242)
    with client.session_transaction() as s:
        s["username"] = "notif.user"
    db_conn.upload_dataframe_to_table(pd.DataFrame({"id": [1], "qty": ["x"]}), t, created_by=4242, username="notif.user")
    items = client.get("/api/notifications").get_json()["items"]
    assert any(i["type"] == "error" and t in i["text"] for i in items)


# ── حماية الجداول من لوحة الأدمن: الحذف القابل للاسترجاع + سجل التعديلات ─────
import core   # noqa: E402

SLUG = core.ADMIN_PANEL_SLUG


def _panel_admin(client):
    _admin(client)
    with client.session_transaction() as s:
        s["admin_authenticated"] = True
    return client


@pytest.fixture
def trust_triggers(db_server):
    """يسمح بالـ triggers على MySQL اللي الـ binlog فيه شغّال (زي ما مسؤول القاعدة هيعمل)."""
    root = db_server.root()
    cur = root.cursor()
    cur.execute("SELECT @@GLOBAL.log_bin_trust_function_creators")
    before = cur.fetchone()[0]
    cur.execute("SET GLOBAL log_bin_trust_function_creators = 1")
    yield
    cur.execute(f"SET GLOBAL log_bin_trust_function_creators = {int(before)}")
    root.close()


def test_enable_soft_delete_previews_then_backs_up_then_alters(client, make_table, db_server):
    t = make_table("id INT PRIMARY KEY, name VARCHAR(10)", "INSERT INTO {t} VALUES (1, 'a'), (2, 'b')")
    _panel_admin(client)
    res = client.post(f"/{SLUG}/api/protection/soft-delete", json={"table": t})
    body = res.get_json()
    assert res.status_code == 409 and body["needs_confirmation"] and "ADD COLUMN `is_deleted`" in body["sql"]
    assert "Power BI" in body["warning"] and "is_deleted" not in _rows(t)[0]          # لسه ما اتغيّرش
    res = client.post(f"/{SLUG}/api/protection/soft-delete", json={"table": t, "confirm": True})
    body = res.get_json()
    assert res.status_code == 200, body
    assert [r["is_deleted"] for r in _rows(t)] == [0, 0]
    backup = body["backup_table"]
    assert len(_rows(backup)) == 2 and backup.startswith("rasid_bak_")
    root = db_server.root(); root.cursor().execute(f"DROP TABLE rasid_test.`{backup}`"); root.close()
    # من هنا الحذف من الشاشة بقى قابل للاسترجاع
    assert client.post("/api/delete-row", json={"table": t, "pk": 1}).get_json()["soft"] is True


def test_audit_needs_privileges_and_explains_why(client, make_table, db_server):
    t = make_table("id INT PRIMARY KEY, name VARCHAR(10)")
    _panel_admin(client)
    problems = client.get(f"/{SLUG}/api/protection").get_json()["audit_problems"]
    res = client.post(f"/{SLUG}/api/protection/audit", json={"table": t, "enabled": True})
    if problems:   # MySQL 8: binlog شغّال والمستخدم مش SUPER (P11)
        assert res.status_code == 400 and "log_bin_trust_function_creators" in res.get_json()["message"]
    else:          # MariaDB: الـ binlog مقفول افتراضياً
        assert res.status_code == 200
        client.post(f"/{SLUG}/api/protection/audit", json={"table": t, "enabled": False})


def test_audit_triggers_record_changes_and_the_right_person(client, make_table, trust_triggers):
    t = make_table("id INT PRIMARY KEY, name VARCHAR(10)", "INSERT INTO {t} VALUES (1, 'a')")
    _panel_admin(client)
    res = client.post(f"/{SLUG}/api/protection/audit", json={"table": t, "enabled": True})
    assert res.status_code == 200, res.get_json()
    try:
        client.post("/api/update-row", json={"table": t, "pk": 1, "values": {"name": "b"}})
        # كتابة تانية على نفس الـ pool من غير ما حد يحدد الفاعل (P9): لازم ماتتنسبش لـ tester
        with db_conn.get_engine().begin() as c:
            c.execute(text(f"UPDATE `{t}` SET name = 'c' WHERE id = 1"))
        with db_conn.get_engine().connect() as c:
            who = [r[0] for r in c.execute(text(
                "SELECT changed_by FROM rasid_audit_log WHERE table_name = :t AND source = 'trigger' ORDER BY id"),
                {"t": t})]
        assert who[0] == "tester" and who[1].startswith("direct:")
    finally:
        client.post(f"/{SLUG}/api/protection/audit", json={"table": t, "enabled": False})


def test_audit_trigger_names_are_short_and_removal_is_exact(make_table, trust_triggers):
    import audit_setup
    long_name = "ج" * 60
    assert all(len(n) <= 64 for n in audit_setup.trigger_names(long_name).values())
    t = make_table("id INT PRIMARY KEY, v INT")
    with db_conn.get_engine().connect() as c:
        c.exec_driver_sql(f"CREATE TRIGGER `audit_company_own` BEFORE INSERT ON `{t}` FOR EACH ROW SET NEW.v = 1")
        audit_setup.install(c, [t])
        audit_setup.remove(c, [t])
        left = [r[0] for r in c.execute(text(
            "SELECT TRIGGER_NAME FROM information_schema.TRIGGERS WHERE EVENT_OBJECT_TABLE = :t"), {"t": t})]
        c.commit()
    assert left == ["audit_company_own"]      # trigger الشركة نفسها ما اتلمسش
