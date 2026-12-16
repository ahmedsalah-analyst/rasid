"""
config.py — التحقق من دخول المستخدمين وقفل الحساب.

الاتصال بالقاعدة في db_conn.py (مصدر واحد للإعدادات و pool واحد)؛ get_engine هنا
مجرد اسم تاني له عشان النداءات القديمة تفضل شغّالة.
"""
import logging
import os

import bcrypt
from sqlalchemy import text

import db_conn

logger = logging.getLogger(__name__)

USERS_TABLE = "rasid_users"

# ── قفل الحساب بعد محاولات دخول فاشلة (قابل للضبط من متغيرات البيئة) ──
LOCKOUT_THRESHOLD = int(os.environ.get("LOGIN_LOCKOUT_THRESHOLD", "5"))   # عدد المحاولات
LOCKOUT_MINUTES   = int(os.environ.get("LOGIN_LOCKOUT_MINUTES", "15"))    # مدة القفل بالدقايق


def get_engine(*_args, **_kwargs):
    return db_conn.get_engine()


# hash ثابت لمقارنة وهمية لما الاسم مش موجود — عشان وقت الرد مايكشفش الأسماء الموجودة
_DUMMY_HASH = bcrypt.hashpw(b"rasid-dummy-password", bcrypt.gensalt()).decode()


def _check_pw(plain: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(plain.encode("utf-8")[:72], hashed.encode("utf-8"))
    except (ValueError, TypeError):
        return False


def verify_user(Username: str, plain_password: str, ip: str = None, trusted_user_id=None) -> dict:
    """
    بترجّع dict:
      {"status": "ok", "user_id": ..., "name": ..., "permissions": ..., ...}
      {"status": "bad_creds"} | {"status": "locked"} | {"status": "no_db"}

    القفل: بعد LOCKOUT_THRESHOLD محاولة غلط متتالية من أجهزة غريبة، الدخول من الأجهزة
    الغريبة بيتقفل LOCKOUT_MINUTES دقيقة. الجهاز الموثوق (trusted_user_id = نفس صاحب
    الحساب، من كوكي الجهاز) مش بيتقفل ومحاولاته الغلط مش بتتحسب في العدّاد —
    فمحدش من برّه يقدر يقفل حساب حد تاني وهو على جهازه.
    """
    if not Username or not plain_password:
        return {"status": "bad_creds"}
    engine = get_engine()
    if engine is None:
        logger.error("verify_user: no engine.")
        return {"status": "no_db"}
    try:
        with engine.begin() as conn:
            row = conn.execute(text(
                "SELECT user_id, password_hash, name, role, allowed_tables, "
                "(locked_until IS NOT NULL AND locked_until > NOW()) AS is_locked, "
                "last_login, last_login_ip, idle_exempt "
                f"FROM {USERS_TABLE} WHERE username = :username"
            ), {"username": Username.strip()}).fetchone()
            if row is None:
                _check_pw(plain_password, _DUMMY_HASH)
                return {"status": "bad_creds"}
            uid, pw_hash, name, role, allowed, is_locked, prev_login, prev_ip, idle_exempt = row
            trusted = trusted_user_id is not None and int(trusted_user_id) == int(uid)
            if is_locked and not trusted:
                return {"status": "locked"}
            if _check_pw(plain_password, pw_hash):
                conn.execute(text(
                    f"UPDATE {USERS_TABLE} SET last_login = NOW(), last_login_ip = :ip, "
                    "failed_attempts = 0, locked_until = NULL WHERE user_id = :id"), {"ip": ip, "id": uid})
                return {"status": "ok", "user_id": uid, "name": name, "permissions": role,
                        "allowed_tables": allowed,
                        "last_login": prev_login.strftime("%d/%m/%Y %H:%M") if prev_login else None,
                        "last_login_ip": prev_ip, "idle_exempt": bool(idle_exempt)}
            if trusted:
                return {"status": "bad_creds"}   # جهاز صاحب الحساب: مفيش عدّاد قفل
            conn.execute(text(
                f"UPDATE {USERS_TABLE} SET failed_attempts = failed_attempts + 1, "
                "locked_until = CASE WHEN failed_attempts + 1 >= :th "
                "  THEN DATE_ADD(NOW(), INTERVAL :m MINUTE) ELSE locked_until END "
                "WHERE user_id = :id"), {"th": LOCKOUT_THRESHOLD, "m": LOCKOUT_MINUTES, "id": uid})
            return {"status": "bad_creds"}
    except Exception as e:
        logger.error("verify_user DB error: %s", e)
        return {"status": "no_db"}
