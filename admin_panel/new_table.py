"""new_table.py — «جدول جديد من Excel» في لوحة الأدمن.

POST /admin/api/new-table/analyze   ملف (multipart) أو {token, sheet} → اقتراحات الأعمدة والربط
POST /admin/api/new-table/create    {token, sheet, table, pk, columns:[…]} → يعمل الجدول ويرفع الصفوف
الملف بيتحفظ مؤقتاً في مجلد الرفع، ومربوط بالأدمن اللي رفعه بس.
"""
import os
import secrets
import tempfile
import time

import core
import table_builder
from . import bp_admin
from ._shared import *   # noqa: F401,F403

_FILES: dict = {}            # token → {"path", "user_id", "name", "at"}
_MAX_AGE = 2 * 60 * 60


def _forget_old():
    now = time.time()
    for tok, f in list(_FILES.items()):
        if now - f["at"] > _MAX_AGE or not os.path.exists(f["path"]):
            _FILES.pop(tok, None)


def _file_for(token):
    f = _FILES.get(str(token or ""))
    if not f or f["user_id"] != session.get("user_id") or not os.path.exists(f["path"]):
        return None
    return f


def _read(f, sheet):
    xf = core.pd.ExcelFile(f["path"])
    try:
        sheets = list(xf.sheet_names)
        sheet = sheet if sheet in sheets else sheets[0]
        return sheets, sheet, core.pd.read_excel(xf, sheet_name=sheet)
    finally:
        xf.close()


@bp_admin.route("/api/new-table/analyze", methods=["POST"])
@limiter.limit("20 per minute")
@admin_required
def admin_new_table_analyze():
    _forget_old()
    sheet = None
    if "file" in request.files:
        up = request.files["file"]
        ext = os.path.splitext(up.filename or "")[1].lower()
        if ext not in (".xlsx", ".xls"):
            return _admin_error("اختار ملف Excel (.xlsx أو .xls)")
        os.makedirs(core._UPLOAD_TMP_DIR, exist_ok=True)
        tmp = tempfile.NamedTemporaryFile(dir=core._UPLOAD_TMP_DIR, delete=False, suffix=ext)
        up.save(tmp.name)
        tmp.close()
        token = secrets.token_urlsafe(16)
        _FILES[token] = {"path": tmp.name, "user_id": session.get("user_id"), "name": up.filename, "at": time.time()}
    else:
        data = request.get_json(silent=True) or {}
        token, sheet = data.get("token"), data.get("sheet")
    f = _file_for(token)
    if not f:
        return _admin_error("الملف مش متاح — اختاره تاني", 404)
    try:
        sheets, sheet, df = _read(f, sheet)
    except Exception as e:      # noqa: BLE001
        logger.warning("new-table: can't read %s: %s", f["name"], e)
        return _admin_error("مقدرناش نقرا الملف ده — اتأكد إنه ملف Excel سليم")
    try:
        result = table_builder.analyze(df, sheet)
    except table_builder.BuildError as e:
        return jsonify({"success": False, "message": str(e), "token": token, "sheets": sheets, "sheet": sheet}), 400
    return jsonify({"success": True, "token": token, "file": f["name"], "sheets": sheets, "sheet": sheet,
                    **result}), 200


@bp_admin.route("/api/new-table/create", methods=["POST"])
@limiter.limit("10 per minute")
@admin_required
def admin_new_table_create():
    data = request.get_json(silent=True) or {}
    f = _file_for(data.get("token"))
    if not f:
        return _admin_error("الملف مش متاح — اختاره تاني", 404)
    try:
        _sheets, _sheet, df = _read(f, data.get("sheet"))
        result = table_builder.create(df, data, user_id=session.get("user_id"),
                                      username=session.get("username"), ip=request.remote_addr)
    except table_builder.BuildError as e:
        return _admin_error(str(e))
    except Exception as e:      # noqa: BLE001
        return server_error(e)
    if result["success"]:
        try:
            os.unlink(f["path"])
        except OSError:
            pass
        _FILES.pop(data.get("token"), None)
        return jsonify(result), 200
    return jsonify(result), 422
