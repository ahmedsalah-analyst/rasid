"""data_entry/export.py — routes (نفس الـURLs، تقسيم داخلي)."""
import io, json, os, tempfile, uuid
from flask import request, jsonify, session, g, send_file
from sqlalchemy import text
import core, reports
from core import (_db, limiter, logger, _ce_error,
    login_required, db_required, require_table_action, _filter_allowed_tables)
from . import bp_data
from ._shared import *   # noqa: F401,F403 (helpers + constants)

@bp_data.route("/api/export-table")
@limiter.limit("10 per minute")
@login_required
@db_required
@require_table_action("view", source="args", need_sheet=False)
def api_export_table():
    table = g.ce_table
    try:
        df = _db.export_table_to_dataframe(table)
        buf = io.BytesIO()
        df.to_excel(buf, index=False, sheet_name="Sheet1")
        buf.seek(0)
        return send_file(
            buf, as_attachment=True, download_name=f"{table}.xlsx",
            mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
    except _db.InvalidTableError:
        return _ce_error("جدول غير صحيح", 400)
    except Exception as e:
        return _ce_error(str(e), 500)


@bp_data.route("/api/export-filtered")
@limiter.limit("10 per minute")
@login_required
@db_required
@require_table_action("view", source="args", need_sheet=False)
def api_export_filtered():
    """تحميل النتيجة المفلترة المعروضة (نفس فلاتر المعاينة) كملف إكسيل."""
    table = g.ce_table
    engine = _db.get_engine()
    if engine is None:
        return _ce_error("لا يوجد اتصال بقاعدة البيانات", 503)
    try:
        with engine.connect() as conn:
            _cols, _types, where, params = _filter_where(conn, table)
            df = core.pd.read_sql(text(f"SELECT * FROM `{table}`{where}"), conn, params=params)

        buf = io.BytesIO()
        df.to_excel(buf, index=False, sheet_name="Sheet1")
        buf.seek(0)
        return send_file(buf, as_attachment=True, download_name=f"{table}_filtered.xlsx",
                         mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    except Exception as e:
        return _ce_error(str(e), 500)


@bp_data.route("/api/table-template")
@limiter.limit("20 per minute")
@login_required
@db_required
@require_table_action("view", source="args", need_sheet=False)
def api_table_template():
    """قالب Excel فاضي بأعمدة الجدول القابلة للإدخال."""
    table = g.ce_table
    try:
        cols = _insertable_columns(table)
        if not cols:
            return _ce_error("مفيش أعمدة قابلة للإدخال", 400)
        df = core.pd.DataFrame(columns=cols)
        buf = io.BytesIO()
        with core.pd.ExcelWriter(buf, engine="openpyxl") as w:
            df.to_excel(w, sheet_name=(table[:28] or "template"), index=False)
        buf.seek(0)
        return send_file(buf, as_attachment=True,
                         download_name=f"template_{table}.xlsx",
                         mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    except Exception as e:
        return _ce_error(str(e), 500)


@bp_data.route("/api/failed-rows-export")
@limiter.limit("20 per minute")
@login_required
@db_required
@require_table_action("view", source="args", need_sheet=False)
def api_failed_rows_export():
    """يصدّر الصفوف اللي فيها مشاكل كـExcel + عمود «⚠️ المشاكل» بالأسباب."""
    table = g.ce_table
    sheet = (request.args.get("sheet") or "").strip()
    if not sheet:
        return _ce_error("sheet is required")
    df, schema, issues, missing, extra, err = _sheet_issue_rows(table, sheet)
    if df is None:
        return _ce_error(err)
    if not issues:
        return _ce_error("مفيش صفوف فيها مشاكل", 400)
    bad_idx = sorted(issues.keys())
    out = df.loc[bad_idx].copy()
    reasons = [" · ".join(f"{c}: {r}" for c, r in issues[i].items()) for i in bad_idx]
    out.insert(0, "⚠️ المشاكل", reasons)
    out.insert(1, "سطر الإكسيل", [i + 2 for i in bad_idx])
    try:
        buf = io.BytesIO()
        with core.pd.ExcelWriter(buf, engine="openpyxl") as w:
            out.to_excel(w, sheet_name="rows", index=False)
        buf.seek(0)
        return send_file(buf, as_attachment=True,
                         download_name=f"failed_{table}.xlsx",
                         mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    except Exception as e:
        return _ce_error(str(e), 500)

