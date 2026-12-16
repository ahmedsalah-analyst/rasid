"""data_entry/review.py — نشاط الجدول، سلة المحذوفات، والتراجع عن عمليات الجلسة."""
import io, json, os, tempfile, uuid
from flask import request, jsonify, session, g, send_file
from sqlalchemy import text
import core
from core import (_db, limiter, logger, _ce_error,
    login_required, db_required, require_table_action, _filter_allowed_tables)
from . import bp_data
from ._shared import *   # noqa: F401,F403 (helpers + constants)


def _qi(name):
    """اسم عمود بين backticks متأمّنة (بمضاعفة أي ` جوّه) — الأسماء هنا جاية من rasid_audit_log."""
    return "`" + str(name).replace("`", "``") + "`"


@bp_data.route("/api/table-activity")
@limiter.exempt
@login_required
@db_required
@require_table_action("view", source="args", need_sheet=False)
def api_table_activity():
    """آخر عمليات على الجدول من rasid_audit_log."""
    table = g.ce_table
    engine = _db.get_engine()
    if engine is None:
        return _ce_error("لا يوجد اتصال بقاعدة البيانات", 503)
    try:
        with engine.connect() as conn:
            rows = conn.execute(text(
                "SELECT operation, changed_by, changed_at, rows_affected, status, source, ip_address "
                "FROM rasid_audit_log WHERE table_name = :t ORDER BY changed_at DESC, id DESC LIMIT 60"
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
    """صفوف محذوفة (is_deleted=1) لاسترجاعها — كل صف ومعاه مفتاحه الكامل."""
    table = g.ce_table
    engine = _db.get_engine()
    if engine is None:
        return _ce_error("لا يوجد اتصال بقاعدة البيانات", 503)
    try:
        if "is_deleted" not in _db.get_table_columns(table):
            return jsonify({"success": True, "supported": False, "items": []}), 200
        with engine.connect() as conn:
            pk, label = _table_pk_and_label(conn, table)
            if not pk:
                return jsonify({"success": True, "supported": False, "items": []}), 200
            cols = list(dict.fromkeys(pk + [label]))
            order = ", ".join(f"{_qi(c)} DESC" for c in pk)
            rows = conn.execute(text(
                f"SELECT {', '.join(_qi(c) for c in cols)} FROM {_qi(table)} "
                f"WHERE `is_deleted` = 1 ORDER BY {order} LIMIT 500")).mappings().fetchall()
        items = [{"pk": _db.key_of(dict(r), pk),
                  "label": (str(r[label])[:120] if r[label] is not None else "")} for r in rows]
        return jsonify({"success": True, "supported": True, "items": items,
                        "pk": pk[0], "pk_cols": pk}), 200
    except Exception as e:
        return _ce_error(str(e), 500)


def restore_rows(conn, table, pk, keys) -> int:
    """يرجّع صفوف محذوفة (is_deleted 1 → 0) بمفاتيحها الكاملة. بيرجّع عدد اللي اترجع فعلاً."""
    n = 0
    for i, key in enumerate(keys):
        where, params = _db.key_where(pk, key, prefix=f"k{i}_")
        n += conn.execute(text(
            f"UPDATE {_qi(table)} SET `is_deleted` = 0 WHERE {where} AND `is_deleted` = 1"), params).rowcount
    return n


@bp_data.route("/api/table-restore", methods=["POST"])
@limiter.limit("60 per minute")
@login_required
@db_required
@require_table_action("write", source="json", need_sheet=False,
                      deny_msg="مش مسموحلك تسترجع بيانات في الجدول ده")
def api_table_restore():
    """استرجاع صف/صفوف محذوفة. يقبل pks (مصفوفة مفاتيح) أو pk (واحد)."""
    table = g.ce_table
    data = request.get_json(silent=True) or {}
    keys = data.get("pks")
    if keys is None:
        keys = [data["pk"]] if data.get("pk") not in (None, "") else []
    keys = [k for k in keys if k not in (None, "")][:500]
    if not keys:
        return _ce_error("مفتاح الصف مطلوب")
    engine = _db.get_engine()
    if engine is None:
        return _ce_error("لا يوجد اتصال بقاعدة البيانات", 503)
    try:
        if "is_deleted" not in _db.get_table_columns(table):
            return _ce_error("الجدول ده مبيدعمش الاسترجاع", 400)
        pk = _db.get_primary_key_columns(table)
        with engine.begin() as conn:
            _set_audit_session(conn)
            n = restore_rows(conn, table, pk, keys)
        return jsonify({"success": True, "restored": n, "requested": len(keys)}), 200
    except _db.RowKeyError as e:
        return _ce_error(str(e), 400)
    except Exception as e:
        return _ce_error(str(e), 500)


class _UndoConflict(Exception):
    pass


def _parse_changes(ch):
    try:
        changes = json.loads(ch) if isinstance(ch, str) else (ch or {})
    except Exception:
        changes = {}
    return changes if isinstance(changes, dict) else {}


@bp_data.route("/api/undo-last", methods=["POST"])
@limiter.limit("20 per minute")
@login_required
@db_required
@require_table_action("write", source="json", need_sheet=False,
                      deny_msg="مش مسموحلك تعدّل بيانات الجدول ده")
def api_undo_last():
    """يتراجع عن آخر عملية ليك على الجدول في الجلسة دي (إضافة/تعديل/حذف).

    قبل ما يرجّع أي صف بيتأكد إن الصف لسه زي ما العملية سابته؛ لو حد عدّله بعدها
    (من راصد أو من برّه) التراجع كله بيتلغي ومفيش حاجة بتتغيّر."""
    table = g.ce_table
    engine = _db.get_engine()
    if engine is None:
        return _ce_error("لا يوجد اتصال بقاعدة البيانات", 503)
    try:
        pk = _db.get_primary_key_columns(table)
        if not pk:
            return _ce_error("الجدول ده مفيهوش Primary Key — التراجع مش مدعوم", 400)
        with engine.begin() as conn:
            last = conn.execute(text(
                "SELECT operation, batch_id, id, user_id FROM rasid_audit_log "
                "WHERE table_name = :t AND source = 'app' AND status = 'success' "
                "AND operation <> 'UNDO' AND batch_id IS NOT NULL "
                "AND NOT EXISTS (SELECT 1 FROM rasid_audit_log u WHERE u.table_name = :t "
                "  AND u.operation = 'UNDO' AND u.undo_of = rasid_audit_log.batch_id) "
                "ORDER BY id DESC LIMIT 1"), {"t": table}).fetchone()
            if not last:
                return jsonify({"success": False, "message": "مفيش عملية تتراجع عنها"}), 200
            op_app, bid, op_id, op_uid = last
            if op_uid is not None and session.get("user_id") is not None and int(op_uid) != int(session.get("user_id")):
                return jsonify({"success": False,
                                "message": "آخر عملية على الجدول ده مش بتاعتك — مينفعش تتراجع عنها"}), 200
            if op_id is not None and int(op_id) <= int(session.get("login_audit_id") or 0):
                return jsonify({"success": False,
                                "message": "العملية دي من جلسة سابقة — التراجع بيشتغل على عمليات جلستك الحالية بس"}), 200
            details = conn.execute(text(
                "SELECT pk_value, operation, changes FROM rasid_audit_log "
                "WHERE table_name = :t AND batch_id = :b AND pk_value IS NOT NULL ORDER BY id DESC"),
                {"t": table, "b": bid}).fetchall()
            if not details:
                return jsonify({"success": False, "message": "مفيش تفاصيل صفوف للتراجع"}), 200

            new_bid = str(uuid.uuid4())
            _set_audit_session(conn, new_bid)
            affected = 0
            try:
                for pkv, dop, ch in details:
                    dop = (dop or "").upper()
                    key = _db.key_from_text(pkv, pk)
                    where, wparams = _db.key_where(pk, key)
                    changes = _parse_changes(ch)
                    current = _fetch_row(conn, table, pk, key, lock=True)
                    if dop == "INSERT":
                        if current is None:
                            continue   # اتحذف خلاص
                        if any(not _same_value(current.get(c), ov.get("new")) for c, ov in changes.items()
                               if isinstance(ov, dict) and c in current):
                            raise _UndoConflict(pkv)
                        affected += conn.execute(text(f"DELETE FROM {_qi(table)} WHERE {where}"), wparams).rowcount
                    elif dop == "UPDATE":
                        if current is None:
                            raise _UndoConflict(pkv)
                        sets, params = [], dict(wparams)
                        for i, (col, ov) in enumerate(changes.items()):
                            if not isinstance(ov, dict) or col not in current:
                                continue
                            if not _same_value(current.get(col), ov.get("new")):
                                raise _UndoConflict(pkv)
                            sets.append(f"{_qi(col)} = :p{i}")
                            params[f"p{i}"] = ov.get("old")
                        if sets:
                            affected += conn.execute(text(
                                f"UPDATE {_qi(table)} SET {', '.join(sets)} WHERE {where}"), params).rowcount
                    elif dop == "DELETE":
                        if current is not None:
                            raise _UndoConflict(pkv)   # فيه صف بنفس المفتاح اتضاف بعد الحذف
                        cols = [c for c, ov in changes.items() if isinstance(ov, dict)]
                        if cols:
                            params = {f"p{i}": changes[c].get("old") for i, c in enumerate(cols)}
                            affected += conn.execute(text(
                                f"INSERT INTO {_qi(table)} ({', '.join(_qi(c) for c in cols)}) "
                                f"VALUES ({', '.join(f':p{i}' for i in range(len(cols)))})"), params).rowcount
            except _UndoConflict as uc:
                conn.rollback()
                return jsonify({"success": False, "conflict": True,
                                "message": f"مينفعش تتراجع: الصف ({uc}) اتغيّر بعد العملية دي "
                                           "(من راصد أو من برّه). مفيش أي حاجة اتغيّرت."}), 200
            # undo_of = الـbatch اللي اترجع عنه (عشان مانرجعش عنه تاني)
            conn.execute(text(
                "INSERT INTO rasid_audit_log (table_name, operation, source, batch_id, rows_affected, "
                "status, changed_by, user_id, ip_address, changed_at, changes, undo_of) "
                "VALUES (:t, 'UNDO', 'app', :b, :ra, 'success', :by, :uid, :ip, NOW(), :ch, :undid)"
            ), {"t": table, "b": new_bid, "ra": affected, "by": session.get("username"),
                "uid": session.get("user_id"), "ip": request.remote_addr,
                "ch": json.dumps({"undid_batch": bid}), "undid": bid})
        return jsonify({"success": True, "undone": affected,
                        "message": f"اترجعنا عن آخر عملية ({op_app}) — {affected} صف"}), 200
    except _db.RowKeyError as e:
        return _ce_error(str(e), 400)
    except Exception as e:
        return _ce_error(str(e), 500)


def _same_value(a, b) -> bool:
    """القيمة الحالية في القاعدة = القيمة اللي العملية كتبتها؟ (مقارنة كنص بعد التطبيع)."""
    a = core.json_safe(a)
    if a is None or b is None:
        return a is None and b is None
    sa, sb = str(a), str(b)
    if sa == sb:
        return True
    try:
        return float(sa) == float(sb)
    except ValueError:
        pass
    norm = lambda x: x.replace("T", " ").replace(" 00:00:00", "").rstrip("0").rstrip(".")
    return norm(sa) == norm(sb)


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
                "SELECT operation, changed_at, rows_affected, status FROM rasid_audit_log "
                "WHERE table_name = :t AND source = 'app' AND user_id = :uid AND id > :lid "
                "ORDER BY id DESC LIMIT 100"
            ), {"t": table, "uid": uid, "lid": lid}).fetchall()
            # في تراجع متاح طالما لسه فيه عملية (مش UNDO) مااتّرجعناش عنها — بيمشي خطوة خطوة
            nxt = conn.execute(text(
                "SELECT 1 FROM rasid_audit_log "
                "WHERE table_name = :t AND source = 'app' AND status = 'success' "
                "AND operation <> 'UNDO' AND batch_id IS NOT NULL "
                "AND NOT EXISTS (SELECT 1 FROM rasid_audit_log u WHERE u.table_name = :t "
                "  AND u.operation = 'UNDO' AND u.undo_of = rasid_audit_log.batch_id) LIMIT 1"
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

