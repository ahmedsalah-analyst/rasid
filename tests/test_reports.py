"""
اختبارات التقارير (reports.py) — كانت غير مغطّاة، وفيها إصلاح باج soft-delete.
بتشتغل على القاعدة المتصلة (project_costing_try المليانة). READ-ONLY — مبتعدّلش داتا.
"""
import pandas as pd
import pytest
from sqlalchemy import text

import core
import reports


# ── _read_active: بيضيف WHERE is_deleted=0 بس لو العمود موجود ──────────────
def test_read_active_filters_when_column_exists(monkeypatch):
    monkeypatch.setattr(core._db, "get_table_columns", lambda t: ["x", "is_deleted"])
    captured = {}
    monkeypatch.setattr(reports.pd, "read_sql",
                        lambda sql, engine: captured.setdefault("sql", str(sql)) or pd.DataFrame())
    reports._read_active(object(), "شجرة الحسابات")
    assert "is_deleted = 0" in captured["sql"]


def test_read_active_no_filter_when_column_absent(monkeypatch):
    monkeypatch.setattr(core._db, "get_table_columns", lambda t: ["y", "z"])
    captured = {}
    monkeypatch.setattr(reports.pd, "read_sql",
                        lambda sql, engine: captured.setdefault("sql", str(sql)) or pd.DataFrame())
    reports._read_active(object(), "dimdate")
    assert "is_deleted" not in captured["sql"]


def test_read_active_survives_columns_error(monkeypatch):
    """لو get_table_columns رمى استثناء، مايكسرش — يقرا من غير فلتر."""
    monkeypatch.setattr(core._db, "get_table_columns", lambda t: (_ for _ in ()).throw(RuntimeError("x")))
    captured = {}
    monkeypatch.setattr(reports.pd, "read_sql",
                        lambda sql, engine: captured.setdefault("sql", str(sql)) or pd.DataFrame())
    reports._read_active(object(), "أي_جدول")
    assert "is_deleted" not in captured["sql"]


# ── ريجريشن للباج: التقارير بتستبعد الصفوف المحذوفة (soft-delete) ──────────
def test_reports_payload_excludes_soft_deleted(app):
    with app.app_context():
        engine = core._db.get_engine()
        if engine is None:
            pytest.skip("مفيش اتصال بقاعدة البيانات")
        with engine.connect() as c:
            active = c.execute(text("SELECT COUNT(*) FROM `شجرة الحسابات` WHERE is_deleted = 0")).scalar()
            total  = c.execute(text("SELECT COUNT(*) FROM `شجرة الحسابات`")).scalar()
        payload = reports._fetch_reports_payload()
        # بادي «data» لازم يساوي عدد الصفوف النشطة (مش الكلي)
        assert len(payload["data"]) == active
        # لو فيه صفوف محذوفة أصلاً، لازم total > active (تأكيد إن الفلتر بيفرق فعلاً)
        if total > active:
            assert len(payload["data"]) < total


def test_reports_payload_has_all_sections(app):
    with app.app_context():
        if core._db.get_engine() is None:
            pytest.skip("مفيش اتصال بقاعدة البيانات")
        payload = reports._fetch_reports_payload()
        for key in ("data", "التحليل النهائي", "المشاريع", "DimDate"):
            assert key in payload
            assert isinstance(payload[key], list)


# ── الإندبوينت: بيرجّع نجاح + payload (المستخدم مسجّل دخول) ────────────────
def test_dashboard_endpoint_returns_payload(auth_client, app):
    with app.app_context():
        if core._db.get_engine() is None:
            pytest.skip("مفيش اتصال بقاعدة البيانات")
        # حضّر الكاش (مسار on-demand بيحسب لو مفيش نسخة)
        reports._refresh_reports_cache("test")
    res = auth_client.get("/api/reports/dashboard-data")
    assert res.status_code == 200
    body = res.get_json()
    assert body["success"] is True
    assert "payload" in body and "data" in body["payload"]
