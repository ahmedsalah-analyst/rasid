"""
export_api.py — تصدير Excel عام وموحّد الشكل.

أي تقرير يبعت أعمدته وصفوفه (اللي ظاهرة/المفلترة عنده) ويرجع ملف .xlsx بنفس الهوية
(RTL، هيدر أخضر، أرقام بصيغة موحّدة، تجميد الصف الأول). بديل عن تكرار كود تصدير لكل تقرير.
"""
import io
import re
import datetime

from flask import Blueprint, request, jsonify, send_file

from core import limiter, login_required, _db, EXPORT_GREEN, EXPORT_GREEN_TEXT, fmt_date

# dd/mm/yyyy → date (بلا لبس؛ الأول يوم). للتصدير كتاريخ حقيقي في Excel.
_DMY = re.compile(r"^(\d{1,2})/(\d{1,2})/(\d{4})$")

def _as_date(v):
    if not isinstance(v, str):
        return None
    m = _DMY.match(v.strip())
    if not m:
        return None
    try:
        return datetime.date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
    except ValueError:
        return None

bp_export = Blueprint("export", __name__)

# مصدر «آخر تاريخ في البيانات» لكل تقرير (allowlist — مفيش إدخال مستخدم في الـSQL)
#   report_key -> (table, date_col, soft_delete_filter)
_DATA_DATE_SRC = {
    "cost":        ("التحليل النهائي", "تاريخ القيد", False),   # الـview بيفلتر is_deleted أصلاً
    "reconcile":   ("تحليل التكاليف", "تاريخ القيد", True),
    "subcontract": ("جدول مقاولات الباطن", "تاريخ", False),
    "customer":    ("client_invoice", "Submitted_Date", True),
}


@bp_export.route("/api/data-date")
@limiter.exempt
@login_required
def data_date():
    """أكبر تاريخ فعلي في بيانات التقرير (allowlisted)."""
    from sqlalchemy import text
    m = _DATA_DATE_SRC.get(request.args.get("report", ""))
    if not m:
        return jsonify({"success": False, "message": "تقرير غير معروف"}), 400
    tbl, col, soft = m
    engine = _db.get_engine()
    if engine is None:
        return jsonify({"success": False, "message": "لا يوجد اتصال"}), 503
    try:
        where = " WHERE `is_deleted` = 0" if soft else ""
        with engine.connect() as conn:
            mx = conn.execute(text("SELECT MAX(`" + col + "`) FROM `" + tbl + "`" + where)).scalar()
        return jsonify({"success": True, "date": fmt_date(mx) if mx is not None else None}), 200
    except Exception as e:
        return jsonify({"success": False, "message": str(e)[:150]}), 200


@bp_export.route("/api/export/xlsx", methods=["POST"])
@limiter.limit("30 per minute")
@login_required
def export_xlsx():
    """تصدير Excel موحّد. شكلين:
       - ورقة واحدة: {columns, rows, sheet}
       - عدة أوراق: {sheets:[{sheet, columns, rows}, ...]} — كله في ملف واحد."""
    data = request.get_json(silent=True) or {}
    filename = (str(data.get("filename") or "export")) + ".xlsx"
    sheets = data.get("sheets")
    if not sheets:   # توافق مع الشكل القديم (ورقة واحدة)
        sheets = [{"sheet": data.get("sheet") or "تقرير",
                   "columns": data.get("columns") or [], "rows": data.get("rows") or []}]
    sheets = [s for s in sheets if s.get("columns")]
    if not sheets:
        return jsonify({"success": False, "message": "لا يوجد أعمدة للتصدير"}), 400
    try:
        import openpyxl
        from openpyxl.styles import Font, PatternFill, Alignment
        from openpyxl.utils import get_column_letter
    except Exception:
        return jsonify({"success": False, "message": "مكتبة Excel غير متاحة على السيرفر"}), 500

    def label(c):
        return c.get("label") if isinstance(c, dict) else c
    hfill = PatternFill("solid", fgColor=EXPORT_GREEN)
    hfont = Font(bold=True, color=EXPORT_GREEN_TEXT)
    center = Alignment(horizontal="center", vertical="center")

    def write_sheet(ws, columns, rows):
        ws.sheet_view.rightToLeft = True
        numset = set(i for i, c in enumerate(columns) if isinstance(c, dict) and c.get("num"))
        for ci, col in enumerate(columns, start=1):
            c = ws.cell(row=1, column=ci, value=label(col))
            c.fill = hfill; c.font = hfont; c.alignment = center
        for ri, row in enumerate((rows or [])[:20000], start=2):
            for ci, val in enumerate(row):
                dval = None if ci in numset else _as_date(val)   # الأعمدة الرقمية مش تواريخ
                c = ws.cell(row=ri, column=ci + 1, value=(dval if dval is not None else val))
                c.alignment = center
                if dval is not None:
                    c.number_format = "DD/MM/YYYY"               # تاريخ حقيقي، قابل للفرز في Excel
                elif ci in numset and isinstance(val, (int, float)):
                    c.number_format = "#,##0.00"
        for ci in range(1, len(columns) + 1):
            ws.column_dimensions[get_column_letter(ci)].width = 18
        ws.freeze_panes = "A2"

    wb = openpyxl.Workbook()
    used = {}
    for i, s in enumerate(sheets):
        name = (str(s.get("sheet") or "ورقة"))[:31] or "ورقة"
        # أسماء الأوراق لازم تكون فريدة في openpyxl
        base = name; n = 2
        while name in used:
            name = (base[:28] + " " + str(n)); n += 1
        used[name] = 1
        ws = wb.active if i == 0 else wb.create_sheet()
        ws.title = name
        write_sheet(ws, s.get("columns") or [], s.get("rows") or [])

    buf = io.BytesIO(); wb.save(buf); buf.seek(0)
    return send_file(buf, mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                     as_attachment=True, download_name=filename)
