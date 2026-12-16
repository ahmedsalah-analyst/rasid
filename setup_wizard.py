"""
setup_wizard.py — معالج الإعداد في أول تشغيل: اللغة ← القاعدة ← حساب الأدمن ← الهوية ← طريقة الوصول ← ملخص.

الحماية:
- بيشتغل بس لحد ما الإعداد يخلص (settings.setup_done)، وبعدها كل روابطه بترجّع 404.
- من الجهاز نفسه بس (127.0.0.1 / ::1) — ومحتاج «رمز الإعداد» اللي بيتولّد مرة في أول
  تشغيل ويتحفظ في <مجلد البيانات>/setup_token ويتكتب في اللوج. المثبّت بيفتح المتصفح على
  /setup/?token=… ، والرمز بيتنقل لكوكي ويختفي من شريط العنوان.
- لحد ما الإعداد يخلص: الصفحة الرئيسية بتحوّل للمعالج، وأي API تاني بيرد 503.
"""
from __future__ import annotations

import hmac
import os
import secrets

from flask import Blueprint, jsonify, redirect, request

import core
import access
import settings

bp_setup = Blueprint("setup", __name__, url_prefix="/setup")
SETUP_DIR = os.path.join(core.FRONTEND_DIR, "setup")
_COOKIE = "rasid_setup"
_LOCAL = {"127.0.0.1", "::1"}
# مسارات مسموحة قبل ما الإعداد يخلص (المعالج نفسه + ملفاته الثابتة)
_OPEN_PREFIXES = ("/setup", "/shared/", "/vendor/", "/img/", "/api/version", "/manifest.webmanifest",
                  "/service-worker.js")


def setup_token() -> str:
    """رمز الإعداد — بيتولّد مرة ويتحفظ في ملف خاص."""
    path = settings.data_path("setup_token")
    if path.exists():
        tok = path.read_text(encoding="utf-8").strip()
        if tok:
            return tok
    tok = secrets.token_urlsafe(24)
    settings.write_private_file(path, tok)
    return tok


def announce(port=None) -> None:
    """يكتب رابط المعالج في اللوج (أول تشغيل)."""
    if settings.setup_done():
        return
    url = f"http://127.0.0.1:{port or os.environ.get('PORT', '5000')}/setup/?token={setup_token()}"
    core.logger.warning("RASID SETUP: open %s on this computer to finish the setup", url)


def _allowed() -> bool:
    if settings.setup_done() or request.remote_addr not in _LOCAL:
        return False
    tok = request.cookies.get(_COOKIE) or ""
    return bool(tok) and hmac.compare_digest(tok, setup_token())


def install_guard(app):
    @app.before_request
    def _setup_guard():
        if settings.setup_done():
            return None
        path = request.path or "/"
        if path.startswith(_OPEN_PREFIXES):
            return None
        if path.startswith("/api/") or path.startswith(core.ADMIN_URL_PREFIX + "/api/"):
            return jsonify({"success": False, "setup_required": True,
                            "message": "راصد لسه محتاج إعداد — افتح معالج الإعداد على جهاز السيرفر"}), 503
        return redirect("/setup/")


def _deny():
    return jsonify({"success": False, "message": "معالج الإعداد مش متاح هنا"}), 404


# ── الصفحة ───────────────────────────────────────────────────────────────────
@bp_setup.route("/")
@core.limiter.exempt
def setup_page():
    if settings.setup_done() or request.remote_addr not in _LOCAL:
        return _deny()
    tok = request.args.get("token")
    if tok:
        if not hmac.compare_digest(tok, setup_token()):
            return _deny()
        resp = redirect("/setup/")   # الرمز يختفي من شريط العنوان والتاريخ
        resp.set_cookie(_COOKIE, tok, httponly=True, samesite="Strict", path="/setup")
        return resp
    if not _allowed():
        return ("<!doctype html><meta charset='utf-8'><title>راصد</title><body style='font-family:sans-serif;padding:40px'>"
                "<h2>معالج إعداد راصد</h2><p>افتح الرابط اللي فيه رمز الإعداد (المثبّت بيفتحه لوحده، "
                "وهو مكتوب كمان في ملف اللوج داخل مجلد البيانات).</p></body>"), 403
    return core.render_versioned_page(SETUP_DIR, "index.html")


@bp_setup.route("/<path:filename>")
@core.limiter.exempt
def setup_assets(filename):
    from flask import send_from_directory
    if filename not in ("setup.js", "setup.css") or settings.setup_done():
        return _deny()
    return send_from_directory(SETUP_DIR, filename)


# ── الـ API ──────────────────────────────────────────────────────────────────
def _guarded(fn):
    import functools

    @functools.wraps(fn)
    def wrapper(*a, **kw):
        if not _allowed():
            return _deny()
        try:
            return fn(*a, **kw)
        except Exception as e:
            return core.server_error(e, where=fn.__name__)
    return wrapper


def _conn_from(data: dict) -> dict:
    return {"host": str(data.get("host") or "").strip(), "port": int(data.get("port") or 3306),
            "database": str(data.get("database") or "").strip(), "user": str(data.get("user") or "").strip(),
            "password": str(data.get("password") or "")}


def _friendly_conn_error(e) -> str:
    code = getattr(e, "args", [None])[0]
    msg = str(e).lower()
    if code == 1045 or "access denied" in msg:
        return "اسم المستخدم أو كلمة المرور بتاعة القاعدة غلط"
    if code == 1049 or "unknown database" in msg:
        return "القاعدة دي مش موجودة على السيرفر — اتأكد من الاسم"
    if code in (2003, 2005) or "can't connect" in msg or "timed out" in msg:
        return "مش قادر أوصل للسيرفر ده — اتأكد من العنوان والمنفذ وإن MySQL/MariaDB شغّال"
    return "تعذّر الاتصال بالقاعدة"


def _check(c: dict) -> dict:
    """يجرّب الاتصال ويرجّع {ok, message, server, warnings}."""
    import pymysql
    from sqlalchemy import create_engine, text
    import audit_setup
    try:
        conn = pymysql.connect(host=c["host"], port=c["port"], user=c["user"], password=c["password"],
                               database=c["database"], connect_timeout=8)
        with conn.cursor() as cur:
            cur.execute("SELECT VERSION()")
            server = cur.fetchone()[0]
        conn.close()
    except Exception as e:
        return {"ok": False, "message": _friendly_conn_error(e)}
    warnings = []
    try:
        url = (f"mysql+pymysql://{c['user']}:{c['password']}@{c['host']}:{c['port']}/{c['database']}?charset=utf8mb4")
        eng = create_engine(url)
        with eng.connect() as conn:
            warnings = audit_setup.check_privileges(conn)
            n = conn.execute(text("SELECT COUNT(*) FROM information_schema.TABLES WHERE TABLE_SCHEMA = DATABASE()")).scalar()
        eng.dispose()
    except Exception:
        n = None
    return {"ok": True, "message": f"اتوصلنا ({server})", "server": server, "tables": n, "warnings": warnings}


@bp_setup.route("/api/state")
@core.limiter.exempt
@_guarded
def setup_state():
    import db_conn
    from sqlalchemy import text
    has_db = db_conn.get_engine() is not None
    admins = 0
    if has_db:
        try:
            with db_conn.get_engine().connect() as conn:
                admins = conn.execute(text("SELECT COUNT(*) FROM rasid_users WHERE role = 'admin'")).scalar() or 0
        except Exception:
            has_db = False
    return jsonify({"success": True, "embedded_available": settings.embedded_database() is not None,
                    "database_ready": has_db, "admins": int(admins),
                    "lang": settings.config_value("setup_lang", "ar")}), 200


@bp_setup.route("/api/test-db", methods=["POST"])
@core.limiter.limit("20 per minute")
@_guarded
def setup_test_db():
    c = _conn_from(request.get_json(silent=True) or {})
    if not c["host"] or not c["database"]:
        return jsonify({"success": False, "message": "اكتب عنوان السيرفر واسم القاعدة"}), 400
    r = _check(c)
    return jsonify({"success": r["ok"], **r}), 200


@bp_setup.route("/api/save-db", methods=["POST"])
@core.limiter.limit("10 per minute")
@_guarded
def setup_save_db():
    import db_conn
    import migrate
    data = request.get_json(silent=True) or {}
    if data.get("embedded"):
        c = settings.embedded_database()
        if not c:
            return jsonify({"success": False, "message": "مفيش قاعدة مدمجة مع النسخة دي"}), 400
        c = _conn_from(c)
        scope = "all"
    else:
        c = _conn_from(data)
        scope = "rasid"
    r = _check(c)
    if not r["ok"]:
        return jsonify({"success": False, "message": r["message"]}), 400
    settings.save_db_connection(c["host"], c["port"], c["database"], c["user"], c["password"])
    db_conn.dispose_all_engines()
    settings.invalidate()
    engine = db_conn.get_engine()
    migrate.upgrade(engine, log=core.logger.info)
    settings.set("backup_scope", scope)
    return jsonify({"success": True, "warnings": r.get("warnings", [])}), 200


@bp_setup.route("/api/admin", methods=["POST"])
@core.limiter.limit("10 per minute")
@_guarded
def setup_admin():
    import db_conn
    import migrate
    data = request.get_json(silent=True) or {}
    engine = db_conn.get_engine()
    if engine is None:
        return jsonify({"success": False, "message": "حدد القاعدة الأول"}), 400
    if data.get("password") != data.get("confirm"):
        return jsonify({"success": False, "message": "كلمتا المرور مش زي بعض"}), 400
    try:
        uid = migrate.create_admin(engine, data.get("username") or "", data.get("password") or "",
                                   name=(data.get("name") or "").strip() or None)
    except ValueError as e:
        return jsonify({"success": False, "message": str(e)}), 400
    return jsonify({"success": True, "user_id": uid}), 200


@bp_setup.route("/api/finish", methods=["POST"])
@core.limiter.limit("10 per minute")
@_guarded
def setup_finish():
    import db_conn
    from sqlalchemy import text
    data = request.get_json(silent=True) or {}
    engine = db_conn.get_engine()
    if engine is None:
        return jsonify({"success": False, "message": "حدد القاعدة الأول"}), 400
    with engine.connect() as conn:
        admins = conn.execute(text("SELECT COUNT(*) FROM rasid_users WHERE role = 'admin'")).scalar() or 0
    if not admins:
        return jsonify({"success": False, "message": "اعمل حساب الأدمن الأول"}), 400
    lang = data.get("lang") if data.get("lang") in ("ar", "en") else "ar"
    mode = data.get("access_mode") if data.get("access_mode") in access.MODES else "local"
    cert = key = ""
    if mode == "certificate":
        cert, key = str(data.get("tls_cert_file") or "").strip(), str(data.get("tls_key_file") or "").strip()
        problem = access.check_tls_files(cert, key)      # checked as the account Rasid runs under
        if problem:
            return jsonify({"success": False, "message": problem}), 400
    with engine.begin() as conn:
        settings.set("default_lang", lang, conn=conn)
        settings.set("access_mode", mode, conn=conn)
        if mode == "certificate":
            settings.set("tls_cert_file", cert, conn=conn)
            settings.set("tls_key_file", key, conn=conn)
        for k in ("brand_name_ar", "brand_name_en"):
            v = str(data.get(k) or "").strip()
            if v:
                settings.set(k, v[:60], conn=conn)
        color = str(data.get("color_primary") or "")
        if len(color) == 7 and color.startswith("#"):
            settings.set("color_primary", color.upper(), conn=conn)
    settings.update_config(setup_done=True, access_mode=mode, tls_cert_file=cert, tls_key_file=key)
    try:
        settings.data_path("setup_token").unlink()
    except OSError:
        pass
    core.logger.info("RASID SETUP finished (access=%s)", mode)
    new_plan = access.plan()
    running = access.running_signature()
    restarting = bool(running) and running != access.signature(new_plan) and access.request_restart()
    resp = jsonify({"success": True, "restarting": restarting,
                    "next_url": access.url(new_plan) if restarting else "/"})
    resp.delete_cookie(_COOKIE, path="/setup")
    return resp, 200
