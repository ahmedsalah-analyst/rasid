"""data_entry/upload.py — routes (نفس الـURLs، تقسيم داخلي)."""
import io, json, os, tempfile, uuid
from flask import request, jsonify, session, g, send_file
from sqlalchemy import text
import core
import lookups
from core import (_db, limiter, logger, _ce_error,
    login_required, db_required, require_table_action, _filter_allowed_tables)
from . import bp_data
from core import server_error
from ._shared import *   # noqa: F401,F403 (helpers + constants)

@bp_data.route("/api/upload-excel", methods=["POST"])
@login_required
@db_required
def upload_excel():
    file = request.files.get("file")
    if not file or file.filename == "":
        return _ce_error("No file provided")

    ext = os.path.splitext(file.filename)[1].lower()
    if ext not in (".xlsx", ".xls"):
        return _ce_error("Only .xlsx / .xls files are supported")

    username = session["username"]
    old = core._excel_cache.get(username, {}).get("path")
    if old and os.path.exists(old):
        try:
            os.unlink(old)
        except OSError as e:
            logger.warning("upload_excel: failed to delete old temp file %s: %s", old, e)

    # الفولدر بيتعمل عند التشغيل بس — لو تنضيف ويندوز مسحه بعدها، نعمله تاني بدل ما الرفع يفشل
    os.makedirs(core._UPLOAD_TMP_DIR, exist_ok=True)
    tmp = tempfile.NamedTemporaryFile(dir=core._UPLOAD_TMP_DIR, delete=False, suffix=ext)
    file.save(tmp.name)
    tmp.close()

    try:
        xf = core.pd.ExcelFile(tmp.name)
        sheets = xf.sheet_names
        xf.close()
        core._excel_cache[username] = {"path": tmp.name, "filename": file.filename}
        return jsonify({"success": True, "sheets": sheets, "filename": file.filename}), 200
    except Exception as e:
        try:
            os.unlink(tmp.name)
        except OSError as unlink_err:
            logger.warning("upload_excel: failed to delete rejected temp file %s: %s", tmp.name, unlink_err)
        logger.warning("upload_excel: unreadable file %s: %s", file.filename, e)
        return _ce_error("الملف ده مش ملف Excel سليم (أو محمي بكلمة مرور)")


@bp_data.route("/api/tables")
@limiter.exempt
@login_required
@db_required
def get_tables():
    # نتأكد من الاتصال الحقيقي الأول (get_all_tables() لوحدها بتبلع الأخطاء وترجع [])
    try:
        _db.check_connection()
    except Exception as e:
        logger.warning("tables: database check failed: %s", e)
        return jsonify({"success": False, "tables": [], "message": "تعذّر الاتصال بقاعدة البيانات"}), 200
    try:
        all_tables = _db.get_all_tables()
        # القوايم المرجعية الصغيرة بتتشال من قوايم اختيار الجداول — بتتدار من شاشة «القوائم المرجعية»
        refs = set(lookups.reference_tables())
        tables = [t for t in _filter_allowed_tables(all_tables) if t not in refs]
        return jsonify({"success": True, "tables": tables}), 200
    except Exception as e:
        logger.warning("tables: %s", e)
        return jsonify({"success": False, "tables": [], "message": "تعذّر تحميل قائمة الجداول"}), 200


@bp_data.route("/api/db-check", methods=["POST"])
@limiter.exempt
@login_required
@db_required
@require_table_action("view")
def db_check():
    table, sheet = g.ce_table, g.ce_sheet
    df, err = core._load_sheet(session["username"], sheet)
    if df is None:
        return _ce_error(err)
    try:
        match, messages = _db.compare_table_columns(table, sheet, df, with_debug=True)
        pk = _db.get_primary_key_columns(table)
        file_cols = {str(c).strip().lower() for c in df.columns}
        pk_found = bool(pk) and all(c.lower() in file_cols for c in pk)
        return jsonify({
            "success": True, "match": match, "messages": messages,
            "pk": " + ".join(pk) if pk else None, "pk_cols": pk, "pk_found": pk_found,
        }), 200
    except Exception as e:
        return server_error(e, 400)


@bp_data.route("/api/mapping-suggest")
@limiter.exempt
@login_required
@db_required
@require_table_action("view", source="args", need_sheet=False)
def api_mapping_suggest():
    """اقتراح ربط أعمدة الإكسيل بأعمدة الجدول (auto-match بالاسم)."""
    table = g.ce_table
    sheet = (request.args.get("sheet") or "").strip()
    if not sheet:
        return _ce_error("sheet is required")
    df, err = core._load_sheet(session["username"], sheet)
    if df is None:
        return _ce_error(err)
    excel_cols = [str(c) for c in df.columns]
    db_cols = _insertable_columns(table)
    norm = lambda s: str(s).strip().lower().replace(" ", "").replace("_", "")
    db_by_norm = {norm(c): c for c in db_cols}
    auto = {}
    for ec in excel_cols:
        auto[ec] = db_by_norm.get(norm(ec))   # None لو مفيش مطابقة

    # ربط ذكي للـlookup: عمود «اسم» الـlookup في الإكسيل (مثل «النشاط»/«الوحدة») →
    # عمود «الكود» في الـDB (مثل «كود النشاط») — عشان ما يربطش يدوي كل مرة.
    # التحويل اسم→كود بيحصل وقت الرفع في _resolve_lookup_names.
    used = set(v for v in auto.values() if v)
    for s in _lookup_specs(table):
        idcol = s.get("id")
        if not idcol or idcol not in db_cols or idcol in used:
            continue
        hints = {norm(s.get("lk") or ""), norm(s.get("lk_label") or ""),
                 norm((idcol or "").replace("كود", "").replace("code", ""))}
        # شيل بادئة id_ من الكود عشان عمود الإكسيل الأصلي يتطابق تلقائي
        # (id_Project_Area ← Project_Area). عام لأي عمود مرجعي id_*.
        if idcol.lower().startswith("id_"):
            hints.add(norm(idcol[3:]))
        hints.discard("")
        for ec in excel_cols:
            if not auto.get(ec) and norm(ec) in hints:
                auto[ec] = idcol
                used.add(idcol)
                break

    return jsonify({"success": True, "excel_cols": excel_cols,
                    "db_cols": db_cols, "auto": auto}), 200


@bp_data.route("/api/sheet-data")
@limiter.exempt
@login_required
@db_required
@require_table_action("view", source="args", need_sheet=False)
def api_sheet_data():
    """صفحة من بيانات الشيت + تمييز الخلايا الغلط (للمحرّر inline)."""
    table = g.ce_table
    sheet = (request.args.get("sheet") or "").strip()
    if not sheet:
        return _ce_error("sheet is required")
    try:
        page = max(1, int(request.args.get("page", 1)))
    except (ValueError, TypeError):
        page = 1
    try:
        page_size = min(500, max(10, int(request.args.get("page_size", 100))))
    except (ValueError, TypeError):
        page_size = 100

    df, err = core._load_sheet(session["username"], sheet)
    if df is None:
        return _ce_error(err)

    schema = _table_schema(table)
    cols = [str(c) for c in df.columns]
    extra_cols, missing_cols = _sheet_col_diff(df, schema)

    total = len(df)
    start = (page - 1) * page_size
    page_df = df.iloc[start:start + page_size]
    issues = _validate_slice(page_df, schema)

    rows = []
    for idx, row in page_df.iterrows():
        rec = {"__i": int(idx)}
        for c in cols:
            val = row[c]
            rec[c] = None if core.pd.isna(val) else core.json_safe(val)
        rows.append(rec)

    return jsonify({
        "success": True, "columns": cols, "rows": rows,
        "total": total, "page": page, "page_size": page_size,
        "pages": (total + page_size - 1) // page_size,
        "issues": {str(k): v for k, v in issues.items()},
        "extra_cols": extra_cols, "missing_cols": missing_cols,
    }), 200


@bp_data.route("/api/sheet-save", methods=["POST"])
@limiter.limit("30 per minute")
@login_required
@require_table_action("view")
def api_sheet_save():
    """يطبّق تعديلات الخلايا على نسخة الإكسيل المؤقتة (مش بيلمس DB)."""
    table, sheet = g.ce_table, g.ce_sheet
    data = request.get_json(silent=True) or {}
    edits = data.get("edits") or []
    if not isinstance(edits, list) or not edits:
        return _ce_error("مفيش تعديلات")
    df, err = core._load_sheet(session["username"], sheet)
    if df is None:
        return _ce_error(err)
    cols = set(str(c) for c in df.columns)
    applied = 0
    records = []   # للأوديت: القيمة القديمة والجديدة لكل خلية اتغيّرت فعلاً
    for e in edits:
        try:
            i = int(e.get("i"))
            col = e.get("col")
            if col not in cols or i not in df.index:
                continue
            old = df.at[i, col]
            new = e.get("value")
            old_safe = None if core.pd.isna(old) else core.json_safe(old)
            if str(old_safe) == str(new):
                continue  # مفيش تغيير فعلي
            df.at[i, col] = new
            records.append({"row": int(i), "col": col, "old": old_safe, "new": new})
            applied += 1
        except (ValueError, TypeError):
            continue
    if applied == 0:
        return _ce_error("مفيش تعديلات صالحة")
    try:
        _save_sheet_back(session["username"], sheet, df)
    except Exception as ex:
        return server_error(ex)
    _log_sheet_edit(table, sheet, records)
    logger.info("SHEET_EDIT user=%s table=%s sheet=%s cells=%s", session.get("username"), table, sheet, applied)
    return jsonify({"success": True, "saved": applied}), 200


@bp_data.route("/api/preview", methods=["POST"])
@limiter.exempt
@login_required
@db_required
@require_table_action("view")
def api_preview():
    table, sheet = g.ce_table, g.ce_sheet
    df, err = _load_sheet_mapped(sheet)
    if df is None:
        return _ce_error(err)
    try:
        result = _db.preview_insert(df, table)
        result.setdefault("success", result.get("ok", False))
        return jsonify(result), 200
    except Exception as e:
        return _ce_error(_friendly_db_error(e))


@bp_data.route("/api/insert", methods=["POST"])
@limiter.limit("30 per minute")
@login_required
@db_required
@require_table_action("write", deny_msg="مش مسموحلك تضيف بيانات في الجدول ده")
def api_insert():
    table, sheet = g.ce_table, g.ce_sheet
    df, err = _load_sheet_mapped(sheet)
    if df is None:
        return _ce_error(err)
    return _run_df_write(_db.upload_dataframe_to_table, df, table, "created_by")


@bp_data.route("/api/update", methods=["POST"])
@limiter.limit("30 per minute")
@login_required
@db_required
@require_table_action("write", deny_msg="مش مسموحلك تعدّل بيانات الجدول ده")
def api_update():
    table, sheet = g.ce_table, g.ce_sheet
    df, err = _load_sheet_mapped(sheet)
    if df is None:
        return _ce_error(err)
    return _run_df_write(_db.update_dataframe_to_table, df, table, "updated_by")


@bp_data.route("/api/delete", methods=["POST"])
@limiter.limit("20 per minute")
@login_required
@db_required
@require_table_action("delete", check_delete=True, deny_msg="مش مسموحلك تحذف بيانات من الجدول ده")
def api_delete():
    table, sheet = g.ce_table, g.ce_sheet
    df, err = _load_sheet_mapped(sheet)
    if df is None:
        return _ce_error(err)
    return _run_df_write(_db.soft_delete_from_dataframe, df, table, "updated_by")


@bp_data.route("/api/validate-sheet")
@limiter.exempt
@login_required
@db_required
@require_table_action("view", source="args", need_sheet=False)
def api_validate_sheet():
    """فحص الشيت كامل قبل الرفع — عدد الصفوف الغلط + عينة أسباب + أعمدة ناقصة/زيادة."""
    table = g.ce_table
    sheet = (request.args.get("sheet") or "").strip()
    if not sheet:
        return _ce_error("sheet is required")
    df, schema, issues, missing, extra, err = _sheet_issue_rows(table, sheet)
    if df is None:
        return _ce_error(err)
    sample = []
    for idx in list(issues.keys())[:20]:
        for col, reason in issues[idx].items():
            sample.append({"row": idx + 2, "col": col, "reason": reason})   # +2 = سطر الإكسيل
    return jsonify({
        "success": True, "total": int(len(df)),
        "bad_rows": len(issues), "bad_cells": sum(len(v) for v in issues.values()),
        "missing_cols": missing, "extra_cols": extra,
        "sample": sample[:50],
    }), 200

