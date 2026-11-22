"""data_entry/review.py — routes (نفس الـURLs، تقسيم داخلي)."""
import io, json, os, tempfile, uuid
from flask import request, jsonify, session, g, send_file
from sqlalchemy import text
import core, reports
from core import (_db, limiter, logger, _ce_error,
    login_required, db_required, require_table_action, _filter_allowed_tables)
from . import bp_data
from ._shared import *   # noqa: F401,F403 (helpers + constants)


def _qi(name):
    """اسم عمود بين backticks متأمّنة (بمضاعفة أي ` جوّه) — الأسماء هنا جاية من audit_log."""
    return "`" + str(name).replace("`", "``") + "`"


@bp_data.route("/api/table-activity")
@limiter.exempt
@login_required
@db_required
@require_table_action("view", source="args", need_sheet=False)
def api_table_activity():
    """آخر عمليات على الجدول من audit_log."""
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
            "at": core.fmt_dt(r[2]),
            "rows": r[3], "status": r[4], "source": r[5], "ip": r[6],
        } for r in rows]
        return jsonify({"success": True, "items": items}), 200
    except Exception as e:
        return _ce_error(str(e), 500)


@bp_data.route("/api/table-deleted")
@limiter.exempt
@login_required
@db_required
@require_table_action("view", source="args", need_sheet=False)
def api_table_deleted():
    """صفوف محذوفة (is_deleted=1) لاسترجاعها."""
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
    """استرجاع صف/صفوف محذوفة (is_deleted = 0). يقبل pks (مصفوفة) أو pk (واحد)."""
    from sqlalchemy import bindparam
    table = g.ce_table
    data = request.get_json(silent=True) or {}
    pks = core.parse_pks(data)
    if not pks:
        return _ce_error("مفتاح الصف مطلوب")
    if "is_deleted" not in _db.get_table_columns(table):
        return _ce_error("الجدول ده مبيدعمش الاسترجاع", 400)
    engine = _db.get_engine()
    if engine is None:
        return _ce_error("لا يوجد اتصال بقاعدة البيانات", 503)
    try:
        pk = _db.get_primary_key(table)
        with engine.begin() as conn:
            _set_audit_session(conn)
            stmt = text(f"UPDATE `{table}` SET `is_deleted` = 0 WHERE `{pk}` IN :vals AND `is_deleted` = 1"
                        ).bindparams(bindparam("vals", expanding=True))
            res = conn.execute(stmt, {"vals": pks})
        if res.rowcount:
            reports._reports_refresh_after_write()
        return jsonify({"success": True, "restored": res.rowcount, "requested": len(pks)}), 200
    except Exception as e:
        return _ce_error(str(e), 500)


@bp_data.route("/api/undo-last", methods=["POST"])
@limiter.limit("20 per minute")
@login_required
@db_required
@require_table_action("write", source="json", need_sheet=False,
                      deny_msg="مش مسموحلك تعدّل بيانات الجدول ده")
def api_undo_last():
    """يتراجع عن آخر عملية app على الجدول (Insert/Update/Delete) باستخدام تفاصيل الـtriggers."""
    table = g.ce_table
    engine = _db.get_engine()
    if engine is None:
        return _ce_error("لا يوجد اتصال بقاعدة البيانات", 503)
    pk = _db.get_primary_key(table)
    if not pk:
        return _ce_error("الجدول ده مفيهوش Primary Key — التراجع مش مدعوم", 400)
    try:
        with engine.begin() as conn:
            # أحدث عملية لسه مااتّرجعناش عنها — بنتخطى أي batch اترجع عنه UNDO قبل كده
            # (التراجع بيمشي خطوة خطوة: كل نداء بياخد اللي قبله). كل UNDO بيسجّل batch اللي رجّعه.
            last = conn.execute(text(
                "SELECT operation, batch_id, id, user_id FROM audit_log "
                "WHERE table_name = :t AND source = 'app' AND status = 'success' "
                "AND operation <> 'UNDO' AND batch_id IS NOT NULL "
                "AND batch_id NOT IN ("
                "  SELECT JSON_UNQUOTE(JSON_EXTRACT(changes, '$.undid_batch')) FROM audit_log "
                "  WHERE table_name = :t AND operation = 'UNDO' AND changes IS NOT NULL"
                ") "
                "ORDER BY id DESC LIMIT 1"
            ), {"t": table}).fetchone()
            if not last:
                return jsonify({"success": False, "message": "مفيش عملية تتراجع عنها"}), 200
            op_app, bid, op_id, op_uid = last
            # نطاق الأمان: عملياتك إنت بس + من الجلسة الحالية بس (بالـ id مش الوقت)
            if op_uid is not None and session.get("user_id") is not None and int(op_uid) != int(session.get("user_id")):
                return jsonify({"success": False,
                                "message": "آخر عملية على الجدول ده مش بتاعتك — مينفعش تتراجع عنها"}), 200
            if op_id is not None and int(op_id) <= int(session.get("login_audit_id") or 0):
                return jsonify({"success": False,
                                "message": "العملية دي من جلسة سابقة — التراجع بيشتغل على عمليات جلستك الحالية بس"}), 200

            # تفاصيل الصفوف من أي مصدر (trigger للجداول الأساسية، app للجداول من غير triggers)
            details = conn.execute(text(
                "SELECT pk_value, operation, changes FROM audit_log "
                "WHERE table_name = :t AND batch_id = :b AND pk_value IS NOT NULL"
            ), {"t": table, "b": bid}).fetchall()
            if not details:
                return jsonify({"success": False, "message": "مفيش تفاصيل صفوف للتراجع"}), 200

            new_bid = str(uuid.uuid4())
            _set_audit_session(conn, new_bid)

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
                        sets.append(f"{_qi(col)} = :{p}")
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
                        cols.append(_qi(col)); vals.append(f":{p}"); params[p] = old
                    if cols:
                        r = conn.execute(text(f"INSERT INTO `{table}` ({', '.join(cols)}) VALUES ({', '.join(vals)})"), params)
                        affected += r.rowcount

            conn.execute(text(
                "INSERT INTO audit_log (table_name, operation, source, batch_id, rows_affected, "
                "status, changed_by, user_id, ip_address, changed_at, changes) "
                "VALUES (:t, 'UNDO', 'app', :b, :ra, 'success', :by, :uid, :ip, NOW(), :ch)"
            ), {"t": table, "b": new_bid, "ra": affected, "by": session.get("username"),
                "uid": session.get("user_id"), "ip": request.remote_addr,
                "ch": json.dumps({"undid_batch": bid})})

        reports._reports_refresh_after_write()
        return jsonify({"success": True, "undone": affected,
                        "message": f"اترجعنا عن آخر عملية ({op_app}) — {affected} صف"}), 200
    except Exception as e:
        return _ce_error(str(e), 500)


@bp_data.route("/api/my-operations")
@limiter.exempt
@login_required
@db_required
@require_table_action("view", source="args", need_sheet=False)
def api_my_operations():
    """قايمة عملياتي على الجدول من الجلسة الحالية (للأحدث أولًا) — لكارت التراجع.
    التراجع مسموح على الأحدث بس (can_undo)."""
    table = g.ce_table
    engine = _db.get_engine()
    if engine is None:
        return _ce_error("لا يوجد اتصال بقاعدة البيانات", 503)
    uid = session.get("user_id")
    lid = session.get("login_audit_id") or 0
    _OPS_AR = {"INSERT": "إضافة", "UPDATE": "تعديل", "DELETE": "حذف", "UNDO": "تراجع", "RESTORE": "استرجاع"}
    try:
        with engine.connect() as conn:
            rows = conn.execute(text(
                "SELECT operation, changed_at, rows_affected, status FROM audit_log "
                "WHERE table_name = :t AND source = 'app' AND user_id = :uid AND id > :lid "
                "ORDER BY id DESC LIMIT 100"
            ), {"t": table, "uid": uid, "lid": lid}).fetchall()
            # في تراجع متاح طالما لسه فيه عملية (مش UNDO) مااتّرجعناش عنها — بيمشي خطوة خطوة
            nxt = conn.execute(text(
                "SELECT 1 FROM audit_log "
                "WHERE table_name = :t AND source = 'app' AND status = 'success' "
                "AND operation <> 'UNDO' AND batch_id IS NOT NULL "
                "AND batch_id NOT IN ("
                "  SELECT JSON_UNQUOTE(JSON_EXTRACT(changes, '$.undid_batch')) FROM audit_log "
                "  WHERE table_name = :t AND operation = 'UNDO' AND changes IS NOT NULL"
                ") LIMIT 1"
            ), {"t": table}).fetchone()
        items = [{
            "op": r[0], "op_ar": _OPS_AR.get((r[0] or "").upper(), r[0]),
            "at": core.fmt_dt(r[1]),
            "rows": r[2], "status": r[3],
        } for r in rows]
        can_undo = nxt is not None
        return jsonify({"success": True, "items": items, "can_undo": can_undo}), 200
    except Exception as e:
        return _ce_error(str(e), 500)

