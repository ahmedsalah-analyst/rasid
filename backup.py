"""
backup.py — نسخ احتياطي واسترجاع.

المجال (إعداد backup_scope):
    "rasid"  جداول راصد بس (rasid_*) — الافتراضي لما راصد متوصّل بقاعدة الشركة.
             قاعدة الشركة نفسها مسؤولية الـ IT عندها (مكتوب في الدليل).
    "all"    القاعدة كلها (جداول + triggers) — للقاعدة المدمجة اللي المثبّت بيجهّزها.

الملف: SQL مضغوط gzip في <مجلد البيانات>/backups. كل أمر بيخلص بسطر «-- rasid:end»، فالاسترجاع
بيقسّم على السطر ده (مش على «;» اللي ممكن تبقى جوّه نص أو جسم trigger).
الاسترجاع بياخد نسخة من الوضع الحالي الأول، وبعدين ينفّذ الملف. MySQL بيعمل commit لكل
أمر DDL فوراً، فلو حصل خطأ في النص، النسخة اللي اتاخدت قبلها هي طريق الرجوع.

النسخة التلقائية: مرة كل 24 ساعة، والقديم بيتمسح ويفضل آخر backup_keep نسخة.
"""
from __future__ import annotations

import datetime
import gzip
import logging
import re
import threading
import time
from pathlib import Path

from sqlalchemy import text

import settings

logger = logging.getLogger(__name__)

HEADER = "-- rasid-backup v1"
END = "-- rasid:end"
_NAME = re.compile(r"^rasid-backup-\d{8}-\d{6}-(rasid|all)(-[a-z]+)?\.sql\.gz$")
_lock = threading.Lock()


def backups_dir() -> Path:
    return settings.data_path("backups", "x").parent


def valid_name(name: str) -> bool:
    return bool(_NAME.match(name or ""))


def list_backups() -> list:
    out = []
    for p in sorted(backups_dir().glob("rasid-backup-*.sql.gz"), reverse=True):
        if valid_name(p.name):
            st = p.stat()
            out.append({"name": p.name, "size": st.st_size,
                        "created": datetime.datetime.fromtimestamp(st.st_mtime).strftime("%d/%m/%Y %H:%M"),
                        "auto": "-auto" in p.name, "scope": "all" if "-all" in p.name else "rasid"})
    return out


def _q(name: str) -> str:
    return "`" + str(name).replace("`", "``") + "`"


def _tables(conn, scope: str) -> list:
    rows = conn.execute(text(
        "SELECT TABLE_NAME FROM information_schema.TABLES "
        "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_TYPE = 'BASE TABLE' ORDER BY TABLE_NAME")).fetchall()
    names = [r[0] for r in rows]
    return names if scope == "all" else [n for n in names if n.lower().startswith("rasid_")]


def create_backup(engine, scope: str = None, label: str = "") -> str:
    """ياخد نسخة ويرجّع اسم الملف."""
    scope = scope or (settings.get("backup_scope") or "rasid")
    if scope not in ("rasid", "all"):
        raise ValueError("backup scope must be rasid or all")
    while True:   # نسختين في نفس الثانية مايكتبوش فوق بعض
        stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        name = f"rasid-backup-{stamp}-{scope}{('-' + label) if label else ''}.sql.gz"
        path = backups_dir() / name
        if not path.exists():
            break
        time.sleep(0.5)
    tmp = path.with_suffix(".tmp")
    with _lock, engine.connect() as conn, gzip.open(tmp, "wt", encoding="utf-8", newline="\n") as f:
        raw = conn.connection.dbapi_connection   # pymysql: escape() بيعمل literal آمن لأي قيمة
        db = conn.execute(text("SELECT DATABASE()")).scalar()
        f.write(f"{HEADER} scope={scope} database={db} created={stamp}\n")
        f.write(f"SET FOREIGN_KEY_CHECKS = 0\n{END}\n")
        tables = _tables(conn, scope)
        for t in tables:
            create = conn.execute(text(f"SHOW CREATE TABLE {_q(t)}")).fetchone()[1]
            f.write(f"DROP TABLE IF EXISTS {_q(t)}\n{END}\n{create}\n{END}\n")
            res = conn.execution_options(stream_results=True).execute(text(f"SELECT * FROM {_q(t)}"))
            cols = ", ".join(_q(c) for c in res.keys())
            batch = []
            for row in res:
                batch.append("(" + ", ".join(raw.escape(v) for v in row) + ")")
                if len(batch) >= 500:
                    f.write(f"INSERT INTO {_q(t)} ({cols}) VALUES\n" + ",\n".join(batch) + f"\n{END}\n")
                    batch = []
            if batch:
                f.write(f"INSERT INTO {_q(t)} ({cols}) VALUES\n" + ",\n".join(batch) + f"\n{END}\n")
        if scope == "all":
            for (trg,) in conn.execute(text(
                    "SELECT TRIGGER_NAME FROM information_schema.TRIGGERS WHERE TRIGGER_SCHEMA = DATABASE()")):
                body = conn.execute(text(f"SHOW CREATE TRIGGER {_q(trg)}")).fetchone()[2]
                body = re.sub(r"^CREATE\s+DEFINER=\S+\s+", "CREATE ", body)   # من غير صاحب معيّن
                f.write(f"DROP TRIGGER IF EXISTS {_q(trg)}\n{END}\n{body}\n{END}\n")
        f.write(f"SET FOREIGN_KEY_CHECKS = 1\n{END}\n")
    tmp.replace(path)
    logger.info("BACKUP_CREATED %s (%s tables)", name, len(tables))
    return name


def read_statements(path: Path):
    with gzip.open(path, "rt", encoding="utf-8", newline="\n") as f:
        first = f.readline()
        if not first.startswith(HEADER):
            raise ValueError("الملف ده مش نسخة احتياطية من راصد")
        buf = []
        for line in f:
            if line.rstrip("\n") == END:
                stmt = "".join(buf).strip()
                if stmt:
                    yield stmt
                buf = []
            else:
                buf.append(line)


def restore_backup(engine, name: str) -> dict:
    """يسترجع نسخة: ياخد نسخة من الوضع الحالي الأول، وبعدين ينفّذ الملف."""
    if not valid_name(name):
        raise ValueError("اسم ملف غير صالح")
    path = backups_dir() / name
    if not path.exists():
        raise FileNotFoundError(name)
    scope = "all" if "-all" in name else "rasid"
    list(read_statements(path))   # يتأكد إن الملف سليم ومقروء قبل ما نلمس أي حاجة
    safety = create_backup(engine, scope=scope, label="safety")
    n = 0
    with _lock, engine.connect() as conn:
        raw = conn.connection.dbapi_connection
        cur = raw.cursor()
        try:
            for stmt in read_statements(path):
                cur.execute(stmt)
                n += 1
            raw.commit()
        finally:
            cur.close()
    logger.warning("BACKUP_RESTORED %s (%s statements); safety copy %s", name, n, safety)
    return {"statements": n, "safety_backup": safety}


def prune(keep: int = None) -> int:
    keep = keep or int(settings.get("backup_keep") or 14)
    autos = [b for b in list_backups() if b["auto"]]
    removed = 0
    for b in autos[keep:]:
        try:
            (backups_dir() / b["name"]).unlink()
            removed += 1
        except OSError:
            pass
    return removed


def auto_backup_loop(get_engine, interval_hours: float = 24.0):
    """خيط خلفي: نسخة تلقائية لو آخر نسخة تلقائية أقدم من interval_hours."""
    time.sleep(600)   # نسيب البرنامج يقوم الأول
    while True:
        try:
            engine = get_engine()
            if engine is not None and settings.get("backup_auto"):
                autos = [b for b in list_backups() if b["auto"]]
                last = (backups_dir() / autos[0]["name"]).stat().st_mtime if autos else 0
                if time.time() - last >= interval_hours * 3600:
                    create_backup(engine, label="auto")
                    prune()
        except Exception as e:
            logger.error("automatic backup failed: %s", e)
        time.sleep(3600)
