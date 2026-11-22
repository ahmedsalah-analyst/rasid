"""
auth.py — تسجيل الدخول/الخروج + الحالة (مين أنا / حالة الداتابيز / الـ workspace).
"""
import os

from flask import Blueprint, request, jsonify, session

import config
import core
from core import _db, _DB_READY, limiter, logger, TEST_USER, WORKSPACE_ITEMS, is_logged_in, login_required, _can_see_reconcile

bp_auth = Blueprint("auth", __name__)


@bp_auth.route("/api/login", methods=["POST"])
@limiter.limit("10 per minute", key_func=core.login_rate_key)   # ضد التخمين — 10 محاولات/دقيقة لكل حساب
@limiter.limit("60 per minute", key_func=lambda: "login:all")   # سقف عام ضد تجربة باسورد على حسابات كتير
def login():
    data = request.get_json(silent=True) or {}
    username = (data.get("username") or "").strip()
    password = data.get("password") or ""

    ip = request.remote_addr
    result = config.verify_user(username, password, ip=ip)
    status = result.get("status")

    # لو الداتابيز مش متاحة، نجرّب الحساب التجريبي — بس لو اتفعّل صراحةً (تطوير محلي)
    if status == "no_db":
        if core._TEST_USER_ENABLED and username == TEST_USER["username"] and password == TEST_USER["password"]:
            session["username"]    = TEST_USER["username"]
            session["name"]        = TEST_USER["name"]
            session["permissions"] = TEST_USER["permissions"]
            logger.info("LOGIN_TEST_OK user=%s ip=%s", username, ip)
            return jsonify({"success": True, "message": "تم تسجيل الدخول (وضع تجريبي)", "name": TEST_USER["name"]}), 200
        logger.warning("LOGIN_NO_DB user=%s ip=%s", username, ip)
        return jsonify({"success": False, "message": "تعذّر الاتصال بقاعدة البيانات (استخدم الحساب التجريبي مؤقتاً)"}), 503

    if status == "ok":
        session.clear()   # امسح أي مفاتيح جلسة قديمة قبل بدء جلسة جديدة (تبديل مستخدم)
        session["username"]       = username
        session["user_id"]        = result.get("user_id")
        session["name"]           = result.get("name") or username
        session["permissions"]    = result.get("permissions")
        session["allowed_tables"] = result.get("allowed_tables")
        session["last_login"]     = result.get("last_login")
        session["last_login_ip"]  = result.get("last_login_ip")
        session["idle_exempt"]    = bool(result.get("idle_exempt"))
        import time as _t
        session["last_seen"]      = int(_t.time())   # بداية عدّاد الخمول
        # نطاق «عملياتي» للتراجع: أقصى id في audit_log وقت الدخول — أي عملية بعده = عملياتي
        # في الجلسة دي. بنستخدم id (تصاعدي) بدل الوقت عشان نتجنّب فرق توقيت Python/MySQL.
        # يتصفّر مع كل login جديد (وبالتالي مع Sign Out).
        session["login_audit_id"] = 0
        try:
            from sqlalchemy import text as _text
            _eng = config.get_engine()
            if _eng is not None:
                with _eng.connect() as _cx:
                    session["login_audit_id"] = int(_cx.execute(_text("SELECT COALESCE(MAX(id),0) FROM audit_log")).scalar() or 0)
        except Exception as _e:
            logger.warning("login: could not read login_audit_id: %s", _e)
        # تدوير توكن الـ CSRF بعد الدخول (يمنع تثبيت التوكن قبل المصادقة)
        import secrets as _secrets
        session["csrf_token"]     = _secrets.token_urlsafe(32)
        # تتبّع الجلسة (للجلسات النشطة + خروج من كل الأجهزة) — best-effort
        try:
            from account import create_session
            sid, sver = create_session(result.get("user_id"), ip, request.headers.get("User-Agent"))
            session["sid"]  = sid
            session["sver"] = sver
        except Exception as e:
            logger.warning("login: create_session failed: %s", e)
        logger.info("LOGIN_OK user=%s ip=%s", username, ip)
        return jsonify({"success": True, "message": "تم تسجيل الدخول بنجاح", "name": session["name"]}), 200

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
    # معفى من الخمول؟ (الأدمن معفى تلقائيًا) — الـ front بيوقف مؤقّت الخمول لو true
    resp["idle_exempt"] = (perms == "admin") or bool(session.get("idle_exempt"))
    if perms == "admin":
        resp["admin_url"] = "/" + core.ADMIN_PANEL_SLUG + "/"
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
            row = conn.execute(text("SELECT Password_Hash FROM app_users WHERE user_id = :id"),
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
            conn.execute(text("UPDATE app_users SET Password_Hash = :pw WHERE user_id = :id"),
                         {"pw": new_hash, "id": uid})
            # أمان: بعد تغيير الباسورد، ابطّل كل الجلسات التانية (لو حد سارق جلسة يتقفل)
            # عبر رفع session_version + إلغاء جلسات الأجهزة الأخرى. الجلسة الحالية تفضل صالحة.
            conn.execute(text("UPDATE app_users SET session_version = session_version + 1 WHERE user_id = :id"),
                         {"id": uid})
            new_ver = conn.execute(text("SELECT session_version FROM app_users WHERE user_id = :id"),
                                   {"id": uid}).scalar() or 0
            conn.execute(text("UPDATE user_sessions SET revoked = 1 WHERE user_id = :uid AND sid <> :sid"),
                         {"uid": uid, "sid": session.get("sid") or ""})
        session["sver"] = int(new_ver)   # نزامن الجلسة الحالية عشان ماتتقفلش
        logger.info("CHANGE_PW_OK user_id=%s ip=%s (other sessions revoked)", uid, ip)
        return jsonify({"success": True, "message": "تم تغيير كلمة المرور بنجاح — تم تسجيل الخروج من الأجهزة الأخرى"}), 200
    except Exception as e:
        logger.error("change_password error: %s", e)
        return jsonify({"success": False, "message": "حدث خطأ غير متوقع"}), 500


@bp_auth.route("/api/db-status")
@limiter.exempt
def db_status():
    if not _DB_READY:
        return jsonify({"connected": False}), 200
    # test_connection() بتعمل اتصال خام حقيقي وبترمي الخطأ الحقيقي لو فشل
    # (get_all_tables() بتبلع الأخطاء وترجع [] فمينفعش نعتمد عليها هنا).
    try:
        _db.test_connection(
            _db.DEFAULT_SERVER_NAME, _db.DEFAULT_DATABASE_NAME,
            username=_db.DEFAULT_USERNAME, password=_db.DEFAULT_PASSWORD,
            port=_db.DEFAULT_PORT,
        )
        return jsonify({"connected": True}), 200
    except Exception as e:
        logger.warning("db_status: connection check failed: %s", e)
        return jsonify({"connected": False}), 200


# بوابات الأيقونات: عنصر عليه "gate" ميظهرش إلا لو المستخدم عدّى شرطها
_WORKSPACE_GATES = {"reconcile": _can_see_reconcile}


@bp_auth.route("/api/workspace")
@limiter.exempt
@login_required
def workspace():
    items = [it for it in WORKSPACE_ITEMS
             if not it.get("gate") or (it["gate"] in _WORKSPACE_GATES and _WORKSPACE_GATES[it["gate"]]())]
    return jsonify({"items": items}), 200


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
