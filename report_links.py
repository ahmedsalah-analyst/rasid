"""
report_links.py — روابط التقارير (Power BI أو أي تقرير على الويب) اللي الأدمن بيضيفها.

كل تقرير: {id, title, title_en, url, icon, roles: [...], users: [...]} في إعداد report_links.
مين يشوفه: الأدمن دايماً، وأي حد دوره في roles، وأي حد اسمه في users.

الرابط لازم يكون https (المتصفح كده كده بيرفض فتح صفحة http جوّه صفحة https).
ملحوظة للأدمن: رابط «النشر على الويب» (Publish to web) مكشوف — اللي يشوف التقرير يقدر
ينسخ الرابط ويبعته لأي حد، وراصد مايقدرش يمنع ده.
"""
from __future__ import annotations

import secrets
from urllib.parse import urlsplit

import settings

ICONS = {
    "chart-column": "fa-solid fa-chart-column", "chart-pie": "fa-solid fa-chart-pie",
    "chart-line": "fa-solid fa-chart-line", "table": "fa-solid fa-table",
    "gauge": "fa-solid fa-gauge-high", "file": "fa-solid fa-file-lines",
}
ROLES = ("editor", "viewer")
MAX_LINKS = 50


def _links() -> list:
    try:
        raw = settings.get("report_links") or []
    except Exception:
        return []
    return [r for r in raw if isinstance(r, dict) and r.get("id") and r.get("url")]


def all_links() -> list:
    return _links()


def get(link_id: str):
    return next((r for r in _links() if r["id"] == link_id), None)


def visible_to(link: dict, username: str, role: str) -> bool:
    if role == "admin":
        return True
    return role in (link.get("roles") or []) or username in (link.get("users") or [])


def links_for(username: str, role: str) -> list:
    return [r for r in _links() if visible_to(r, username, role)]


def origin(url: str) -> str:
    p = urlsplit(url)
    return f"{p.scheme}://{p.netloc}"


def validate(data: dict, existing_id=None):
    """(رابط نضيف، رسالة خطأ أو None)."""
    title = str(data.get("title") or "").strip()
    title_en = str(data.get("title_en") or "").strip()
    url = str(data.get("url") or "").strip()
    if not title or len(title) > 80 or len(title_en) > 80:
        return None, "اسم التقرير مطلوب (80 حرف بالكتير)"
    p = urlsplit(url)
    if p.scheme != "https" or not p.hostname or len(url) > 2000:
        return None, "الرابط لازم يبدأ بـ https:// (رابط التقرير من Power BI أو أي موقع تقارير)"
    if p.username or p.password:
        return None, "الرابط مينفعش يكون فيه اسم مستخدم أو كلمة مرور"
    icon = data.get("icon") or "chart-column"
    if icon not in ICONS:
        return None, "أيقونة غير معروفة"
    roles = [r for r in (data.get("roles") or []) if r in ROLES]
    users = sorted({str(u).strip() for u in (data.get("users") or []) if str(u).strip()})[:500]
    return {"id": existing_id or secrets.token_hex(6), "title": title, "title_en": title_en or title,
            "url": url, "icon": icon, "roles": roles, "users": users}, None


def save(link: dict, conn=None) -> None:
    links = [r for r in _links() if r["id"] != link["id"]]
    if len(links) >= MAX_LINKS:
        raise ValueError(f"الحد الأقصى {MAX_LINKS} تقرير")
    old = get(link["id"])
    if old:   # نحافظ على ترتيبه
        links = [link if r["id"] == link["id"] else r for r in _links()]
    else:
        links.append(link)
    settings.set("report_links", links, conn=conn)


def delete(link_id: str, conn=None) -> bool:
    links = _links()
    keep = [r for r in links if r["id"] != link_id]
    if len(keep) == len(links):
        return False
    settings.set("report_links", keep, conn=conn)
    return True


def workspace_item(link: dict) -> dict:
    return {"label": link.get("title_en") or link["title"], "label_ar": link["title"],
            "icon": ICONS.get(link.get("icon"), ICONS["chart-column"]),
            "url": f"/report/{link['id']}", "ready": True, "kind": "report"}
