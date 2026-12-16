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


def verify_user(Username: str, plain_password: str, ip: str = None) -> dict:
    """
    بترجّع dict:
      {"status": "ok", "user_id": ..., "name": ..., "permissions": ...}
      {"status": "bad_creds"}
      {"status": "locked", "locked_until": ...}   # الحساب متوقّف مؤقتاً
      {"status": "no_db"}
      {"status": "error"}

    قفل الحساب: بعد LOCKOUT_THRESHOLD محاولة فاشلة متتالية، الحساب بيتقفل
    LOCKOUT_MINUTES دقيقة. أول دخول ناجح بيصفّر العدّاد.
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
                "failed_attempts, locked_until, "
                "(locked_until IS NOT NULL AND locked_until > NOW()) AS is_locked, "
                "last_login, last_login_ip, idle_exempt "
                f"FROM {USERS_TABLE} WHERE username = :username"
            ), {"username": Username.strip()}).fetchone()

            if row is None:
                return {"status": "bad_creds"}                    # المستخدم مش موجود

            if row[7]:                                            # الحساب متوقّف حالياً
                return {"status": "locked",
                        "locked_until": row[6].isoformat() if row[6] else None}

            try:
                password_ok = bcrypt.checkpw(plain_password.encode(), row[1].encode())
            except Exception as e:
                logger.error("verify_user bcrypt error: %s", e)
                return {"status": "error"}

            if password_ok:
                prev_login    = row[8]   # آخر دخول سابق (قبل الحالي) — ده اللي بنعرضه للمستخدم
                prev_login_ip = row[9]
                # نسجّل الدخول الحالي (وقت + IP) ونصفّر عدّاد المحاولات
                conn.execute(text(
                    f"UPDATE {USERS_TABLE} SET last_login = NOW(), last_login_ip = :ip, "
                    "failed_attempts = 0, locked_until = NULL WHERE user_id = :id"
                ), {"ip": ip, "id": row[0]})
                return {"status": "ok", "user_id": row[0], "name": row[2],
                        "permissions": row[3], "allowed_tables": row[4],
                        "last_login": prev_login.strftime("%d/%m/%Y %H:%M") if prev_login else None,
                        "last_login_ip": prev_login_ip,
                        "idle_exempt": bool(row[10]) if len(row) > 10 else False}

            # باسورد غلط → نزوّد العدّاد، ونقفل لو وصل الحد
            attempts = (row[5] or 0) + 1
            if attempts >= LOCKOUT_THRESHOLD:
                conn.execute(text(
                    f"UPDATE {USERS_TABLE} SET failed_attempts = :a, "
                    "locked_until = DATE_ADD(NOW(), INTERVAL :m MINUTE) WHERE user_id = :id"
                ), {"a": attempts, "m": LOCKOUT_MINUTES, "id": row[0]})
                logger.warning("ACCOUNT_LOCKED user=%s after %s attempts", Username, attempts)
                return {"status": "locked", "locked_until": None}
            conn.execute(text(
                f"UPDATE {USERS_TABLE} SET failed_attempts = :a WHERE user_id = :id"
            ), {"a": attempts, "id": row[0]})
            return {"status": "bad_creds"}

    except Exception as e:
        logger.error("verify_user DB error: %s", e)
        return {"status": "no_db"}
