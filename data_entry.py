"""
data_entry.py — واجهات Cost Entry (رفع إكسل، فحص، Preview، Insert/Update/Delete).

كل التكرار اللي كان في بداية كل route (تسجيل الدخول + جاهزية الداتابيز + التحقق
من الجدول/الشيت + الصلاحيات) اتشال في decorators من core:
    @login_required @db_required @require_table_action(...)
"""
import io
import os
import tempfile

from flask import Blueprint, request, jsonify, session, send_file, g

import core
import reports
from core import (
    _db, limiter, logger, _ce_error,
    login_required, db_required, require_table_action, _filter_allowed_tables,
)

bp_data = Blueprint("data_entry", __name__)


# ── رفع ملف Excel ──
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
        return _ce_error(f"Failed to read file: {e}")


# ── قائمة الجداول (مفلترة حسب صلاحيات المستخدم) ──
@bp_data.route("/api/tables")
@limiter.exempt
@login_required
@db_required
def get_tables():
    # نتأكد من الاتصال الحقيقي الأول (get_all_tables() لوحدها بتبلع الأخطاء وترجع [])
    try:
        _db.test_connection(
            _db.DEFAULT_SERVER_NAME, _db.DEFAULT_DATABASE_NAME,
            username=_db.DEFAULT_USERNAME, password=_db.DEFAULT_PASSWORD,
            port=_db.DEFAULT_PORT,
        )
    except Exception as e:
        return jsonify({"success": False, "tables": [], "message": str(e)}), 200
    try:
        all_tables = _db.get_all_tables()
        tables = _filter_allowed_tables(all_tables)
        return jsonify({"success": True, "tables": tables}), 200
    except Exception as e:
        return jsonify({"success": False, "tables": [], "message": str(e)}), 200


# ── تحميل بيانات جدول كامل كملف إكسيل (نسخة احتياطية/مراجعة سريعة) ──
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


# ── فحص الأعمدة والـ Primary Key ──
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
        pk      = _db.get_primary_key(table)
        pk_cols = [str(c).strip().lower() for c in df.columns]
        pk_found = bool(pk and pk.lower() in pk_cols)
        return jsonify({
            "success": True, "match": match, "messages": messages,
            "pk": pk, "pk_found": pk_found,
        }), 200
    except Exception as e:
        return _ce_error(str(e))


# ── Preview (Dry-run) ──
# ════════════════════════════════════════
#   محرّر البيانات inline (تصحيح أخطاء بسيطة قبل الرفع)
# ════════════════════════════════════════
_NUMERIC_TYPES = {"int", "bigint", "smallint", "tinyint", "mediumint",
                  "decimal", "double", "float", "numeric"}
_DATE_TYPES = {"date", "datetime", "timestamp"}


# ════════════════════════════════════════
#   ربط الأعمدة المرجعية بجداول lookup (اتأكّد منه من الـDB — مفيش FKs)
#   كل عنصر: field = العمود اللي يظهر combobox عليه
#            text = العمود النصّي (أو None) · id = العمود الرقمي (أو None)
#            lk/lk_id/lk_label = جدول القائمة + عمود القيمة + عمود العرض
# ════════════════════════════════════════
# النسخة الجينيريك: مفيش ربط lookup مخصّص (schema-agnostic). العميل يقدر يعرّفه
# في app_config.json تحت "lookup_map" بنفس الشكل، وإلا يفضل فاضي.
import json as _json


def _load_lookup_map():
    try:
        cfg_path = os.path.join(core.BASE_DIR, "app_config.json")
        if os.path.exists(cfg_path):
            with open(cfg_path, "r", encoding="utf-8") as f:
                return (_json.load(f) or {}).get("lookup_map", {}) or {}
    except Exception:
        pass
    return {}


LOOKUP_MAP = _load_lookup_map()


def _lookup_specs(table):
    return LOOKUP_MAP.get(table, [])


def _apply_column_mapping(df, mapping):
    """يعيد تسمية أعمدة الإكسيل لأعمدة الجدول حسب mapping={excel_col: db_col}.
    الأعمدة اللي db_col فاضي (تجاهُل) أو مش في الـmapping بتتشال."""
    if not mapping:
        return df
    keep = {ex: db for ex, db in mapping.items() if db}   # تجاهُل = db فاضي
    cols = [c for c in df.columns if str(c) in keep]
    return df[cols].rename(columns={c: keep[str(c)] for c in cols})


def _friendly_db_error(msg):
    """يحوّل رسائل MySQL الخام لرسالة عربي مفهومة."""
    m = str(msg or "")
    low = m.lower()
    if "unknown column" in low:
        return "فيه عمود في ملفك مش موجود في الجدول — استخدم زر «ربط الأعمدة» وطابقه أو تجاهله. (%s)" % m
    if "cannot be null" in low or "doesn't have a default value" in low:
        return "فيه عمود مطلوب سايبه فاضي في بعض الصفوف. (%s)" % m
    if ("incorrect" in low and "value" in low) or "out of range" in low:
        return "فيه قيمة نوعها غلط (رقم/تاريخ) في عمود مش مطابق لنوعه. (%s)" % m
    if "duplicate entry" in low:
        import re
        mk = re.search(r"for key '([^']+)'", m)
        key = mk.group(1).split(".")[-1] if mk else ""
        if key and key.upper() != "PRIMARY":
            return ("فيه صفوف موجودة بالفعل (قيد فريد: %s) — لو عايز تعدّلها استخدم Update بدل Insert. (%s)" % (key, m))
        return "فيه صف بمفتاح (Primary Key) متكرر. (%s)" % m
    if "data too long" in low:
        return "فيه قيمة أطول من الطول المسموح للعمود. (%s)" % m
    return m


def _load_sheet_mapped(sheet):
    """يحمّل الشيت ويطبّق ربط الأعمدة (mapping) من جسم الطلب لو موجود."""
    df, err = core._load_sheet(session["username"], sheet)
    if df is None:
        return None, err
    data = request.get_json(silent=True) or {}
    mapping = data.get("mapping") or {}
    if mapping:
        try:
            df = _apply_column_mapping(df, mapping)
        except Exception as e:
            return None, f"فشل ربط الأعمدة: {e}"
    return df, None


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
    return jsonify({"success": True, "excel_cols": excel_cols,
                    "db_cols": db_cols, "auto": auto}), 200


def _lookup_options(conn, spec):
    """[{id,label}] من جدول الـlookup — مرتّبة بالعرض."""
    from sqlalchemy import text
    rows = conn.execute(text(
        f"SELECT `{spec['lk_id']}` AS v, `{spec['lk_label']}` AS l "
        f"FROM `{spec['lk']}` ORDER BY l"
    )).fetchall()
    out = []
    for v, l in rows:
        if v is None:
            continue
        out.append({"id": v, "label": ("" if l is None else str(l))})
    return out


def _table_schema(table):
    """{col: {type, nullable, generated, auto, has_default}} من information_schema."""
    from sqlalchemy import text
    engine = _db.get_engine()
    schema = {}
    if engine is None:
        return schema
    with engine.connect() as conn:
        rows = conn.execute(text(
            "SELECT column_name, data_type, is_nullable, extra, column_default "
            "FROM information_schema.columns WHERE table_schema = DATABASE() AND table_name = :t"
        ), {"t": table}).fetchall()
    for cn, dt, nl, ex, dflt in rows:
        exu = (ex or "").upper()
        schema[cn] = {
            "type": (dt or "").lower(),
            "nullable": (nl == "YES"),
            "generated": "GENERATED" in exu,
            "auto": "AUTO_INCREMENT" in exu,
            "has_default": dflt is not None,
        }
    return schema


def _cell_issue(val, meta):
    """يرجّع سبب المشكلة في الخلية أو None لو سليمة."""
    import math
    empty = (val is None
             or (isinstance(val, float) and math.isnan(val))
             or (isinstance(val, str) and val.strip() == ""))
    if empty:
        if not meta["nullable"] and not meta["generated"] and not meta["auto"] and not meta["has_default"]:
            return "مطلوب (لا يقبل فراغ)"
        return None
    dt = meta["type"]
    if dt in _NUMERIC_TYPES:
        try:
            float(str(val).replace(",", "").strip())
        except (ValueError, TypeError):
            return "قيمة رقمية غير صالحة"
    elif dt in _DATE_TYPES:
        if core.pd.isna(core.pd.to_datetime(val, errors="coerce")):
            return "تاريخ غير صالح"
    return None


def _validate_slice(page_df, schema):
    """{row_index: {col: reason}} للصفوف المعروضة فقط."""
    issues = {}
    lower_map = {c.lower(): c for c in schema}
    for idx, row in page_df.iterrows():
        row_issues = {}
        for col, val in row.items():
            meta_key = lower_map.get(str(col).lower())
            if not meta_key:
                continue  # عمود مش في الجدول — بيتعالج كـ extra على مستوى الأعمدة
            reason = _cell_issue(val, schema[meta_key])
            if reason:
                row_issues[col] = reason
        if row_issues:
            issues[int(idx)] = row_issues
    return issues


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
    lower_schema = {c.lower() for c in schema}
    extra_cols = [c for c in cols if c.lower() not in lower_schema]
    file_lower = {c.lower() for c in cols}
    missing_cols = [c for c, m in schema.items()
                    if (not m["nullable"] and not m["generated"] and not m["auto"]
                        and not m["has_default"] and c.lower() not in file_lower)]

    total = len(df)
    start = (page - 1) * page_size
    page_df = df.iloc[start:start + page_size]
    issues = _validate_slice(page_df, schema)

    rows = []
    for idx, row in page_df.iterrows():
        rec = {"__i": int(idx)}
        for c in cols:
            val = row[c]
            rec[c] = None if core.pd.isna(val) else reports._json_safe(val)
        rows.append(rec)

    return jsonify({
        "success": True, "columns": cols, "rows": rows,
        "total": total, "page": page, "page_size": page_size,
        "pages": (total + page_size - 1) // page_size,
        "issues": {str(k): v for k, v in issues.items()},
        "extra_cols": extra_cols, "missing_cols": missing_cols,
    }), 200


# ════════════════════════════════════════
#   إدخال يدوي صف بصف (نموذج ديناميكي حسب الجدول)
# ════════════════════════════════════════
@bp_data.route("/api/table-schema")
@limiter.exempt
@login_required
@db_required
@require_table_action("view", source="args", need_sheet=False)
def api_table_schema():
    """أعمدة الجدول + خصائصها لبناء نموذج إدخال صف ديناميكي."""
    from sqlalchemy import text
    table = g.ce_table
    SKIP = {"created_at", "created_by", "updated_at", "updated_by", "is_deleted"}
    NUM = {"int", "bigint", "smallint", "tinyint", "mediumint", "decimal", "numeric", "float", "double"}
    DATE = {"date", "datetime", "timestamp"}
    try:
        engine = _db.get_engine()
        if engine is None:
            return _ce_error("لا يوجد اتصال بقاعدة البيانات", 503)
        specs = _lookup_specs(table)
        # الأعمدة اللي نخبّيها كحقل مستقل (العمود الرقمي اللي بيتكتب تلقائي مع الاسم)
        hide = {s["id"] for s in specs if s.get("text") and s.get("id")}
        anchor_spec = {}   # anchor column -> spec
        for s in specs:
            anchor_spec[s.get("text") or s.get("id")] = s
        with engine.connect() as conn:
            rows = conn.execute(text(
                "SELECT column_name, data_type, is_nullable, column_key, extra, "
                "column_default, character_maximum_length "
                "FROM information_schema.columns "
                "WHERE table_schema = DATABASE() AND table_name = :t ORDER BY ordinal_position"
            ), {"t": table}).fetchall()
            fields = []
            for cn, dt, nl, key, extra, dflt, maxlen in rows:
                exu = (extra or "").upper()
                low = cn.lower()
                if low in SKIP or "GENERATED" in exu or "AUTO_INCREMENT" in exu:
                    continue  # نظام / محسوب / تلقائي — مش بيتدخل يدوي
                if cn in hide:
                    continue  # العمود الرقمي للـlookup بيتكتب تلقائي مع الاسم
                dtl = (dt or "").lower()
                cat = "number" if dtl in NUM else ("date" if dtl in DATE else "text")
                field = {
                    "name": cn, "category": cat, "type": dtl,
                    "required": (nl == "NO" and dflt is None),
                    "is_pk": (key == "PRI"),
                    "maxlen": int(maxlen) if maxlen else None,
                    "is_long": dtl == "text",
                }
                if cn in anchor_spec:
                    s = anchor_spec[cn]
                    field["lookup"] = {
                        "text_col": s.get("text"), "id_col": s.get("id"),
                        "options": _lookup_options(conn, s),
                    }
                fields.append(field)
        return jsonify({"success": True, "table": table, "fields": fields}), 200
    except Exception as e:
        return _ce_error(str(e), 500)


@bp_data.route("/api/insert-row", methods=["POST"])
@limiter.limit("60 per minute")
@login_required
@db_required
@require_table_action("write", source="json", need_sheet=False,
                      deny_msg="مش مسموحلك تضيف بيانات في الجدول ده")
def api_insert_row():
    """إدخال صف واحد يدوي — بيعيد استخدام محرك الرفع (تنظيف أرقام + أوديت + استبعاد المحسوب)."""
    table = g.ce_table
    data = request.get_json(silent=True) or {}
    values = data.get("values") or {}
    if not isinstance(values, dict) or not values:
        return _ce_error("مفيش قيم")
    clean = {k: v for k, v in values.items() if v not in (None, "")}
    if not clean:
        return _ce_error("املأ حقل واحد على الأقل")
    df = core.pd.DataFrame([clean])
    logs = []
    try:
        result = _db.upload_dataframe_to_table(
            df, table,
            created_by=session.get("user_id"),
            username=session.get("username"),
            ip=request.remote_addr,
            log_callback=logs.append,
            progress_callback=lambda _: None,
        )
        result["logs"] = logs
        if result.get("success"):
            reports._reports_refresh_after_write()
        return jsonify(result), 200
    except _db.InvalidTableError as e:
        return jsonify({"success": False, "message": str(e), "logs": logs}), 400
    except Exception as e:
        return jsonify({"success": False, "message": _friendly_db_error(e), "logs": logs}), 500


# ════════════════════════════════════════
#   مراجعة البيانات (معاينة الجدول + سجل النشاط + سلة المحذوفات)
# ════════════════════════════════════════
@bp_data.route("/api/table-rows")
@limiter.exempt
@login_required
@db_required
@require_table_action("view", source="args", need_sheet=False)
def api_table_rows():
    """صفحة من صفوف الجدول الحقيقي + بحث عام/بعمود + مدى تاريخ + ترتيب (بتفلتر is_deleted)."""
    from sqlalchemy import text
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
        # أعمدة الجدول الحقيقية + أنواعها (whitelist ضد الحقن)
        with engine.connect() as conn:
            meta = conn.execute(text(
                "SELECT column_name, data_type FROM information_schema.columns "
                "WHERE table_schema = DATABASE() AND table_name = :t ORDER BY ordinal_position"
            ), {"t": table}).fetchall()
        real_cols = [m[0] for m in meta]
        col_type = {m[0]: (m[1] or "").lower() for m in meta}
        date_types = {"date", "datetime", "timestamp"}

        q = (request.args.get("q") or "").strip()
        fcol = (request.args.get("fcol") or "").strip()
        fval = (request.args.get("fval") or "").strip()
        dfrom = (request.args.get("dfrom") or "").strip()
        dto = (request.args.get("dto") or "").strip()
        sort = (request.args.get("sort") or "").strip()
        sdir = "DESC" if (request.args.get("sdir") or "").lower() == "desc" else "ASC"

        clauses, params = [], {}
        if "is_deleted" in {c.lower() for c in real_cols}:
            clauses.append("`is_deleted` = 0")
        # بحث عام — بنتجنّب أعمدة blob/binary/json الثقيلة (بتكبّر الـ scan بلا فايدة)
        if q:
            _skip = {"blob", "mediumblob", "longblob", "tinyblob", "binary", "varbinary", "json"}
            searchable = [c for c in real_cols if col_type.get(c) not in _skip]
            if searchable:
                ors = [f"CAST(`{c}` AS CHAR) LIKE :q" for c in searchable]
                params["q"] = f"%{q}%"
                clauses.append("(" + " OR ".join(ors) + ")")
        # بحث/فلتر بعمود محدّد
        if fcol in real_cols:
            if col_type[fcol] in date_types:
                if dfrom:
                    clauses.append(f"`{fcol}` >= :dfrom"); params["dfrom"] = dfrom
                if dto:
                    clauses.append(f"`{fcol}` <= :dto"); params["dto"] = dto
            elif fval:
                clauses.append(f"CAST(`{fcol}` AS CHAR) LIKE :fval")
                params["fval"] = f"%{fval}%"

        where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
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
                        "pk": pk, "date_cols": [c for c in real_cols if col_type[c] in date_types],
                        "total": int(total), "page": page, "page_size": page_size,
                        "pages": (int(total) + page_size - 1) // page_size}), 200
    except Exception as e:
        return _ce_error(str(e), 500)


@bp_data.route("/api/table-activity")
@limiter.exempt
@login_required
@db_required
@require_table_action("view", source="args", need_sheet=False)
def api_table_activity():
    """آخر عمليات على الجدول من audit_log."""
    from sqlalchemy import text
    table = g.ce_table
    engine = _db.get_engine()
    if engine is None:
        return _ce_error("لا يوجد اتصال بقاعدة البيانات", 503)
    try:
        with engine.connect() as conn:
            rows = conn.execute(text(
                "SELECT operation, changed_by, changed_at, rows_affected, status, source, ip_address "
                "FROM audit_log WHERE table_name = :t ORDER BY changed_at DESC, id DESC LIMIT 60"
            ), {"t": table}).fetchall()
        items = [{
            "operation": r[0], "by": r[1],
            "at": r[2].isoformat(sep=" ", timespec="minutes") if r[2] else None,
            "rows": r[3], "status": r[4], "source": r[5], "ip": r[6],
        } for r in rows]
        return jsonify({"success": True, "items": items}), 200
    except Exception as e:
        return _ce_error(str(e), 500)


def _table_pk_and_label(conn, table):
    from sqlalchemy import text
    pk = _db.get_primary_key(table)
    meta = conn.execute(text(
        "SELECT column_name, data_type FROM information_schema.columns "
        "WHERE table_schema = DATABASE() AND table_name = :t ORDER BY ordinal_position"
    ), {"t": table}).fetchall()
    label = None
    for cn, dt in meta:
        if cn != pk and (dt or "").lower() in ("varchar", "text", "char"):
            label = cn
            break
    return pk, (label or pk)


@bp_data.route("/api/table-deleted")
@limiter.exempt
@login_required
@db_required
@require_table_action("view", source="args", need_sheet=False)
def api_table_deleted():
    """صفوف محذوفة (is_deleted=1) لاسترجاعها."""
    from sqlalchemy import text
    table = g.ce_table
    engine = _db.get_engine()
    if engine is None:
        return _ce_error("لا يوجد اتصال بقاعدة البيانات", 503)
    try:
        if "is_deleted" not in _db.get_table_columns(table):
            return jsonify({"success": True, "supported": False, "items": []}), 200
        with engine.connect() as conn:
            pk, label = _table_pk_and_label(conn, table)
            rows = conn.execute(text(
                f"SELECT `{pk}` AS k, `{label}` AS lbl FROM `{table}` "
                f"WHERE `is_deleted` = 1 ORDER BY `{pk}` DESC LIMIT 500"
            )).fetchall()
        items = [{"pk": r[0], "label": (str(r[1])[:120] if r[1] is not None else "")} for r in rows]
        return jsonify({"success": True, "supported": True, "items": items, "pk": pk}), 200
    except Exception as e:
        return _ce_error(str(e), 500)


@bp_data.route("/api/table-restore", methods=["POST"])
@limiter.limit("60 per minute")
@login_required
@db_required
@require_table_action("write", source="json", need_sheet=False,
                      deny_msg="مش مسموحلك تسترجع بيانات في الجدول ده")
def api_table_restore():
    """استرجاع صف محذوف (is_deleted = 0)."""
    from sqlalchemy import text
    table = g.ce_table
    data = request.get_json(silent=True) or {}
    pkval = data.get("pk")
    if pkval is None or pkval == "":
        return _ce_error("مفتاح الصف مطلوب")
    if "is_deleted" not in _db.get_table_columns(table):
        return _ce_error("الجدول ده مبيدعمش الاسترجاع", 400)
    engine = _db.get_engine()
    if engine is None:
        return _ce_error("لا يوجد اتصال بقاعدة البيانات", 503)
    try:
        pk = _db.get_primary_key(table)
        with engine.begin() as conn:
            try:
                conn.execute(text("SET @app_user = :u, @app_user_id = :uid, @app_ip = :ip, @app_batch = NULL"),
                             {"u": session.get("username"), "uid": session.get("user_id"), "ip": request.remote_addr})
            except Exception:
                pass
            res = conn.execute(text(f"UPDATE `{table}` SET `is_deleted` = 0 WHERE `{pk}` = :v"), {"v": pkval})
        if res.rowcount:
            reports._reports_refresh_after_write()
        return jsonify({"success": True, "restored": res.rowcount}), 200
    except Exception as e:
        return _ce_error(str(e), 500)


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
            old_safe = None if core.pd.isna(old) else reports._json_safe(old)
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
        return jsonify({"success": False, "message": f"فشل الحفظ: {ex}"}), 500
    _log_sheet_edit(table, sheet, records)
    logger.info("SHEET_EDIT user=%s table=%s sheet=%s cells=%s", session.get("username"), table, sheet, applied)
    return jsonify({"success": True, "saved": applied}), 200


def _log_sheet_edit(table, sheet, records):
    """يسجّل تعديلات المحرّر inline في audit_log كـ source='sheet_edit' (best-effort)."""
    import json
    import uuid
    from sqlalchemy import text
    engine = _db.get_engine()
    if engine is None or not records:
        return
    payload = {
        "sheet": sheet,
        "total": len(records),
        "edits": records[:500],   # سقف عشان الـ JSON ميكبرش
    }
    distinct_rows = len({r["row"] for r in records})
    try:
        with engine.begin() as conn:
            conn.execute(text(
                "INSERT INTO audit_log (table_name, operation, pk_value, changes, rows_affected, "
                "status, changed_by, ip_address, changed_at, user_id, source, batch_id) "
                "VALUES (:t, 'EDIT', :pk, :ch, :ra, 'success', :by, :ip, NOW(), :uid, 'sheet_edit', :bid)"
            ), {
                "t": table, "pk": sheet,
                "ch": json.dumps(payload, ensure_ascii=False),
                "ra": distinct_rows,
                "by": session.get("username"),
                "ip": request.remote_addr,
                "uid": session.get("user_id"),
                "bid": str(uuid.uuid4()),
            })
    except Exception as e:
        logger.warning("sheet edit audit failed: %s", e)


def _save_sheet_back(username, sheet, df):
    """يعيد كتابة الشيت المعدّل في ملف الإكسيل المؤقت مع الحفاظ على باقي الشيتات."""
    path = core._excel_cache[username]["path"]
    xf = core.pd.ExcelFile(path)
    names = xf.sheet_names
    data = {}
    for n in names:
        data[n] = df if n == sheet else xf.parse(n)
    xf.close()
    with core.pd.ExcelWriter(path, engine="openpyxl") as writer:
        for n, d in data.items():
            d.to_excel(writer, sheet_name=n, index=False)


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


# ── Insert ──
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
    logs = []
    try:
        result = _db.upload_dataframe_to_table(
            df, table,
            created_by=session.get("user_id"),
            username=session.get("username"),
            ip=request.remote_addr,
            log_callback=logs.append,
            progress_callback=lambda _: None,
        )
        result["logs"] = logs
        if result.get("success"):
            reports._reports_refresh_after_write()
        return jsonify(result), 200
    except _db.InvalidTableError as e:
        return jsonify({"success": False, "message": str(e), "logs": logs}), 400
    except Exception as e:
        return jsonify({"success": False, "message": _friendly_db_error(e), "logs": logs}), 500


# ── Update ──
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
    logs = []
    try:
        result = _db.update_dataframe_to_table(
            df, table,
            updated_by=session.get("user_id"),
            username=session.get("username"),
            ip=request.remote_addr,
            log_callback=logs.append,
            progress_callback=lambda _: None,
        )
        result["logs"] = logs
        if result.get("success"):
            reports._reports_refresh_after_write()
        return jsonify(result), 200
    except _db.InvalidTableError as e:
        return jsonify({"success": False, "message": str(e), "logs": logs}), 400
    except Exception as e:
        return jsonify({"success": False, "message": _friendly_db_error(e), "logs": logs}), 500


# ── Delete (Soft) ──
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
    logs = []
    try:
        result = _db.soft_delete_from_dataframe(
            df, table,
            updated_by=session.get("user_id"),
            username=session.get("username"),
            ip=request.remote_addr,
            log_callback=logs.append,
            progress_callback=lambda _: None,
        )
        result["logs"] = logs
        if result.get("success"):
            reports._reports_refresh_after_write()
        return jsonify(result), 200
    except _db.InvalidTableError as e:
        return jsonify({"success": False, "message": str(e), "logs": logs}), 400
    except Exception as e:
        return jsonify({"success": False, "message": _friendly_db_error(e), "logs": logs}), 500


# ════════════════════════════════════════
#   (1) قالب Excel جاهز لكل جدول
# ════════════════════════════════════════
def _insertable_columns(table):
    """أسماء الأعمدة اللي اليوزر بيملاها يدوي (بعد استبعاد النظام/المحسوب/التلقائي
    وإخفاء العمود الرقمي للـlookup — بنسيب العمود الودود بس)."""
    from sqlalchemy import text
    SKIP = {"created_at", "created_by", "updated_at", "updated_by", "is_deleted"}
    specs = _lookup_specs(table)
    hide = {s["id"] for s in specs if s.get("text") and s.get("id")}
    engine = _db.get_engine()
    cols = []
    with engine.connect() as conn:
        rows = conn.execute(text(
            "SELECT column_name, extra FROM information_schema.columns "
            "WHERE table_schema = DATABASE() AND table_name = :t ORDER BY ordinal_position"
        ), {"t": table}).fetchall()
    for cn, extra in rows:
        exu = (extra or "").upper()
        if cn.lower() in SKIP or "GENERATED" in exu or "AUTO_INCREMENT" in exu or cn in hide:
            continue
        cols.append(cn)
    return cols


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


# ════════════════════════════════════════
#   (2) فحص قبل الرفع (validation) + تصدير الصفوف اللي فيها مشاكل
# ════════════════════════════════════════
def _sheet_issue_rows(table, sheet):
    """(df, schema, {row_index: {col: reason}}, missing_cols, extra_cols, err) لكل الشيت."""
    df, err = core._load_sheet(session["username"], sheet)
    if df is None:
        return None, None, None, None, None, err
    schema = _table_schema(table)
    cols = [str(c) for c in df.columns]
    lower_schema = {c.lower() for c in schema}
    extra_cols = [c for c in cols if c.lower() not in lower_schema]
    file_lower = {c.lower() for c in cols}
    missing_cols = [c for c, m in schema.items()
                    if (not m["nullable"] and not m["generated"] and not m["auto"]
                        and not m["has_default"] and c.lower() not in file_lower)]
    issues = _validate_slice(df, schema)   # بيشتغل على أي df — هنا الشيت كامل
    return df, schema, issues, missing_cols, extra_cols, None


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


# ════════════════════════════════════════
#   (4) تراجع عن آخر عملية (Undo) — بالاعتماد على batch_id في audit_log
# ════════════════════════════════════════
@bp_data.route("/api/undo-last", methods=["POST"])
@limiter.limit("20 per minute")
@login_required
@db_required
@require_table_action("write", source="json", need_sheet=False,
                      deny_msg="مش مسموحلك تعدّل بيانات الجدول ده")
def api_undo_last():
    """يتراجع عن آخر عملية app على الجدول (Insert/Update/Delete) باستخدام تفاصيل الـtriggers."""
    import json
    import uuid
    from sqlalchemy import text
    table = g.ce_table
    engine = _db.get_engine()
    if engine is None:
        return _ce_error("لا يوجد اتصال بقاعدة البيانات", 503)
    pk = _db.get_primary_key(table)
    if not pk:
        return _ce_error("الجدول ده مفيهوش Primary Key — التراجع مش مدعوم", 400)
    try:
        with engine.begin() as conn:
            last = conn.execute(text(
                "SELECT operation, batch_id, changed_at FROM audit_log "
                "WHERE table_name = :t AND source = 'app' AND status = 'success' "
                "ORDER BY id DESC LIMIT 1"
            ), {"t": table}).fetchone()
            if not last:
                return jsonify({"success": False, "message": "مفيش عملية تتراجع عنها"}), 200
            op_app, bid, when = last
            if (op_app or "").upper() == "UNDO":
                return jsonify({"success": False, "message": "آخر حاجة كانت تراجع — مفيش عملية جديدة"}), 200
            if not bid:
                return jsonify({"success": False, "message": "العملية دي مش قابلة للتراجع (مفيش batch)"}), 200

            # تفاصيل الصفوف من أي مصدر (trigger للجداول الأساسية، app للجداول من غير triggers)
            details = conn.execute(text(
                "SELECT pk_value, operation, changes FROM audit_log "
                "WHERE table_name = :t AND batch_id = :b AND pk_value IS NOT NULL"
            ), {"t": table, "b": bid}).fetchall()
            if not details:
                return jsonify({"success": False, "message": "مفيش تفاصيل صفوف للتراجع"}), 200

            new_bid = str(uuid.uuid4())
            try:
                conn.execute(text("SET @app_user = :u, @app_user_id = :uid, @app_ip = :ip, @app_batch = :b"),
                             {"u": session.get("username"), "uid": session.get("user_id"),
                              "ip": request.remote_addr, "b": new_bid})
            except Exception:
                pass

            affected = 0
            for pkv, dop, ch in details:
                dop = (dop or "").upper()
                if pkv is None:
                    continue
                if dop == "INSERT":
                    r = conn.execute(text(f"DELETE FROM `{table}` WHERE `{pk}` = :v"), {"v": pkv})
                    affected += r.rowcount
                elif dop == "UPDATE":
                    try:
                        changes = json.loads(ch) if isinstance(ch, str) else (ch or {})
                    except Exception:
                        changes = {}
                    sets, params = [], {"v": pkv}
                    for i, (col, ov) in enumerate(changes.items()):
                        old = ov.get("old") if isinstance(ov, dict) else None
                        p = f"p{i}"
                        sets.append(f"`{col}` = :{p}")
                        params[p] = old
                    if sets:
                        r = conn.execute(text(f"UPDATE `{table}` SET {', '.join(sets)} WHERE `{pk}` = :v"), params)
                        affected += r.rowcount
                elif dop == "DELETE":
                    # عكس الحذف النهائي = إعادة إدراج الصف بقيمه القديمة
                    try:
                        changes = json.loads(ch) if isinstance(ch, str) else (ch or {})
                    except Exception:
                        changes = {}
                    cols, vals, params = [], [], {}
                    for i, (col, ov) in enumerate(changes.items()):
                        old = ov.get("old") if isinstance(ov, dict) else None
                        p = f"p{i}"
                        cols.append(f"`{col}`"); vals.append(f":{p}"); params[p] = old
                    if cols:
                        r = conn.execute(text(f"INSERT INTO `{table}` ({', '.join(cols)}) VALUES ({', '.join(vals)})"), params)
                        affected += r.rowcount

            conn.execute(text(
                "INSERT INTO audit_log (table_name, operation, source, batch_id, rows_affected, "
                "status, changed_by, user_id, ip_address, changed_at) "
                "VALUES (:t, 'UNDO', 'app', :b, :ra, 'success', :by, :uid, :ip, NOW())"
            ), {"t": table, "b": new_bid, "ra": affected, "by": session.get("username"),
                "uid": session.get("user_id"), "ip": request.remote_addr})

        reports._reports_refresh_after_write()
        return jsonify({"success": True, "undone": affected,
                        "message": f"اترجعنا عن آخر عملية ({op_app}) — {affected} صف"}), 200
    except Exception as e:
        return _ce_error(str(e), 500)


# ════════════════════════════════════════
#   تعديل/حذف صف مباشر على الجدول (كارت «تعديل الجدول»)
# ════════════════════════════════════════
_TABLEEDIT_SKIP = {"created_at", "created_by", "updated_at", "updated_by"}


def _editable_columns(table):
    """أعمدة قابلة للتعديل اليدوي (استبعاد النظام/المحسوب/التلقائي)، مع الاحتفاظ بـpk للعرض."""
    from sqlalchemy import text
    engine = _db.get_engine()
    editable, auto = [], set()
    with engine.connect() as conn:
        rows = conn.execute(text(
            "SELECT column_name, extra FROM information_schema.columns "
            "WHERE table_schema = DATABASE() AND table_name = :t ORDER BY ordinal_position"
        ), {"t": table}).fetchall()
    for cn, extra in rows:
        exu = (extra or "").upper()
        if "GENERATED" in exu or "AUTO_INCREMENT" in exu:
            auto.add(cn)
            continue
        if cn.lower() in _TABLEEDIT_SKIP or cn.lower() == "is_deleted":
            continue
        editable.append(cn)
    return editable, auto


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


def _has_audit_triggers(table):
    """هل الجدول عليه audit triggers؟ (الجداول الأساسية آه، جداول lookup غالباً لأ)."""
    from sqlalchemy import text
    engine = _db.get_engine()
    with engine.connect() as conn:
        n = conn.execute(text(
            "SELECT COUNT(*) FROM information_schema.TRIGGERS "
            "WHERE TRIGGER_SCHEMA = DATABASE() AND EVENT_OBJECT_TABLE = :t"
        ), {"t": table}).scalar()
    return bool(n)


def _fetch_row(conn, table, pk, pkval):
    from sqlalchemy import text
    row = conn.execute(text(f"SELECT * FROM `{table}` WHERE `{pk}` = :v"), {"v": pkval}).mappings().fetchone()
    return dict(row) if row else None


def _write_app_audit(conn, table, operation, pkval, changes, rows, bid):
    """يكتب صف audit على مستوى التطبيق (source='app'). pk_value=None = صف ملخّص فقط."""
    import json
    from sqlalchemy import text
    conn.execute(text(
        "INSERT INTO audit_log (table_name, operation, pk_value, changes, source, batch_id, "
        "rows_affected, status, changed_by, user_id, ip_address, changed_at) "
        "VALUES (:t, :op, :pk, :ch, 'app', :b, :ra, 'success', :by, :uid, :ip, NOW())"
    ), {"t": table, "op": operation, "pk": (str(pkval) if pkval is not None else None),
        "ch": (json.dumps(changes, ensure_ascii=False, default=str) if changes else None),
        "b": bid, "ra": rows, "by": session.get("username"),
        "uid": session.get("user_id"), "ip": request.remote_addr})


@bp_data.route("/api/update-row", methods=["POST"])
@limiter.limit("60 per minute")
@login_required
@db_required
@require_table_action("write", source="json", need_sheet=False,
                      deny_msg="مش مسموحلك تعدّل بيانات الجدول ده")
def api_update_row():
    """تعديل صف واحد بالـPrimary Key (يكتب فقط الأعمدة القابلة للتعديل)."""
    from sqlalchemy import text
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
    if not clean:
        return _ce_error("مفيش أعمدة صالحة للتعديل")
    engine = _db.get_engine()
    if engine is None:
        return _ce_error("لا يوجد اتصال بقاعدة البيانات", 503)
    try:
        import uuid
        bid = str(uuid.uuid4())
        has_trg = _has_audit_triggers(table)
        sets, params = [], {"pkv": pkval}
        for i, (col, val) in enumerate(clean.items()):
            p = f"p{i}"
            sets.append(f"`{col}` = :{p}")
            params[p] = val
        with engine.begin() as conn:
            try:
                conn.execute(text("SET @app_user = :u, @app_user_id = :uid, @app_ip = :ip, @app_batch = :b"),
                             {"u": session.get("username"), "uid": session.get("user_id"),
                              "ip": request.remote_addr, "b": bid})
            except Exception:
                pass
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
    from sqlalchemy import text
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
        import uuid
        bid = str(uuid.uuid4())
        has_trg = _has_audit_triggers(table)
        with engine.begin() as conn:
            try:
                conn.execute(text("SET @app_user = :u, @app_user_id = :uid, @app_ip = :ip, @app_batch = :b"),
                             {"u": session.get("username"), "uid": session.get("user_id"),
                              "ip": request.remote_addr, "b": bid})
            except Exception:
                pass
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


# ── دليل الجدول (تعليمات تلقائية من الـschema تظهر في الكونسول عند اختيار الجدول) ──
@bp_data.route("/api/table-guide")
@limiter.exempt
@login_required
@db_required
@require_table_action("view", source="args", need_sheet=False)
def api_table_guide():
    from sqlalchemy import text
    table = g.ce_table
    engine = _db.get_engine()
    if engine is None:
        return _ce_error("لا يوجد اتصال بقاعدة البيانات", 503)
    SYS = {"created_at", "updated_at", "created_by", "updated_by", "is_deleted"}
    try:
        pk = _db.get_primary_key(table)
        pk_auto = False
        with engine.connect() as conn:
            if pk:
                ex = conn.execute(text(
                    "SELECT extra FROM information_schema.columns "
                    "WHERE table_schema=DATABASE() AND table_name=:t AND column_name=:c"
                ), {"t": table, "c": pk}).scalar()
                pk_auto = "auto_increment" in (ex or "").lower()
            # قيود فريدة (غير الـPRIMARY)
            uq = {}
            for iname, col in conn.execute(text(
                "SELECT INDEX_NAME, COLUMN_NAME FROM information_schema.STATISTICS "
                "WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME=:t AND NON_UNIQUE=0 "
                "AND INDEX_NAME<>'PRIMARY' ORDER BY INDEX_NAME, SEQ_IN_INDEX"
            ), {"t": table}):
                uq.setdefault(iname, []).append(col)
        required = [c for c in _db.get_required_columns(table) if c not in SYS and c != (pk or "").lower()]
        dates    = [c for c in _db.get_date_columns(table) if c.lower() not in SYS]
        numeric  = [c for c in _db.get_numeric_columns(table) if c.lower() not in SYS]
        lookups  = [s["field"] for s in _lookup_specs(table)]
        return jsonify({
            "success": True, "table": table,
            "pk": pk, "pk_auto": pk_auto,
            "required": required, "dates": dates,
            "numeric_count": len(numeric), "lookups": lookups,
            "unique": [cols for cols in uq.values()],
        }), 200
    except Exception as e:
        return _ce_error(str(e), 500)
