"""
اختبارات تكامل على القاعدة التجريبية (tests/fixtures/demo_schema.sql): products بتشاور
على units و categories بـ Foreign Keys، و calendar جدول عادي.
"""
import pytest

import core
import lookups
import settings


@pytest.fixture
def hidden_calendar():
    settings.set("hidden_tables", ["calendar"])
    lookups.invalidate()
    yield
    settings.set("hidden_tables", [])
    lookups.invalidate()


def test_tables_endpoint_returns_real_tables(auth_client):
    res = auth_client.get("/api/tables")
    assert res.status_code == 200
    tables = res.get_json()["tables"]
    assert "products" in tables and "calendar" in tables


def test_tables_endpoint_never_lists_rasid_tables(auth_client):
    tables = auth_client.get("/api/tables").get_json()["tables"]
    assert not [t for t in tables if t.startswith("rasid_")]


def test_table_schema_real_table(auth_client):
    body = auth_client.get("/api/table-schema?table=products").get_json()
    assert body["success"] is True
    fields = {f["name"]: f for f in body["fields"]}
    # unit_id بقى قايمة اختيار من جدول units (من الـ Foreign Key) — بالاسم مش الرقم
    assert {o["label"] for o in fields["unit_id"]["lookup"]["options"]} == {"قطعة", "كجم"}


def test_table_rows_skip_soft_deleted(auth_client):
    body = auth_client.get("/api/table-rows?table=products&page=1").get_json()
    assert body["total"] == 2
    assert all(r["name"] != "منتج محذوف" for r in body["rows"])


def test_viewer_cannot_write(viewer_client):
    res = viewer_client.post("/api/update-row", json={"table": "products", "pk": 1, "values": {"name": "x"}})
    assert res.status_code == 403


def test_picker_hides_reference_and_hidden_tables(auth_client, hidden_calendar):
    tables = auth_client.get("/api/tables").get_json()["tables"]
    assert "units" not in tables and "categories" not in tables   # قوائم مرجعية → شاشتها الخاصة
    assert "calendar" not in tables                                 # مخفي من الإعدادات
    assert "products" in tables


def test_reference_tables_detected_from_foreign_keys(auth_client):
    body = auth_client.get("/api/reference/tables").get_json()
    assert body["success"] is True
    assert {t["name"] for t in body["tables"]} == {"units", "categories"}


def test_reference_rows_show_id_and_label(auth_client):
    body = auth_client.get("/api/reference/rows?table=units").get_json()
    assert body["id_col"] == "id" and body["label_col"] == "name"
    assert len(body["rows"]) == 2


def test_reference_value_in_use_cannot_be_deleted(auth_client):
    res = auth_client.post("/api/reference/delete", json={"table": "units", "id": 1})
    body = res.get_json()
    # products 1 بيستخدمها؛ products 3 محذوف (is_deleted=1) فمش بيتحسب
    assert body["success"] is False and body["blocked"] is True and body["count"] == 1


def test_reference_tables_viewer_denied(viewer_client):
    assert viewer_client.get("/api/reference/tables").status_code == 403


def test_reference_rejects_non_reference_table(auth_client):
    assert auth_client.get("/api/reference/rows?table=products").status_code == 400


def test_workspace_is_generic(auth_client):
    urls = [i["url"] for i in auth_client.get("/api/workspace").get_json()["items"]]
    assert urls == ["/data/", "/admin/"]


def test_system_table_check():
    assert core.is_system_table("rasid_users") and core.is_system_table("app_users")
    assert not core.is_system_table("products")
