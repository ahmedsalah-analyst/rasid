"""trash.py — سلة المحذوفات (soft-delete): قائمة الجداول المدعومة + عرض الصفوف المحذوفة + الاسترجاع."""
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
    """صفوف محذوفة (is_deleted=1) لجدول شغل محدّد. العرض محدود بـ500 (الأحدث)؛
    البحث الاختياري q بيفلتر على السيرفر (المفتاح + الوصف) عشان الصفوف القديمة
    اللي بره الـ500 توصل برضه — جزئي (LIKE %q%)."""
    from sqlalchemy import text
    table = (request.args.get("table") or "").strip()
    q = (request.args.get("q") or "").strip()
    meta = SOFT_DELETE_TABLES.get(table)
    if not meta:
        return _admin_error("جدول غير مدعوم للاسترجاع", 400)
    # pk/label أسماء ثابتة من SOFT_DELETE_TABLES (مش إدخال مستخدم) → آمنة بين backticks؛
    # قيمة البحث نفسها parametrized (:q) ضد الحقن.
    pk, label = meta["pk"], meta["label"]
    try:
        engine = _db.get_engine()
        if engine is None:
            return _admin_error("تعذّر الاتصال بقاعدة البيانات", 503)
        where = "is_deleted = 1"
        params = {}
        if q:
            where += f" AND (CAST(`{pk}` AS CHAR) LIKE :q OR CAST(`{label}` AS CHAR) LIKE :q)"
            params["q"] = f"%{q}%"
        with engine.connect() as conn:
            rows = conn.execute(text(
                f"SELECT `{pk}` AS k, `{label}` AS lbl FROM `{table}` "
                f"WHERE {where} ORDER BY `{pk}` DESC LIMIT 500"
            ), params).fetchall()
            total = conn.execute(text(
                f"SELECT COUNT(*) FROM `{table}` WHERE is_deleted = 1"
            )).scalar() or 0
        items = [{"pk": r[0], "label": (str(r[1])[:120] if r[1] is not None else "")} for r in rows]
        return jsonify({"success": True, "items": items, "pk": pk, "table": table,
                        "total": int(total), "shown": len(items), "q": q}), 200
    except Exception as e:
        return _admin_error(str(e), 500)


@bp_admin.route("/api/restore", methods=["POST"])
@limiter.limit("30 per minute")
@admin_required
@db_required
def admin_restore():
    """استرجاع صف/صفوف محذوفة (is_deleted = 0). يقبل pks (مصفوفة) أو pk (واحد — توافق خلفي)."""
    from sqlalchemy import text, bindparam
    data = request.get_json(silent=True) or {}
    table = (data.get("table") or "").strip()
    meta = SOFT_DELETE_TABLES.get(table)
    if not meta:
        return _admin_error("جدول غير مدعوم للاسترجاع", 400)
    # اجمع المفاتيح: pks (مصفوفة) أو pk (واحد) — من غير فاضي/تكرار، حد أقصى 500 (زي حد العرض)
    pks = parse_pks(data)
    if not pks:
        return _admin_error("مفتاح الصف مطلوب", 400)
    pk = meta["pk"]
    try:
        engine = _db.get_engine()
        if engine is None:
            return _admin_error("تعذّر الاتصال بقاعدة البيانات", 503)
        with engine.begin() as conn:
            set_audit_actor(conn, "admin-panel:restore", ip=request.remote_addr)  # نسب العملية في الأوديت
            # is_deleted = 1 في الشرط: لو صف اترجّع قبل كده (أدمن تاني) مبيتحسبش في rowcount
            stmt = text(
                f"UPDATE `{table}` SET is_deleted = 0 WHERE `{pk}` IN :vals AND is_deleted = 1"
            ).bindparams(bindparam("vals", expanding=True))
            res = conn.execute(stmt, {"vals": pks})
        logger.info("ADMIN_RESTORE table=%s count=%s rows=%s", table, len(pks), res.rowcount)
        # استرجاع صفوف في مركز التكلفة/تحليل التكاليف بيغيّر مطابقة القيود → نبطّل كاشها
        if table in ("مركز التكلفة", "تحليل التكاليف"):
            try:
                import reconcile
                reconcile.invalidate("admin-restore")
            except Exception:
                pass
        return jsonify({"success": True, "restored": res.rowcount, "requested": len(pks)}), 200
    except Exception as e:
        return _admin_error(str(e), 500)
