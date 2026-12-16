"""audit.py — عرض سجل التعديلات (rasid_audit_log) بفلترة (جدول/مستخدم/عملية/مصدر/تاريخ) و pagination."""
from . import bp_admin
from ._shared import *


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
                "SELECT DISTINCT table_name FROM rasid_audit_log ORDER BY table_name")).fetchall()]
            users = [r[0] for r in conn.execute(text(
                "SELECT DISTINCT changed_by FROM rasid_audit_log WHERE changed_by IS NOT NULL ORDER BY changed_by")).fetchall()]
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
    q      = (args.get("q") or "").strip()            # بحث عام على كل الداتا (مش الصفحة بس)

    # الفرز — server-side على كل الداتا. أسماء الأعمدة allowlist (مفيش SQL injection).
    _SORT_COLS = {"id", "table_name", "operation", "pk_value", "changed_by",
                  "changed_at", "source", "status", "rows_affected", "ip_address"}
    sort = (args.get("sort") or "changed_at").strip()
    if sort not in _SORT_COLS:
        sort = "changed_at"
    direction = "ASC" if (args.get("dir", "desc").strip().lower() == "asc") else "DESC"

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
    if q:
        where.append("(table_name LIKE :q OR IFNULL(changed_by,'') LIKE :q "
                     "OR CAST(pk_value AS CHAR) LIKE :q OR operation LIKE :q "
                     "OR IFNULL(error_msg,'') LIKE :q OR IFNULL(ip_address,'') LIKE :q)")
        params["q"] = f"%{q}%"
    where_sql = ("WHERE " + " AND ".join(where)) if where else ""
    order_sql = f"ORDER BY {sort} {direction}, id DESC"

    try:
        engine = _db.get_engine()
        if engine is None:
            return _admin_error("تعذّر الاتصال بقاعدة البيانات", 503)
        with engine.connect() as conn:
            if not _audit_table_exists(conn):
                return jsonify({"success": True, "items": [], "total": 0, "page": 1,
                                "pages": 0, "page_size": page_size, "enabled": False}), 200
            total = conn.execute(text(f"SELECT COUNT(*) FROM rasid_audit_log {where_sql}"), params).scalar()
            rows = conn.execute(text(
                f"SELECT id, table_name, operation, pk_value, changes, changed_by, changed_at, "
                f"source, status, rows_affected, ip_address, error_msg "
                f"FROM rasid_audit_log {where_sql} {order_sql} "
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
                "changed_at": r[6].strftime("%d/%m/%Y %H:%M:%S") if r[6] else None,
                "source": r[7], "status": r[8], "rows_affected": r[9],
                "ip_address": r[10], "error_msg": r[11],
            })
        return jsonify({"success": True, "items": items, "total": total, "page": page,
                        "page_size": page_size, "pages": (total + page_size - 1) // page_size,
                        "enabled": True}), 200
    except Exception as e:
        return _admin_error(str(e), 500)
