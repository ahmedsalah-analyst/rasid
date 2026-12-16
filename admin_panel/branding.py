"""branding.py — هوية الشركة (للأدمن): الاسم، الألوان، إيميل الدعم، اللغة الافتراضية، اللوجو، والخلفية.

الملفات بتتحفظ في <مجلد البيانات>/branding باسم عشوائي، وبتتقدّم للكل على /branding/<اسم>
(صفحة الدخول نفسها محتاجاها). نوع الملف بيتعرف من أول بايتات فيه مش من اسمه:
صور PNG / JPEG / WEBP بس (مفيش SVG — ممكن يشيل سكربت)، وفيديو MP4 / WEBM.
"""
import re
import secrets

import settings
from . import bp_admin
from ._shared import *   # noqa: F401,F403

_COLOR = re.compile(r"^#[0-9A-Fa-f]{6}$")
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_TEXT_KEYS = ("brand_name_ar", "brand_name_en", "support_email", "default_lang",
              "color_primary", "color_theme", "color_background")

# kind → (الإعداد، الأنواع المسموحة، أقصى حجم بالـMB)
_UPLOADS = {
    "logo": ("logo_file", ("png", "jpg", "webp"), 2),
    "background": ("background_file", ("png", "jpg", "webp", "mp4", "webm"), 30),
    "poster": ("background_poster", ("png", "jpg", "webp"), 10),
}


def sniff(head: bytes):
    """نوع الملف من أول بايتات فيه — أو None لو مش من الأنواع المسموحة."""
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if head.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "webp"
    if head[4:8] == b"ftyp":
        return "mp4"
    if head.startswith(b"\x1a\x45\xdf\xa3"):
        return "webm"
    return None


def branding_dir():
    return settings.data_path("branding", "x").parent


def _remove_file(name):
    if name and re.fullmatch(r"[0-9a-f]{24}\.(png|jpg|webp|mp4|webm)", name):
        try:
            (branding_dir() / name).unlink()
        except OSError:
            pass


@bp_admin.route("/api/branding")
@limiter.exempt
@admin_required
def admin_branding_get():
    return jsonify({"success": True, "settings": {k: settings.get(k) for k in _TEXT_KEYS + (
        "logo_file", "background_kind", "background_file", "background_poster")}}), 200


@bp_admin.route("/api/branding", methods=["POST"])
@limiter.limit("30 per minute")
@admin_required
def admin_branding_save():
    data = request.get_json(silent=True) or {}
    clean = {}
    for k in ("brand_name_ar", "brand_name_en"):
        if k in data:
            v = str(data[k] or "").strip()
            if not v or len(v) > 60:
                return _admin_error("اسم الشركة مطلوب (60 حرف بالكتير)")
            clean[k] = v
    for k in ("color_primary", "color_theme", "color_background"):
        if k in data:
            if not _COLOR.match(str(data[k] or "")):
                return _admin_error("اللون لازم يكون بالشكل #RRGGBB")
            clean[k] = str(data[k]).upper()
    if "support_email" in data:
        v = str(data["support_email"] or "").strip()
        if v and (len(v) > 150 or not _EMAIL.match(v)):
            return _admin_error("صيغة الإيميل غير صحيحة")
        clean["support_email"] = v
    if "default_lang" in data:
        if data["default_lang"] not in ("ar", "en"):
            return _admin_error("اللغة لازم تكون ar أو en")
        clean["default_lang"] = data["default_lang"]
    if "background_kind" in data:
        kind = data["background_kind"]
        if kind not in ("default", "image", "video"):
            return _admin_error("نوع الخلفية غير معروف")
        clean["background_kind"] = kind
    try:
        engine = _db.get_engine()
        with engine.begin() as conn:
            for k, v in clean.items():
                settings.set(k, v, conn=conn)
        logger.info("BRANDING_SAVED keys=%s by=%s", ",".join(clean), session.get("username"))
        return jsonify({"success": True, "saved": sorted(clean)}), 200
    except Exception as e:
        return server_error(e)


@bp_admin.route("/api/branding/upload", methods=["POST"])
@limiter.limit("20 per minute")
@admin_required
def admin_branding_upload():
    kind = (request.form.get("kind") or "").strip()
    f = request.files.get("file")
    if kind not in _UPLOADS or not f:
        return _admin_error("اختار ملف")
    key, allowed, max_mb = _UPLOADS[kind]
    data = f.read(max_mb * 1024 * 1024 + 1)
    if len(data) > max_mb * 1024 * 1024:
        return _admin_error(f"الملف أكبر من {max_mb} ميجا")
    ext = sniff(data[:16])
    if ext not in allowed:
        return _admin_error("نوع الملف مش مسموح — " + ("صورة PNG أو JPG أو WEBP، أو فيديو MP4 أو WEBM"
                                                       if kind == "background" else "صورة PNG أو JPG أو WEBP"))
    name = f"{secrets.token_hex(12)}.{ext}"
    (branding_dir() / name).write_bytes(data)
    old = settings.get(key)
    updates = {key: name}
    if kind == "background":
        updates["background_kind"] = "video" if ext in ("mp4", "webm") else "image"
    engine = _db.get_engine()
    with engine.begin() as conn:
        for k, v in updates.items():
            settings.set(k, v, conn=conn)
    _remove_file(old)
    logger.info("BRANDING_UPLOAD kind=%s file=%s size=%s by=%s", kind, name, len(data), session.get("username"))
    return jsonify({"success": True, "file": name, "url": f"/branding/{name}", **updates}), 200


@bp_admin.route("/api/branding/reset", methods=["POST"])
@limiter.limit("20 per minute")
@admin_required
def admin_branding_reset():
    """يرجّع اللوجو أو الخلفية لشكل راصد الافتراضي ويمسح الملف."""
    what = ((request.get_json(silent=True) or {}).get("what") or "").strip()
    keys = {"logo": ["logo_file"], "background": ["background_file", "background_poster"]}.get(what)
    if not keys:
        return _admin_error("مش معروف إيه اللي يرجع للافتراضي")
    engine = _db.get_engine()
    with engine.begin() as conn:
        for k in keys:
            _remove_file(settings.get(k))
            settings.set(k, None, conn=conn)
        if what == "background":
            settings.set("background_kind", "default", conn=conn)
    return jsonify({"success": True}), 200
