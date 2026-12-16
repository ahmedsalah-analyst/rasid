"""
_shared.py — helpers وثوابت مشتركة بين موديولات لوحة الأدمن.
(باسورد اللوحة + قفل المحاولات + فحص وجود rasid_audit_log + جداول سلة المحذوفات)
الموديولات التانية بتعمل: from ._shared import *
"""
import json
import os
import secrets

import bcrypt
from flask import request, jsonify, session

from core import (
    _db, ADMIN_DIR, ADMIN_PERMISSIONS, is_system_table, hidden_tables, BASE_DIR,
    limiter, logger, _admin_error, _admin_authed, is_logged_in,
    admin_required, db_required, render_versioned_page, validate_password_strength,
    restrict_file_perms as _restrict_file_perms, set_audit_actor, parse_pks,
)


# ── باسورد اللوحة: bcrypt hash (مش نص واضح) ──
#   الأولوية: ADMIN_PANEL_PASSWORD (env، نص واضح، بنعمله hash في الذاكرة).
#   وإلا: ملف hash محلي (.admin_panel_password_hash). لو لقينا ملف نص واضح قديم
#   بنهاجره لـ hash ونمسح القديم. لو مفيش أي حاجة بنولّد باسورد عشوائي ونطبعه مرة واحدة.
def _load_admin_password_hash() -> bytes:
    env_pw = os.environ.get("ADMIN_PANEL_PASSWORD")
    if env_pw:
        return bcrypt.hashpw(env_pw.encode(), bcrypt.gensalt())

    hash_path = os.path.join(BASE_DIR, ".admin_panel_password_hash")
    old_path  = os.path.join(BASE_DIR, ".admin_panel_password")

    if os.path.exists(hash_path):
        _restrict_file_perms(hash_path)
        with open(hash_path, "rb") as f:
            h = f.read().strip()
            if h:
                return h

    # هجرة من ملف نص واضح قديم → hash + مسح القديم
    if os.path.exists(old_path):
        with open(old_path, "r", encoding="utf-8") as f:
            pw = f.read().strip()
        if pw:
            h = bcrypt.hashpw(pw.encode(), bcrypt.gensalt())
            with open(hash_path, "wb") as f:
                f.write(h)
            _restrict_file_perms(hash_path)
            try:
                os.remove(old_path)
            except Exception:
                pass
            logger.warning("ADMIN_PW: migrated plaintext file -> bcrypt hash; old file removed")
            return h

    # توليد باسورد جديد — يتطبع مرة واحدة في اللوج (احفظه)
    new_pw = secrets.token_urlsafe(14)
    h = bcrypt.hashpw(new_pw.encode(), bcrypt.gensalt())
    with open(hash_path, "wb") as f:
        f.write(h)
    _restrict_file_perms(hash_path)
    logger.warning("ADMIN_PANEL_PASSWORD generated (shown once, SAVE IT NOW): %s", new_pw)
    return h


ADMIN_PW_HASH = _load_admin_password_hash()

# ── قفل لوحة الأدمن بعد محاولات فاشلة (في الذاكرة — بيتصفّر مع الـ restart) ──
#   طبقتين: (1) قفل per-key بعد 5 محاولات، (2) حاجز عام ضد تدوير المفاتيح.
#   الـkey = يوزر التطبيق (اللوحة محتاجة لوجين أصلاً)، مش الـIP: خلف Funnel كل الناس 127.0.0.1،
#   فقفل الـIP كان بيقفل اللوحة على كل الأدمنز بسبب غلط واحد.
_ADMIN_LOCK_THRESHOLD  = 5          # فشل per-key قبل القفل
_ADMIN_LOCK_MINUTES    = 15         # مدة القفل per-key
_ADMIN_GLOBAL_WINDOW   = 15 * 60    # نافذة الحاجز العام (ثواني)
_ADMIN_GLOBAL_MAX      = 20         # أقصى فشل إجمالي (كل المفاتيح) في النافذة قبل قفل اللوحة كلها
_admin_login_fails: dict = {}       # { key: {"count": int, "until": epoch|None} }
_admin_global_fails: list = []      # [epoch, ...] لكل محاولة فاشلة


def _admin_lock_key():
    """مفتاح قفل اللوحة: يوزر التطبيق (fallback للـIP لو مفيش)."""
    u = session.get("username")
    return f"user:{u}" if u else request.remote_addr


def _admin_ip_locked(ip):
    import time as _t
    now = _t.time()
    # (2) الحاجز العام: لو الفشل الإجمالي في النافذة تعدّى الحد → اللوحة كلها مقفولة
    recent = [t for t in _admin_global_fails if t > now - _ADMIN_GLOBAL_WINDOW]
    _admin_global_fails[:] = recent
    if len(recent) >= _ADMIN_GLOBAL_MAX:
        return int(_ADMIN_GLOBAL_WINDOW)       # قفل لباقي النافذة
    # (1) القفل per-key (يوزر)
    rec = _admin_login_fails.get(ip)
    if rec and rec.get("until") and rec["until"] > now:
        return int(rec["until"] - now)         # ثواني متبقية على القفل
    return 0


def _admin_login_record_fail(ip):
    import time as _t
    now = _t.time()
    _admin_global_fails.append(now)
    rec = _admin_login_fails.get(ip) or {"count": 0, "until": None}
    rec["count"] += 1
    if rec["count"] >= _ADMIN_LOCK_THRESHOLD:
        rec["until"] = now + _ADMIN_LOCK_MINUTES * 60
        rec["count"] = 0
    _admin_login_fails[ip] = rec


def _admin_login_clear(ip):
    _admin_login_fails.pop(ip, None)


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
    "set_audit_actor", "parse_pks", "ADMIN_PW_HASH", "_admin_lock_key", "_admin_ip_locked", "_admin_login_record_fail", "_admin_login_clear",
    "_audit_table_exists", "soft_delete_tables",
]
