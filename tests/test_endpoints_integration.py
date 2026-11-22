"""
اختبارات تكامل (قراءة فقط) على القاعدة المتصلة — بتتأكد إن الـpackage المقسّم
(upload/rows/review/tableedit/export) شغّال على داتا حقيقية. READ-ONLY — مبيعدّلش أي صف.
"""
import pytest

import core


def _skip_if_no_db(app):
    with app.app_context():
        if core._db.get_engine() is None:
            pytest.skip("مفيش اتصال بقاعدة البيانات")


# ── upload module: قائمة الجداول ──────────────────────────────────────────
def test_tables_endpoint_returns_real_tables(auth_client, app):
    _skip_if_no_db(app)
    res = auth_client.get("/api/tables")
    assert res.status_code == 200
    tables = res.get_json().get("tables", res.get_json())
    assert isinstance(tables, list) and len(tables) > 0


# ── rows module: schema لجدول حقيقي ──────────────────────────────────────
def test_table_schema_real_table(auth_client, app):
    _skip_if_no_db(app)
    res = auth_client.get("/api/table-schema?table=شجرة الحسابات")
    assert res.status_code == 200
    body = res.get_json()
    assert body.get("success") is not False   # مش رجّع خطأ


# ── tableedit module: rows بترجّع صفوف حقيقية ─────────────────────────────
def test_table_rows_real_data(auth_client, app):
    _skip_if_no_db(app)
    res = auth_client.get("/api/table-rows?table=شجرة الحسابات&page=1")
    assert res.status_code == 200
    body = res.get_json()
    # لازم يكون فيه إجمالي/صفوف (مزروعة في القاعدة المؤقتة)
    assert body.get("total", 0) > 0 or body.get("rows")


# ── الصلاحيات: viewer ممنوع من الكتابة عبر الموديول المقسّم ───────────────
def test_viewer_cannot_write_after_split(viewer_client, app):
    _skip_if_no_db(app)
    res = viewer_client.post("/api/update-row", json={"table": "dimdate", "pk": 1, "values": {"x": 1}})
    assert res.status_code == 403   # الصلاحية لسه محكومة بعد التفكيك


# ── القوائم المرجعية: الإخفاء من الـpicker + شاشة الإدارة ──────────────────
def test_picker_hides_reference_and_hidden_tables(auth_client, app):
    _skip_if_no_db(app)
    tables = auth_client.get("/api/tables").get_json().get("tables", [])
    # الجداول المرجعية + المخفية مش بتظهر في قايمة اختيار الجداول
    for t in core.REFERENCE_TABLES | core.HIDDEN_TABLES:
        assert t not in tables, f"{t} لسه ظاهر في الـpicker"


def test_reference_tables_admin_ok(auth_client, app):
    _skip_if_no_db(app)
    ok = auth_client.get("/api/reference/tables")
    assert ok.status_code == 200 and ok.get_json().get("success") is True


def test_reference_tables_viewer_denied(viewer_client, app):
    _skip_if_no_db(app)
    denied = viewer_client.get("/api/reference/tables")
    assert denied.status_code == 403   # الشاشة للأدمن/المحرّر بس


def test_reference_rejects_non_reference_table(auth_client, app):
    _skip_if_no_db(app)
    res = auth_client.get("/api/reference/rows?table=المشاريع")
    assert res.status_code == 400   # جدول رئيسي مش مرجعي
