"""
auth.py — تسجيل الدخول/الخروج + الحالة (مين أنا / حالة الداتابيز / الـ workspace).
"""
import os

from flask import Blueprint, request, jsonify, session

import config
import core
from core import _db, _DB_READY, limiter, logger, is_logged_in, login_required

bp_auth = Blueprint("auth", __name__)


@bp_auth.route("/api/login", methods=["POST"])
@limiter.limit("10 per minute", key_func=core.login_rate_key)   # ضد التخمين — لكل (حساب + جهاز)
@limiter.limit("60 per minute", key_func=lambda: "login:all",   # سقف عام ضد تجربة باسورد على حسابات كتير
               exempt_when=core.trusted_device_request)          # الأجهزة الموثوقة مش بتتعدّ فيه
def login():
    import time as _t
    import secrets as _secrets
    from sqlalchemy import text as _text
    data = request.get_json(silent=True) or {}
    username = (data.get("username") or "").strip()
    password = data.get("password") or ""

    ip = request.remote_addr
    result = config.verify_user(username, password, ip=ip, trusted_user_id=core.device_user_id())
    status = result.get("status")

    if status == "no_db":
        logger.warning("LOGIN_NO_DB user=%s ip=%s", username, ip)
        return jsonify({"success": False, "message": "تعذّر الاتصال بقاعدة البيانات"}), 503

    if status == "ok":
        # الجلسة لازم تتسجّل في القاعدة الأول — من غيرها حارس الجلسة هيرفض كل الطلبات
        try:
            from account import create_session
            sid, sver = create_session(result.get("user_id"), ip, request.headers.get("User-Agent"))
            eng = config.get_engine()
            with eng.connect() as cx:
                login_audit_id = int(cx.execute(_text("SELECT COALESCE(MAX(id),0) FROM rasid_audit_log")).scalar() or 0)
        except Exception as e:
            logger.error("login: could not record the session: %s", e)
            return jsonify({"success": False, "message": "تعذّر تسجيل الجلسة — جرّب تاني"}), 503
        session.clear()   # امسح أي مفاتيح جلسة قديمة قبل بدء جلسة جديدة (تبديل مستخدم)
        now = int(_t.time())
        session.update({
            "username": username, "user_id": result.get("user_id"),
            "name": result.get("name") or username, "permissions": result.get("permissions"),
            "allowed_tables": result.get("allowed_tables"),
            "last_login": result.get("last_login"), "last_login_ip": result.get("last_login_ip"),
            "idle_exempt": bool(result.get("idle_exempt")),
            "login_at": now, "last_seen": now,
            # نطاق «عملياتي» للتراجع: أي عملية id بتاعها أكبر من ده = من الجلسة دي
            "login_audit_id": login_audit_id,
            "sid": sid, "sver": sver,
            # تدوير توكن الـ CSRF بعد الدخول (يمنع تثبيت التوكن قبل المصادقة)
            "csrf_token": _secrets.token_urlsafe(32),
        })
        logger.info("LOGIN_OK user=%s ip=%s", username, ip)
        resp = jsonify({"success": True, "message": "تم تسجيل الدخول بنجاح", "name": session["name"]})
        # الجهاز ده بقى موثوق للحساب ده (قفل المحاولات الغلط مش بيطبّق عليه)
        from flask import current_app
        resp.set_cookie(core.DEVICE_COOKIE, core.make_device_token(result["user_id"]),
                        max_age=core.DEVICE_MAX_AGE, httponly=True, samesite="Lax",
                        secure=current_app.config.get("SESSION_COOKIE_SECURE", False))
        return resp, 200

    if status == "locked":
        logger.warning("LOGIN_LOCKED user=%s ip=%s", username, ip)
        return jsonify({
            "success": False,
            "message": "الحساب متوقّف مؤقتًا بسبب محاولات دخول كتير غلط. جرّب تاني بعد شوية.",
        }), 403

    if status == "bad_creds":
        logger.warning("LOGIN_FAIL user=%s ip=%s", username, ip)
        return jsonify({"success": False, "message": "اسم المستخدم أو كلمة المرور غير صحيحة"}), 401

    logger.error("LOGIN_ERROR user=%s ip=%s status=%s", username, ip, status)
    return jsonify({"success": False, "message": "حدث خطأ غير متوقع"}), 500


@bp_auth.route("/api/me")
@limiter.exempt
def me():
    if not is_logged_in():
        return jsonify({"logged_in": False}), 401
    perms = session.get("permissions")
    resp = {
        "logged_in": True,
        "name": session.get("name"),
        "permissions": perms,
        "last_login": session.get("last_login"),
        "last_login_ip": session.get("last_login_ip"),
        "current_ip": request.remote_addr,
    }
    # معفى من الخمول؟ (من إعداد المستخدم بس — الأدمن مش معفى تلقائياً)
    resp["idle_exempt"] = bool(session.get("idle_exempt"))
    if perms == "admin":
        resp["admin_url"] = core.ADMIN_URL_PREFIX + "/"
    return jsonify(resp), 200


@bp_auth.route("/api/heartbeat", methods=["POST"])
@limiter.exempt
def heartbeat():
    """نبضة نشاط: الـ before_app_request بيحدّث last_seen تلقائيًا لأنها مش في قائمة الاستثناء.
    الـ front بينادِيها بس لما يكون فيه نشاط حقيقي من المستخدم (مش polling في الخلفية)."""
    if not is_logged_in():
        return jsonify({"logged_in": False}), 401
    return jsonify({"ok": True}), 200


@bp_auth.route("/api/version")
@limiter.exempt
def app_version():
    return jsonify({"version": core.APP_VERSION}), 200


@bp_auth.route("/api/change-password", methods=["POST"])
@limiter.limit("10 per minute")
def change_password():
    """تغيير المستخدم لكلمة مروره بنفسه (لازم كلمة المرور الحالية الصحيحة)."""
    if not is_logged_in():
        return jsonify({"success": False, "message": "غير مصرّح"}), 401
    data = request.get_json(silent=True) or {}
    current = data.get("current") or ""
    new_pw  = data.get("new") or ""
    _ok, _msg = core.validate_password_strength(new_pw)
    if not _ok:
        return jsonify({"success": False, "message": _msg}), 400
    uid = session.get("user_id")
    ip = request.remote_addr
    if not uid:
        return jsonify({"success": False, "message": "الجلسة غير صالحة"}), 401
    try:
        import bcrypt
        from sqlalchemy import text
        engine = config.get_engine()
        if engine is None:
            return jsonify({"success": False, "message": "تعذّر الاتصال بقاعدة البيانات"}), 503
        with engine.begin() as conn:
            row = conn.execute(text("SELECT password_hash FROM rasid_users WHERE user_id = :id"),
                               {"id": uid}).fetchone()
            if not row:
                return jsonify({"success": False, "message": "المستخدم غير موجود"}), 404
            try:
                ok = bcrypt.checkpw(current.encode(), row[0].encode())
            except Exception:
                ok = False
            if not ok:
                logger.warning("CHANGE_PW_FAIL user_id=%s ip=%s", uid, ip)
                return jsonify({"success": False, "message": "كلمة المرور الحالية غير صحيحة"}), 401
            new_hash = bcrypt.hashpw(new_pw.encode(), bcrypt.gensalt()).decode()
            core.set_audit_actor(conn, session.get("username"), uid, ip)  # تسجيل الفاعل في الأوديت (best-effort)
            conn.execute(text("UPDATE rasid_users SET password_hash = :pw WHERE user_id = :id"),
                         {"pw": new_hash, "id": uid})
            # أمان: بعد تغيير الباسورد، ابطّل كل الجلسات التانية (لو حد سارق جلسة يتقفل)
            # عبر رفع session_version + إلغاء جلسات الأجهزة الأخرى. الجلسة الحالية تفضل صالحة.
            conn.execute(text("UPDATE rasid_users SET session_version = session_version + 1 WHERE user_id = :id"),
                         {"id": uid})
            new_ver = conn.execute(text("SELECT session_version FROM rasid_users WHERE user_id = :id"),
                                   {"id": uid}).scalar() or 0
            conn.execute(text("UPDATE rasid_sessions SET revoked = 1 WHERE user_id = :uid AND sid <> :sid"),
                         {"uid": uid, "sid": session.get("sid") or ""})
        session["sver"] = int(new_ver)   # نزامن الجلسة الحالية عشان ماتتقفلش
        logger.info("CHANGE_PW_OK user_id=%s ip=%s (other sessions revoked)", uid, ip)
        return jsonify({"success": True, "message": "تم تغيير كلمة المرور بنجاح — تم تسجيل الخروج من الأجهزة الأخرى"}), 200
    except Exception as e:
        logger.error("change_password error: %s", e)
        return jsonify({"success": False, "message": "حدث خطأ غير متوقع"}), 500


_DB_STATUS_TTL = 30.0
_db_status_cache = {"at": 0.0, "ok": False}
_db_status_lock = __import__("threading").Lock()


@bp_auth.route("/api/db-status")
@limiter.exempt
def db_status():
    """حالة الاتصال بالقاعدة (للشارة في صفحة الدخول). عامة، فالنتيجة متكاشة 30 ثانية:
    مهما اتطلبت، القاعدة بتتسأل مرة واحدة بس كل 30 ثانية (P10)."""
    import time as _t
    if not _DB_READY:
        return jsonify({"connected": False}), 200
    with _db_status_lock:
        if _t.monotonic() - _db_status_cache["at"] >= _DB_STATUS_TTL:
            try:
                _db.check_connection()
                _db_status_cache["ok"] = True
            except Exception as e:
                logger.warning("db_status: connection check failed: %s", e)
                _db_status_cache["ok"] = False
            _db_status_cache["at"] = _t.monotonic()
        ok = _db_status_cache["ok"]
    return jsonify({"connected": ok}), 200


@bp_auth.route("/api/workspace")
@limiter.exempt
@login_required
def workspace():
    return jsonify({"items": core.workspace_items(session.get("username"), session.get("permissions"))}), 200


@bp_auth.route("/api/logout", methods=["POST"])
def logout():
    username = session.get("username")
    try:
        from account import end_session
        end_session(session.get("sid"))
    except Exception as e:
        logger.warning("logout: end_session failed: %s", e)
    if username:
        old_path = core._excel_cache.pop(username, {}).get("path")
        if old_path and os.path.exists(old_path):
            try:
                os.unlink(old_path)
            except OSError as e:
                logger.warning("logout: failed to delete temp file %s: %s", old_path, e)
    session.clear()
    return jsonify({"success": True}), 200
