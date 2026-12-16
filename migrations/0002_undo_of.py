"""Undo bookkeeping: rasid_audit_log.undo_of says which batch an UNDO reversed.

Before this, the reversed batch was only inside the JSON of the "changes" column, and a
NULL there could make every later undo on the table look impossible. Existing UNDO rows
are filled from that JSON once.
"""
from sqlalchemy import text


def _has_column(conn, table, column):
    return bool(conn.execute(text(
        "SELECT COUNT(*) FROM information_schema.COLUMNS "
        "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = :t AND COLUMN_NAME = :c"),
        {"t": table, "c": column}).scalar())


def _has_index(conn, table, index):
    return bool(conn.execute(text(
        "SELECT COUNT(*) FROM information_schema.STATISTICS "
        "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = :t AND INDEX_NAME = :i"),
        {"t": table, "i": index}).scalar())


def up(conn):
    if not _has_column(conn, "rasid_audit_log", "undo_of"):
        conn.execute(text("ALTER TABLE rasid_audit_log ADD COLUMN undo_of CHAR(36) NULL"))
    if not _has_index(conn, "rasid_audit_log", "idx_rasid_audit_undo"):
        conn.execute(text("CREATE INDEX idx_rasid_audit_undo ON rasid_audit_log (table_name, undo_of)"))
    conn.execute(text(
        "UPDATE rasid_audit_log SET undo_of = JSON_UNQUOTE(JSON_EXTRACT(changes, '$.undid_batch')) "
        "WHERE operation = 'UNDO' AND undo_of IS NULL AND changes IS NOT NULL"))
