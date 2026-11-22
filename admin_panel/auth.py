"""auth.py — بوابة لوحة الأدمن: عرض الصفحة، فحص الجلسة، تسجيل الدخول/الخروج."""
from flask import redirect

from . import bp_admin
from ._shared import *


def _app_admin() -> bool:
    """لوجين التطبيق + صلاحية admin — شرط قبل أي تعامل مع اللوحة."""
    return is_logged_in() and session.get("permissions") == "admin"


@bp_admin.route("/")
@limiter.exempt
def admin_panel_page():
    # اللوحة مش مكشوفة للنت: لازم لوجين التطبيق بصلاحية admin الأول
    if not _app_admin():
        return redirect("/")
    return render_versioned_page(ADMIN_DIR, "panel.html")


@bp_admin.route("/api/session")
@limiter.exempt
def admin_session():
    # غير الـapp-admin: 404 (يخفي إن الـslug صحيح — بلا تسريب)
    if not _app_admin():
        return jsonify({"message": "Not found"}), 404
    return jsonify({"authenticated": _admin_authed()}), 200


@bp_admin.route("/api/login", methods=["POST"])
@limiter.limit("10 per minute")
def admin_login():
    # قبل أي فحص باسورد: لازم يكون داخل التطبيق بصلاحية admin
    # (كده البوابة مش قابلة للتخمين من النت أصلاً)
    if not _app_admin():
        logger.warning("ADMIN_GATE_DENIED ip=%s user=%s", request.remote_addr, session.get("username"))
        return _admin_error("غير مصرّح", 401)
    data = request.get_json(silent=True) or {}
    password = (data.get("password") or "").strip()
    ip = request.remote_addr
    key = _admin_lock_key()   # القفل لكل يوزر — مش IP (خلف Funnel الكل 127.0.0.1)
    user = session.get("username")
    locked = _admin_ip_locked(key)
    if locked:
        mins = (locked // 60) + 1
        logger.warning("ADMIN_LOGIN_LOCKED ip=%s user=%s", ip, user)
        return _admin_error(f"اتقفلت مؤقتًا بسبب محاولات كتير غلط. جرّب بعد {mins} دقيقة.", 429)
    try:
        pw_ok = bool(password) and bcrypt.checkpw(password.encode(), ADMIN_PW_HASH)
    except Exception:
        pw_ok = False
    if not pw_ok:
        _admin_login_record_fail(key)
        logger.warning("ADMIN_LOGIN_FAIL ip=%s user=%s", ip, user)
        return _admin_error("باسورد غلط", 401)
    _admin_login_clear(key)
    session["admin_authenticated"] = True
    logger.info("ADMIN_LOGIN_OK ip=%s user=%s", ip, user)
    return jsonify({"success": True}), 200


@bp_admin.route("/api/logout", methods=["POST"])
@limiter.exempt
def admin_logout():
    session.pop("admin_authenticated", None)
    return jsonify({"success": True}), 200
