import io

import pandas as pd

import app as app_module
import core


def _make_excel_bytes(rows, sheet_name="Sheet1"):
    df = pd.DataFrame(rows)
    buf = io.BytesIO()
    df.to_excel(buf, index=False, sheet_name=sheet_name)
    buf.seek(0)
    return buf


# ── db-status (عام - من غير تسجيل دخول) ─────────────────────────
def test_db_status_true_when_connection_ok(client, mocker):
    mocker.patch.object(app_module._db, "test_connection", return_value=None)
    res = client.get("/api/db-status")
    assert res.status_code == 200
    assert res.get_json()["connected"] is True


def test_db_status_false_when_connection_fails(client, mocker):
    # لازم يعتمد على test_connection() الحقيقية مش على get_all_tables()
    # اللي بتبلع الأخطاء وترجع [] حتى لو الاتصال فاشل تماماً
    mocker.patch.object(app_module._db, "test_connection", side_effect=Exception("Login failed"))
    mocker.patch.object(app_module._db, "get_all_tables", return_value=[])
    import auth
    auth._db_status_cache["at"] = 0.0          # النتيجة متكاشة 30 ثانية — نبدأ من غير كاش
    res = client.get("/api/db-status")
    auth._db_status_cache["at"] = 0.0
    assert res.status_code == 200
    assert res.get_json()["connected"] is False


def test_db_status_works_without_login(client, mocker):
    mocker.patch.object(app_module._db, "test_connection", return_value=None)
    res = client.get("/api/db-status")
    assert res.status_code == 200


# ── upload-excel ──────────────────────────────────────────────
def test_upload_excel_requires_file(auth_client):
    res = auth_client.post("/api/upload-excel", data={}, content_type="multipart/form-data")
    assert res.status_code == 400


def test_upload_excel_rejects_bad_extension(auth_client):
    data = {"file": (io.BytesIO(b"not excel"), "data.txt")}
    res = auth_client.post("/api/upload-excel", data=data, content_type="multipart/form-data")
    assert res.status_code == 400


def test_upload_excel_success_caches_file(auth_client):
    excel = _make_excel_bytes({"id": [1, 2], "name": ["a", "b"]})
    data = {"file": (excel, "data.xlsx")}
    res = auth_client.post("/api/upload-excel", data=data, content_type="multipart/form-data")
    assert res.status_code == 200
    body = res.get_json()
    assert body["success"] is True
    assert "Sheet1" in body["sheets"]
    assert "testuser" in app_module._excel_cache


# ── tables ────────────────────────────────────────────────────
def test_tables_returns_mocked_list(auth_client, mocker):
    mocker.patch.object(app_module._db, "test_connection", return_value=None)
    mocker.patch.object(app_module._db, "get_all_tables", return_value=["Projects", "Costs"])
    res = auth_client.get("/api/tables")
    assert res.status_code == 200
    assert res.get_json()["tables"] == ["Projects", "Costs"]


def test_tables_handles_db_error_gracefully(auth_client, mocker):
    mocker.patch.object(app_module._db, "test_connection", return_value=None)
    mocker.patch.object(app_module._db, "get_all_tables", side_effect=Exception("conn failed"))
    res = auth_client.get("/api/tables")
    assert res.status_code == 200
    body = res.get_json()
    assert body["success"] is False
    assert body["tables"] == []


def test_tables_handles_real_connection_failure(auth_client, mocker):
    # get_all_tables() بيبلع الأخطاء ويرجع [] حتى لو الاتصال فاشل تماماً —
    # فالفحص الحقيقي لازم يعتمد على test_connection() قبلها
    mocker.patch.object(app_module._db, "test_connection", side_effect=Exception("Login failed"))
    mocker.patch.object(app_module._db, "get_all_tables", return_value=[])
    res = auth_client.get("/api/tables")
    assert res.status_code == 200
    body = res.get_json()
    assert body["success"] is False
    assert "Login failed" not in body["message"]          # تفاصيل الخطأ الداخلي مش بتوصل للمتصفح
    assert body["message"] == "تعذّر الاتصال بقاعدة البيانات"


# ── table/sheet validation shared by insert/update/delete/preview/db-check ──
def test_insert_requires_table_and_sheet(auth_client):
    res = auth_client.post("/api/insert", json={})
    assert res.status_code == 400


def test_insert_without_uploaded_excel(auth_client, mocker):
    mocker.patch.object(core, "_table_permitted", return_value=True)
    res = auth_client.post("/api/insert", json={"table": "Projects", "sheet": "Sheet1"})
    assert res.status_code == 400
    assert "No Excel file uploaded" in res.get_json()["message"]


# ── SQL injection regression: InvalidTableError من db_conn لازم يوقف الطلب ──
def test_insert_rejects_invalid_table_name(auth_client, mocker):
    mocker.patch.object(core, "_table_permitted", return_value=True)
    mocker.patch.object(core, "_load_sheet", return_value=(pd.DataFrame({"a": [1]}), None))
    mocker.patch.object(
        app_module._db, "upload_dataframe_to_table",
        side_effect=app_module._db.InvalidTableError("Invalid table."),
    )
    res = auth_client.post("/api/insert", json={
        "table": "Projects]; DROP TABLE rasid_users; --",
        "sheet": "Sheet1",
    })
    assert res.status_code == 400
    assert res.get_json()["message"] == "Invalid table."


def test_update_rejects_invalid_table_name(auth_client, mocker):
    mocker.patch.object(core, "_table_permitted", return_value=True)
    mocker.patch.object(core, "_load_sheet", return_value=(pd.DataFrame({"a": [1]}), None))
    mocker.patch.object(
        app_module._db, "update_dataframe_to_table",
        side_effect=app_module._db.InvalidTableError("Invalid table."),
    )
    res = auth_client.post("/api/update", json={"table": "x", "sheet": "Sheet1"})
    assert res.status_code == 400
    assert res.get_json()["message"] == "Invalid table."


def test_delete_rejects_invalid_table_name(auth_client, mocker):
    mocker.patch.object(core, "_table_permitted", return_value=True)
    mocker.patch.object(core, "_table_supports_delete", return_value=True)
    mocker.patch.object(core, "_load_sheet", return_value=(pd.DataFrame({"a": [1]}), None))
    mocker.patch.object(
        app_module._db, "soft_delete_from_dataframe",
        side_effect=app_module._db.InvalidTableError("Invalid table."),
    )
    res = auth_client.post("/api/delete", json={"table": "x", "sheet": "Sheet1"})
    assert res.status_code == 400
    assert res.get_json()["message"] == "Invalid table."


def test_preview_rejects_invalid_table_name(auth_client, mocker):
    mocker.patch.object(core, "_table_permitted", return_value=True)
    mocker.patch.object(core, "_load_sheet", return_value=(pd.DataFrame({"a": [1]}), None))
    mocker.patch.object(
        app_module._db, "preview_insert",
        side_effect=app_module._db.InvalidTableError("Invalid table."),
    )
    res = auth_client.post("/api/preview", json={"table": "x", "sheet": "Sheet1"})
    assert res.status_code == 400


# ── happy paths ──────────────────────────────────────────────
def test_insert_success(auth_client, mocker):
    mocker.patch.object(core, "_table_permitted", return_value=True)
    mocker.patch.object(core, "_load_sheet", return_value=(pd.DataFrame({"a": [1]}), None))
    mocker.patch.object(app_module._db, "upload_dataframe_to_table", return_value={
        "success": True, "message": "ok", "total": 1, "inserted": 1, "skipped": 0, "failed": 0,
    })
    res = auth_client.post("/api/insert", json={"table": "Projects", "sheet": "Sheet1"})
    assert res.status_code == 200
    assert res.get_json()["success"] is True


def test_update_success(auth_client, mocker):
    mocker.patch.object(core, "_table_permitted", return_value=True)
    mocker.patch.object(core, "_load_sheet", return_value=(pd.DataFrame({"a": [1]}), None))
    mocker.patch.object(app_module._db, "update_dataframe_to_table", return_value={
        "success": True, "message": "ok", "total": 1, "updated": 1, "skipped": 0, "failed": 0,
    })
    res = auth_client.post("/api/update", json={"table": "Projects", "sheet": "Sheet1"})
    assert res.status_code == 200
    assert res.get_json()["success"] is True


def test_delete_success(auth_client, mocker):
    mocker.patch.object(core, "_table_permitted", return_value=True)
    mocker.patch.object(core, "_table_supports_delete", return_value=True)
    mocker.patch.object(core, "_load_sheet", return_value=(pd.DataFrame({"a": [1]}), None))
    mocker.patch.object(app_module._db, "soft_delete_from_dataframe", return_value={
        "success": True, "message": "ok", "total": 1, "deleted": 1, "not_found": 0, "failed": 0,
    })
    res = auth_client.post("/api/delete", json={"table": "Projects", "sheet": "Sheet1"})
    assert res.status_code == 200
    assert res.get_json()["success"] is True


# ── إنفاذ الصلاحيات الجديد: viewer/editor/admin + قايمة الجداول المسموحة ──
def test_viewer_cannot_insert(viewer_client, mocker):
    mocker.patch.object(core, "_load_sheet", return_value=(pd.DataFrame({"a": [1]}), None))
    res = viewer_client.post("/api/insert", json={"table": "products", "sheet": "Sheet1"})
    assert res.status_code == 403


def test_editor_can_insert_allowed_table(editor_client, mocker):
    # لازم نموك get_all_tables عشان _table_permitted متعتمدش على اتصال داتابيز حقيقي
    mocker.patch.object(app_module._db, "get_all_tables", return_value=["products", "المنتجات", "calendar"])
    mocker.patch.object(core, "_load_sheet", return_value=(pd.DataFrame({"a": [1]}), None))
    mocker.patch.object(app_module._db, "upload_dataframe_to_table", return_value={
        "success": True, "message": "ok", "total": 1, "inserted": 1, "skipped": 0, "failed": 0,
    })
    res = editor_client.post("/api/insert", json={"table": "products", "sheet": "Sheet1"})
    assert res.status_code == 200


def test_editor_cannot_delete(editor_client, mocker):
    mocker.patch.object(core, "_load_sheet", return_value=(pd.DataFrame({"a": [1]}), None))
    res = editor_client.post("/api/delete", json={"table": "products", "sheet": "Sheet1"})
    assert res.status_code == 403


def test_editor_cannot_touch_table_outside_whitelist(editor_client, mocker):
    mocker.patch.object(core, "_load_sheet", return_value=(pd.DataFrame({"a": [1]}), None))
    res = editor_client.post("/api/insert", json={"table": "calendar", "sheet": "Sheet1"})
    assert res.status_code == 403


def test_system_tables_never_permitted_even_for_admin(auth_client, mocker):
    mocker.patch.object(core, "_load_sheet", return_value=(pd.DataFrame({"a": [1]}), None))
    res = auth_client.post("/api/insert", json={"table": "rasid_users", "sheet": "Sheet1"})
    assert res.status_code == 403


def test_tables_list_excludes_system_tables(auth_client, mocker):
    mocker.patch.object(app_module._db, "test_connection", return_value=None)
    mocker.patch.object(app_module._db, "get_all_tables", return_value=["rasid_users", "rasid_audit_log", "app_users", "products"])
    res = auth_client.get("/api/tables")
    assert res.status_code == 200
    assert res.get_json()["tables"] == ["products"]


def test_viewer_tables_list_filtered_to_allowed(viewer_client, mocker):
    mocker.patch.object(app_module._db, "test_connection", return_value=None)
    mocker.patch.object(app_module._db, "get_all_tables", return_value=["products", "المنتجات", "calendar"])
    res = viewer_client.get("/api/tables")
    assert res.status_code == 200
    assert sorted(res.get_json()["tables"]) == ["products", "المنتجات"]
