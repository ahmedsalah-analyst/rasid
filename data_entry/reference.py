"""data_entry/reference.py — «إدارة القوائم المرجعية».

جداول الـlookup الصغيرة (الوحدة، نوع اليومية، العملة… إلخ) اتشالت من قوايم اختيار
الجداول في data-entry، وبتتدار من هنا بشاشة مستقلة. الوصول للأدمن + المحرّر (editor)
حسب الدور — مش حسب whitelist المستخدم، لأن دي قوايم عامّة.

ملاحظات أمان/سلامة بيانات:
- الجداول الرئيسية بتخزّن قيمة الـlookup كنص متكرّر (denormalized) مش FK، فـ:
  • حذف قيمة مستخدمة → ممنوع (بيدّي عدد الصفوف + تصدير xlsx بيها).
  • تعديل (rename) قيمة مستخدمة → cascade: بيحدّث الاسم في القائمة + كل الصفوف
    المرتبطة في معاملة واحدة، مع تسجيل أوديت لكل جدول اتمسّ.
"""
import io
import uuid
from flask import request, jsonify, session, send_file
from sqlalchemy import text
import core, reports
from core import _db, limiter, logger, _ce_error, login_required, db_required
from . import bp_data
from ._shared import (LOOKUP_MAP, _editable_columns, _has_audit_triggers,
                      _set_audit_session, _write_app_audit, _friendly_db_error)


# ── خريطة عكسية: جدول مرجعي ← (عمود id، عمود الاسم، الجداول اللي بتستهلكه) ──
def _ref_meta(ref):
    """يرجّع (id_col, label_col, consumers) من LOOKUP_MAP.
    consumers: [{main, id_col, text_col}] — id_col عمود الكود في الجدول الرئيسي،
    text_col عمود النص المتكرّر (أو None لو الجدول بيخزّن الكود بس)."""
    id_col = label_col = None
    consumers = []
    for main, specs in LOOKUP_MAP.items():
        for s in specs:
            if s.get("lk") == ref:
                id_col = s.get("lk_id")
                label_col = s.get("lk_label")
                consumers.append({"main": main, "id_col": s.get("id"),
                                  "text_col": s.get("text")})
    return id_col, label_col, consumers


def _ref_guard(table):
    """بوابة الشاشة: دور admin/editor + الجدول لازم يكون مرجعي. يرجّع رد خطأ أو None."""
    if session.get("permissions") not in ("admin", "editor"):
        return _ce_error("مش مسموح — الشاشة دي للأدمن والمحرّر بس", 403)
    if table not in core.REFERENCE_TABLES:
        return _ce_error("الجدول ده مش قائمة مرجعية", 400)
    return None


def _usage_cond(c, has_text):
    """شرط المطابقة لصف مستهلك: بالكود، أو بالكود/النص للجداول اللي بتخزّن نص متكرّر.
    (بعض الصفوف بتبقى نص من غير كود — لازم تتحسب كمان)."""
    idcol, tcol = c["id_col"], c["text_col"]
    if tcol and has_text:
        return f"(`{idcol}` = :v OR `{tcol}` = :lbl)"
    return f"`{idcol}` = :v"


def _usage_breakdown(conn, ref, idval, label=None):
    """عدد الصفوف اللي بتستخدم قيمة الـlookup (بالكود أو النص) في كل جدول مستهلك.
    يرجّع (total, [{main, count}]). بيتجاهل الصفوف المحذوفة (is_deleted=1)."""
    _idc, _lbl, consumers = _ref_meta(ref)
    total = 0
    rows = []
    for c in consumers:
        main = c["main"]
        try:
            cols = {x.lower() for x in _db.get_table_columns(main)}
        except Exception:
            cols = set()
        soft = " AND `is_deleted` = 0" if "is_deleted" in cols else ""
        cond = _usage_cond(c, label is not None)
        params = {"v": idval}
        if label is not None and c["text_col"]:
            params["lbl"] = label
        n = conn.execute(text(
            f"SELECT COUNT(*) FROM `{main}` WHERE {cond}{soft}"
        ), params).scalar() or 0
        n = int(n)
        if n:
            rows.append({"main": main, "count": n})
            total += n
    return total, rows


# ════════════════════════════════════════════════════════════
@bp_data.route("/api/reference/tables")
@limiter.exempt
@login_required
@db_required
def ref_tables():
    """قائمة الجداول المرجعية + عدد صفوف كل واحد (للأدمن/المحرّر)."""
    if session.get("permissions") not in ("admin", "editor"):
        return _ce_error("مش مسموح — الشاشة دي للأدمن والمحرّر بس", 403)
    engine = _db.get_engine()
    if engine is None:
        return _ce_error("لا يوجد اتصال بقاعدة البيانات", 503)
    out = []
    try:
        all_tables = set(_db.get_all_tables())
        with engine.connect() as conn:
            for t in sorted(core.REFERENCE_TABLES):
                if t not in all_tables:
                    continue
                cnt = conn.execute(text(f"SELECT COUNT(*) FROM `{t}`")).scalar() or 0
                out.append({"name": t, "count": int(cnt)})
        return jsonify({"success": True, "tables": out}), 200
    except Exception as e:
        return _ce_error(str(e), 500)


@bp_data.route("/api/reference/rows")
@limiter.exempt
@login_required
@db_required
def ref_rows():
    """صفوف جدول مرجعي كاملة + عمود المفتاح/الاسم + الأعمدة القابلة للتعديل."""
    table = (request.args.get("table") or "").strip()
    guard = _ref_guard(table)
    if guard:
        return guard
    engine = _db.get_engine()
    if engine is None:
        return _ce_error("لا يوجد اتصال بقاعدة البيانات", 503)
    id_col, label_col, _c = _ref_meta(table)
    try:
        editable, _auto = _editable_columns(table)
        order = f" ORDER BY `{label_col}`" if label_col else ""
        with engine.connect() as conn:
            res = conn.execute(text(f"SELECT * FROM `{table}`{order}"))
            colnames = list(res.keys())
            rows = []
            for r in res:
                rec = {}
                for c, v in zip(colnames, r):
                    rec[c] = None if core.pd.isna(v) else reports._json_safe(v)
                rows.append(rec)
        return jsonify({"success": True, "table": table, "columns": colnames,
                        "rows": rows, "id_col": id_col, "label_col": label_col,
                        "editable": editable}), 200
    except Exception as e:
        return _ce_error(str(e), 500)


@bp_data.route("/api/reference/insert", methods=["POST"])
@limiter.limit("60 per minute")
@login_required
@db_required
def ref_insert():
    """إضافة صف جديد لجدول مرجعي (الكود التلقائي بيتحطّ من القاعدة لو auto_increment)."""
    data = request.get_json(silent=True) or {}
    table = (data.get("table") or "").strip()
    guard = _ref_guard(table)
    if guard:
        return guard
    values = data.get("values") or {}
    clean = {k: v for k, v in values.items() if v not in (None, "")}
    if not clean:
        return _ce_error("املأ حقل واحد على الأقل")
    df = core.pd.DataFrame([clean])
    from ._shared import _run_df_write
    return _run_df_write(_db.upload_dataframe_to_table, df, table, "created_by")


@bp_data.route("/api/reference/usage", methods=["POST"])
@limiter.exempt
@login_required
@db_required
def ref_usage():
    """عدد استخدام قيمة مرجعية (قبل الحذف/التعديل) + تفصيل لكل جدول + الاسم الحالي."""
    data = request.get_json(silent=True) or {}
    table = (data.get("table") or "").strip()
    guard = _ref_guard(table)
    if guard:
        return guard
    idval = data.get("id")
    if idval is None or idval == "":
        return _ce_error("مفتاح الصف مطلوب")
    id_col, label_col, _c = _ref_meta(table)
    engine = _db.get_engine()
    if engine is None:
        return _ce_error("لا يوجد اتصال بقاعدة البيانات", 503)
    try:
        with engine.connect() as conn:
            label = conn.execute(text(
                f"SELECT `{label_col}` FROM `{table}` WHERE `{id_col}` = :v"
            ), {"v": idval}).scalar()
            total, rows = _usage_breakdown(conn, table, idval,
                                           None if label is None else str(label))
        return jsonify({"success": True, "count": total, "breakdown": rows,
                        "label": ("" if label is None else str(label))}), 200
    except Exception as e:
        return _ce_error(str(e), 500)


@bp_data.route("/api/reference/update", methods=["POST"])
@limiter.limit("60 per minute")
@login_required
@db_required
def ref_update():
    """تعديل صف مرجعي. لو اتغيّر الاسم وهو مستخدم → cascade: يحدّث النص المتكرّر
    في كل الصفوف المرتبطة (بالكود) في معاملة واحدة + أوديت لكل جدول."""
    data = request.get_json(silent=True) or {}
    table = (data.get("table") or "").strip()
    guard = _ref_guard(table)
    if guard:
        return guard
    idval = data.get("id")
    values = data.get("values") or {}
    if idval is None or idval == "":
        return _ce_error("مفتاح الصف مطلوب")
    if not isinstance(values, dict) or not values:
        return _ce_error("مفيش قيم للتعديل")
    id_col, label_col, consumers = _ref_meta(table)
    editable, _auto = _editable_columns(table)
    editable_set = set(editable)
    clean = {k: (None if v == "" else v) for k, v in values.items()
             if k in editable_set and k != id_col}
    if not clean:
        return _ce_error("مفيش أعمدة صالحة للتعديل")
    engine = _db.get_engine()
    if engine is None:
        return _ce_error("لا يوجد اتصال بقاعدة البيانات", 503)
    try:
        bid = str(uuid.uuid4())
        with engine.begin() as conn:
            _set_audit_session(conn, bid)
            old_label = conn.execute(text(
                f"SELECT `{label_col}` FROM `{table}` WHERE `{id_col}` = :v"
            ), {"v": idval}).scalar()
            # 1) تحديث صف القائمة نفسه
            sets, params = [], {"idv": idval}
            for i, (col, val) in enumerate(clean.items()):
                p = f"p{i}"
                sets.append(f"`{col}` = :{p}")
                params[p] = val
            res = conn.execute(text(
                f"UPDATE `{table}` SET {', '.join(sets)} WHERE `{id_col}` = :idv"
            ), params)
            if _has_audit_triggers(table):
                _write_app_audit(conn, table, "UPDATE", None, None, res.rowcount, bid)
            else:
                _write_app_audit(conn, table, "UPDATE", idval,
                                 {c: {"new": clean[c]} for c in clean}, res.rowcount, bid)
            # 2) cascade على النص المتكرّر لو الاسم اتغيّر فعلاً
            cascaded = {}
            new_label = clean.get(label_col)
            if label_col in clean and str(new_label) != str(old_label):
                for c in consumers:
                    main, tcol, idcol = c["main"], c["text_col"], c["id_col"]
                    if not tcol:
                        continue   # الجدول ده بيخزّن الكود بس — مفيش نص يتصحّح
                    # نطابق بالكود أو بالاسم القديم (بعض الصفوف نص من غير كود)
                    r2 = conn.execute(text(
                        f"UPDATE `{main}` SET `{tcol}` = :new "
                        f"WHERE `{idcol}` = :idv OR `{tcol}` = :old"
                    ), {"new": new_label, "idv": idval, "old": old_label})
                    if r2.rowcount:
                        cascaded[main] = int(r2.rowcount)
                        _write_app_audit(conn, main, "UPDATE", None,
                                         {tcol: {"old": old_label, "new": new_label}},
                                         r2.rowcount, bid)
        reports._reports_refresh_after_write()
        return jsonify({"success": True, "updated": res.rowcount,
                        "cascaded": cascaded}), 200
    except Exception as e:
        return _ce_error(_friendly_db_error(e), 500)


@bp_data.route("/api/reference/delete", methods=["POST"])
@limiter.limit("60 per minute")
@login_required
@db_required
def ref_delete():
    """حذف صف مرجعي — ممنوع لو مستخدم في أي جدول (بيرجّع العدد + تفصيل)."""
    data = request.get_json(silent=True) or {}
    table = (data.get("table") or "").strip()
    guard = _ref_guard(table)
    if guard:
        return guard
    idval = data.get("id")
    if idval is None or idval == "":
        return _ce_error("مفتاح الصف مطلوب")
    id_col, label_col, _c = _ref_meta(table)
    engine = _db.get_engine()
    if engine is None:
        return _ce_error("لا يوجد اتصال بقاعدة البيانات", 503)
    try:
        bid = str(uuid.uuid4())
        with engine.begin() as conn:
            label = conn.execute(text(
                f"SELECT `{label_col}` FROM `{table}` WHERE `{id_col}` = :v"
            ), {"v": idval}).scalar()
            total, rows = _usage_breakdown(conn, table, idval,
                                           None if label is None else str(label))
            if total:
                return jsonify({"success": False, "blocked": True, "count": total,
                                "breakdown": rows,
                                "message": f"القيمة مستخدمة في {total} صف — مينفعش تتحذف"}), 200
            _set_audit_session(conn, bid)
            res = conn.execute(text(
                f"DELETE FROM `{table}` WHERE `{id_col}` = :v"), {"v": idval})
            if _has_audit_triggers(table):
                _write_app_audit(conn, table, "DELETE", None, None, res.rowcount, bid)
            else:
                _write_app_audit(conn, table, "DELETE", idval, None, res.rowcount, bid)
        reports._reports_refresh_after_write()
        return jsonify({"success": True, "deleted": res.rowcount}), 200
    except Exception as e:
        return _ce_error(_friendly_db_error(e), 500)


@bp_data.route("/api/reference/usage-export")
@limiter.exempt
@login_required
@db_required
def ref_usage_export():
    """تصدير xlsx بكل الصفوف اللي بتستخدم قيمة مرجعية (عشان تصحيحها قبل الحذف)."""
    table = (request.args.get("table") or "").strip()
    guard = _ref_guard(table)
    if guard:
        return guard
    idval = request.args.get("id")
    if idval is None or idval == "":
        return _ce_error("مفتاح الصف مطلوب")
    _idc, label_col, consumers = _ref_meta(table)
    engine = _db.get_engine()
    if engine is None:
        return _ce_error("لا يوجد اتصال بقاعدة البيانات", 503)
    try:
        records = []
        with engine.connect() as conn:
            label = conn.execute(text(
                f"SELECT `{label_col}` FROM `{table}` WHERE `{_idc}` = :v"
            ), {"v": idval}).scalar()
            for c in consumers:
                main, idcol, tcol = c["main"], c["id_col"], c["text_col"]
                try:
                    pk = _db.get_primary_key(main)
                except Exception:
                    pk = None
                cols = {x.lower() for x in _db.get_table_columns(main)}
                soft = " AND `is_deleted` = 0" if "is_deleted" in cols else ""
                pk_sel = f"`{pk}`" if pk else "NULL"
                # نطابق بالكود أو بالاسم (بعض الصفوف نص من غير كود)
                params = {"v": idval}
                if tcol and label is not None:
                    cond = f"(`{idcol}` = :v OR `{tcol}` = :lbl)"
                    params["lbl"] = str(label)
                else:
                    cond = f"`{idcol}` = :v"
                res = conn.execute(text(
                    f"SELECT {pk_sel} AS pkv FROM `{main}` WHERE {cond}{soft}"
                ), params)
                for row in res:
                    records.append({"الجدول": main, "عمود الكود": idcol,
                                    "المفتاح": pk or "", "قيمة المفتاح": row[0]})
        df = core.pd.DataFrame(records) if records else core.pd.DataFrame(
            columns=["الجدول", "عمود الكود", "المفتاح", "قيمة المفتاح"])
        buf = io.BytesIO()
        with core.pd.ExcelWriter(buf, engine="openpyxl") as xw:
            df.to_excel(xw, index=False, sheet_name="الاستخدام")
        buf.seek(0)
        fname = f"usage_{table}_{idval}.xlsx"
        return send_file(buf, as_attachment=True, download_name=fname,
                         mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    except Exception as e:
        return _ce_error(str(e), 500)
