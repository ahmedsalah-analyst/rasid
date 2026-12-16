"""
updates.py — «فيه إصدار جديد؟» للوحة الأدمن.

بيسأل صفحة إصدارات راصد على GitHub (إعداد update_check_url) مرة كل 12 ساعة بالكتير، ويقارن
رقم آخر إصدار برقم النسخة الشغّالة. الطلب مفيهوش أي بيانات عن الشركة. لو الإنترنت مقفول أو
الصفحة مش متاحة، النتيجة بتبقى «مقدرناش نتأكد» ومفيش حاجة بتقف.
"""
from __future__ import annotations

import json
import re
import threading
import time
import urllib.request

import settings

_TTL = 12 * 3600
_cache = {"at": 0.0, "result": None}
_lock = threading.Lock()


def parse_version(v: str):
    m = re.match(r"^v?(\d+)\.(\d+)\.(\d+)", str(v or "").strip())
    return tuple(int(x) for x in m.groups()) if m else None


def check(current: str, force: bool = False) -> dict:
    """{"checked": bool, "current", "latest", "newer": bool, "url"}"""
    with _lock:
        if not force and _cache["result"] and time.monotonic() - _cache["at"] < _TTL:
            return _cache["result"]
    result = {"checked": False, "current": current, "latest": None, "newer": False, "url": None}
    url = settings.get("update_check_url")
    if url:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Rasid-update-check",
                                                       "Accept": "application/vnd.github+json"})
            with urllib.request.urlopen(req, timeout=5) as r:
                data = json.loads(r.read().decode("utf-8"))
            latest = data.get("tag_name") or data.get("name")
            cur_v, new_v = parse_version(current), parse_version(latest)
            result.update(checked=bool(new_v), latest=latest, url=data.get("html_url"),
                          newer=bool(cur_v and new_v and new_v > cur_v))
        except Exception:
            pass
    with _lock:
        _cache.update(at=time.monotonic(), result=result)
    return result
