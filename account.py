"""
account.py — مزايا قائمة الحساب:
  - سجل نشاطي (My Activity) من rasid_audit_log
  - إشعارات/تنبيهات (عملياتي الفاشلة + حالة الداتابيز)
  - الجلسات النشطة + «خروج من كل الأجهزة» (rasid_sessions + session_version)
  - الملف الشخصي (الاسم/الإيميل/الموبايل)
  - عن النظام (الإصدار + تاريخ البناء)

كل استعلامات الداتابيز best-effort: أي فشل بيرجّع رد آمن من غير ما يكسر التطبيق،
وفحص session_version بيـ«يفشل مفتوح» (ما يقفلش حد بالغلط).
"""
import os
import sys
import time
import uuid
import datetime

from flask import Blueprint, request, jsonify, session

import config
import core
from core import limiter, logger, is_logged_in

bp_account = Blueprint("account", __name__)


# ════════════════════════════════════════
#   أدوات الجلسات (تُستدعى من auth.login)
# ════════════════════════════════════════
def create_session(user_id, ip, user_agent):
    """يسجّل جلسة جديدة في rasid_sessions ويرجّع (sid, session_version). بيرمي لو فشل —
    الدخول نفسه لازم يفشل ساعتها (جلسة مش متسجّلة = حارس الجلسة هيرفضها)."""
    from sqlalchemy import text
    sid = uuid.uuid4().hex[:32]
    engine = config.get_engine()
    if engine is None:
        raise RuntimeError("no database")
    with engine.begin() as conn:
        row = conn.execute(text("SELECT session_version FROM rasid_users WHERE user_id = :id"),
                           {"id": user_id}).fetchone()
        sver = int(row[0]) if row and row[0] is not None else 0
        conn.execute(text(
            "INSERT INTO rasid_sessions (user_id, sid, ip, user_agent) VALUES (:uid, :sid, :ip, :ua)"
        ), {"uid": user_id, "sid": sid, "ip": ip, "ua": (user_agent or "")[:400]})
    return sid, sver


def end_session(sid):
    """يعلّم الجلسة الحالية كمُبطَلة عند تسجيل الخروج العادي. best-effort."""
    if not sid:
        return
    try:
        from sqlalchemy import text
        engine = config.get_engine()
        if engine is None:
            return
        with engine.begin() as conn:
            conn.execute(text("UPDATE rasid_sessions SET revoked = 1 WHERE sid = :sid"), {"sid": sid})
    except Exception as e:
        logger.warning("end_session failed: %s", e)


def _agent_label(ua):
    """اسم جهاز/متصفح مختصر وقابل للقراءة من الـ User-Agent."""
    ua = ua or ""
    os_name = ("Windows" if "Windows" in ua else "Android" if "Android" in ua else
               "iPhone" if "iPhone" in ua else "iPad" if "iPad" in ua else
               "Mac" if "Macintosh" in ua else "Linux" if "Linux" in ua else "جهاز")
    br = ("Edge" if "Edg" in ua else "Chrome" if "Chrome" in ua else
          "Firefox" if "Firefox" in ua else "Safari" if "Safari" in ua else "متصفح")
    return f"{br} · {os_name}"


# ════════════════════════════════════════
#   حارس الجلسة — على كل طلب API لمستخدم داخل
# ════════════════════════════════════════
_GUARD_SKIP = {"/api/login", "/api/logout", "/api/version", "/api/db-status"}


def _end(message, code=401, **extra):
    session.clear()
    return jsonify({"logged_in": False, "revoked": True, "message": message, **extra}), code


@bp_account.before_app_request
def _session_guard():
    """
    كوكي الجلسة عند المتصفح، فالحقيقة لازم تتراجع في القاعدة مع كل طلب:
      - الجلسة دي لسه مسجّلة ومش ملغية (الخروج بيلغيها — نسخة منسوخة من الكوكي ماتشتغلش)
      - المستخدم لسه موجود، ونسخة جلساته (session_version) ما اتغيّرتش
      - العمر الأقصى للجلسة (SESSION_MAX_HOURS) ما عدّاش، ومهلة الخمول ما عدّتش
    والصلاحيات والجداول المسموحة بتتحدّث من القاعدة، فتعديل الأدمن بيطبّق فوراً.
    لو القاعدة مش بترد: الطلب بيترفض (503) — مش بيتسمح له على عماه.
    """
    path = request.path or ""
    if not session.get("username"):
        return None
    is_page = path.startswith("/report/")   # صفحة التقرير بتكشف رابطه — لازم جلسة سليمة برضه
    if not (is_page or path.startswith("/api/") or path.startswith(core.ADMIN_URL_PREFIX + "/api/"))             or path in _GUARD_SKIP:
        return None
    resp = _check_session()
    if resp is not None and is_page:
        from flask import redirect
        return redirect("/")
    return resp


def _check_session():
    """None لو الجلسة سليمة (وبيحدّث الصلاحيات)، وإلا الرد المناسب."""
    now = int(time.time())
    started = session.get("login_at")
    if not started or now - int(started) > core.SESSION_MAX_SECONDS:
        logger.info("SESSION_EXPIRED user=%s", session.get("username"))
        return _end("الجلسة خلصت مدتها. سجّل الدخول من جديد.", expired=True)
    sid = session.get("sid")
    if not sid:
        return _end("الجلسة غير صالحة. سجّل الدخول من جديد.")
    try:
        from sqlalchemy import text
        engine = config.get_engine()
        if engine is None:
            raise RuntimeError("no database")
        with engine.connect() as conn:
            row = conn.execute(text(
                "SELECT u.session_version, u.idle_exempt, u.role, u.allowed_tables, u.name, s.revoked "
                "FROM rasid_users u LEFT JOIN rasid_sessions s ON s.sid = :sid AND s.user_id = u.user_id "
                "WHERE u.user_id = :id"), {"id": session.get("user_id"), "sid": sid}).fetchone()
    except Exception as e:
        logger.warning("session guard: database check failed: %s", e)
        return jsonify({"success": False, "message": "تعذّر التحقق من الجلسة دلوقتي — جرّب تاني بعد شوية"}), 503
    if not row:
        logger.info("SESSION_REVOKED user=%s (user deleted)", session.get("username"))
        return _end("الحساب لم يعد موجودًا. تم إنهاء الجلسة.")
    version, idle_exempt, role, allowed, name, revoked = row
    if revoked is None or int(revoked):
        logger.info("SESSION_REVOKED user=%s (signed out)", session.get("username"))
        return _end("الجلسة دي اتقفلت. سجّل الدخول من جديد.")
    if int(version or 0) != int(session.get("sver", -1)):
        logger.info("SESSION_REVOKED user=%s (version bumped)", session.get("username"))
        return _end("تم إنهاء الجلسة (اتغيّرت كلمة المرور أو سجّلت خروج من كل الأجهزة)")
    if not idle_exempt:
        ls = session.get("last_seen")
        if ls and (now - int(ls)) > core.IDLE_TIMEOUT_SECONDS:
            logger.info("SESSION_IDLE_TIMEOUT user=%s", session.get("username"))
            return _end("انتهت الجلسة بسبب عدم النشاط. سجّل الدخول من جديد.", idle=True)
    session["last_seen"] = now
    session["permissions"] = role
    session["allowed_tables"] = allowed
    session["idle_exempt"] = bool(idle_exempt)
    return None


# ════════════════════════════════════════
#   سجل نشاطي
# ════════════════════════════════════════
@bp_account.route("/api/my-activity")
@limiter.exempt
def my_activity():
    if not is_logged_in():
        return jsonify({"success": False, "message": "غير مصرّح"}), 401
    uid = session.get("user_id")
    uname = session.get("username")
    try:
        limit = min(max(int(request.args.get("limit", 30)), 1), 100)
    except (TypeError, ValueError):
        limit = 30
    try:
        offset = max(int(request.args.get("offset", 0)), 0)
    except (TypeError, ValueError):
        offset = 0
    try:
        from sqlalchemy import text
        engine = config.get_engine()
        if engine is None:
            return jsonify({"success": False, "message": "لا يوجد اتصال بقاعدة البيانات"}), 503
        with engine.connect() as conn:
            rows = conn.execute(text(
                "SELECT operation, table_name, rows_affected, status, changed_at, ip_address "
                "FROM rasid_audit_log WHERE user_id = :uid OR changed_by = :uname "
                "ORDER BY changed_at DESC LIMIT :lim OFFSET :off"
            ), {"uid": uid, "uname": uname, "lim": limit, "off": offset}).fetchall()
            total = conn.execute(text(
                "SELECT COUNT(*) FROM rasid_audit_log WHERE user_id = :uid OR changed_by = :uname"
            ), {"uid": uid, "uname": uname}).scalar() or 0
        items = [{
            "operation": r[0], "table": r[1], "rows": r[2],
            "status": r[3] or "ok",
            "at": core.fmt_dt(r[4]),
            "ip": r[5],
        } for r in rows]
        return jsonify({"success": True, "items": items, "total": int(total),
                        "limit": limit, "offset": offset}), 200
    except Exception as e:
        logger.error("my_activity error: %s", e)
        return jsonify({"success": False, "message": "تعذّر تحميل السجل"}), 500


# ════════════════════════════════════════
#   إشعارات / تنبيهات
# ════════════════════════════════════════
@bp_account.route("/api/notifications")
@limiter.exempt
def notifications():
    if not is_logged_in():
        return jsonify({"success": False, "message": "غير مصرّح"}), 401
    uid = session.get("user_id")
    uname = session.get("username")
    items = []
    db_connected = True
    try:
        from sqlalchemy import text
        engine = config.get_engine()
        if engine is None:
            db_connected = False
        else:
            with engine.connect() as conn:
                fails = conn.execute(text(
                    "SELECT operation, table_name, changed_at FROM rasid_audit_log "
                    "WHERE (user_id = :uid OR changed_by = :uname) AND status = 'fail' "
                    "AND changed_at >= (NOW() - INTERVAL 7 DAY) "
                    "ORDER BY changed_at DESC LIMIT 20"
                ), {"uid": uid, "uname": uname}).fetchall()
            for f in fails:
                items.append({
                    "type": "error", "icon": "fa-triangle-exclamation",
                    "text": f"فشل {f[0]} على «{f[1]}»",
                    "at": core.fmt_dt(f[2]),
                })
    except Exception as e:
        logger.warning("notifications db error: %s", e)
        db_connected = False

    if not db_connected:
        items.insert(0, {"type": "warn", "icon": "fa-database",
                         "text": "الاتصال بقاعدة البيانات غير متاح حالياً", "at": None})

    return jsonify({"success": True, "count": len(items), "items": items,
                    "db_connected": db_connected}), 200


# ════════════════════════════════════════
#   الجلسات النشطة + خروج من كل الأجهزة
# ════════════════════════════════════════
@bp_account.route("/api/sessions")
@limiter.exempt
def sessions_list():
    if not is_logged_in():
        return jsonify({"success": False, "message": "غير مصرّح"}), 401
    uid = session.get("user_id")
    cur_sid = session.get("sid")
    try:
        from sqlalchemy import text
        engine = config.get_engine()
        if engine is None:
            return jsonify({"success": False, "message": "لا يوجد اتصال بقاعدة البيانات"}), 503
        with engine.begin() as conn:
            if cur_sid:  # حدّث آخر ظهور للجلسة الحالية
                conn.execute(text("UPDATE rasid_sessions SET last_seen = NOW() WHERE sid = :sid"),
                             {"sid": cur_sid})
            rows = conn.execute(text(
                "SELECT sid, ip, user_agent, created_at, last_seen FROM rasid_sessions "
                "WHERE user_id = :uid AND revoked = 0 ORDER BY last_seen DESC LIMIT 50"
            ), {"uid": uid}).fetchall()
        items = [{
            "device": _agent_label(r[2]), "ip": r[1],
            "created": core.fmt_dt(r[3]),
            "last_seen": core.fmt_dt(r[4]),
            "current": (r[0] == cur_sid),
        } for r in rows]
        return jsonify({"success": True, "items": items}), 200
    except Exception as e:
        logger.error("sessions_list error: %s", e)
        return jsonify({"success": False, "message": "تعذّر تحميل الجلسات"}), 500


@bp_account.route("/api/logout-all", methods=["POST"])
@limiter.limit("10 per minute")
def logout_all():
    """يبطّل كل الجلسات على كل الأجهزة عدا الحالية (برفع session_version)."""
    if not is_logged_in():
        return jsonify({"success": False, "message": "غير مصرّح"}), 401
    uid = session.get("user_id")
    cur_sid = session.get("sid")
    try:
        from sqlalchemy import text
        engine = config.get_engine()
        if engine is None:
            return jsonify({"success": False, "message": "لا يوجد اتصال بقاعدة البيانات"}), 503
        with engine.begin() as conn:
            conn.execute(text(
                "UPDATE rasid_users SET session_version = session_version + 1 WHERE user_id = :id"
            ), {"id": uid})
            new_ver = conn.execute(text("SELECT session_version FROM rasid_users WHERE user_id = :id"),
                                   {"id": uid}).scalar() or 0
            conn.execute(text(
                "UPDATE rasid_sessions SET revoked = 1 WHERE user_id = :uid AND sid <> :sid"
            ), {"uid": uid, "sid": cur_sid or ""})
        session["sver"] = int(new_ver)   # الجلسة الحالية تفضل صالحة
        logger.info("LOGOUT_ALL user=%s new_ver=%s", session.get("username"), new_ver)
        return jsonify({"success": True, "message": "تم تسجيل الخروج من كل الأجهزة الأخرى"}), 200
    except Exception as e:
        logger.error("logout_all error: %s", e)
        return jsonify({"success": False, "message": "حدث خطأ غير متوقع"}), 500


# ════════════════════════════════════════
#   الملف الشخصي
# ════════════════════════════════════════
@bp_account.route("/api/profile", methods=["GET"])
@limiter.exempt
def profile_get():
    if not is_logged_in():
        return jsonify({"success": False, "message": "غير مصرّح"}), 401
    uid = session.get("user_id")
    try:
        from sqlalchemy import text
        engine = config.get_engine()
        if engine is None:
            return jsonify({"success": False, "message": "لا يوجد اتصال بقاعدة البيانات"}), 503
        with engine.connect() as conn:
            row = conn.execute(text(
                "SELECT username, name, email, phone, role FROM rasid_users WHERE user_id = :id"
            ), {"id": uid}).fetchone()
        if not row:
            return jsonify({"success": False, "message": "المستخدم غير موجود"}), 404
        return jsonify({"success": True, "username": row[0], "name": row[1],
                        "email": row[2] or "", "phone": row[3] or "",
                        "permissions": row[4]}), 200
    except Exception as e:
        logger.error("profile_get error: %s", e)
        return jsonify({"success": False, "message": "تعذّر تحميل الملف"}), 500


@bp_account.route("/api/profile", methods=["POST"])
@limiter.limit("20 per minute")
def profile_update():
    if not is_logged_in():
        return jsonify({"success": False, "message": "غير مصرّح"}), 401
    uid = session.get("user_id")
    ip = request.remote_addr
    data = request.get_json(silent=True) or {}
    name  = (data.get("name") or "").strip()
    email = (data.get("email") or "").strip()
    phone = (data.get("phone") or "").strip()
    if not name:
        return jsonify({"success": False, "message": "الاسم مطلوب"}), 400
    if len(name) > 100 or len(email) > 150 or len(phone) > 30:
        return jsonify({"success": False, "message": "قيمة أطول من المسموح"}), 400
    if email and ("@" not in email or "." not in email.split("@")[-1]):
        return jsonify({"success": False, "message": "صيغة الإيميل غير صحيحة"}), 400
    try:
        from sqlalchemy import text
        engine = config.get_engine()
        if engine is None:
            return jsonify({"success": False, "message": "لا يوجد اتصال بقاعدة البيانات"}), 503
        with engine.begin() as conn:
            core.set_audit_actor(conn, session.get("username"), uid, ip)
            conn.execute(text(
                "UPDATE rasid_users SET name = :n, email = :e, phone = :p WHERE user_id = :id"
            ), {"n": name, "e": email or None, "p": phone or None, "id": uid})
        session["name"] = name
        return jsonify({"success": True, "message": "تم حفظ الملف الشخصي", "name": name}), 200
    except Exception as e:
        logger.error("profile_update error: %s", e)
        return jsonify({"success": False, "message": "حدث خطأ غير متوقع"}), 500


# ════════════════════════════════════════
#   عن النظام + الدعم الفني
# ════════════════════════════════════════
@bp_account.route("/api/about")
@limiter.exempt
def about():
    if not is_logged_in():
        return jsonify({"success": False, "message": "غير مصرّح"}), 401
    build_date = None
    try:
        built = sys.executable if getattr(sys, "frozen", False) else os.path.join(core.BASE_DIR, "core.py")
        mtime = os.path.getmtime(built)
        build_date = core.fmt_date(datetime.datetime.fromtimestamp(mtime))
    except Exception:
        pass
    return jsonify({
        "success": True,
        "version": core.APP_VERSION,
        "build_date": build_date,
        "server_time": core.fmt_dt(datetime.datetime.now()),
        "support_email": core.setting("support_email") or "",
        "idle_minutes": core.IDLE_TIMEOUT_SECONDS // 60,
    }), 200


# ════════════════════════════════════════
#   ملخّص الصفحة الرئيسية (للأدمن): أرقام عامة + آخر النشاط
# ════════════════════════════════════════
@bp_account.route("/api/home-stats")
@limiter.exempt
def home_stats():
    if not is_logged_in():
        return jsonify({"success": False, "message": "غير مصرّح"}), 401
    if session.get("permissions") != "admin":
        return jsonify({"success": False, "message": "للأدمن فقط"}), 403
    try:
        from sqlalchemy import text
        engine = config.get_engine()
        if engine is None:
            return jsonify({"success": False, "message": "لا يوجد اتصال بقاعدة البيانات"}), 503
        tables = [t for t in core._db.get_all_tables() if not core.is_system_table(t)]
        with engine.connect() as conn:
            users = conn.execute(text("SELECT COUNT(*) FROM rasid_users")).scalar() or 0
            ops7, failed7 = conn.execute(text(
                "SELECT COUNT(*), COALESCE(SUM(status = 'fail'), 0) FROM rasid_audit_log "
                "WHERE source = 'app' AND changed_at >= (NOW() - INTERVAL 7 DAY)")).one()
            recent = conn.execute(text(
                "SELECT operation, table_name, changed_by, changed_at FROM rasid_audit_log "
                "WHERE source = 'app' ORDER BY id DESC LIMIT 10")).fetchall()
        return jsonify({"success": True,
                        "stats": {"users": int(users), "tables": len(tables),
                                  "ops7": int(ops7 or 0), "failed7": int(failed7 or 0)},
                        "recent": [{"op": r[0], "table": r[1], "by": r[2], "at": core.fmt_dt(r[3])}
                                   for r in recent]}), 200
    except Exception as e:
        logger.error("home_stats error: %s", e)
        return jsonify({"success": False, "message": "تعذّر تحميل الملخّص"}), 500


# ════════════════════════════════════════
#   الصفحة الرئيسية لكل مستخدم: جداولي + آخر عملياتي
# ════════════════════════════════════════
@bp_account.route("/api/home")
@limiter.exempt
def home_summary():
    if not is_logged_in():
        return jsonify({"success": False, "message": "غير مصرّح"}), 401
    try:
        tables = core._user_allowed_tables()
        recent = []
        engine = config.get_engine()
        if engine is not None:
            from sqlalchemy import text
            with engine.connect() as conn:
                recent = [{"op": r[0], "table": r[1], "rows": r[2], "status": r[3], "at": core.fmt_dt(r[4])}
                          for r in conn.execute(text(
                              "SELECT operation, table_name, rows_affected, status, changed_at FROM rasid_audit_log "
                              "WHERE user_id = :uid AND source = 'app' ORDER BY id DESC LIMIT 6"),
                              {"uid": session.get("user_id")})]
        return jsonify({"success": True, "tables": tables[:30], "tables_total": len(tables), "recent": recent}), 200
    except Exception as e:
        return core.server_error(e)
