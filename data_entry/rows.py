"""data_entry/rows.py — routes (نفس الـURLs، تقسيم داخلي)."""
import io, json, os, tempfile, uuid
from flask import request, jsonify, session, g, send_file
from sqlalchemy import text
import core, reports
from core import (_db, limiter, logger, _ce_error,
    login_required, db_required, require_table_action, _filter_allowed_tables)
from . import bp_data
from ._shared import *   # noqa: F401,F403 (helpers + constants)

@bp_data.route("/api/table-schema")
@limiter.exempt
@login_required
@db_required
@require_table_action("view", source="args", need_sheet=False)
def api_table_schema():
    """أعمدة الجدول + خصائصها لبناء نموذج إدخال صف ديناميكي."""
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
    return _run_df_write(_db.upload_dataframe_to_table, df, table, "created_by")


@bp_data.route("/api/table-guide")
@limiter.exempt
@login_required
@db_required
@require_table_action("view", source="args", need_sheet=False)
def api_table_guide():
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

