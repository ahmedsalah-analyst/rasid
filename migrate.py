"""
migrate.py — Rasid's own tables (rasid_*), created and upgraded step by step.

Each step is a file migrations/NNNN_name.py with a docstring and a function up(conn).
Steps run in order, once each, and are recorded in rasid_schema_migrations. They only
create or change Rasid's own tables; they never touch the company's tables.

MySQL commits DDL immediately, so a step cannot be rolled back half way. Every step is
therefore written to be safe to run again (CREATE TABLE IF NOT EXISTS, copy only into
an empty table …): if one fails, fix the cause and run it again.

The app applies pending steps automatically at start-up. From the command line:
    python migrate.py status                 what is applied and what is pending
    python migrate.py up                     apply pending steps
    python migrate.py create-admin <name>    add an admin account (asks for the password)
"""
from __future__ import annotations

import getpass
import importlib.util
import sys
from pathlib import Path

from sqlalchemy import text

MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"
TRACKING_TABLE = "rasid_schema_migrations"
_LOCK_NAME = "rasid_migrate"


def _steps() -> list[tuple[str, Path]]:
    files = sorted(p for p in MIGRATIONS_DIR.glob("[0-9][0-9][0-9][0-9]_*.py"))
    return [(p.stem, p) for p in files]


def _load(path: Path):
    spec = importlib.util.spec_from_file_location(f"rasid_migration_{path.stem}", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    if not callable(getattr(mod, "up", None)):
        raise RuntimeError(f"{path.name} has no up(conn) function")
    return mod


def _ensure_tracking(conn) -> None:
    conn.execute(text(
        f"CREATE TABLE IF NOT EXISTS {TRACKING_TABLE} ("
        "  version VARCHAR(255) NOT NULL PRIMARY KEY,"
        "  applied_at DATETIME NOT NULL"
        ") CHARACTER SET utf8mb4"))


def applied_versions(conn) -> set[str]:
    _ensure_tracking(conn)
    return {r[0] for r in conn.execute(text(f"SELECT version FROM {TRACKING_TABLE}"))}


def pending(engine) -> list[str]:
    with engine.begin() as conn:
        done = applied_versions(conn)
    return [v for v, _ in _steps() if v not in done]


def upgrade(engine, log=print) -> list[str]:
    """Applies every pending step; returns the versions applied. Raises on the first failure."""
    applied: list[str] = []
    with engine.connect() as conn:
        # one process at a time (two service starts, or the CLI while the app starts)
        got = conn.execute(text("SELECT GET_LOCK(:n, 60)"), {"n": _LOCK_NAME}).scalar()
        if got != 1:
            raise RuntimeError("another process is applying migrations; try again in a minute")
        try:
            done = applied_versions(conn)
            conn.commit()
            for version, path in _steps():
                if version in done:
                    continue
                mod = _load(path)
                title = (mod.__doc__ or "").strip().splitlines()[0] if mod.__doc__ else ""
                log(f"applying {version}: {title}")
                mod.up(conn)
                conn.execute(text(f"INSERT INTO {TRACKING_TABLE} (version, applied_at) VALUES (:v, NOW())"),
                             {"v": version})
                conn.commit()
                applied.append(version)
        finally:
            conn.execute(text("SELECT RELEASE_LOCK(:n)"), {"n": _LOCK_NAME})
            conn.commit()
    return applied


def create_admin(engine, username: str, password: str, name: str | None = None) -> int:
    """Adds an admin account; returns its user_id. Raises ValueError on a weak password or a taken name."""
    import bcrypt
    from core import validate_password_strength
    username = (username or "").strip()
    if not username:
        raise ValueError("اسم المستخدم مطلوب")
    ok, msg = validate_password_strength(password)
    if not ok:
        raise ValueError(msg)
    pw_hash = bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()
    with engine.begin() as conn:
        if conn.execute(text("SELECT 1 FROM rasid_users WHERE username = :u"), {"u": username}).first():
            raise ValueError("اسم المستخدم ده موجود فعلاً")
        res = conn.execute(text(
            "INSERT INTO rasid_users (username, name, password_hash, role, allowed_tables) "
            "VALUES (:u, :n, :p, 'admin', '')"), {"u": username, "n": name or username, "p": pw_hash})
        return int(res.lastrowid)


def reset_password(engine, username: str, password: str, make_admin: bool = False) -> None:
    """For a locked-out admin: sets a new password, unlocks the account and signs it out
    everywhere (optionally makes it an admin). Raises ValueError on a weak password or an
    unknown user."""
    import bcrypt
    from core import validate_password_strength
    ok, msg = validate_password_strength(password)
    if not ok:
        raise ValueError(msg)
    pw_hash = bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()
    with engine.begin() as conn:
        row = conn.execute(text("SELECT user_id FROM rasid_users WHERE username = :u"), {"u": username}).first()
        if not row:
            raise ValueError(f"مفيش مستخدم اسمه «{username}»")
        conn.execute(text(
            "UPDATE rasid_users SET password_hash = :p, session_version = session_version + 1, "
            "failed_attempts = 0, locked_until = NULL" + (", role = 'admin'" if make_admin else "") +
            " WHERE user_id = :uid"), {"p": pw_hash, "uid": row[0]})
        conn.execute(text("UPDATE rasid_sessions SET revoked = 1 WHERE user_id = :uid"), {"uid": row[0]})


def _engine_or_exit():
    import db_conn
    engine = db_conn.get_engine()
    if engine is None:
        raise SystemExit("❌ راصد لسه مش متوصّل بقاعدة بيانات (config.json في مجلد البيانات أو متغيرات RASID_DB_*)")
    return engine


def main(argv: list[str]) -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    cmd = argv[1] if len(argv) > 1 else "status"
    engine = _engine_or_exit()
    if cmd == "status":
        with engine.begin() as conn:
            done = applied_versions(conn)
        for version, _ in _steps():
            print(("✅ " if version in done else "⏳ ") + version)
    elif cmd == "up":
        applied = upgrade(engine)
        print("✅ " + (", ".join(applied) if applied else "لا يوجد جديد — القاعدة محدّثة"))
    elif cmd == "create-admin" and len(argv) > 2:
        upgrade(engine, log=lambda _m: None)
        pw = getpass.getpass("كلمة المرور: ")
        if pw != getpass.getpass("تأكيد كلمة المرور: "):
            raise SystemExit("❌ كلمتا المرور مختلفتان")
        try:
            uid = create_admin(engine, argv[2], pw)
        except ValueError as e:
            raise SystemExit(f"❌ {e}")
        print(f"✅ اتعمل حساب الأدمن «{argv[2]}» (user_id={uid})")
    else:
        print(__doc__)
        raise SystemExit(1)


if __name__ == "__main__":
    main(sys.argv)
