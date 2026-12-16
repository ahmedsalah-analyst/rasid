"""R4 — هوية الشركة: الاسم والألوان واللغة، واللوجو والخلفية (رفع + عرض + رجوع للافتراضي)."""
import io

import pytest
from PIL import Image
from sqlalchemy import text

import db_conn
import settings
from conftest import login_as

A = "/admin/api/branding"


def _png(color=(255, 0, 0)):
    buf = io.BytesIO()
    Image.new("RGB", (8, 8), color).save(buf, "PNG")
    return buf.getvalue()


@pytest.fixture
def admin(app):
    c = login_as(app.test_client(), "brand.admin", "admin", reauth=True)
    yield c
    with db_conn.get_engine().begin() as conn:
        conn.execute(text("DELETE FROM rasid_settings"))
    settings.invalidate()


def _upload(client, kind, data, name="f.bin"):
    return client.post(f"{A}/upload", data={"kind": kind, "file": (io.BytesIO(data), name)},
                       content_type="multipart/form-data")


def test_save_identity_and_it_reaches_brand_js(admin, client):
    res = admin.post(A, json={"brand_name_ar": "شركة النور", "brand_name_en": "Al Nour", "color_primary": "#AA3300",
                              "support_email": "it@alnour.example", "default_lang": "en"})
    assert res.status_code == 200
    js = client.get("/shared/brand.js").get_data(as_text=True)
    assert "شركة النور" in js and "#AA3300" in js and '"lang": "en"' in js


@pytest.mark.parametrize("body", [{"color_primary": "red"}, {"support_email": "not-an-email"},
                                  {"brand_name_ar": ""}, {"default_lang": "fr"}, {"background_kind": "gif"}])
def test_bad_identity_values_are_refused(admin, body):
    assert admin.post(A, json=body).status_code == 400


def test_logo_upload_is_served_and_used(admin, client):
    res = _upload(admin, "logo", _png(), "logo.png").get_json()
    assert res["success"] is True
    got = client.get(res["url"])
    assert got.status_code == 200 and got.mimetype == "image/png" and got.data == _png()
    assert res["url"] in client.get("/shared/brand.js").get_data(as_text=True)


@pytest.mark.parametrize("data,name", [
    (b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>', "logo.png"),
    (b"<html><script>alert(1)</script></html>", "logo.jpg"),
    (b"MZ\x90\x00" + b"\x00" * 40, "logo.webp"),
])
def test_only_real_images_are_accepted_whatever_the_name(admin, data, name):
    res = _upload(admin, "logo", data, name)
    assert res.status_code == 400


def test_video_background_and_still_image(admin, client):
    mp4 = b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 64
    bg = _upload(admin, "background", mp4, "bg.mp4").get_json()
    assert bg["background_kind"] == "video"
    poster = _upload(admin, "poster", _png((0, 0, 255)), "still.png").get_json()
    js = client.get("/shared/brand.js").get_data(as_text=True)
    assert '"bgKind": "video"' in js and bg["url"] in js and poster["url"] in js
    assert client.get(bg["url"]).mimetype == "video/mp4"


def test_logo_size_limit(admin):
    big = _png() + b"\x00" * (2 * 1024 * 1024 + 10)
    assert _upload(admin, "logo", big, "big.png").status_code == 400


def test_reset_goes_back_to_rasid_defaults_and_deletes_the_file(admin, client):
    url = _upload(admin, "logo", _png(), "logo.png").get_json()["url"]
    assert admin.post(f"{A}/reset", json={"what": "logo"}).status_code == 200
    assert client.get(url).status_code == 404
    assert '"logo": null' in client.get("/shared/brand.js").get_data(as_text=True)


@pytest.mark.parametrize("path", ["/branding/../config.json", "/branding/x.png", "/branding/0123456789abcdef01234567.svg",
                                  "/branding/0123456789abcdef01234567.png"])
def test_branding_route_serves_only_its_own_files(client, path):
    assert client.get(path).status_code == 404


def test_branding_needs_admin(app):
    c = login_as(app.test_client(), "brand.editor", "editor")
    assert c.post(A, json={"brand_name_ar": "x"}).status_code == 403
