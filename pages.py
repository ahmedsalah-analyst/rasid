"""
pages.py — تقديم الصفحات والملفات الثابتة.

الصفحة الرئيسية عامة، ولوحة Cost و Cost Entry محميّة (للمسجّل دخول فقط).
كل الروابط دي معفيّة من الـ rate limit الافتراضي (صفحة فيها فيديو + خطوط +
iframe بسهولة تعدّي 50 طلب/ساعة لمستخدم واحد شغّال عادي).
"""
import os

from flask import Blueprint, jsonify, send_from_directory, session, Response

from core import (
    BASE_DIR, DASHBOARD_DIR, CUSTOMER_DIR, COST_ENTRY_DIR, CRM_DIR, SUBCONTRACT_DIR, RECONCILE_DIR,
    limiter, is_logged_in, _can_see_reconcile,
    render_versioned_page, SHARED_DIR, IMG_DIR, VENDOR_DIR, HOME_DIR, ADMIN_DIR, BRAND, APP_NAME,
    PWA_THEME_COLOR, PWA_BG_COLOR,
)

bp_pages = Blueprint("pages", __name__)

_STATIC_EXTENSIONS = {
    ".css", ".js", ".png", ".jpg", ".jpeg", ".gif", ".svg",
    ".ico", ".mp4", ".webm", ".woff", ".woff2", ".ttf", ".eot",
}

# الأصول العامة اتنقلت فعليًا تحت frontend/ بس روابطها فضلت نضيفة وثابتة
# (/shared /img /vendor /home) — بنوجّهها لمجلداتها الجديدة من غير ما نغيّر أي مرجع.
_PUBLIC_ASSET_DIRS = {"shared": SHARED_DIR, "img": IMG_DIR, "vendor": VENDOR_DIR,
                      "home": HOME_DIR, "admin": ADMIN_DIR}


@bp_pages.route("/")
@limiter.exempt
def root():
    # حماية: لو وصلت credentials في الـquery (فورم GET بالغلط) — redirect نظيف فورًا
    # عشان تختفي من الـURL/الهيستوري/الـbookmark (ومتفضلش في سجل المتصفح).
    from flask import request, redirect
    if request.args.get("password") is not None or request.args.get("username") is not None:
        return redirect("/", code=302)
    return render_versioned_page(BASE_DIR, "index.html")


# ── PWA: manifest + service worker (عامّين، عشان التثبيت يشتغل قبل الدخول) ──
@bp_pages.route("/manifest.webmanifest")
@limiter.exempt
def pwa_manifest():
    # القالب فيه {brand} — بيتحقن باسم الشركة من core.BRAND (مصدر واحد)
    with open(os.path.join(BASE_DIR, "manifest.webmanifest"), encoding="utf-8") as f:
        body = (f.read().replace("{app_name}", APP_NAME).replace("{brand}", BRAND)
                .replace("{pwa_theme}", PWA_THEME_COLOR).replace("{pwa_bg}", PWA_BG_COLOR))
    return Response(body, mimetype="application/manifest+json")


# ── brand.js يتولّد من السيرفر: اسم الشركة من core.BRAND (مصدر واحد لكل النصوص) ──
@bp_pages.route("/shared/brand.js")
@limiter.exempt
def brand_js():
    import json as _json
    b = _json.dumps(BRAND)         # هروب آمن للنص داخل JS
    a = _json.dumps(APP_NAME)
    tc = _json.dumps(PWA_THEME_COLOR)
    js = (
        "/* مُتولّد من core.BRAND/APP_NAME/PWA_THEME_COLOR — غيّرهم من هناك بس */\n"
        "(function(){var B=" + b + ",A=" + a + ",TC=" + tc + ";window.PZ_BRAND=B;window.PZ_APP_NAME=A;\n"
        "function apply(){\n"
        "  document.querySelectorAll('[data-brand]').forEach(function(el){el.textContent=B;});\n"
        "  document.querySelectorAll('[data-app-name]').forEach(function(el){el.textContent=A;});\n"
        "  document.querySelectorAll('[data-brand-alt]').forEach(function(el){el.setAttribute('alt',B);});\n"
        "  var m=document.querySelector('meta[name=\"apple-mobile-web-app-title\"]');if(m)m.setAttribute('content',B);\n"
        "  var mt=document.querySelector('meta[name=\"theme-color\"]');if(mt)mt.setAttribute('content',TC);\n"
        "  if(document.title.indexOf('{brand}')>=0)document.title=document.title.replace(/\\{brand\\}/g,B);\n"
        "  if(document.title.indexOf('{app_name}')>=0)document.title=document.title.replace(/\\{app_name\\}/g,A);\n"
        "}\n"
        "if(document.readyState!=='loading')apply();else document.addEventListener('DOMContentLoaded',apply);\n"
        "})();\n"
    )
    resp = Response(js, mimetype="application/javascript")
    resp.headers["Cache-Control"] = "no-cache"
    return resp


@bp_pages.route("/service-worker.js")
@limiter.exempt
def pwa_service_worker():
    resp = send_from_directory(BASE_DIR, "service-worker.js",
                               mimetype="application/javascript")
    resp.headers["Service-Worker-Allowed"] = "/"      # scope كامل الموقع
    resp.headers["Cache-Control"] = "no-cache"        # يتحدّث بسرعة لمّا نغيّره
    return resp


# لوحة Power BI to Web — لازم شرطة "/" في الآخر عشان لينكات الـ CSS/JS النسبية تتحل صح
@bp_pages.route("/dashboard/")
@limiter.exempt
def dashboard():
    if not is_logged_in():
        return jsonify({"message": "غير مصرّح"}), 401
    return render_versioned_page(DASHBOARD_DIR, "index.html")


@bp_pages.route("/dashboard/<path:filename>")
@limiter.exempt
def dashboard_assets(filename):
    if not is_logged_in():
        return jsonify({"message": "غير مصرّح"}), 401
    return send_from_directory(DASHBOARD_DIR, filename)


# تقرير مستخلصات العملاء — نفس نمط لوحة Cost (شرطة "/" في الآخر للينكات النسبية)
@bp_pages.route("/customer/")
@limiter.exempt
def customer_page():
    if not is_logged_in():
        return jsonify({"message": "غير مصرّح"}), 401
    return render_versioned_page(CUSTOMER_DIR, "index.html")


@bp_pages.route("/customer/<path:filename>")
@limiter.exempt
def customer_assets(filename):
    if not is_logged_in():
        return jsonify({"message": "غير مصرّح"}), 401
    return send_from_directory(CUSTOMER_DIR, filename)


# CRM (عرض فقط) — بروفايل العملاء ومقاولين الباطن
@bp_pages.route("/crm/")
@limiter.exempt
def crm_page():
    if not is_logged_in():
        return jsonify({"message": "غير مصرّح"}), 401
    return render_versioned_page(CRM_DIR, "index.html")


@bp_pages.route("/crm/<path:filename>")
@limiter.exempt
def crm_assets(filename):
    if not is_logged_in():
        return jsonify({"message": "غير مصرّح"}), 401
    return send_from_directory(CRM_DIR, filename)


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


@bp_pages.route("/subcontract/")
@limiter.exempt
def subcontract_page():
    if not is_logged_in():
        return jsonify({"message": "غير مصرّح"}), 401
    return render_versioned_page(SUBCONTRACT_DIR, "report.html")


@bp_pages.route("/subcontract/<path:filename>")
@limiter.exempt
def subcontract_assets(filename):
    if not is_logged_in():
        return jsonify({"message": "غير مصرّح"}), 401
    import os
    ext = os.path.splitext(filename)[1].lower()
    if ext not in _STATIC_EXTENSIONS:
        return jsonify({"message": "Not found"}), 404
    return send_from_directory(SUBCONTRACT_DIR, filename)


@bp_pages.route("/reconcile/")
@limiter.exempt
def reconcile_page():
    if not is_logged_in():
        return jsonify({"message": "غير مصرّح"}), 401
    if not _can_see_reconcile():
        return jsonify({"message": "غير مصرّح"}), 403
    return render_versioned_page(RECONCILE_DIR, "index.html")


@bp_pages.route("/reconcile/<path:filename>")
@limiter.exempt
def reconcile_assets(filename):
    if not is_logged_in():
        return jsonify({"message": "غير مصرّح"}), 401
    ext = os.path.splitext(filename)[1].lower()
    if ext not in _STATIC_EXTENSIONS:
        return jsonify({"message": "Not found"}), 404
    return send_from_directory(RECONCILE_DIR, filename)


# الأصول العامة تحت frontend/ (روابط ثابتة /shared /img /vendor /home)
@bp_pages.route("/<any(shared, img, vendor, home, admin):top>/<path:filename>")
@limiter.exempt
def frontend_static(top, filename):
    ext = os.path.splitext(filename)[1].lower()
    if ext not in _STATIC_EXTENSIONS:
        return jsonify({"message": "Not found"}), 404
    # ملفات لوحة الإدارة مش عامة (باقي الأصول لازم تفضل عامة عشان صفحة الدخول)
    if top == "admin" and not (is_logged_in() and session.get("permissions") == "admin"):
        return jsonify({"message": "غير مصرّح"}), 401
    return send_from_directory(_PUBLIC_ASSET_DIRS[top], filename)


# ملفات ثابتة عامة (بامتدادات مسموحة فقط — يمنع تسريب كود السيرفر أو ملفات الأسرار)
@bp_pages.route("/<path:filename>")
@limiter.exempt
def static_files(filename):
    ext = os.path.splitext(filename)[1].lower()
    if ext not in _STATIC_EXTENSIONS:
        return jsonify({"message": "Not found"}), 404
    return send_from_directory(BASE_DIR, filename)
