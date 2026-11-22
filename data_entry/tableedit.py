"""data_entry/tableedit.py — routes (نفس الـURLs، تقسيم داخلي)."""
import io, json, os, tempfile, uuid
from flask import request, jsonify, session, g, send_file
from sqlalchemy import text
import core, reports
from core import (_db, limiter, logger, _ce_error,
    login_required, db_required, require_table_action, _filter_allowed_tables)
from . import bp_data
from ._shared import *   # noqa: F401,F403 (helpers + constants)

@bp_data.route("/api/table-rows")
@limiter.exempt
@login_required
@db_required
@require_table_action("view", source="args", need_sheet=False)
def api_table_rows():
    """صفحة من صفوف الجدول الحقيقي + بحث عام/بعمود + مدى تاريخ + ترتيب (بتفلتر is_deleted)."""
    table = g.ce_table
    try:
        page = max(1, int(request.args.get("page", 1)))
    except (ValueError, TypeError):
        page = 1
    page_size = 50
    engine = _db.get_engine()
    if engine is None:
        return _ce_error("لا يوجد اتصال بقاعدة البيانات", 503)
    try:
        with engine.connect() as conn:
            real_cols, col_type, where, params = _filter_where(conn, table)
        sort = (request.args.get("sort") or "").strip()
        sdir = "DESC" if (request.args.get("sdir") or "").lower() == "desc" else "ASC"
        pk = _db.get_primary_key(table)
        if sort in real_cols:
            order = f" ORDER BY `{sort}` {sdir}"
        elif pk:
            order = f" ORDER BY `{pk}` DESC"
        else:
            order = ""

        with engine.connect() as conn:
            total = conn.execute(text(f"SELECT COUNT(*) FROM `{table}`{where}"), params).scalar() or 0
            params2 = dict(params, lim=page_size, off=(page - 1) * page_size)
            res = conn.execute(text(f"SELECT * FROM `{table}`{where}{order} LIMIT :lim OFFSET :off"), params2)
            colnames = list(res.keys())
            rows = []
            for r in res:
                rec = {}
                for c, v in zip(colnames, r):
                    rec[c] = None if core.pd.isna(v) else reports._json_safe(v)
                rows.append(rec)
        return jsonify({"success": True, "columns": colnames, "rows": rows,
                        "pk": pk, "date_cols": [c for c in real_cols if col_type[c] in _DATE_TYPES],
                        "total": int(total), "page": page, "page_size": page_size,
                        "pages": (int(total) + page_size - 1) // page_size}), 200
    except Exception as e:
        return _ce_error(str(e), 500)


@bp_data.route("/api/table-editcols")
@limiter.exempt
@login_required
@db_required
@require_table_action("view", source="args", need_sheet=False)
def api_table_editcols():
    """قائمة الأعمدة القابلة للتعديل + الـpk (للمحرّر المباشر)."""
    table = g.ce_table
    try:
        editable, _auto = _editable_columns(table)
        return jsonify({"success": True, "pk": _db.get_primary_key(table),
                        "editable": editable}), 200
    except Exception as e:
        return _ce_error(str(e), 500)


@bp_data.route("/api/update-row", methods=["POST"])
@limiter.limit("60 per minute")
@login_required
@db_required
@require_table_action("write", source="json", need_sheet=False,
                      deny_msg="مش مسموحلك تعدّل بيانات الجدول ده")
def api_update_row():
    """تعديل صف واحد بالـPrimary Key (يكتب فقط الأعمدة القابلة للتعديل)."""
    table = g.ce_table
    data = request.get_json(silent=True) or {}
    pkval = data.get("pk")
    values = data.get("values") or {}
    if pkval is None or pkval == "":
        return _ce_error("مفتاح الصف مطلوب")
    if not isinstance(values, dict) or not values:
        return _ce_error("مفيش قيم للتعديل")
    pk = _db.get_primary_key(table)
    if not pk:
        return _ce_error("الجدول ده مفيهوش Primary Key — التعديل مش مدعوم", 400)
    editable, _auto = _editable_columns(table)
    editable_set = set(editable)
    clean = {k: (None if v == "" else v) for k, v in values.items() if k in editable_set and k != pk}
    _normalize_enum_values(table, clean)   # ينضّف قيم ENUM (تطويل/مسافات/حالة الأحرف)
    if not clean:
        return _ce_error("مفيش أعمدة صالحة للتعديل")
    engine = _db.get_engine()
    if engine is None:
        return _ce_error("لا يوجد اتصال بقاعدة البيانات", 503)
    try:
        bid = str(uuid.uuid4())
        has_trg = _has_audit_triggers(table)
        sets, params = [], {"pkv": pkval}
        for i, (col, val) in enumerate(clean.items()):
            p = f"p{i}"
            sets.append(f"`{col}` = :{p}")
            params[p] = val
        with engine.begin() as conn:
            _set_audit_session(conn, bid)
            old = _fetch_row(conn, table, pk, pkval) or {}
            res = conn.execute(text(f"UPDATE `{table}` SET {', '.join(sets)} WHERE `{pk}` = :pkv"), params)
            # تسجيل ذاتي في audit — تفصيلي للجداول من غير triggers، وملخّص للي عليها triggers
            if has_trg:
                _write_app_audit(conn, table, "UPDATE", None, None, res.rowcount, bid)
            else:
                changes = {c: {"old": old.get(c), "new": clean[c]} for c in clean}
                _write_app_audit(conn, table, "UPDATE", pkval, changes, res.rowcount, bid)
        if res.rowcount:
            reports._reports_refresh_after_write()
        return jsonify({"success": True, "updated": res.rowcount}), 200
    except Exception as e:
        return _ce_error(str(e), 500)


@bp_data.route("/api/delete-row", methods=["POST"])
@limiter.limit("60 per minute")
@login_required
@db_required
@require_table_action("delete", source="json", need_sheet=False, check_delete=False,
                      deny_msg="مش مسموحلك تحذف بيانات من الجدول ده")
def api_delete_row():
    """حذف صف واحد بالـPrimary Key — ناعم (is_deleted=1) لو مدعوم، وإلا حذف نهائي."""
    table = g.ce_table
    data = request.get_json(silent=True) or {}
    pkval = data.get("pk")
    if pkval is None or pkval == "":
        return _ce_error("مفتاح الصف مطلوب")
    pk = _db.get_primary_key(table)
    if not pk:
        return _ce_error("الجدول ده مفيهوش Primary Key — الحذف مش مدعوم", 400)
    soft = "is_deleted" in _db.get_table_columns(table)
    engine = _db.get_engine()
    if engine is None:
        return _ce_error("لا يوجد اتصال بقاعدة البيانات", 503)
    try:
        bid = str(uuid.uuid4())
        has_trg = _has_audit_triggers(table)
        with engine.begin() as conn:
            _set_audit_session(conn, bid)
            old = _fetch_row(conn, table, pk, pkval) or {}
            if soft:
                res = conn.execute(text(f"UPDATE `{table}` SET `is_deleted` = 1 WHERE `{pk}` = :v"), {"v": pkval})
            else:
                res = conn.execute(text(f"DELETE FROM `{table}` WHERE `{pk}` = :v"), {"v": pkval})
            # تسجيل ذاتي في audit
            if has_trg:
                _write_app_audit(conn, table, "DELETE", None, None, res.rowcount, bid)
            elif soft:
                _write_app_audit(conn, table, "UPDATE", pkval, {"is_deleted": {"old": 0, "new": 1}}, res.rowcount, bid)
            else:
                changes = {c: {"old": v, "new": None} for c, v in old.items()}
                _write_app_audit(conn, table, "DELETE", pkval, changes, res.rowcount, bid)
        if res.rowcount:
            reports._reports_refresh_after_write()
        return jsonify({"success": True, "deleted": res.rowcount, "soft": soft}), 200
    except Exception as e:
        return _ce_error(str(e), 500)

