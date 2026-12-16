"""
audit_setup.py — يولّد ويركّب triggers الأوديت على جداول الشغل (تكتب في rasid_audit_log).

الفكرة: MySQL مبيقدرش يعمل trigger عام يمشي على أعمدة أي جدول ديناميكياً، فبنقرأ
أعمدة كل جدول من INFORMATION_SCHEMA ونولّد له 3 triggers (AFTER INSERT/UPDATE/DELETE)
بتكتب في جدول rasid_audit_log المركزي. أي تعديل من أي مصدر (التطبيق أو مباشرة على القاعدة)
بيتسجّل.

الاستخدام:
    python audit_setup.py install         يركّب/يحدّث كل الـ triggers (آمن يتكرّر)
    python audit_setup.py status          يعرض عدد الـ triggers المركّبة لكل جدول
    python audit_setup.py drop             يشيل كل triggers الأوديت
    python audit_setup.py prune --days 180 يمسح سجلات أقدم من N يوم (أرشفة/تنظيف)

مهم: بعد أي تعديل في أعمدة أي جدول (migration فيه ALTER)، شغّل "install" تاني عشان
الـ triggers تتحدّث بالأعمدة الجديدة.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

# جداول مستبعدة من الأوديت: كل جداول راصد نفسه (rasid_*) وجداول النظام من النسخة القديمة (قبل راصد)
_LEGACY_SYSTEM_TABLES = {"app_users", "audit_log", "schema_migrations", "user_sessions"}


def _excluded(table: str) -> bool:
    t = table.lower()
    return t.startswith("rasid_") or t in _LEGACY_SYSTEM_TABLES

# أعمدة مستبعدة من الأوديت في كل الجداول (بالحروف الصغيرة):
#   password_hash: أمان — مش عايزين الهاش يتخزّن في جدول ممكن يتقري على نطاق أوسع
#   failed_attempts/locked_until: حالة قفل الحساب — بتتغيّر مع كل محاولة دخول
#     ومش عايزينها تعمل ضوضاء في سجل التعديلات
EXCLUDE_COLUMNS = {"password_hash", "failed_attempts", "locked_until"}


def _engine():
    engine = config.get_engine()
    if engine is None:
        raise SystemExit("❌ لا يوجد اتصال بقاعدة البيانات (راجع db_config.json)")
    return engine


def _q(name: str) -> str:
    """يقتبس identifier بـ backticks بشكل آمن."""
    return "`" + name.replace("`", "``") + "`"


def _sql_str(s: str) -> str:
    """literal نصّي آمن للـ SQL (يضاعف علامات الاقتباس المفردة)."""
    return "'" + s.replace("'", "''") + "'"


def _target_tables(conn):
    rows = conn.exec_driver_sql(
        "SELECT TABLE_NAME FROM INFORMATION_SCHEMA.TABLES "
        "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_TYPE = 'BASE TABLE'"
    ).fetchall()
    return sorted(r[0] for r in rows if not _excluded(r[0]))


def _columns(conn, table):
    # يستبعد الأعمدة المولّدة (GENERATED) لأنها محسوبة مش تعديل حقيقي من مستخدم
    rows = conn.exec_driver_sql(
        "SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS "
        "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = %s "
        "AND (GENERATION_EXPRESSION IS NULL OR GENERATION_EXPRESSION = '') "
        "ORDER BY ORDINAL_POSITION",
        (table,),
    ).fetchall()
    return [r[0] for r in rows if r[0].lower() not in EXCLUDE_COLUMNS]


def _pk_columns(conn, table):
    rows = conn.exec_driver_sql(
        "SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.KEY_COLUMN_USAGE "
        "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = %s AND CONSTRAINT_NAME = 'PRIMARY' "
        "ORDER BY ORDINAL_POSITION",
        (table,),
    ).fetchall()
    return [r[0] for r in rows]


_CHANGED_BY = "COALESCE(@app_user, CONCAT('direct:', SUBSTRING_INDEX(CURRENT_USER(), '@', 1)))"


def _pk_expr(prefix, pk_cols):
    if not pk_cols:
        return "NULL"
    if len(pk_cols) == 1:
        return f"CAST({prefix}.{_q(pk_cols[0])} AS CHAR)"
    parts = ", ".join(f"CAST({prefix}.{_q(c)} AS CHAR)" for c in pk_cols)
    return f"CONCAT_WS('||', {parts})"


def _json_path(col):
    """path لمفتاح JSON آمن (يهرّب علامات الاقتباس المزدوجة والباك-سلاش) كـ literal نصّي SQL."""
    key = col.replace("\\", "\\\\").replace('"', '\\"')
    return _sql_str(f'$."{key}"')


def _json_full(prefix, cols, side):
    """JSON_OBJECT لكل الأعمدة: side='new' للإدراج (old=null)، 'old' للحذف (new=null)."""
    pairs = []
    for c in cols:
        if side == "new":
            val = f"JSON_OBJECT('old', NULL, 'new', {prefix}.{_q(c)})"
        else:
            val = f"JSON_OBJECT('old', {prefix}.{_q(c)}, 'new', NULL)"
        pairs.append(f"{_sql_str(c)}, {val}")
    return "JSON_OBJECT(" + ", ".join(pairs) + ")"


def _triggers_for(table, cols, pk_cols):
    """يرجّع [(trigger_name, create_sql), ...] للجدول."""
    t_lit = _sql_str(table)
    pk_new = _pk_expr("NEW", pk_cols)
    pk_old = _pk_expr("OLD", pk_cols)

    # الأعمدة الموحّدة: صفوف الـ trigger بتملا source='trigger' + التفاصيل، وبتقرا
    # user_id/ip/batch من session vars (@app_user_id/@app_ip/@app_batch) اللي التطبيق
    # بيحطّها قبل التعديل — لو تعديل مباشر بيفضلوا NULL.
    COLS = ("(source, batch_id, table_name, operation, pk_value, changes, "
            "user_id, changed_by, ip_address, changed_at)")

    ins_name = f"audit_{table}_ins"
    ins = (
        f"CREATE TRIGGER {_q(ins_name)} AFTER INSERT ON {_q(table)} FOR EACH ROW\n"
        f"INSERT INTO rasid_audit_log {COLS}\n"
        f"VALUES ('trigger', @app_batch, {t_lit}, 'INSERT', {pk_new}, {_json_full('NEW', cols, 'new')}, "
        f"@app_user_id, {_CHANGED_BY}, @app_ip, NOW());"
    )

    del_name = f"audit_{table}_del"
    dele = (
        f"CREATE TRIGGER {_q(del_name)} AFTER DELETE ON {_q(table)} FOR EACH ROW\n"
        f"INSERT INTO rasid_audit_log {COLS}\n"
        f"VALUES ('trigger', @app_batch, {t_lit}, 'DELETE', {pk_old}, {_json_full('OLD', cols, 'old')}, "
        f"@app_user_id, {_CHANGED_BY}, @app_ip, NOW());"
    )

    # UPDATE: الأعمدة اللي اتغيّرت بس (<=> مقارنة آمنة مع NULL)
    upd_name = f"audit_{table}_upd"
    lines = ["  DECLARE v_changes JSON DEFAULT JSON_OBJECT();"]
    for c in cols:
        # JSON_SET (مش JSON_MERGE_PATCH) عشان يحافظ على قيم null داخل الكائن —
        # المرج-باتش بيشيل المفاتيح اللي قيمتها null (RFC 7396) وده بيضيّع معلومة
        # إن العمود كان/بقى NULL.
        lines.append(
            f"  IF NOT (OLD.{_q(c)} <=> NEW.{_q(c)}) THEN "
            f"SET v_changes = JSON_SET(v_changes, {_json_path(c)}, "
            f"JSON_OBJECT('old', OLD.{_q(c)}, 'new', NEW.{_q(c)})); "
            f"END IF;"
        )
    lines.append("  IF JSON_LENGTH(v_changes) > 0 THEN")
    lines.append(
        f"    INSERT INTO rasid_audit_log {COLS} "
        f"VALUES ('trigger', @app_batch, {t_lit}, 'UPDATE', {pk_new}, v_changes, "
        f"@app_user_id, {_CHANGED_BY}, @app_ip, NOW());"
    )
    lines.append("  END IF;")
    upd = (
        f"CREATE TRIGGER {_q(upd_name)} AFTER UPDATE ON {_q(table)} FOR EACH ROW\n"
        f"BEGIN\n" + "\n".join(lines) + "\nEND;"
    )

    return [(ins_name, ins), (upd_name, upd), (del_name, dele)]


def cmd_install():
    engine = _engine()
    with engine.connect() as conn:
        tables = _target_tables(conn)
        total = 0
        for t in tables:
            cols = _columns(conn, t)
            if not cols:
                print(f"  ⚠️  تخطّي {t} (مفيش أعمدة قابلة للأوديت)")
                continue
            pk = _pk_columns(conn, t)
            for name, create_sql in _triggers_for(t, cols, pk):
                # نضاعف أي % عشان pymysql بيعامل الـ SQL كـ format string (paramstyle)
                # فأي عمود اسمه فيه % (زي «نسبة %») بيكسر التنفيذ من غير المضاعفة.
                conn.exec_driver_sql(f"DROP TRIGGER IF EXISTS {_q(name)}".replace("%", "%%"))
                conn.exec_driver_sql(create_sql.replace("%", "%%"))
                total += 1
            pk_note = ", ".join(pk) if pk else "بدون PK"
            print(f"  ✅ {t} ({len(cols)} عمود، PK: {pk_note})")
        print(f"\n✅ اتركّب {total} trigger على {len(tables)} جدول.")


def cmd_status():
    engine = _engine()
    with engine.connect() as conn:
        rows = conn.exec_driver_sql(
            "SELECT EVENT_OBJECT_TABLE, COUNT(*) FROM INFORMATION_SCHEMA.TRIGGERS "
            "WHERE TRIGGER_SCHEMA = DATABASE() AND TRIGGER_NAME LIKE %s "
            "GROUP BY EVENT_OBJECT_TABLE ORDER BY EVENT_OBJECT_TABLE",
            ("audit_%",),
        ).fetchall()
        if not rows:
            print("مفيش triggers أوديت مركّبة. شغّل: python audit_setup.py install")
            return
        print("triggers الأوديت المركّبة:")
        for table, cnt in rows:
            print(f"  {table}: {cnt}/3")
        total_rows = conn.exec_driver_sql("SELECT COUNT(*) FROM rasid_audit_log").scalar()
        print(f"\nإجمالي الجداول المراقَبة: {len(rows)} | سجلات الأوديت الحالية: {total_rows}")


def cmd_drop():
    engine = _engine()
    with engine.connect() as conn:
        rows = conn.exec_driver_sql(
            "SELECT TRIGGER_NAME FROM INFORMATION_SCHEMA.TRIGGERS "
            "WHERE TRIGGER_SCHEMA = DATABASE() AND TRIGGER_NAME LIKE %s",
            ("audit_%",),
        ).fetchall()
        for (name,) in rows:
            conn.exec_driver_sql(f"DROP TRIGGER IF EXISTS {_q(name)}")
        print(f"✅ اتشال {len(rows)} trigger أوديت.")


def cmd_prune(days):
    engine = _engine()
    with engine.begin() as conn:
        r = conn.exec_driver_sql(
            "DELETE FROM rasid_audit_log WHERE changed_at < (NOW() - INTERVAL %s DAY)", (days,)
        )
        print(f"✅ اتمسح {r.rowcount} سجل أقدم من {days} يوم.")


def main():
    args = sys.argv[1:]
    cmd = args[0] if args else "status"
    if cmd == "install":
        cmd_install()
    elif cmd == "status":
        cmd_status()
    elif cmd == "drop":
        cmd_drop()
    elif cmd == "prune":
        days = 180
        if "--days" in args:
            days = int(args[args.index("--days") + 1])
        cmd_prune(days)
    else:
        print(__doc__)
        raise SystemExit(f"أمر غير معروف: {cmd}")


if __name__ == "__main__":
    main()
