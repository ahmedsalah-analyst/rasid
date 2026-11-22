"""users.py — إدارة اليوزرات: الجداول المتاحة + عرض/إضافة/حذف/تغيير باسورد/جداول/إعفاء خمول."""
from . import bp_admin
from ._shared import *


@bp_admin.route("/api/available-tables")
@limiter.exempt
@admin_required
def admin_available_tables():
    if not _db:
        return jsonify({"success": True, "tables": []}), 200
    try:
        tables = [t for t in _db.get_all_tables() if t not in _SYSTEM_TABLES]
        return jsonify({"success": True, "tables": tables}), 200
    except Exception as e:
        return jsonify({"success": True, "tables": [], "message": str(e)}), 200


@bp_admin.route("/api/users")
@limiter.exempt
@admin_required
@db_required
def admin_list_users():
    try:
        engine = _db.get_engine()
        if engine is None:
            return _admin_error("تعذّر الاتصال بقاعدة البيانات", 503)
        from sqlalchemy import text
        with engine.connect() as conn:
            rows = conn.execute(text(
                "SELECT user_id, Username, Name, permissions, allowed_tables, idle_exempt "
                "FROM app_users ORDER BY Username"
            )).fetchall()
        users = [
            {"user_id": r[0], "username": r[1], "name": r[2], "permissions": r[3],
             "allowed_tables": r[4] or "", "idle_exempt": bool(r[5])}
            for r in rows
        ]
        return jsonify({"success": True, "users": users}), 200
    except Exception as e:
        return _admin_error(str(e), 500)


@bp_admin.route("/api/users", methods=["POST"])
@limiter.limit("30 per minute")
@admin_required
@db_required
def admin_add_user():
    data = request.get_json(silent=True) or {}
    username       = (data.get("username") or "").strip()
    name           = (data.get("name") or "").strip()
    password       = data.get("password") or ""
    permissions    = (data.get("permissions") or "").strip()
    allowed_tables = (data.get("allowed_tables") or "").strip()

    idle_exempt    = 1 if data.get("idle_exempt") else 0
    if not username or not name or not password:
        return _admin_error("اسم المستخدم والاسم والباسورد كلهم مطلوبين")
    _ok, _msg = validate_password_strength(password)
    if not _ok:
        return _admin_error(_msg)
    if permissions not in ADMIN_PERMISSIONS:
        return _admin_error("الصلاحية لازم تكون admin أو editor أو viewer")

    try:
        engine = _db.get_engine()
        if engine is None:
            return _admin_error("تعذّر الاتصال بقاعدة البيانات", 503)
        pw_hash = bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()
        from sqlalchemy import text
        from sqlalchemy.exc import IntegrityError
        with engine.begin() as conn:
            set_audit_actor(conn, "admin-panel", ip=request.remote_addr, strict=True)
            try:
                conn.execute(text(
                    "INSERT INTO app_users (Username, Name, Password_Hash, permissions, allowed_tables, idle_exempt) "
                    "VALUES (:username, :name, :pw, :perm, :tables, :idle)"
                ), {"username": username, "name": name, "pw": pw_hash, "perm": permissions,
                    "tables": allowed_tables, "idle": idle_exempt})
            except IntegrityError:
                return _admin_error("اسم المستخدم ده موجود فعلاً", 409)
        logger.info("ADMIN_USER_ADDED username=%s by_ip=%s", username, request.remote_addr)
        return jsonify({"success": True, "message": "تم إضافة المستخدم بنجاح"}), 200
    except Exception as e:
        return _admin_error(str(e), 500)


@bp_admin.route("/api/users/<int:user_id>", methods=["DELETE"])
@limiter.limit("30 per minute")
@admin_required
@db_required
def admin_delete_user(user_id):
    try:
        engine = _db.get_engine()
        if engine is None:
            return _admin_error("تعذّر الاتصال بقاعدة البيانات", 503)
        from sqlalchemy import text
        with engine.begin() as conn:
            set_audit_actor(conn, "admin-panel", ip=request.remote_addr, strict=True)
            result = conn.execute(text("DELETE FROM app_users WHERE user_id = :uid"), {"uid": user_id})
        if result.rowcount == 0:
            return _admin_error("المستخدم مش موجود", 404)
        logger.info("ADMIN_USER_DELETED user_id=%s by_ip=%s", user_id, request.remote_addr)
        return jsonify({"success": True, "message": "تم حذف المستخدم"}), 200
    except Exception as e:
        return _admin_error(str(e), 500)


@bp_admin.route("/api/users/<int:user_id>/password", methods=["POST"])
@limiter.limit("30 per minute")
@admin_required
@db_required
def admin_change_password(user_id):
    data = request.get_json(silent=True) or {}
    password = data.get("password") or ""
    _ok, _msg = validate_password_strength(password)
    if not _ok:
        return _admin_error(_msg)
    try:
        engine = _db.get_engine()
        if engine is None:
            return _admin_error("تعذّر الاتصال بقاعدة البيانات", 503)
        pw_hash = bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()
        from sqlalchemy import text
        with engine.begin() as conn:
            set_audit_actor(conn, "admin-panel", ip=request.remote_addr, strict=True)
            result = conn.execute(text(
                "UPDATE app_users SET Password_Hash = :pw WHERE user_id = :uid"
            ), {"pw": pw_hash, "uid": user_id})
        if result.rowcount == 0:
            return _admin_error("المستخدم مش موجود", 404)
        logger.info("ADMIN_PASSWORD_CHANGED user_id=%s by_ip=%s", user_id, request.remote_addr)
        return jsonify({"success": True, "message": "تم تغيير الباسورد"}), 200
    except Exception as e:
        return _admin_error(str(e), 500)


@bp_admin.route("/api/users/<int:user_id>/tables", methods=["POST"])
@limiter.limit("30 per minute")
@admin_required
@db_required
def admin_update_tables(user_id):
    data = request.get_json(silent=True) or {}
    allowed_tables = (data.get("allowed_tables") or "").strip()
    try:
        engine = _db.get_engine()
        if engine is None:
            return _admin_error("تعذّر الاتصال بقاعدة البيانات", 503)
        from sqlalchemy import text
        with engine.begin() as conn:
            set_audit_actor(conn, "admin-panel", ip=request.remote_addr, strict=True)
            # bump session_version عشان جلسة المستخدم الحالية تتحدّث فورًا بالصلاحيات
            # الجديدة (الجداول متخزّنة في الكوكي) — يتطرد ويعيد الدخول بصلاحيات محدّثة
            result = conn.execute(text(
                "UPDATE app_users SET allowed_tables = :tables, "
                "session_version = COALESCE(session_version, 0) + 1 WHERE user_id = :uid"
            ), {"tables": allowed_tables, "uid": user_id})
        if result.rowcount == 0:
            return _admin_error("المستخدم مش موجود", 404)
        logger.info("ADMIN_TABLES_UPDATED user_id=%s by_ip=%s", user_id, request.remote_addr)
        return jsonify({"success": True, "message": "تم تحديث الجداول المسموحة"}), 200
    except Exception as e:
        return _admin_error(str(e), 500)


@bp_admin.route("/api/users/<int:user_id>/idle-exempt", methods=["POST"])
@limiter.limit("30 per minute")
@admin_required
@db_required
def admin_update_idle_exempt(user_id):
    """تفعيل/إلغاء إعفاء المستخدم من الخروج التلقائي بسبب الخمول."""
    data = request.get_json(silent=True) or {}
    idle_exempt = 1 if data.get("idle_exempt") else 0
    try:
        engine = _db.get_engine()
        if engine is None:
            return _admin_error("تعذّر الاتصال بقاعدة البيانات", 503)
        from sqlalchemy import text
        with engine.begin() as conn:
            set_audit_actor(conn, "admin-panel", ip=request.remote_addr, strict=True)
            result = conn.execute(text(
                "UPDATE app_users SET idle_exempt = :ie WHERE user_id = :uid"
            ), {"ie": idle_exempt, "uid": user_id})
        if result.rowcount == 0:
            return _admin_error("المستخدم مش موجود", 404)
        logger.info("ADMIN_IDLE_EXEMPT_SET user_id=%s val=%s", user_id, idle_exempt)
        return jsonify({"success": True, "message": "تم تحديث إعفاء الخمول"}), 200
    except Exception as e:
        return _admin_error(str(e), 500)
