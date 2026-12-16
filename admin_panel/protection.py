"""protection.py — حماية بيانات جداول الشركة، جدول جدول (للأدمن):

- الحذف القابل للاسترجاع: بيضيف عمود is_deleted للجدول. ده تعديل في جدول الشركة، فبيتعمل
  على خطوتين: الأولى بترجّع الأمر اللي هيتنفّذ بالظبط والتحذيرات، والتانية (confirm=true)
  بتاخد نسخة احتياطية كاملة من الجدول (جدول rasid_bak_…) وبعدين تضيف العمود.
- سجل التعديلات: بيركّب/يشيل triggers المراقبة على الجدول (audit_setup.py).
"""
import datetime
import hashlib

from sqlalchemy import text

import audit_setup
import settings
from . import bp_admin
from ._shared import *   # noqa: F401,F403

_POWER_BI_WARNING = ("تقارير Power BI (أو أي برنامج تاني) بتقرا من الجدول ده هتفضل تحسب الصفوف المحذوفة، "
                     "إلا لو التقرير اتعدّل وبقى بيستبعد الصفوف اللي is_deleted = 1.")


def _qi(name):
    return "`" + str(name).replace("`", "``") + "`"


def _work_tables():
    hidden = set(settings.get("hidden_tables") or [])
    return [t for t in _db.get_all_tables() if not is_system_table(t) and t not in hidden]


def _actor(conn):
    set_audit_actor(conn, session.get("username"), session.get("user_id"), request.remote_addr)


def _log(conn, table, operation, message):
    conn.execute(text(
        f"INSERT INTO {_db.AUDIT_TABLE} (table_name, operation, source, rows_affected, status, error_msg, "
        "user_id, changed_by, ip_address, changed_at) VALUES (:t, :op, 'app', 0, 'success', :m, :uid, :by, :ip, NOW())"),
        {"t": table, "op": operation, "m": message, "uid": session.get("user_id"),
         "by": session.get("username"), "ip": request.remote_addr})


@bp_admin.route("/api/protection")
@limiter.exempt
@admin_required
@db_required
def admin_protection_status():
    """كل جدول شغل: هل الحذف قابل للاسترجاع؟ هل التعديلات بتتسجّل؟ + مشاكل الصلاحيات."""
    engine = _db.get_engine()
    if engine is None:
        return _admin_error("تعذّر الاتصال بقاعدة البيانات", 503)
    try:
        chosen = set(settings.get("audited_tables") or [])
        with engine.connect() as conn:
            inst = audit_setup.installed(conn)
            problems = audit_setup.check_privileges(conn)
            soft = {r[0] for r in conn.execute(text(
                "SELECT TABLE_NAME FROM information_schema.COLUMNS "
                "WHERE TABLE_SCHEMA = DATABASE() AND COLUMN_NAME = 'is_deleted'"))}
        tables = [{"table": t, "soft_delete": t in soft,
                   "audited": inst.get(t, 0) == 3, "audit_chosen": t in chosen} for t in _work_tables()]
        return jsonify({"success": True, "tables": tables, "audit_problems": problems,
                        "power_bi_warning": _POWER_BI_WARNING}), 200
    except Exception as e:
        return _admin_error(str(e), 500)


@bp_admin.route("/api/protection/soft-delete", methods=["POST"])
@limiter.limit("20 per minute")
@admin_required
@db_required
def admin_enable_soft_delete():
    """تفعيل الحذف القابل للاسترجاع على جدول: معاينة أولاً، وبعد confirm=true نسخة احتياطية ثم ALTER."""
    data = request.get_json(silent=True) or {}
    table = (data.get("table") or "").strip()
    if table not in _work_tables():
        return _admin_error("جدول غير صالح", 400)
    engine = _db.get_engine()
    if engine is None:
        return _admin_error("تعذّر الاتصال بقاعدة البيانات", 503)
    if "is_deleted" in _db.get_table_columns(table):
        return jsonify({"success": True, "already": True,
                        "message": f"الحذف القابل للاسترجاع مفعّل بالفعل على «{table}» (فيه عمود is_deleted)."}), 200
    alter_sql = f"ALTER TABLE {_qi(table)} ADD COLUMN `is_deleted` TINYINT(1) NOT NULL DEFAULT 0"
    stamp = datetime.datetime.now().strftime("%Y%m%d%H%M%S")
    backup = f"rasid_bak_{hashlib.sha1(table.encode('utf-8')).hexdigest()[:8]}_{stamp}"
    if data.get("confirm") is not True:
        with engine.connect() as conn:
            rows = conn.execute(text(f"SELECT COUNT(*) FROM {_qi(table)}")).scalar() or 0
        return jsonify({"success": False, "needs_confirmation": True, "sql": alter_sql, "rows": int(rows),
                        "backup_table": backup, "warning": _POWER_BI_WARNING,
                        "message": f"هيتعمل نسخة احتياطية من «{table}» ({rows} صف) في جدول {backup}، "
                                   "وبعدين يتضاف عمود is_deleted. الصفوف الحالية كلها هتفضل ظاهرة."}), 409
    try:
        with engine.connect() as conn:
            conn.execute(text(f"CREATE TABLE {_qi(backup)} LIKE {_qi(table)}"))
            conn.execute(text(f"INSERT INTO {_qi(backup)} SELECT * FROM {_qi(table)}"))
            src = conn.execute(text(f"SELECT COUNT(*) FROM {_qi(table)}")).scalar()
            copied = conn.execute(text(f"SELECT COUNT(*) FROM {_qi(backup)}")).scalar()
            conn.commit()
            if src != copied:
                return _admin_error(f"النسخة الاحتياطية مش كاملة ({copied} من {src}) — مفيش تعديل اتعمل.", 500)
            conn.execute(text(alter_sql))
            conn.commit()
            _db.invalidate_table_info(table)
            if table in set(settings.get("audited_tables") or []):
                audit_setup.install(conn, [table])   # الـ triggers لازم تشمل العمود الجديد
            _actor(conn)
            _log(conn, table, "ALTER", f"تفعيل الحذف القابل للاسترجاع — نسخة احتياطية في {backup}")
            conn.commit()
        logger.info("SOFT_DELETE_ENABLED table=%s backup=%s by=%s", table, backup, session.get("username"))
        return jsonify({"success": True, "backup_table": backup, "warning": _POWER_BI_WARNING,
                        "message": f"اتفعّل الحذف القابل للاسترجاع على «{table}». النسخة الاحتياطية: {backup}"}), 200
    except Exception as e:
        return _admin_error(_db._friendly_row_error(e), 500)


@bp_admin.route("/api/protection/audit", methods=["POST"])
@limiter.limit("20 per minute")
@admin_required
@db_required
def admin_set_audit():
    """تشغيل/إيقاف تسجيل كل تعديلات جدول (triggers)."""
    data = request.get_json(silent=True) or {}
    table = (data.get("table") or "").strip()
    enabled = data.get("enabled") is True
    if table not in _work_tables():
        return _admin_error("جدول غير صالح", 400)
    engine = _db.get_engine()
    if engine is None:
        return _admin_error("تعذّر الاتصال بقاعدة البيانات", 503)
    try:
        with engine.connect() as conn:
            chosen = set(settings.get("audited_tables") or [])
            if enabled:
                audit_setup.install(conn, [table])
                chosen.add(table)
            else:
                audit_setup.remove(conn, [table])
                chosen.discard(table)
            settings.set("audited_tables", sorted(chosen), conn=conn)
            _actor(conn)
            _log(conn, table, "AUDIT", "تشغيل سجل التعديلات" if enabled else "إيقاف سجل التعديلات")
            conn.commit()
        return jsonify({"success": True, "audited": enabled}), 200
    except audit_setup.AuditSetupError as e:
        return _admin_error(str(e), 400)
    except Exception as e:
        return _admin_error(str(e), 500)
