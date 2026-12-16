"""
audit_setup.py — triggers سجل التعديلات على الجداول اللي الأدمن بيختارها.

MySQL مبيقدرش يعمل trigger عام لأي جدول، فبنقرا أعمدة كل جدول من information_schema
ونولّد له 3 triggers (AFTER INSERT/UPDATE/DELETE) بتكتب في rasid_audit_log. أي تعديل
من أي مصدر (راصد أو مباشرة على القاعدة) بيتسجّل، بقيمه القديمة والجديدة.

- الجداول المراقَبة = إعداد audited_tables (الأدمن بيختارها). جداول راصد نفسه (rasid_*)
  وجداول النظام القديمة عمرها ما بتتراقب.
- أسماء الـ triggers ثابتة لكل جدول (rasid_a<hash>_ins/upd/del) وأقل من 64 حرف حتى
  لو اسم الجدول طويل، والإزالة بالاسم بالظبط — عمرنا ما بنمسح trigger مش بتاعنا.
- triggers قديمة بالشكل audit_<table>_ins/upd/del (من النسخة قبل راصد) بتتشال لما
  الجدول يتراقب من جديد، عشان التعديل مايتسجّلش مرتين.
- لازم صلاحية TRIGGER على القاعدة. ولو الـ binary log شغّال (الافتراضي في MySQL 8)
  لازم كمان SUPER أو log_bin_trust_function_creators = 1 — check_privileges() بتقول
  للأدمن ده بالعربي قبل ما نحاول.

بعد أي تعديل في أعمدة جدول مراقَب: install تاني عشان الـ triggers تشمل الأعمدة الجديدة.

    python audit_setup.py status
    python audit_setup.py install            (الجداول المختارة في الإعدادات)
    python audit_setup.py install t1 t2      (يضيفهم للمختارة ويركّب)
    python audit_setup.py remove t1          (يشيل المراقبة عن جدول)
    python audit_setup.py prune --days 180
"""
from __future__ import annotations

import hashlib
import sys

from sqlalchemy import text

AUDIT_TABLE = "rasid_audit_log"
_LEGACY_SYSTEM_TABLES = {"app_users", "audit_log", "schema_migrations", "user_sessions"}
# أعمدة مش بتتسجّل أبداً (أمان/ضوضاء)
EXCLUDE_COLUMNS = {"password_hash", "failed_attempts", "locked_until"}
_EVENTS = (("ins", "INSERT"), ("upd", "UPDATE"), ("del", "DELETE"))


class AuditSetupError(RuntimeError):
    """رسالة عربية للأدمن: ليه التركيب مش ممكن وإزاي يتحل."""


def excluded(table: str) -> bool:
    t = table.lower()
    return t.startswith("rasid_") or t in _LEGACY_SYSTEM_TABLES


def trigger_names(table: str) -> dict:
    """{"INSERT": name, ...} — ثابتة وقصيرة: rasid_a + أول 12 حرف من sha1 لاسم الجدول."""
    h = hashlib.sha1(table.encode("utf-8")).hexdigest()[:12]
    return {ev: f"rasid_a{h}_{suffix}" for suffix, ev in _EVENTS}


def legacy_trigger_names(table: str) -> list:
    return [f"audit_{table}_{suffix}" for suffix, _ in _EVENTS]


def _q(name: str) -> str:
    return "`" + name.replace("`", "``") + "`"


def _sql_str(s: str) -> str:
    return "'" + s.replace("\\", "\\\\").replace("'", "''") + "'"


def _json_path(col):
    key = col.replace("\\", "\\\\").replace('"', '\\"')
    return _sql_str(f'$."{key}"')


def _columns(conn, table):
    rows = conn.execute(text(
        "SELECT COLUMN_NAME FROM information_schema.COLUMNS "
        "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = :t "
        "AND (GENERATION_EXPRESSION IS NULL OR GENERATION_EXPRESSION = '') "
        "ORDER BY ORDINAL_POSITION"), {"t": table}).fetchall()
    return [r[0] for r in rows if r[0].lower() not in EXCLUDE_COLUMNS]


def _pk_columns(conn, table):
    return [r[0] for r in conn.execute(text(
        "SELECT COLUMN_NAME FROM information_schema.KEY_COLUMN_USAGE "
        "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = :t AND CONSTRAINT_NAME = 'PRIMARY' "
        "ORDER BY ORDINAL_POSITION"), {"t": table})]


def _pk_expr(prefix, pk_cols):
    """مفتاح الصف كنص: القيمة نفسها لعمود واحد، أو JSON {عمود: قيمة} لمفتاح مركّب
    (نفس صيغة db_conn.key_to_text عشان التراجع يفهمها)."""
    if not pk_cols:
        return "NULL"
    if len(pk_cols) == 1:
        return f"CAST({prefix}.{_q(pk_cols[0])} AS CHAR)"
    pairs = ", ".join(f"{_sql_str(c)}, {prefix}.{_q(c)}" for c in pk_cols)
    return f"CAST(JSON_OBJECT({pairs}) AS CHAR)"


_CHANGED_BY = "COALESCE(@app_user, CONCAT('direct:', SUBSTRING_INDEX(CURRENT_USER(), '@', 1)))"
_COLS = ("(source, batch_id, table_name, operation, pk_value, changes, "
         "user_id, changed_by, ip_address, changed_at)")


def _json_full(prefix, cols, side):
    pairs = []
    for c in cols:
        val = (f"JSON_OBJECT('old', NULL, 'new', {prefix}.{_q(c)})" if side == "new"
               else f"JSON_OBJECT('old', {prefix}.{_q(c)}, 'new', NULL)")
        pairs.append(f"{_sql_str(c)}, {val}")
    return "JSON_OBJECT(" + ", ".join(pairs) + ")"


def _triggers_for(table, cols, pk_cols):
    """[(name, create_sql)] للجدول."""
    names = trigger_names(table)
    t_lit = _sql_str(table)
    ins = (f"CREATE TRIGGER {_q(names['INSERT'])} AFTER INSERT ON {_q(table)} FOR EACH ROW\n"
           f"INSERT INTO {AUDIT_TABLE} {_COLS}\n"
           f"VALUES ('trigger', @app_batch, {t_lit}, 'INSERT', {_pk_expr('NEW', pk_cols)}, "
           f"{_json_full('NEW', cols, 'new')}, @app_user_id, {_CHANGED_BY}, @app_ip, NOW())")
    dele = (f"CREATE TRIGGER {_q(names['DELETE'])} AFTER DELETE ON {_q(table)} FOR EACH ROW\n"
            f"INSERT INTO {AUDIT_TABLE} {_COLS}\n"
            f"VALUES ('trigger', @app_batch, {t_lit}, 'DELETE', {_pk_expr('OLD', pk_cols)}, "
            f"{_json_full('OLD', cols, 'old')}, @app_user_id, {_CHANGED_BY}, @app_ip, NOW())")
    lines = ["  DECLARE v_changes JSON DEFAULT JSON_OBJECT();"]
    for c in cols:
        # JSON_SET (مش JSON_MERGE_PATCH) عشان يحافظ على null جوّه الكائن
        lines.append(f"  IF NOT (OLD.{_q(c)} <=> NEW.{_q(c)}) THEN SET v_changes = JSON_SET(v_changes, "
                     f"{_json_path(c)}, JSON_OBJECT('old', OLD.{_q(c)}, 'new', NEW.{_q(c)})); END IF;")
    lines.append("  IF JSON_LENGTH(v_changes) > 0 THEN")
    lines.append(f"    INSERT INTO {AUDIT_TABLE} {_COLS} VALUES ('trigger', @app_batch, {t_lit}, 'UPDATE', "
                 f"{_pk_expr('NEW', pk_cols)}, v_changes, @app_user_id, {_CHANGED_BY}, @app_ip, NOW());")
    lines.append("  END IF;")
    upd = (f"CREATE TRIGGER {_q(names['UPDATE'])} AFTER UPDATE ON {_q(table)} FOR EACH ROW\n"
           "BEGIN\n" + "\n".join(lines) + "\nEND")
    return [(names["INSERT"], ins), (names["UPDATE"], upd), (names["DELETE"], dele)]


# ── الصلاحيات ────────────────────────────────────────────────────────────────
def check_privileges(conn) -> list:
    """قائمة مشاكل (نص عربي) تمنع تركيب الـ triggers. فاضية = كله تمام."""
    problems = []
    grants = " ".join(r[0] for r in conn.execute(text("SHOW GRANTS FOR CURRENT_USER()"))).upper()
    db = conn.execute(text("SELECT DATABASE()")).scalar()
    has_all = "ALL PRIVILEGES ON *.*" in grants
    if not (has_all or "TRIGGER" in grants or "ALL PRIVILEGES ON" in grants):
        problems.append(f"مستخدم القاعدة اللي راصد بيستخدمه مالوش صلاحية TRIGGER على قاعدة «{db}».")
    log_bin = conn.execute(text("SELECT @@GLOBAL.log_bin")).scalar()
    if log_bin in (1, "1", "ON"):
        trust = conn.execute(text("SELECT @@GLOBAL.log_bin_trust_function_creators")).scalar()
        is_super = has_all or "SUPER" in grants
        if trust not in (1, "1", "ON") and not is_super:
            problems.append(
                "الـ binary log شغّال على السيرفر (الإعداد الافتراضي في MySQL 8)، وفي الحالة دي MySQL "
                "بيطلب صلاحية SUPER لعمل triggers. الحل الأسهل: مسؤول القاعدة ينفّذ "
                "SET GLOBAL log_bin_trust_function_creators = 1; ويضيف السطر "
                "log_bin_trust_function_creators=1 في ملف إعدادات MySQL عشان يفضل بعد إعادة التشغيل.")
    return problems


# ── تركيب / إزالة / حالة ────────────────────────────────────────────────────
def installed(conn) -> dict:
    """{table: عدد triggers راصد عليه (0..3)}"""
    out = {}
    for name, table in conn.execute(text(
            "SELECT TRIGGER_NAME, EVENT_OBJECT_TABLE FROM information_schema.TRIGGERS "
            "WHERE TRIGGER_SCHEMA = DATABASE()")):
        if name in trigger_names(table).values():
            out[table] = out.get(table, 0) + 1
    return out


def install(conn, tables) -> dict:
    """يركّب/يحدّث triggers الجداول دي. {table: عدد الأعمدة المراقَبة}. يرمي AuditSetupError."""
    problems = check_privileges(conn)
    if problems:
        raise AuditSetupError(" ".join(problems))
    real = {r[0] for r in conn.execute(text(
        "SELECT TABLE_NAME FROM information_schema.TABLES "
        "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_TYPE = 'BASE TABLE'"))}
    done = {}
    for t in tables:
        if t not in real:
            raise AuditSetupError(f"الجدول «{t}» مش موجود")
        if excluded(t):
            raise AuditSetupError(f"«{t}» جدول نظام — مش بيتراقب")
        cols = _columns(conn, t)
        if not cols:
            continue
        for old in legacy_trigger_names(t) + list(trigger_names(t).values()):
            conn.exec_driver_sql(f"DROP TRIGGER IF EXISTS {_q(old)}".replace("%", "%%"))
        for _name, create_sql in _triggers_for(t, cols, _pk_columns(conn, t)):
            # pymysql بيعامل الـSQL كـ format string: أي % في اسم عمود لازم تتضاعف
            conn.exec_driver_sql(create_sql.replace("%", "%%"))
        done[t] = len(cols)
    return done


def remove(conn, tables) -> int:
    n = 0
    for t in tables:
        for name in trigger_names(t).values():
            conn.exec_driver_sql(f"DROP TRIGGER IF EXISTS {_q(name)}".replace("%", "%%"))
            n += 1
    return n


def prune(conn, days: int) -> int:
    return conn.execute(text(
        f"DELETE FROM {AUDIT_TABLE} WHERE changed_at < (NOW() - INTERVAL :d DAY)"), {"d": int(days)}).rowcount


# ── سطر الأوامر ──────────────────────────────────────────────────────────────
def main(argv):
    import db_conn
    import settings
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    engine = db_conn.get_engine()
    if engine is None:
        raise SystemExit("❌ راصد لسه مش متوصّل بقاعدة بيانات")
    cmd, args = (argv[1] if len(argv) > 1 else "status"), argv[2:]
    with engine.begin() as conn:
        chosen = list(settings.get("audited_tables") or [])
        if cmd == "status":
            inst = installed(conn)
            for t in sorted(set(chosen) | set(inst)):
                print(f"  {t}: {inst.get(t, 0)}/3" + ("" if t in chosen else "  (مش في القائمة المختارة)"))
            for p in check_privileges(conn):
                print("⚠️ " + p)
        elif cmd == "install":
            if args:
                chosen = sorted(set(chosen) | set(args))
                settings.set("audited_tables", chosen, conn=conn)
            try:
                done = install(conn, chosen)
            except AuditSetupError as e:
                raise SystemExit(f"❌ {e}")
            print(f"✅ اتركّب على {len(done)} جدول: {', '.join(done)}")
        elif cmd == "remove" and args:
            remove(conn, args)
            settings.set("audited_tables", [t for t in chosen if t not in args], conn=conn)
            print("✅ اتشالت المراقبة عن: " + ", ".join(args))
        elif cmd == "prune":
            days = int(args[args.index("--days") + 1]) if "--days" in args else 180
            print(f"✅ اتمسح {prune(conn, days)} سجل أقدم من {days} يوم")
        else:
            print(__doc__)
            raise SystemExit(1)


if __name__ == "__main__":
    main(sys.argv)
