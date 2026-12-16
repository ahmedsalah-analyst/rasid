"""data_entry/tableedit.py — تصفّح صفوف الجدول الحقيقي وتعديل/حذف صف واحد.

مفتاح الصف = كل أعمدة الـ Primary Key. الصفوف بترجع ومعاها "_key" (قيمة واحدة أو
{عمود: قيمة})، والتعديل والحذف بيبعتوا نفس القيمة دي.

حماية التعديل المتزامن: الواجهة بتبعت القيم الأصلية اللي اتعرضت ("original")، ولو
الصف اتغيّر في القاعدة من ساعتها التعديل بيترفض (409) بدل ما يمسح تعديل حد تاني.

الحذف: لو الجدول فيه is_deleted → حذف قابل للاسترجاع. لو مفيهوش → الحذف نهائي ولازم
الواجهة تبعت "permanent": true بعد ما المستخدم يأكّد. أي فشل في قراءة بنية الجدول
بيوقف الحذف (عمره ما بيتحوّل لحذف نهائي من غير قصد).
"""
import uuid

from flask import request, jsonify, g
from sqlalchemy import text

import core
from core import _db, limiter, _ce_error, login_required, db_required, require_table_action
from . import bp_data
from core import server_error
from ._shared import (_DATE_TYPES, _editable_columns, _fetch_row, _filter_where, _has_audit_triggers,
                      _normalize_enum_values, _set_audit_session, _write_app_audit)


def _same(a, b) -> bool:
    """مقارنة قيمة الصف الحالية بالقيمة اللي الواجهة شافتها (كنص بعد التطبيع)."""
    a, b = core.json_safe(a), b
    if a is None or a == "":
        return b in (None, "")
    if b is None:
        return False
    sa, sb = str(a), str(b)
    if sa == sb:
        return True
    try:
        return float(sa) == float(sb)
    except ValueError:
        pass
    # تواريخ: '2026-01-10T00:00:00' مقابل '2026-01-10'
    return sa.replace("T00:00:00", "") == sb.replace("T00:00:00", "")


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
        pk = _db.get_primary_key_columns(table)
        with engine.connect() as conn:
            real_cols, col_type, where, params = _filter_where(conn, table)
            sort = (request.args.get("sort") or "").strip()
            sdir = "DESC" if (request.args.get("sdir") or "").lower() == "desc" else "ASC"
            if sort in real_cols:
                order = f" ORDER BY {_db.q(sort)} {sdir}"
            elif pk:
                order = " ORDER BY " + ", ".join(f"{_db.q(c)} DESC" for c in pk)
            else:
                order = ""
            total = conn.execute(text(f"SELECT COUNT(*) FROM {_db.q(table)}{where}"), params).scalar() or 0
            params2 = dict(params, lim=page_size, off=(page - 1) * page_size)
            res = conn.execute(text(f"SELECT * FROM {_db.q(table)}{where}{order} LIMIT :lim OFFSET :off"), params2)
            colnames = list(res.keys())
            rows = []
            for r in res:
                rec = {c: (None if core.pd.isna(v) else core.json_safe(v)) for c, v in zip(colnames, r)}
                if pk:
                    rec["_key"] = _db.key_of(rec, pk)
                rows.append(rec)
        return jsonify({"success": True, "columns": colnames, "rows": rows,
                        "pk": pk[0] if pk else None, "pk_cols": pk,
                        "date_cols": [c for c in real_cols if col_type[c] in _DATE_TYPES],
                        "total": int(total), "page": page, "page_size": page_size,
                        "pages": (int(total) + page_size - 1) // page_size}), 200
    except Exception as e:
        return server_error(e)


@bp_data.route("/api/table-editcols")
@limiter.exempt
@login_required
@db_required
@require_table_action("view", source="args", need_sheet=False)
def api_table_editcols():
    """الأعمدة القابلة للتعديل + أعمدة المفتاح + هل الحذف قابل للاسترجاع."""
    table = g.ce_table
    try:
        editable, _auto = _editable_columns(table)
        pk = _db.get_primary_key_columns(table)
        return jsonify({"success": True, "pk": pk[0] if pk else None, "pk_cols": pk,
                        "editable": [c for c in editable if c not in pk],
                        "soft_delete": "is_deleted" in _db.get_table_columns(table)}), 200
    except Exception as e:
        return server_error(e)


@bp_data.route("/api/update-row", methods=["POST"])
@limiter.limit("60 per minute")
@login_required
@db_required
@require_table_action("write", source="json", need_sheet=False,
                      deny_msg="مش مسموحلك تعدّل بيانات الجدول ده")
def api_update_row():
    """تعديل صف واحد بمفتاحه الكامل. "original" = القيم اللي المستخدم شافها قبل التعديل."""
    table = g.ce_table
    data = request.get_json(silent=True) or {}
    key = data.get("pk")
    values = data.get("values") or {}
    original = data.get("original")
    if not isinstance(values, dict) or not values:
        return _ce_error("مفيش قيم للتعديل")
    engine = _db.get_engine()
    if engine is None:
        return _ce_error("لا يوجد اتصال بقاعدة البيانات", 503)
    try:
        pk = _db.get_primary_key_columns(table)
        if not pk:
            return _ce_error("الجدول ده مفيهوش Primary Key — التعديل مش مدعوم", 400)
        _db.key_where(pk, key)   # يتأكد إن المفتاح كامل قبل أي حاجة
        editable, _auto = _editable_columns(table)
        editable_set = set(editable) - set(pk)
        clean = {k: (None if v == "" else v) for k, v in values.items() if k in editable_set}
        _normalize_enum_values(table, clean)
        if not clean:
            return _ce_error("مفيش أعمدة صالحة للتعديل")
        bid = str(uuid.uuid4())
        has_trg = _has_audit_triggers(table)
        where, wparams = _db.key_where(pk, key)
        sets, params = [], dict(wparams)
        for i, (col, val) in enumerate(clean.items()):
            sets.append(f"{_db.q(col)} = :p{i}")
            params[f"p{i}"] = val
        with engine.begin() as conn:
            _set_audit_session(conn, bid)
            old = _fetch_row(conn, table, pk, key, lock=True)
            if old is None:
                return _ce_error("الصف ده مش موجود (ممكن يكون اتحذف)", 404)
            if isinstance(original, dict):
                changed = [c for c in clean if c in original and not _same(old.get(c), original[c])]
                if changed:
                    return jsonify({"success": False, "conflict": True, "columns": changed,
                                    "message": "حد تاني عدّل الصف ده بعد ما فتحته — حدّث الصفحة وراجع قبل ما تحفظ. "
                                               f"(الأعمدة: {', '.join(changed)})"}), 409
            res = conn.execute(text(f"UPDATE {_db.q(table)} SET {', '.join(sets)} WHERE {where}"), params)
            if has_trg:
                _write_app_audit(conn, table, "UPDATE", None, None, res.rowcount, bid)
            else:
                changes = {c: {"old": old.get(c), "new": clean[c]} for c in clean}
                _write_app_audit(conn, table, "UPDATE", _db.key_to_text(key, pk), changes, res.rowcount, bid)
        return jsonify({"success": True, "updated": res.rowcount}), 200
    except _db.RowKeyError as e:
        return _ce_error(str(e), 400)
    except Exception as e:
        return _ce_error(_db._friendly_row_error(e), 500)


@bp_data.route("/api/delete-row", methods=["POST"])
@limiter.limit("60 per minute")
@login_required
@db_required
@require_table_action("delete", source="json", need_sheet=False, check_delete=False,
                      deny_msg="مش مسموحلك تحذف بيانات من الجدول ده")
def api_delete_row():
    """حذف صف واحد بمفتاحه الكامل — قابل للاسترجاع لو الجدول فيه is_deleted، وإلا نهائي بتأكيد صريح."""
    table = g.ce_table
    data = request.get_json(silent=True) or {}
    key = data.get("pk")
    engine = _db.get_engine()
    if engine is None:
        return _ce_error("لا يوجد اتصال بقاعدة البيانات", 503)
    try:
        info = _db.table_info(table)   # MetadataError → 500، مفيش حذف خالص
        pk = info["pk"]
        if not pk:
            return _ce_error("الجدول ده مفيهوش Primary Key — الحذف مش مدعوم", 400)
        where, wparams = _db.key_where(pk, key)
        soft = "is_deleted" in info["meta"]
        if not soft and data.get("permanent") is not True:
            return jsonify({"success": False, "needs_confirmation": True,
                            "message": "الجدول ده مفيهوش حذف قابل للاسترجاع — الحذف هيبقى نهائي. "
                                       "أكّد الحذف النهائي، أو اطلب من الأدمن يفعّل الحذف القابل للاسترجاع."}), 409
        bid = str(uuid.uuid4())
        has_trg = _has_audit_triggers(table)
        with engine.begin() as conn:
            _set_audit_session(conn, bid)
            old = _fetch_row(conn, table, pk, key, lock=True) or {}
            if soft:
                res = conn.execute(text(f"UPDATE {_db.q(table)} SET `is_deleted` = 1 WHERE {where}"), wparams)
            else:
                res = conn.execute(text(f"DELETE FROM {_db.q(table)} WHERE {where}"), wparams)
            ktext = _db.key_to_text(key, pk)
            if has_trg:
                _write_app_audit(conn, table, "DELETE", None, None, res.rowcount, bid)
            elif soft:
                _write_app_audit(conn, table, "UPDATE", ktext, {"is_deleted": {"old": 0, "new": 1}}, res.rowcount, bid)
            else:
                changes = {c: {"old": v, "new": None} for c, v in old.items()}
                _write_app_audit(conn, table, "DELETE", ktext, changes, res.rowcount, bid)
        return jsonify({"success": True, "deleted": res.rowcount, "soft": soft}), 200
    except _db.RowKeyError as e:
        return _ce_error(str(e), 400)
    except _db.MetadataError as e:
        return _ce_error(str(e), 503)
    except Exception as e:
        return _ce_error(_db._friendly_row_error(e), 500)
