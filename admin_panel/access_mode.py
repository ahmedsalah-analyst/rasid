"""access_mode.py — «طريقة الوصول» في لوحة الأدمن: نفس اختيارات معالج الإعداد.
التغيير بيتحفظ في config.json، والخدمة بتعيد تشغيل راصد على العنوان الجديد."""
import access
import settings
from . import bp_admin
from ._shared import *   # noqa: F401,F403


@bp_admin.route("/api/access")
@limiter.exempt
@admin_required
def admin_access_get():
    return jsonify({"success": True, **access.info()}), 200


@bp_admin.route("/api/access", methods=["POST"])
@limiter.limit("6 per minute")
@admin_required
def admin_access_save():
    data = request.get_json(silent=True) or {}
    mode = data.get("mode")
    if mode not in access.MODES:
        return _admin_error("اختار طريقة الوصول", 400)
    cert = key = ""
    if mode == "certificate":
        cert, key = str(data.get("tls_cert_file") or "").strip(), str(data.get("tls_key_file") or "").strip()
        problem = access.check_tls_files(cert, key)      # بحساب الخدمة نفسه — يعني الخدمة هتقدر تقراه
        if problem:
            return _admin_error(problem, 400)
    settings.set("access_mode", mode)
    if mode == "certificate":
        settings.set("tls_cert_file", cert)
        settings.set("tls_key_file", key)
    access.save_config(mode, cert, key)
    logger.info("ACCESS_MODE %s by=%s", mode, session.get("username"))
    return jsonify({"success": True, **access.apply_change()}), 200
