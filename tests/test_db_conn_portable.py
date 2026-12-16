"""
اختبارات حقيقية (مش mocked) لطبقة db_conn.py بعد إضافة دعم MySQL جنب SQL Server.
بتستخدم SQLite في الذاكرة كمحرك بديل زهيد الإعداد — الهدف إثبات إن الكود
بقى "محايد" للمحرك (يستخدم SQLAlchemy Inspector + quoting + MetaData/Table
بدل T-SQL/بريكيتس مكتوبة يدوي) وشغال فعلاً مع أي محرك SQL، مش SQL Server بس.
"""
import pandas as pd
import pytest
from sqlalchemy import create_engine, text

import app as app_module

_db = app_module._db


@pytest.fixture
def sqlite_engine(monkeypatch):
    engine = create_engine("sqlite:///:memory:")
    with engine.begin() as conn:
        conn.execute(text("""
            CREATE TABLE projects (
                id INTEGER PRIMARY KEY,
                name TEXT,
                cost REAL,
                is_deleted INTEGER DEFAULT 0,
                updated_by INTEGER,
                updated_at TEXT
            )
        """))
        # السجل الموحّد (rasid_audit_log) — log_activity بيكتب فيه صف source='app'
        conn.execute(text("""
            CREATE TABLE rasid_audit_log (
                id INTEGER PRIMARY KEY,
                source TEXT, batch_id TEXT, table_name TEXT, operation TEXT,
                pk_value TEXT, changes TEXT, rows_affected INTEGER, status TEXT,
                error_msg TEXT, user_id INTEGER, changed_by TEXT, ip_address TEXT,
                changed_at TEXT
            )
        """))
    monkeypatch.setattr(_db, "get_engine", lambda *a, **kw: engine)
    yield engine


def test_get_all_tables_real_engine(sqlite_engine):
    assert "projects" in _db.get_all_tables()


def test_get_table_columns_real_engine(sqlite_engine):
    cols = _db.get_table_columns("projects")
    assert cols == {"id", "name", "cost", "is_deleted", "updated_by", "updated_at"}


def test_get_primary_key_real_engine(sqlite_engine):
    assert _db.get_primary_key("projects") == "id"


def test_upload_dataframe_to_table_real_engine(sqlite_engine):
    df = pd.DataFrame({"id": [1, 2], "name": ["a", "b"], "cost": [100.0, 200.0]})
    result = _db.upload_dataframe_to_table(df, "projects", username="tester")
    assert result["success"] is True
    assert result["inserted"] == 2
    with sqlite_engine.connect() as conn:
        rows = conn.execute(text("SELECT id, name, cost FROM projects ORDER BY id")).fetchall()
    assert [tuple(r) for r in rows] == [(1, "a", 100.0), (2, "b", 200.0)]


def test_update_dataframe_to_table_real_engine(sqlite_engine):
    with sqlite_engine.begin() as conn:
        conn.execute(text("INSERT INTO projects (id, name, cost) VALUES (1, 'old', 50.0)"))

    df = pd.DataFrame({"id": [1], "name": ["new"], "cost": [999.0]})
    result = _db.update_dataframe_to_table(df, "projects", username="tester")
    assert result["success"] is True
    assert result["updated"] == 1

    with sqlite_engine.connect() as conn:
        row = conn.execute(text("SELECT name, cost FROM projects WHERE id = 1")).fetchone()
    assert row[0] == "new"
    assert row[1] == 999.0


def test_soft_delete_from_dataframe_real_engine(sqlite_engine):
    with sqlite_engine.begin() as conn:
        conn.execute(text("INSERT INTO projects (id, name, cost) VALUES (1, 'a', 10.0)"))

    df = pd.DataFrame({"id": [1]})
    result = _db.soft_delete_from_dataframe(df, "projects", username="tester")
    assert result["success"] is True
    assert result["deleted"] == 1

    with sqlite_engine.connect() as conn:
        row = conn.execute(text("SELECT is_deleted FROM projects WHERE id = 1")).fetchone()
    assert row[0] == 1


def test_invalid_table_still_rejected_with_real_engine(sqlite_engine):
    """رجريشن: التحقق من whitelist اسم الجدول لسه شغال بعد إعادة الكتابة."""
    df = pd.DataFrame({"id": [1]})
    with pytest.raises(_db.InvalidTableError):
        _db.upload_dataframe_to_table(df, "nonexistent_table; DROP TABLE projects; --")


def test_activity_log_written_to_unified_audit(sqlite_engine):
    # log_activity بقى بيكتب في rasid_audit_log كصف source='app' (بعد دمج app_activity_log)
    _db.log_activity(1, "tester", "projects", "Insert", 2, "success", ip="10.0.0.9", batch_id="b-123")
    with sqlite_engine.connect() as conn:
        row = conn.execute(text(
            "SELECT source, operation, rows_affected, status, changed_by, ip_address, batch_id "
            "FROM rasid_audit_log WHERE source='app'"
        )).fetchone()
    assert row == ("app", "INSERT", 2, "success", "tester", "10.0.0.9", "b-123")
