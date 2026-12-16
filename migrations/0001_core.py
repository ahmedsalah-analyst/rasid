"""Rasid's own tables (users, sessions, audit log, settings), plus a one-time copy from the tables of the version before Rasid.

On a database used by the version before Rasid, the accounts (app_users) and the audit history
(audit_log) are copied into the new tables the first time this runs. The old tables are
left exactly as they were. Sessions are not copied: everyone signs in again once.
"""
from sqlalchemy import text

TABLES = [
    """CREATE TABLE IF NOT EXISTS rasid_users (
        user_id         INT AUTO_INCREMENT PRIMARY KEY,
        username        VARCHAR(100) NOT NULL,
        name            VARCHAR(100) NULL,
        password_hash   VARCHAR(100) NOT NULL,
        role            VARCHAR(20)  NOT NULL DEFAULT 'viewer',
        allowed_tables  TEXT         NULL,
        failed_attempts INT          NOT NULL DEFAULT 0,
        locked_until    DATETIME     NULL,
        last_login      DATETIME     NULL,
        last_login_ip   VARCHAR(45)  NULL,
        email           VARCHAR(150) NULL,
        phone           VARCHAR(30)  NULL,
        session_version INT          NOT NULL DEFAULT 0,
        idle_exempt     TINYINT(1)   NOT NULL DEFAULT 0,
        created_at      DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
        UNIQUE KEY uq_rasid_users_username (username)
    ) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci""",
    """CREATE TABLE IF NOT EXISTS rasid_sessions (
        id         BIGINT AUTO_INCREMENT PRIMARY KEY,
        user_id    INT NOT NULL,
        sid        CHAR(36) NOT NULL,
        ip         VARCHAR(45) NULL,
        user_agent VARCHAR(400) NULL,
        created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        last_seen  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        revoked    TINYINT NOT NULL DEFAULT 0,
        UNIQUE KEY uq_rasid_sessions_sid (sid),
        KEY idx_rasid_sessions_user (user_id, revoked)
    ) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci""",
    """CREATE TABLE IF NOT EXISTS rasid_audit_log (
        id            BIGINT       NOT NULL AUTO_INCREMENT PRIMARY KEY,
        table_name    VARCHAR(200) NOT NULL,
        operation     VARCHAR(10)  NOT NULL,
        pk_value      VARCHAR(255) NULL,
        changes       JSON         NULL,
        changed_by    VARCHAR(190) NULL,
        changed_at    DATETIME     NOT NULL,
        source        VARCHAR(20)  NOT NULL DEFAULT 'trigger',
        batch_id      CHAR(36)     NULL,
        rows_affected INT          NULL,
        status        VARCHAR(20)  NULL,
        error_msg     TEXT         NULL,
        user_id       INT          NULL,
        ip_address    VARCHAR(45)  NULL,
        KEY idx_rasid_audit_table (table_name, id),
        KEY idx_rasid_audit_changed_at (changed_at),
        KEY idx_rasid_audit_changed_by (changed_by),
        KEY idx_rasid_audit_batch (batch_id),
        KEY idx_rasid_audit_user (user_id, id)
    ) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci""",
    """CREATE TABLE IF NOT EXISTS rasid_settings (
        k          VARCHAR(100) NOT NULL PRIMARY KEY,
        v          LONGTEXT     NULL,
        updated_at DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
    ) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci""",
]

# old column (case-insensitive) → new column
_USER_COLUMNS = {
    "user_id": "user_id", "username": "username", "name": "name", "password_hash": "password_hash",
    "permissions": "role", "allowed_tables": "allowed_tables", "failed_attempts": "failed_attempts",
    "locked_until": "locked_until", "last_login": "last_login", "last_login_ip": "last_login_ip",
    "email": "email", "phone": "phone", "session_version": "session_version", "idle_exempt": "idle_exempt",
}
_AUDIT_COLUMNS = {c: c for c in (
    "id", "table_name", "operation", "pk_value", "changes", "changed_by", "changed_at", "source",
    "batch_id", "rows_affected", "status", "error_msg", "user_id", "ip_address")}


def _columns(conn, table):
    return {r[0].lower(): r[0] for r in conn.execute(text(
        "SELECT COLUMN_NAME FROM information_schema.COLUMNS "
        "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = :t"), {"t": table})}


def _copy(conn, old, new, mapping, required):
    old_cols = _columns(conn, old)
    if not old_cols or not required <= set(old_cols):
        return
    if conn.execute(text(f"SELECT COUNT(*) FROM {new}")).scalar():
        return   # already has data: never copy twice
    pairs = [(old_cols[o], n) for o, n in mapping.items() if o in old_cols]
    src = ", ".join(f"`{o}`" for o, _ in pairs)
    dst = ", ".join(f"`{n}`" for _, n in pairs)
    conn.execute(text(f"INSERT INTO {new} ({dst}) SELECT {src} FROM `{old}`"))


def up(conn):
    for ddl in TABLES:
        conn.execute(text(ddl))
    _copy(conn, "app_users", "rasid_users", _USER_COLUMNS, {"username", "password_hash"})
    _copy(conn, "audit_log", "rasid_audit_log", _AUDIT_COLUMNS, {"table_name", "operation", "changed_at"})
