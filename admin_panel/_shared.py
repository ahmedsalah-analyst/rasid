"""
_shared.py — helpers وثوابت مشتركة بين موديولات لوحة الأدمن.
(فحص وجود rasid_audit_log + جداول سلة المحذوفات)
الموديولات التانية بتعمل: from ._shared import *
"""
import json

import bcrypt
from flask import request, jsonify, session

from core import (
    _db, ADMIN_DIR, ADMIN_PERMISSIONS, is_system_table, hidden_tables,
    limiter, logger, _admin_error, _admin_authed, is_logged_in,
    admin_required, db_required, render_versioned_page, validate_password_strength,
    set_audit_actor, parse_pks, server_error,
)


def actor(conn):
    """فاعل العملية في السجل = الأدمن اللي عاملها (مش كلمة ثابتة)."""
    set_audit_actor(conn, session.get("username"), session.get("user_id"), request.remote_addr, strict=True)


def _audit_table_exists(conn):
    from sqlalchemy import text
    return conn.execute(text(
        "SELECT COUNT(*) FROM INFORMATION_SCHEMA.TABLES "
        "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'rasid_audit_log'"
    )).scalar() > 0


def soft_delete_tables():
    """{table: {"pk": [أعمدة المفتاح], "label": عمود العرض أو None}} لكل جدول شغل فيه عمود is_deleted (الحذف القابل للاسترجاع).
    الأسماء جاية من information_schema (مش من المستخدم) فآمنة بين backticks."""
    from sqlalchemy import text
    import lookups
    engine = _db.get_engine() if _db else None
    if engine is None:
        return {}
    with engine.connect() as conn:
        names = [r[0] for r in conn.execute(text(
            "SELECT TABLE_NAME FROM information_schema.COLUMNS "
            "WHERE TABLE_SCHEMA = DATABASE() AND COLUMN_NAME = 'is_deleted' ORDER BY TABLE_NAME"))]
    hidden = hidden_tables()
    out = {}
    for t in names:
        if is_system_table(t) or t in hidden:
            continue
        pk = _db.get_primary_key_columns(t)
        if pk:
            label = lookups.label_column(t, pk[0])
            out[t] = {"pk": pk, "label": label if label not in pk else None}
    return out


__all__ = [
    "json", "bcrypt", "request", "jsonify", "session",
    "_db", "ADMIN_DIR", "ADMIN_PERMISSIONS", "is_system_table",
    "limiter", "logger", "_admin_error", "_admin_authed", "is_logged_in",
    "admin_required", "db_required", "render_versioned_page", "validate_password_strength",
    "set_audit_actor", "parse_pks", "server_error",
    "_audit_table_exists", "soft_delete_tables", "actor",
]
