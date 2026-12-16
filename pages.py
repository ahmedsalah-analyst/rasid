"""
pages.py — تقديم الصفحات والملفات الثابتة.

الصفحة الرئيسية عامة، وإدارة البيانات ولوحة الأدمن محميّة (للمسجّل دخول فقط).
كل الروابط دي معفيّة من الـ rate limit الافتراضي (صفحة فيها فيديو + خطوط +
iframe بسهولة تعدّي 50 طلب/ساعة لمستخدم واحد شغّال عادي).
"""
import os

from flask import Blueprint, jsonify, send_from_directory, session, Response

import core
from core import (
    BASE_DIR, COST_ENTRY_DIR, limiter, is_logged_in,
    render_versioned_page, SHARED_DIR, IMG_DIR, VENDOR_DIR, HOME_DIR, ADMIN_DIR,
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
    # الاسم والألوان من إعدادات الهوية (rasid_settings) — القالب فيه {app_name}/{brand}/{pwa_*}
    import json as _json
    name = core.brand_name("ar")
    with open(os.path.join(BASE_DIR, "manifest.webmanifest"), encoding="utf-8") as f:
        tpl = f.read()
    esc = lambda v: _json.dumps(str(v))[1:-1]   # نص آمن جوّه JSON
    body = (tpl.replace("{app_name}", esc(name)).replace("{brand}", esc(name))
               .replace("{pwa_theme}", esc(core.setting("color_theme")))
               .replace("{pwa_bg}", esc(core.setting("color_background"))))
    return Response(body, mimetype="application/manifest+json")


# قالب brand.js — __DATA__ بيتبدّل بـ JSON فيه الاسم بالعربي والإنجليزي والألوان
_BRAND_JS = r"""/* مُتولّد من إعدادات الهوية — بيتغيّر من لوحة الأدمن */
(function () {
  var D = __DATA__;
  // لغة الشركة الافتراضية لأي حد لسه ما اختارش — نفس المفتاح في كل الصفحات
  try { if (!localStorage.getItem('pz_lang')) localStorage.setItem('pz_lang', D.lang === 'en' ? 'en' : 'ar'); } catch (e) {}
  function lang() { try { return localStorage.getItem('pz_lang') === 'en' ? 'en' : 'ar'; } catch (e) { return D.lang === 'en' ? 'en' : 'ar'; } }
  var B = D[lang()] || D.ar;
  window.PZ_BRAND = B; window.PZ_APP_NAME = B; window.RASID_BRAND = D;
  function apply() {
    B = D[lang()] || D.ar; window.PZ_BRAND = B; window.PZ_APP_NAME = B;
    document.querySelectorAll('[data-brand]').forEach(function (el) { el.textContent = B; });
    document.querySelectorAll('[data-app-name]').forEach(function (el) { el.textContent = B; });
    document.querySelectorAll('[data-brand-alt]').forEach(function (el) { el.setAttribute('alt', B); });
    var m = document.querySelector('meta[name="apple-mobile-web-app-title"]'); if (m) m.setAttribute('content', B);
    var mt = document.querySelector('meta[name="theme-color"]'); if (mt && D.theme) mt.setAttribute('content', D.theme);
    if (D.primary) document.documentElement.style.setProperty('--brand-primary', D.primary);
    document.title = document.title.replace(/\{brand\}|\{app_name\}/g, B);
    if (D.logo) document.querySelectorAll('img[data-brand-logo]').forEach(function (el) { el.src = D.logo; });
    applyBackground();
  }
  // الخلفية: صورة، أو فيديو (وعلى الموبايل أو مع «تقليل الحركة» بتظهر صورة بداله)، أو تدرّج راصد
  function applyBackground() {
    var box = document.querySelector('[data-brand-background]');
    if (!box || box.getAttribute('data-applied') === D.bgKind + (D.bg || '')) return;
    box.setAttribute('data-applied', D.bgKind + (D.bg || ''));
    var old = box.querySelector('video'); if (old) old.remove();
    box.style.backgroundImage = '';
    if (D.bgKind === 'image' && D.bg) {
      box.classList.remove('rasid-default-bg');
      box.style.backgroundImage = 'url("' + D.bg + '")';
      box.style.backgroundSize = 'cover'; box.style.backgroundPosition = 'center';
      return;
    }
    if (D.bgKind === 'video' && D.bg) {
      var still = window.matchMedia && (window.matchMedia('(prefers-reduced-motion: reduce)').matches ||
                                        window.matchMedia('(max-width: 768px)').matches);
      box.classList.remove('rasid-default-bg');
      if (still) {
        if (D.poster) { box.style.backgroundImage = 'url("' + D.poster + '")'; box.style.backgroundSize = 'cover'; box.style.backgroundPosition = 'center'; }
        else box.classList.add('rasid-default-bg');
        return;
      }
      var v = document.createElement('video');
      v.id = 'bg-video'; v.autoplay = true; v.muted = true; v.loop = true; v.playsInline = true;
      v.setAttribute('playsinline', ''); if (D.poster) v.poster = D.poster;
      v.src = D.bg; box.insertBefore(v, box.firstChild);
      return;
    }
    box.classList.add('rasid-default-bg');
  }
  window.RASID_APPLY_BRAND = apply;
  if (document.readyState !== 'loading') apply(); else document.addEventListener('DOMContentLoaded', apply);
})();
"""


def _branding_url(name):
    return f"/branding/{name}" if name else None


_BRANDING_TYPES = {"png": "image/png", "jpg": "image/jpeg", "webp": "image/webp",
                   "mp4": "video/mp4", "webm": "video/webm"}


@bp_pages.route("/branding/<name>")
@limiter.exempt
def branding_file(name):
    """ملفات هوية الشركة (لوجو/خلفية) — عامة لأن صفحة الدخول محتاجاها. أسماء عشوائية بس."""
    import re as _re
    import settings
    m = _re.fullmatch(r"[0-9a-f]{24}\.(png|jpg|webp|mp4|webm)", name)
    if not m:
        return jsonify({"message": "Not found"}), 404
    resp = send_from_directory(settings.data_path("branding", "x").parent, name, mimetype=_BRANDING_TYPES[m.group(1)])
    resp.headers["Cache-Control"] = "public, max-age=86400"
    return resp


# ── brand.js يتولّد من السيرفر: الاسم (عربي/إنجليزي) والألوان من إعدادات الهوية ──
@bp_pages.route("/shared/brand.js")
@limiter.exempt
def brand_js():
    import json as _json
    data = _json.dumps({"ar": core.brand_name("ar"), "en": core.brand_name("en"),
                        "theme": core.setting("color_theme"), "primary": core.setting("color_primary"),
                        "lang": core.setting("default_lang") or "ar",
                        "logo": _branding_url(core.setting("logo_file")),
                        "bgKind": core.setting("background_kind") or "default",
                        "bg": _branding_url(core.setting("background_file")),
                        "poster": _branding_url(core.setting("background_poster"))},
                       ensure_ascii=False)
    js = _BRAND_JS.replace("__DATA__", data.replace("</", "<\\/"))   # يمنع قفل <script> من جوّه النص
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


# إدارة البيانات — /data/ (الشرطة "/" في الآخر عشان الروابط النسبية لـ js/ و css/ تتحل صح)
@bp_pages.route("/data/")
@limiter.exempt
def data_manager_page():
    if not is_logged_in():
        return jsonify({"message": "غير مصرّح"}), 401
    return render_versioned_page(COST_ENTRY_DIR, "code.html")


@bp_pages.route("/data/<path:filename>")
@limiter.exempt
def data_manager_assets(filename):
    if not is_logged_in():
        return jsonify({"message": "غير مصرّح"}), 401
    return send_from_directory(COST_ENTRY_DIR, filename)


# الرابط القديم (/cost-entry/) — تحويل دائم للجديد عشان الـbookmarks والتطبيقات المثبّتة
@bp_pages.route("/cost-entry/")
@bp_pages.route("/cost-entry/<path:filename>")
@limiter.exempt
def old_data_manager_url(filename=""):
    from flask import redirect
    return redirect("/data/" + filename, code=301)


# ── صفحة تقرير: إطار لموقع التقرير + ملء الشاشة + فتح في تبويب جديد ──
REPORT_DIR = os.path.join(BASE_DIR, "frontend", "report")


@bp_pages.route("/report/<link_id>")
@limiter.exempt
def report_page(link_id):
    import report_links
    from flask import g, redirect
    if not is_logged_in():
        return redirect("/")
    link = report_links.get(link_id)
    if not link or not report_links.visible_to(link, session.get("username"), session.get("permissions")):
        return jsonify({"message": "التقرير مش موجود أو مش مسموح لك"}), 404
    g.report_frame_src = report_links.origin(link["url"])   # CSP: الصفحة دي بس تعرض الموقع ده
    return render_versioned_page(REPORT_DIR, "index.html")


@bp_pages.route("/report-assets/<filename>")
@limiter.exempt
def report_assets(filename):
    if filename not in ("report.js", "report.css"):
        return jsonify({"message": "Not found"}), 404
    return send_from_directory(REPORT_DIR, filename)


@bp_pages.route("/api/report/<link_id>")
@limiter.exempt
def report_info(link_id):
    import report_links
    if not is_logged_in():
        return jsonify({"success": False, "message": "غير مصرّح"}), 401
    link = report_links.get(link_id)
    if not link or not report_links.visible_to(link, session.get("username"), session.get("permissions")):
        return jsonify({"success": False, "message": "التقرير مش موجود أو مش مسموح لك"}), 404
    return jsonify({"success": True, "title": link["title"], "title_en": link["title_en"], "url": link["url"]}), 200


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
