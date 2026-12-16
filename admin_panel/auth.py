"""auth.py — بوابة لوحة الأدمن: عرض الصفحة، حالة التأكيد، تأكيد كلمة المرور، والخروج من اللوحة."""
import time

from flask import redirect

import config
from . import bp_admin
from ._shared import *   # noqa: F401,F403


def _app_admin() -> bool:
    """دخول التطبيق + دور admin — شرط قبل أي تعامل مع اللوحة."""
    return is_logged_in() and session.get("permissions") == "admin"


@bp_admin.route("/")
@limiter.exempt
def admin_panel_page():
    if not _app_admin():
        return redirect("/")
    return render_versioned_page(ADMIN_DIR, "panel.html")


@bp_admin.route("/api/session")
@limiter.exempt
def admin_session():
    if not _app_admin():
        return jsonify({"authenticated": False}), 403
    return jsonify({"authenticated": _admin_authed()}), 200


@bp_admin.route("/api/login", methods=["POST"])
@limiter.limit("10 per minute")
def admin_login():
    """تأكيد كلمة مرور الأدمن (كلمة مرور حسابه هو) قبل فتح اللوحة."""
    if not _app_admin():
        logger.warning("ADMIN_GATE_DENIED ip=%s user=%s", request.remote_addr, session.get("username"))
        return _admin_error("غير مصرّح", 401)
    password = (request.get_json(silent=True) or {}).get("password") or ""
    engine = _db.get_engine()
    if engine is None:
        return _admin_error("تعذّر الاتصال بقاعدة البيانات", 503)
    from sqlalchemy import text
    with engine.connect() as conn:
        h = conn.execute(text("SELECT password_hash FROM rasid_users WHERE user_id = :id"),
                         {"id": session.get("user_id")}).scalar()
    if not h or not config._check_pw(password, h):
        logger.warning("ADMIN_REAUTH_FAIL ip=%s user=%s", request.remote_addr, session.get("username"))
        return _admin_error("كلمة المرور غلط", 401)
    session["reauth_at"] = time.time()
    logger.info("ADMIN_REAUTH_OK ip=%s user=%s", request.remote_addr, session.get("username"))
    return jsonify({"success": True}), 200


@bp_admin.route("/api/logout", methods=["POST"])
@limiter.exempt
def admin_logout():
    session.pop("reauth_at", None)
    return jsonify({"success": True}), 200


@bp_admin.route("/api/update-check")
@limiter.limit("20 per minute")
@admin_required
def admin_update_check():
    """فيه إصدار أحدث من راصد على GitHub؟ (متكاش 12 ساعة)"""
    import core
    import updates
    return jsonify({"success": True, **updates.check(core.APP_VERSION)}), 200
