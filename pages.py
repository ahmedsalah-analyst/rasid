"""
pages.py (النسخة الجينيريك) — تقديم الصفحات والأصول + خانة التقرير الموحّدة.

مفيش تقارير مخصّصة. كل «تقرير» = خانة (slot) في app_config.json:
    "reports": { "<slug>": { "mode": "powerbi" | "html" | "empty", "title": ..., ... } }
  - powerbi : Power BI embed (توكن من السيرفر) — شِل عام frontend/report/index.html
  - html    : صفحة HTML مخصّصة يحطها العميل في frontend/report/<slug>/index.html
  - empty   : خانة فاضية «قريباً»
"""
import os

from flask import Blueprint, jsonify, session, send_from_directory

import core
from core import (
    BASE_DIR, COST_ENTRY_DIR, limiter, is_logged_in, render_versioned_page,
    SHARED_DIR, IMG_DIR, VENDOR_DIR, HOME_DIR, ADMIN_DIR, REPORTS_DIR,
)

bp_pages = Blueprint("pages", __name__)

_STATIC_EXTENSIONS = {
    ".css", ".js", ".png", ".jpg", ".jpeg", ".gif", ".svg",
    ".ico", ".mp4", ".webm", ".woff", ".woff2", ".ttf", ".eot",
}

_PUBLIC_ASSET_DIRS = {"shared": SHARED_DIR, "img": IMG_DIR, "vendor": VENDOR_DIR,
                      "home": HOME_DIR, "admin": ADMIN_DIR}


@bp_pages.route("/")
@limiter.exempt
def root():
    return render_versioned_page(BASE_DIR, "index.html")


# ── PWA ──
@bp_pages.route("/manifest.webmanifest")
@limiter.exempt
def pwa_manifest():
    return send_from_directory(BASE_DIR, "manifest.webmanifest",
                               mimetype="application/manifest+json")


@bp_pages.route("/service-worker.js")
@limiter.exempt
def pwa_service_worker():
    resp = send_from_directory(BASE_DIR, "service-worker.js",
                               mimetype="application/javascript")
    resp.headers["Service-Worker-Allowed"] = "/"
    resp.headers["Cache-Control"] = "no-cache"
    return resp


# ── إدارة البيانات (جينيريك) ──
@bp_pages.route("/cost-entry/")
@limiter.exempt
def cost_entry_page():
    if not is_logged_in():
        return jsonify({"message": "غير مصرّح"}), 401
    return render_versioned_page(COST_ENTRY_DIR, "code.html")


@bp_pages.route("/cost-entry/<path:filename>")
@limiter.exempt
def cost_entry_assets(filename):
    if not is_logged_in():
        return jsonify({"message": "غير مصرّح"}), 401
    return send_from_directory(COST_ENTRY_DIR, filename)


# ── خانة التقرير الموحّدة ──
def _slot(slug):
    return (core.REPORT_SLOTS or {}).get(slug)


@bp_pages.route("/report/<slug>/")
@limiter.exempt
def report_page(slug):
    if not is_logged_in():
        return jsonify({"message": "غير مصرّح"}), 401
    slot = _slot(slug)
    if not slot:
        return jsonify({"message": "التقرير غير معرّف في app_config.json"}), 404
    mode = (slot.get("mode") or "empty").lower()
    if mode == "html":
        # صفحة HTML مخصّصة يحطها العميل في frontend/report/<slug>/index.html
        custom = os.path.join(REPORTS_DIR, slug)
        if os.path.isfile(os.path.join(custom, "index.html")):
            return render_versioned_page(custom, "index.html")
        return jsonify({"message": f"مفيش frontend/report/{slug}/index.html"}), 404
    # powerbi / empty → الشِل العام (بيقرأ الإعداد من الـ API)
    return render_versioned_page(REPORTS_DIR, "index.html")


@bp_pages.route("/report/<slug>/<path:filename>")
@limiter.exempt
def report_assets(slug, filename):
    if not is_logged_in():
        return jsonify({"message": "غير مصرّح"}), 401
    ext = os.path.splitext(filename)[1].lower()
    if ext not in _STATIC_EXTENSIONS:
        return jsonify({"message": "Not found"}), 404
    base = os.path.join(REPORTS_DIR, slug)
    if os.path.isfile(os.path.join(base, filename)):
        return send_from_directory(base, filename)
    return send_from_directory(REPORTS_DIR, filename)   # أصول الشِل العام


@bp_pages.route("/api/report-config/<slug>")
@limiter.exempt
def report_config(slug):
    """إعداد الخانة للـfront (من غير أسرار Power BI)."""
    if not is_logged_in():
        return jsonify({"success": False, "message": "غير مصرّح"}), 401
    slot = _slot(slug)
    if not slot:
        return jsonify({"success": False, "message": "غير معرّف"}), 404
    return jsonify({
        "success": True, "slug": slug,
        "mode":  (slot.get("mode") or "empty").lower(),
        "title": slot.get("title") or slug,
        "title_ar": slot.get("title_ar") or slot.get("title") or slug,
        "embed_url": slot.get("embed_url") or "",
        "report_id": slot.get("report_id") or "",
    }), 200


@bp_pages.route("/api/report-embed/<slug>", methods=["POST"])
@limiter.limit("30 per minute")
def report_embed_token(slug):
    """توليد Power BI embed token من السيرفر (كود أعمى — محتاج أسرار Azure حقيقية)."""
    if not is_logged_in():
        return jsonify({"success": False, "message": "غير مصرّح"}), 401
    slot = _slot(slug)
    if not slot or (slot.get("mode") or "").lower() != "powerbi":
        return jsonify({"success": False, "message": "الخانة مش Power BI"}), 400
    try:
        import powerbi
        data = powerbi.get_embed_token(slot, core.POWERBI_CFG)
        return jsonify({"success": True, **data}), 200
    except Exception as e:
        core.logger.warning("powerbi embed failed: %s", e)
        return jsonify({"success": False, "message": f"فشل توليد التوكن: {e}"}), 502


# ── الأصول العامة (روابط ثابتة) ──
@bp_pages.route("/<any(shared, img, vendor, home, admin):top>/<path:filename>")
@limiter.exempt
def frontend_static(top, filename):
    ext = os.path.splitext(filename)[1].lower()
    if ext not in _STATIC_EXTENSIONS:
        return jsonify({"message": "Not found"}), 404
    return send_from_directory(_PUBLIC_ASSET_DIRS[top], filename)


@bp_pages.route("/<path:filename>")
@limiter.exempt
def static_files(filename):
    ext = os.path.splitext(filename)[1].lower()
    if ext not in _STATIC_EXTENSIONS:
        return jsonify({"message": "Not found"}), 404
    return send_from_directory(BASE_DIR, filename)
