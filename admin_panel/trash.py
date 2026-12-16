"""trash.py — سلة المحذوفات (soft-delete): كل جدول فيه is_deleted + عرض الصفوف المحذوفة + الاسترجاع."""
from . import bp_admin
from ._shared import *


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
            for tbl in soft_delete_tables():
                try:
                    n = conn.execute(text(f"SELECT COUNT(*) FROM `{tbl}` WHERE is_deleted = 1")).scalar()
                except Exception:
                    n = None  # الجدول ممكن يكون اتغيّر اسمه/اتشال
                out.append({"table": tbl, "deleted_count": n})
        return jsonify({"success": True, "tables": out}), 200
    except Exception as e:
        return _admin_error(str(e), 500)


def _qi(name):
    return "`" + str(name).replace("`", "``") + "`"


@bp_admin.route("/api/deleted")
@limiter.exempt
@admin_required
@db_required
def admin_deleted_rows():
    """صفوف محذوفة (is_deleted=1) لجدول شغل محدّد — كل صف ومعاه مفتاحه الكامل. العرض محدود
    بـ500 (الأحدث)؛ البحث q بيفلتر على السيرفر (المفتاح + الوصف) عشان القديم يوصل برضه."""
    from sqlalchemy import text
    table = (request.args.get("table") or "").strip()
    q = (request.args.get("q") or "").strip()
    meta = soft_delete_tables().get(table)
    if not meta:
        return _admin_error("جدول غير مدعوم للاسترجاع", 400)
    pk, label = meta["pk"], meta["label"]
    try:
        engine = _db.get_engine()
        if engine is None:
            return _admin_error("تعذّر الاتصال بقاعدة البيانات", 503)
        where, params = "is_deleted = 1", {}
        if q:
            searchable = pk + ([label] if label else [])
            where += " AND (" + " OR ".join(f"CAST({_qi(c)} AS CHAR) LIKE :q" for c in searchable) + ")"
            params["q"] = f"%{q}%"
        cols = pk + ([label] if label else [])
        with engine.connect() as conn:
            rows = conn.execute(text(
                f"SELECT {', '.join(_qi(c) for c in cols)} FROM {_qi(table)} WHERE {where} "
                f"ORDER BY {', '.join(_qi(c) + ' DESC' for c in pk)} LIMIT 500"), params).mappings().fetchall()
            total = conn.execute(text(f"SELECT COUNT(*) FROM {_qi(table)} WHERE is_deleted = 1")).scalar() or 0
        items = [{"pk": _db.key_of(dict(r), pk),
                  "label": (str(r[label])[:120] if label and r[label] is not None else "")} for r in rows]
        return jsonify({"success": True, "items": items, "pk": pk[0], "pk_cols": pk, "table": table,
                        "total": int(total), "shown": len(items), "q": q}), 200
    except Exception as e:
        return _admin_error(str(e), 500)


@bp_admin.route("/api/restore", methods=["POST"])
@limiter.limit("30 per minute")
@admin_required
@db_required
def admin_restore():
    """استرجاع صف/صفوف محذوفة (is_deleted = 0). يقبل pks (مصفوفة مفاتيح) أو pk (واحد)."""
    from data_entry.review import restore_rows
    data = request.get_json(silent=True) or {}
    table = (data.get("table") or "").strip()
    meta = soft_delete_tables().get(table)
    if not meta:
        return _admin_error("جدول غير مدعوم للاسترجاع", 400)
    keys = data.get("pks")
    if keys is None:
        keys = [data["pk"]] if data.get("pk") not in (None, "") else []
    keys = [k for k in keys if k not in (None, "")][:500]
    if not keys:
        return _admin_error("مفتاح الصف مطلوب", 400)
    try:
        engine = _db.get_engine()
        if engine is None:
            return _admin_error("تعذّر الاتصال بقاعدة البيانات", 503)
        with engine.begin() as conn:
            set_audit_actor(conn, session.get("username"), session.get("user_id"), request.remote_addr)
            n = restore_rows(conn, table, meta["pk"], keys)
        logger.info("ADMIN_RESTORE table=%s requested=%s restored=%s", table, len(keys), n)
        return jsonify({"success": True, "restored": n, "requested": len(keys)}), 200
    except _db.RowKeyError as e:
        return _admin_error(str(e), 400)
    except Exception as e:
        return _admin_error(str(e), 500)
