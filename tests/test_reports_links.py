"""R4 — روابط التقارير: الإضافة، مين يشوف إيه، صفحة التقرير، والـ CSP."""
import pytest
from sqlalchemy import text

import db_conn
import settings
from conftest import login_as

A = "/admin/api/reports"
PBI = "https://app.powerbi.com/view?r=eyJrIjoiMTIzIn0"


@pytest.fixture
def admin(app):
    c = login_as(app.test_client(), "rep.admin", "admin", reauth=True)
    yield c
    with db_conn.get_engine().begin() as conn:
        conn.execute(text("DELETE FROM rasid_settings WHERE k = 'report_links'"))
    settings.invalidate()


def _add(admin, **kw):
    body = {"title": "المبيعات", "url": PBI, "icon": "chart-pie", **kw}
    res = admin.post(A, json=body)
    assert res.status_code == 200, res.get_json()
    return res.get_json()["report"]


def test_report_visibility_by_role_and_user(app, admin):
    sales = _add(admin, roles=["editor"])
    private = _add(admin, title="سري", users=["rep.viewer2"])
    admins_only = _add(admin, title="للأدمن")
    editor = login_as(app.test_client(), "rep.editor", "editor")
    viewer = login_as(app.test_client(), "rep.viewer", "viewer")
    viewer2 = login_as(app.test_client(), "rep.viewer2", "viewer")
    urls = lambda c: [i["url"] for i in c.get("/api/workspace").get_json()["items"]]
    assert f"/report/{sales['id']}" in urls(editor) and f"/report/{private['id']}" not in urls(editor)
    assert urls(viewer) == ["/data/"]
    assert f"/report/{private['id']}" in urls(viewer2)
    assert {f"/report/{r['id']}" for r in (sales, private, admins_only)} <= set(urls(admin))
    # الصفحة والـ API بيحترموا نفس القاعدة
    assert viewer.get(f"/report/{sales['id']}").status_code == 404
    assert viewer.get(f"/api/report/{sales['id']}").status_code == 404
    assert editor.get(f"/api/report/{sales['id']}").get_json()["url"] == PBI


def test_report_page_allows_framing_only_that_site(admin):
    r = _add(admin)
    page = admin.get(f"/report/{r['id']}")
    assert page.status_code == 200
    csp = page.headers["Content-Security-Policy"]
    assert "frame-src 'self' https://app.powerbi.com;" in csp
    assert "frame-src" not in admin.get("/api/me").headers["Content-Security-Policy"]
    assert admin.get("/report-assets/report.js").status_code == 200


def test_report_page_needs_a_valid_session(app, admin):
    r = _add(admin)
    assert app.test_client().get(f"/report/{r['id']}").status_code == 302          # مش داخل → صفحة الدخول
    c = login_as(app.test_client(), "rep.revoked", "admin")
    with db_conn.get_engine().begin() as conn:
        conn.execute(text("UPDATE rasid_sessions SET revoked = 1 WHERE user_id = "
                          "(SELECT user_id FROM rasid_users WHERE username = 'rep.revoked')"))
    assert c.get(f"/report/{r['id']}").status_code == 302


@pytest.mark.parametrize("url", ["http://app.powerbi.com/x", "javascript:alert(1)", "https://user:pw@example.com/",
                                 "ftp://example.com/r", "https://"])
def test_bad_report_links_are_refused(admin, url):
    assert admin.post(A, json={"title": "x", "url": url}).status_code == 400


def test_unknown_icon_is_refused(admin):
    assert admin.post(A, json={"title": "x", "url": PBI, "icon": "evil\" onclick=\"x"}).status_code == 400


def test_edit_and_delete_report(admin):
    r = _add(admin)
    res = admin.post(A, json={"id": r["id"], "title": "المبيعات 2026", "url": PBI, "icon": "table"})
    assert res.get_json()["report"]["title"] == "المبيعات 2026"
    assert len(admin.get(A).get_json()["reports"]) == 1
    assert admin.post(f"{A}/delete", json={"id": r["id"]}).status_code == 200
    assert admin.get(A).get_json()["reports"] == []


def test_home_lists_my_tables_and_my_operations(app):
    c = login_as(app.test_client(), "home.editor", "editor", "products")
    d = c.get("/api/home").get_json()
    assert d["success"] is True and d["tables"] == ["products"] and isinstance(d["recent"], list)
