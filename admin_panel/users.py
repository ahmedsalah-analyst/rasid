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
        tables = [t for t in _db.get_all_tables() if not is_system_table(t)]
        return jsonify({"success": True, "tables": tables}), 200
    except Exception as e:
        logger.warning("available tables: %s", e)
        return jsonify({"success": True, "tables": []}), 200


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
                "SELECT user_id, username, name, role, allowed_tables, idle_exempt "
                "FROM rasid_users ORDER BY username"
            )).fetchall()
        users = [
            {"user_id": r[0], "username": r[1], "name": r[2], "permissions": r[3],
             "allowed_tables": r[4] or "", "idle_exempt": bool(r[5])}
            for r in rows
        ]
        return jsonify({"success": True, "users": users}), 200
    except Exception as e:
        return server_error(e)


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
            actor(conn)
            try:
                conn.execute(text(
                    "INSERT INTO rasid_users (username, name, password_hash, role, allowed_tables, idle_exempt) "
                    "VALUES (:username, :name, :pw, :perm, :tables, :idle)"
                ), {"username": username, "name": name, "pw": pw_hash, "perm": permissions,
                    "tables": allowed_tables, "idle": idle_exempt})
            except IntegrityError:
                return _admin_error("اسم المستخدم ده موجود فعلاً", 409)
        logger.info("ADMIN_USER_ADDED username=%s by_ip=%s", username, request.remote_addr)
        return jsonify({"success": True, "message": "تم إضافة المستخدم بنجاح"}), 200
    except Exception as e:
        return server_error(e)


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
        if int(user_id) == int(session.get("user_id") or 0):
            return _admin_error("مينفعش تحذف حسابك وانت داخل بيه", 400)
        with engine.begin() as conn:
            if _is_last_admin(conn, user_id):
                return _admin_error("ده آخر حساب أدمن — مينفعش يتحذف", 400)
            actor(conn)
            conn.execute(text("UPDATE rasid_sessions SET revoked = 1 WHERE user_id = :uid"), {"uid": user_id})
            result = conn.execute(text("DELETE FROM rasid_users WHERE user_id = :uid"), {"uid": user_id})
        if result.rowcount == 0:
            return _admin_error("المستخدم مش موجود", 404)
        logger.info("ADMIN_USER_DELETED user_id=%s by_ip=%s", user_id, request.remote_addr)
        return jsonify({"success": True, "message": "تم حذف المستخدم"}), 200
    except Exception as e:
        return server_error(e)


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
            actor(conn)
            # تغيير الباسورد بيقفل كل جلسات الحساب (لو حد كان سارقها، بيتطرد فوراً) — P6
            result = conn.execute(text(
                "UPDATE rasid_users SET password_hash = :pw, session_version = session_version + 1, "
                "failed_attempts = 0, locked_until = NULL WHERE user_id = :uid"
            ), {"pw": pw_hash, "uid": user_id})
            conn.execute(text("UPDATE rasid_sessions SET revoked = 1 WHERE user_id = :uid"), {"uid": user_id})
        if result.rowcount == 0:
            return _admin_error("المستخدم مش موجود", 404)
        logger.info("ADMIN_PASSWORD_CHANGED user_id=%s by_ip=%s", user_id, request.remote_addr)
        return jsonify({"success": True, "message": "تم تغيير الباسورد"}), 200
    except Exception as e:
        return server_error(e)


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
            actor(conn)
            # bump session_version عشان جلسة المستخدم الحالية تتحدّث فورًا بالصلاحيات
            # الجديدة (الجداول متخزّنة في الكوكي) — يتطرد ويعيد الدخول بصلاحيات محدّثة
            result = conn.execute(text(
                "UPDATE rasid_users SET allowed_tables = :tables, "
                "session_version = COALESCE(session_version, 0) + 1 WHERE user_id = :uid"
            ), {"tables": allowed_tables, "uid": user_id})
        if result.rowcount == 0:
            return _admin_error("المستخدم مش موجود", 404)
        logger.info("ADMIN_TABLES_UPDATED user_id=%s by_ip=%s", user_id, request.remote_addr)
        return jsonify({"success": True, "message": "تم تحديث الجداول المسموحة"}), 200
    except Exception as e:
        return server_error(e)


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
            actor(conn)
            result = conn.execute(text(
                "UPDATE rasid_users SET idle_exempt = :ie WHERE user_id = :uid"
            ), {"ie": idle_exempt, "uid": user_id})
        if result.rowcount == 0:
            return _admin_error("المستخدم مش موجود", 404)
        logger.info("ADMIN_IDLE_EXEMPT_SET user_id=%s val=%s", user_id, idle_exempt)
        return jsonify({"success": True, "message": "تم تحديث إعفاء الخمول"}), 200
    except Exception as e:
        return server_error(e)


def _is_last_admin(conn, user_id) -> bool:
    from sqlalchemy import text
    role = conn.execute(text("SELECT role FROM rasid_users WHERE user_id = :u"), {"u": user_id}).scalar()
    if role != "admin":
        return False
    return (conn.execute(text("SELECT COUNT(*) FROM rasid_users WHERE role = 'admin'")).scalar() or 0) <= 1


@bp_admin.route("/api/users/<int:user_id>/role", methods=["POST"])
@limiter.limit("30 per minute")
@admin_required
@db_required
def admin_change_role(user_id):
    """تغيير دور المستخدم (admin/editor/viewer) — مينفعش يشيل آخر أدمن."""
    role = ((request.get_json(silent=True) or {}).get("role") or "").strip()
    if role not in ADMIN_PERMISSIONS:
        return _admin_error("الصلاحية لازم تكون admin أو editor أو viewer")
    try:
        engine = _db.get_engine()
        if engine is None:
            return _admin_error("تعذّر الاتصال بقاعدة البيانات", 503)
        from sqlalchemy import text
        with engine.begin() as conn:
            if role != "admin" and _is_last_admin(conn, user_id):
                return _admin_error("ده آخر حساب أدمن — لازم يفضل فيه أدمن واحد على الأقل", 400)
            actor(conn)
            result = conn.execute(text("UPDATE rasid_users SET role = :r WHERE user_id = :uid"),
                                  {"r": role, "uid": user_id})
        if result.rowcount == 0:
            return _admin_error("المستخدم مش موجود", 404)
        logger.info("ADMIN_ROLE_CHANGED user_id=%s role=%s by=%s", user_id, role, session.get("username"))
        return jsonify({"success": True, "message": "تم تغيير الصلاحية"}), 200
    except Exception as e:
        return server_error(e)
