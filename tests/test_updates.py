"""R4 — تنبيه الإصدار الجديد (من غير إنترنت: الرد متقلّد)."""
import io
import json

import pytest

import updates
from conftest import login_as


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


@pytest.fixture(autouse=True)
def _fresh_cache():
    updates._cache.update(at=0.0, result=None)
    yield
    updates._cache.update(at=0.0, result=None)


def _fake(monkeypatch, tag):
    monkeypatch.setattr(updates.urllib.request, "urlopen",
                        lambda req, timeout: _Resp(json.dumps({"tag_name": tag, "html_url": "https://github.com/x/r"}).encode()))


def test_newer_release_is_reported(app, monkeypatch):
    _fake(monkeypatch, "v1.2.0")
    d = login_as(app.test_client(), "upd.admin", "admin", reauth=True).get("/admin/api/update-check").get_json()
    assert d["newer"] is True and d["latest"] == "v1.2.0"


def test_same_or_older_is_not_newer(monkeypatch):
    _fake(monkeypatch, "v0.9.0")
    assert updates.check("0.9.0")["newer"] is False


def test_no_internet_is_harmless():
    # حارس الشبكة في الاختبارات بيرفض الاتصال — زي سيرفر شركة مالوش إنترنت
    d = updates.check("0.9.0", force=True)
    assert d["checked"] is False and d["newer"] is False


def test_version_parsing():
    assert updates.parse_version("v1.10.2") == (1, 10, 2) and updates.parse_version("latest") is None


def test_a_failed_check_is_retried_soon(monkeypatch):
    """الفشل مايتحفظش 12 ساعة: لو الإصدار اتنشر بعد أول فحص فاشل، التنبيه يظهر بعد 10 دقايق بالكتير."""
    clock = {"t": 1000.0}
    monkeypatch.setattr(updates.time, "monotonic", lambda: clock["t"])

    def offline(req, timeout):
        raise OSError("timed out")
    monkeypatch.setattr(updates.urllib.request, "urlopen", offline)
    assert updates.check("0.9.1")["checked"] is False
    _fake(monkeypatch, "v1.0.0")
    clock["t"] += 5 * 60
    assert updates.check("0.9.1")["checked"] is False          # لسه جوّه الـ 10 دقايق
    clock["t"] += 6 * 60
    d = updates.check("0.9.1")
    assert d["newer"] is True and d["latest"] == "v1.0.0"
    clock["t"] += 3600
    monkeypatch.setattr(updates.urllib.request, "urlopen", offline)
    assert updates.check("0.9.1")["newer"] is True               # النجاح بيتحفظ 12 ساعة
