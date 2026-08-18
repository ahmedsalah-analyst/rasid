"""
migrate.py — نظام migrations خفيف لتتبّع تغييرات الـ schema.

كل تغيير في الـ schema بيتكتب في ملف .sql مرقّم جوه مجلد migrations/ (مثال
0002_add_something.sql)، والسكربت ده بيطبّقهم بالترتيب مرة واحدة بس، ويسجّل
اللي اتطبّق في جدول schema_migrations.

الاستخدام:
    python migrate.py status      عرض المطبّق والمنتظر
    python migrate.py up          تطبيق كل الملفات اللي لسه ماتطبّقتش
    python migrate.py baseline    تسجيل كل الملفات الحالية كـ "متطبّقة" من غير تنفيذ
                                  (للقاعدة الموجودة اللي الـ schema فيها متظبّط بالفعل)

إضافة migration جديد:
    اعمل ملف migrations/0002_وصف_قصير.sql فيه جمل SQL مفصولة بـ ";" ثم "python migrate.py up"
"""
import glob
import os
import sys

from sqlalchemy import text

# ويندوز بيفتح الـ console بترميز cp1252 اللي مبيعرفش يطبع عربي — نحوّله UTF-8
try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config

MIGRATIONS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "migrations")


def _engine():
    engine = config.get_engine()
    if engine is None:
        raise SystemExit("❌ لا يوجد اتصال بقاعدة البيانات (راجع db_config.json)")
    return engine


def _ensure_tracking_table(conn):
    conn.execute(text(
        "CREATE TABLE IF NOT EXISTS schema_migrations ("
        "  version VARCHAR(255) PRIMARY KEY,"
        "  applied_at DATETIME NOT NULL"
        ") CHARACTER SET utf8mb4"
    ))


def _applied_versions(conn):
    rows = conn.execute(text("SELECT version FROM schema_migrations")).fetchall()
    return {r[0] for r in rows}


def _migration_files():
    return sorted(glob.glob(os.path.join(MIGRATIONS_DIR, "*.sql")))


def _version_of(path):
    return os.path.basename(path)


def _statements(sql_text):
    """يقسّم ملف الـ migration لجمل.

    الملفات اللي فيها trigger/procedure (BEGIN...END) مبيتقسموش على ";" — لأن
    فيه ";" جوّه جسم الـ trigger — فبنشغّلها كوحدة واحدة. غير كده بنقسّم عادي.
    ملاحظة: كل ملف يفضّل يحتوي trigger واحد لو محتاج BEGIN...END."""
    low = sql_text.lower()
    if "begin" in low and ("create trigger" in low or "create procedure" in low
                           or "create function" in low):
        stmt = sql_text.strip()
        return [stmt] if stmt else []
    return [s.strip() for s in sql_text.split(";") if s.strip()]


def _record(conn, version):
    conn.execute(
        text("INSERT INTO schema_migrations (version, applied_at) VALUES (:v, NOW())"),
        {"v": version},
    )


def cmd_status():
    engine = _engine()
    with engine.begin() as conn:
        _ensure_tracking_table(conn)
        applied = _applied_versions(conn)
    files = _migration_files()
    if not files:
        print("لا توجد ملفات migrations.")
        return
    print("الحالة:")
    for f in files:
        v = _version_of(f)
        mark = "✅ متطبّق" if v in applied else "⏳ منتظر"
        print(f"  {mark}  {v}")
    pending = [f for f in files if _version_of(f) not in applied]
    print(f"\nالمنتظر: {len(pending)} | المطبّق: {len(applied)}")


def cmd_up():
    engine = _engine()
    with engine.begin() as conn:
        _ensure_tracking_table(conn)
        applied = _applied_versions(conn)
    files = _migration_files()
    pending = [f for f in files if _version_of(f) not in applied]
    if not pending:
        print("✅ لا يوجد migrations منتظرة — القاعدة محدّثة.")
        return
    for f in pending:
        v = _version_of(f)
        with open(f, "r", encoding="utf-8") as fh:
            sql = fh.read()
        print(f"▶️  تطبيق {v} ...")
        # كل migration في transaction لوحده: لو فشل، نوقف ونسيب اللي قبله متطبّق
        with engine.begin() as conn:
            for stmt in _statements(sql):
                conn.execute(text(stmt))
            _record(conn, v)
        print(f"   ✅ اتطبّق {v}")
    print("\n✅ خلصت كل الـ migrations المنتظرة.")


def cmd_baseline():
    engine = _engine()
    files = _migration_files()
    with engine.begin() as conn:
        _ensure_tracking_table(conn)
        applied = _applied_versions(conn)
        stamped = 0
        for f in files:
            v = _version_of(f)
            if v not in applied:
                _record(conn, v)
                stamped += 1
                print(f"  📌 اتسجّل كـ baseline (من غير تنفيذ): {v}")
    print(f"\n✅ baseline خلص — اتسجّل {stamped} ملف. أي migration جديد بعد كده هيتنفّذ عادي بـ up.")


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    if cmd == "status":
        cmd_status()
    elif cmd == "up":
        cmd_up()
    elif cmd == "baseline":
        cmd_baseline()
    else:
        print(__doc__)
        raise SystemExit(f"أمر غير معروف: {cmd}")


if __name__ == "__main__":
    main()
