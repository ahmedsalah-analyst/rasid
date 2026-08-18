"""
admin_panel.py — صفحة إدارة اليوزرات (app_users).

رابط سرّي (url_prefix = ADMIN_PANEL_SLUG)، معزولة عن نظام تسجيل الدخول العادي،
ومحمية بباسورد خاص بيها (session key منفصل: admin_authenticated).
"""
import json
import os
import secrets

import bcrypt
from flask import Blueprint, request, jsonify, session, send_from_directory

from core import (
    _db, ADMIN_DIR, ADMIN_PANEL_SLUG, ADMIN_PERMISSIONS, MIN_PASSWORD_LENGTH,
    _SYSTEM_TABLES, BASE_DIR, limiter, logger, _admin_error, _admin_authed,
    admin_required, db_required, render_versioned_page, validate_password_strength,
)

bp_admin = Blueprint("admin", __name__, url_prefix=f"/{ADMIN_PANEL_SLUG}")


# ── باسورد اللوحة: بيتخزّن كـ bcrypt hash (مش نص واضح) ──
#   الأولوية: متغير البيئة ADMIN_PANEL_PASSWORD (نص واضح، بنعمله hash في الذاكرة).
#   وإلا: ملف hash محلي (.admin_panel_password_hash). لو لقينا ملف نص واضح قديم
#   بنهاجره لـ hash ونمسح القديم. لو مفيش أي حاجة بنولّد باسورد عشوائي ونطبعه مرة واحدة.
from core import restrict_file_perms as _restrict_file_perms


def _load_admin_password_hash() -> bytes:
    env_pw = os.environ.get("ADMIN_PANEL_PASSWORD")
    if env_pw:
        return bcrypt.hashpw(env_pw.encode(), bcrypt.gensalt())

    hash_path = os.path.join(BASE_DIR, ".admin_panel_password_hash")
    old_path  = os.path.join(BASE_DIR, ".admin_panel_password")

    if os.path.exists(hash_path):
        _restrict_file_perms(hash_path)
        with open(hash_path, "rb") as f:
            h = f.read().strip()
            if h:
                return h

    # هجرة من ملف نص واضح قديم → hash + مسح القديم
    if os.path.exists(old_path):
        with open(old_path, "r", encoding="utf-8") as f:
            pw = f.read().strip()
        if pw:
            h = bcrypt.hashpw(pw.encode(), bcrypt.gensalt())
            with open(hash_path, "wb") as f:
                f.write(h)
            _restrict_file_perms(hash_path)
            try:
                os.remove(old_path)
            except Exception:
                pass
            logger.warning("ADMIN_PW: migrated plaintext file -> bcrypt hash; old file removed")
            return h

    # توليد باسورد جديد — يتطبع مرة واحدة في اللوج (احفظه)
    new_pw = secrets.token_urlsafe(14)
    h = bcrypt.hashpw(new_pw.encode(), bcrypt.gensalt())
    with open(hash_path, "wb") as f:
        f.write(h)
    _restrict_file_perms(hash_path)
    logger.warning("ADMIN_PANEL_PASSWORD generated (shown once, SAVE IT NOW): %s", new_pw)
    return h

ADMIN_PW_HASH = _load_admin_password_hash()

# ── قفل لوحة الأدمن بعد محاولات فاشلة (في الذاكرة — بيتصفّر مع الـ restart) ──
#   طبقتين: (1) قفل per-IP بعد 5 محاولات، (2) حاجز عام ضد تدوير الـ IPs.
_ADMIN_LOCK_THRESHOLD  = 5          # فشل per-IP قبل القفل
_ADMIN_LOCK_MINUTES    = 15         # مدة القفل per-IP
_ADMIN_GLOBAL_WINDOW   = 15 * 60    # نافذة الحاجز العام (ثواني)
_ADMIN_GLOBAL_MAX      = 20         # أقصى فشل إجمالي (كل الـ IPs) في النافذة قبل قفل اللوحة كلها
_admin_login_fails: dict = {}       # { ip: {"count": int, "until": epoch|None} }
_admin_global_fails: list = []      # [epoch, ...] لكل محاولة فاشلة


def _admin_ip_locked(ip):
    import time as _t
    now = _t.time()
    # (2) الحاجز العام: لو الفشل الإجمالي في النافذة تعدّى الحد → اللوحة كلها مقفولة
    recent = [t for t in _admin_global_fails if t > now - _ADMIN_GLOBAL_WINDOW]
    _admin_global_fails[:] = recent
    if len(recent) >= _ADMIN_GLOBAL_MAX:
        return int(_ADMIN_GLOBAL_WINDOW)       # قفل لباقي النافذة
    # (1) القفل per-IP
    rec = _admin_login_fails.get(ip)
    if rec and rec.get("until") and rec["until"] > now:
        return int(rec["until"] - now)         # ثواني متبقية على القفل
    return 0


def _admin_login_record_fail(ip):
    import time as _t
    now = _t.time()
    _admin_global_fails.append(now)
    rec = _admin_login_fails.get(ip) or {"count": 0, "until": None}
    rec["count"] += 1
    if rec["count"] >= _ADMIN_LOCK_THRESHOLD:
        rec["until"] = now + _ADMIN_LOCK_MINUTES * 60
        rec["count"] = 0
    _admin_login_fails[ip] = rec


def _admin_login_clear(ip):
    _admin_login_fails.pop(ip, None)


@bp_admin.route("/")
@limiter.exempt
def admin_panel_page():
    return render_versioned_page(ADMIN_DIR, "panel.html")


@bp_admin.route("/api/session")
@limiter.exempt
def admin_session():
    return jsonify({"authenticated": _admin_authed()}), 200


@bp_admin.route("/api/login", methods=["POST"])
@limiter.limit("10 per minute")
def admin_login():
    data = request.get_json(silent=True) or {}
    password = (data.get("password") or "").strip()
    ip = request.remote_addr
    locked = _admin_ip_locked(ip)
    if locked:
        mins = (locked // 60) + 1
        logger.warning("ADMIN_LOGIN_LOCKED ip=%s", ip)
        return _admin_error(f"اتقفلت مؤقتًا بسبب محاولات كتير غلط. جرّب بعد {mins} دقيقة.", 429)
    try:
        pw_ok = bool(password) and bcrypt.checkpw(password.encode(), ADMIN_PW_HASH)
    except Exception:
        pw_ok = False
    if not pw_ok:
        _admin_login_record_fail(ip)
        logger.warning("ADMIN_LOGIN_FAIL ip=%s", ip)
        return _admin_error("باسورد غلط", 401)
    _admin_login_clear(ip)
    session["admin_authenticated"] = True
    logger.info("ADMIN_LOGIN_OK ip=%s", ip)
    return jsonify({"success": True}), 200


@bp_admin.route("/api/logout", methods=["POST"])
@limiter.exempt
def admin_logout():
    session.pop("admin_authenticated", None)
    return jsonify({"success": True}), 200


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
@limiter.exempt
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
            conn.exec_driver_sql(
                "SET @app_user = %s, @app_user_id = NULL, @app_ip = %s, @app_batch = NULL",
                ("admin-panel", request.remote_addr),
            )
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
@limiter.exempt
@admin_required
@db_required
def admin_delete_user(user_id):
    try:
        engine = _db.get_engine()
        if engine is None:
            return _admin_error("تعذّر الاتصال بقاعدة البيانات", 503)
        from sqlalchemy import text
        with engine.begin() as conn:
            conn.exec_driver_sql(
                "SET @app_user = %s, @app_user_id = NULL, @app_ip = %s, @app_batch = NULL",
                ("admin-panel", request.remote_addr),
            )
            result = conn.execute(text("DELETE FROM app_users WHERE user_id = :uid"), {"uid": user_id})
        if result.rowcount == 0:
            return _admin_error("المستخدم مش موجود", 404)
        logger.info("ADMIN_USER_DELETED user_id=%s by_ip=%s", user_id, request.remote_addr)
        return jsonify({"success": True, "message": "تم حذف المستخدم"}), 200
    except Exception as e:
        return _admin_error(str(e), 500)


@bp_admin.route("/api/users/<int:user_id>/password", methods=["POST"])
@limiter.exempt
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
            conn.exec_driver_sql(
                "SET @app_user = %s, @app_user_id = NULL, @app_ip = %s, @app_batch = NULL",
                ("admin-panel", request.remote_addr),
            )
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
@limiter.exempt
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
            conn.exec_driver_sql(
                "SET @app_user = %s, @app_user_id = NULL, @app_ip = %s, @app_batch = NULL",
                ("admin-panel", request.remote_addr),
            )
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
@limiter.exempt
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
            conn.exec_driver_sql(
                "SET @app_user = %s, @app_user_id = NULL, @app_ip = %s, @app_batch = NULL",
                ("admin-panel", request.remote_addr),
            )
            result = conn.execute(text(
                "UPDATE app_users SET idle_exempt = :ie WHERE user_id = :uid"
            ), {"ie": idle_exempt, "uid": user_id})
        if result.rowcount == 0:
            return _admin_error("المستخدم مش موجود", 404)
        logger.info("ADMIN_IDLE_EXEMPT_SET user_id=%s val=%s", user_id, idle_exempt)
        return jsonify({"success": True, "message": "تم تحديث إعفاء الخمول"}), 200
    except Exception as e:
        return _admin_error(str(e), 500)


# ════════════════════════════════════════
#   عرض سجل التعديلات (audit_log) — بفلترة و pagination
# ════════════════════════════════════════
def _audit_table_exists(conn):
    from sqlalchemy import text
    return conn.execute(text(
        "SELECT COUNT(*) FROM INFORMATION_SCHEMA.TABLES "
        "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'audit_log'"
    )).scalar() > 0


@bp_admin.route("/api/audit/meta")
@limiter.exempt
@admin_required
@db_required
def admin_audit_meta():
    """قيم الفلاتر: الجداول والمستخدمين الموجودين فعلاً في السجل."""
    from sqlalchemy import text
    try:
        engine = _db.get_engine()
        if engine is None:
            return _admin_error("تعذّر الاتصال بقاعدة البيانات", 503)
        with engine.connect() as conn:
            if not _audit_table_exists(conn):
                return jsonify({"success": True, "tables": [], "users": [], "enabled": False}), 200
            tables = [r[0] for r in conn.execute(text(
                "SELECT DISTINCT table_name FROM audit_log ORDER BY table_name")).fetchall()]
            users = [r[0] for r in conn.execute(text(
                "SELECT DISTINCT changed_by FROM audit_log WHERE changed_by IS NOT NULL ORDER BY changed_by")).fetchall()]
        return jsonify({"success": True, "tables": tables, "users": users, "enabled": True}), 200
    except Exception as e:
        return _admin_error(str(e), 500)


@bp_admin.route("/api/audit")
@limiter.exempt
@admin_required
@db_required
def admin_audit():
    """سجلات الأوديت مع فلاتر (جدول/مستخدم/عملية/تاريخ) و pagination."""
    from sqlalchemy import text
    args = request.args
    table     = (args.get("table") or "").strip()
    user      = (args.get("user") or "").strip()
    operation = (args.get("operation") or "").strip().upper()
    date_from = (args.get("date_from") or "").strip()
    date_to   = (args.get("date_to") or "").strip()
    try:
        page = max(1, int(args.get("page", 1)))
    except (ValueError, TypeError):
        page = 1
    try:
        page_size = min(200, max(1, int(args.get("page_size", 50))))
    except (ValueError, TypeError):
        page_size = 50

    source = (args.get("source") or "").strip().lower()

    where, params = [], {}
    if table:
        where.append("table_name = :table"); params["table"] = table
    if user:
        where.append("changed_by LIKE :user"); params["user"] = f"%{user}%"
    if operation in ("INSERT", "UPDATE", "DELETE"):
        where.append("operation = :op"); params["op"] = operation
    if source in ("trigger", "app"):
        where.append("source = :source"); params["source"] = source
    if date_from:
        where.append("changed_at >= :dfrom"); params["dfrom"] = date_from
    if date_to:
        where.append("changed_at < DATE_ADD(:dto, INTERVAL 1 DAY)"); params["dto"] = date_to
    where_sql = ("WHERE " + " AND ".join(where)) if where else ""

    try:
        engine = _db.get_engine()
        if engine is None:
            return _admin_error("تعذّر الاتصال بقاعدة البيانات", 503)
        with engine.connect() as conn:
            if not _audit_table_exists(conn):
                return jsonify({"success": True, "items": [], "total": 0, "page": 1,
                                "pages": 0, "page_size": page_size, "enabled": False}), 200
            total = conn.execute(text(f"SELECT COUNT(*) FROM audit_log {where_sql}"), params).scalar()
            rows = conn.execute(text(
                f"SELECT id, table_name, operation, pk_value, changes, changed_by, changed_at, "
                f"source, status, rows_affected, ip_address, error_msg "
                f"FROM audit_log {where_sql} ORDER BY changed_at DESC, id DESC "
                f"LIMIT :limit OFFSET :offset"
            ), {**params, "limit": page_size, "offset": (page - 1) * page_size}).fetchall()

        items = []
        for r in rows:
            raw = r[4]
            if isinstance(raw, (dict, list)):
                changes = raw
            elif raw:
                try:
                    changes = json.loads(raw)
                except Exception:
                    changes = None
            else:
                changes = None
            items.append({
                "id": r[0], "table_name": r[1], "operation": r[2], "pk_value": r[3],
                "changes": changes, "changed_by": r[5],
                "changed_at": r[6].isoformat(sep=" ", timespec="seconds") if r[6] else None,
                "source": r[7], "status": r[8], "rows_affected": r[9],
                "ip_address": r[10], "error_msg": r[11],
            })
        return jsonify({"success": True, "items": items, "total": total, "page": page,
                        "page_size": page_size, "pages": (total + page_size - 1) // page_size,
                        "enabled": True}), 200
    except Exception as e:
        return _admin_error(str(e), 500)


# ════════════════════════════════════════
#   سلة المحذوفات (soft-delete: عرض + استرجاع)
# ════════════════════════════════════════
# whitelist: جدول الشغل -> (عمود المفتاح، عمود العرض). الأسماء ثابتة (مش من المستخدم)
# فآمنة ضد الـ SQL injection؛ قيمة المفتاح دايماً parametrized.
SOFT_DELETE_TABLES = {
    "المشاريع":       {"pk": "كود المشروع",        "label": "اسم المشروع"},
    "تحليل التكاليف": {"pk": "مسلسل",              "label": "شرح القيد"},
    "مركز التكلفة":   {"pk": "id",                 "label": "الملاحظات"},
    "شجرة الحسابات":  {"pk": "كود تفاصيل التكاليف", "label": "تفاصيل التكاليف"},
}


@bp_admin.route("/api/deleted-tables")
@limiter.exempt
@admin_required
def admin_deleted_tables():
    """قائمة الجداول اللي بتدعم الاسترجاع + عدد المحذوف في كل واحد."""
    from sqlalchemy import text
    engine = _db.get_engine()
    if engine is None:
        return _admin_error("تعذّر الاتصال بقاعدة البيانات", 503)
    out = []
    try:
        with engine.connect() as conn:
            for tbl in SOFT_DELETE_TABLES:
                try:
                    n = conn.execute(text(f"SELECT COUNT(*) FROM `{tbl}` WHERE is_deleted = 1")).scalar()
                except Exception:
                    n = None  # الجدول ممكن يكون اتغيّر اسمه/اتشال
                out.append({"table": tbl, "deleted_count": n})
        return jsonify({"success": True, "tables": out}), 200
    except Exception as e:
        return _admin_error(str(e), 500)


@bp_admin.route("/api/deleted")
@limiter.exempt
@admin_required
@db_required
def admin_deleted_rows():
    """صفوف محذوفة (is_deleted=1) لجدول شغل محدّد."""
    from sqlalchemy import text
    table = (request.args.get("table") or "").strip()
    meta = SOFT_DELETE_TABLES.get(table)
    if not meta:
        return _admin_error("جدول غير مدعوم للاسترجاع", 400)
    pk, label = meta["pk"], meta["label"]
    try:
        engine = _db.get_engine()
        if engine is None:
            return _admin_error("تعذّر الاتصال بقاعدة البيانات", 503)
        with engine.connect() as conn:
            rows = conn.execute(text(
                f"SELECT `{pk}` AS k, `{label}` AS lbl FROM `{table}` "
                f"WHERE is_deleted = 1 ORDER BY `{pk}` DESC LIMIT 500"
            )).fetchall()
        items = [{"pk": r[0], "label": (str(r[1])[:120] if r[1] is not None else "")} for r in rows]
        return jsonify({"success": True, "items": items, "pk": pk, "table": table}), 200
    except Exception as e:
        return _admin_error(str(e), 500)


@bp_admin.route("/api/restore", methods=["POST"])
@limiter.limit("30 per minute")
@admin_required
@db_required
def admin_restore():
    """استرجاع صف محذوف (is_deleted = 0)."""
    from sqlalchemy import text
    data = request.get_json(silent=True) or {}
    table = (data.get("table") or "").strip()
    pkval = data.get("pk")
    meta = SOFT_DELETE_TABLES.get(table)
    if not meta:
        return _admin_error("جدول غير مدعوم للاسترجاع", 400)
    if pkval is None or pkval == "":
        return _admin_error("مفتاح الصف مطلوب", 400)
    pk = meta["pk"]
    try:
        engine = _db.get_engine()
        if engine is None:
            return _admin_error("تعذّر الاتصال بقاعدة البيانات", 503)
        with engine.begin() as conn:
            try:  # نسب العملية في الأوديت
                conn.execute(text("SET @app_user = :u, @app_user_id = NULL, @app_ip = :ip, @app_batch = NULL"),
                             {"u": "admin-panel:restore", "ip": request.remote_addr})
            except Exception:
                pass
            res = conn.execute(text(f"UPDATE `{table}` SET is_deleted = 0 WHERE `{pk}` = :v"), {"v": pkval})
        logger.info("ADMIN_RESTORE table=%s pk=%s rows=%s", table, pkval, res.rowcount)
        return jsonify({"success": True, "restored": res.rowcount}), 200
    except Exception as e:
        return _admin_error(str(e), 500)
