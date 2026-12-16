"""
app.py — الـ Application Factory: بيجمّع الـ blueprints والإضافات والأمان مع بعض.

البنية:
    settings.py     مجلد البيانات + إعدادات الاتصال + إعدادات البرنامج (rasid_settings)
    db_conn.py      الاتصال بالقاعدة (pool واحد) + محرك الرفع/التعديل/الحذف
    migrate.py      جداول راصد (rasid_*) — بتتطبّق تلقائياً عند التشغيل
    core.py         الأساس المشترك (ثوابت، limiter، صلاحيات، decorators، أمان)
    auth.py         تسجيل الدخول/الخروج + الحالة
    account.py      قائمة الحساب (نشاطي، الجلسات، الملف الشخصي)
    data_entry/     إدارة البيانات (رفع Excel، الصفوف، المراجعة، التراجع، القوائم المرجعية)
    admin_panel/    لوحة الأدمن
    pages.py        تقديم الصفحات والملفات الثابتة

التشغيل:
    python serve.py      (إنتاج — waitress)
    python app.py        (تطوير — خادم Flask مع auto-reload)
"""
import os
import secrets
import threading
import time

from flask import Flask, jsonify

import config          # noqa: F401 — لازم يفضل متسورد هنا (اختبارات بتعمل patch لـ app.config.verify_user)
import core
import migrate
import settings
from core import limiter, install_security, LoopbackProxyFix, _db, _excel_cache  # noqa: F401
from flask_compress import Compress
from auth import bp_auth
from account import bp_account
from data_entry import bp_data
from admin_panel import bp_admin
from pages import bp_pages
import setup_wizard


# ── مفتاح سري: من متغير البيئة، وإلا يتولّد عشوائي مرة واحدة ويتخزن في مجلد البيانات ──
def _get_or_create_secret_key() -> str:
    env_key = os.environ.get("FLASK_SECRET_KEY")
    if env_key:
        return env_key
    key_path = settings.data_path(".secret_key")
    if key_path.exists():
        stored = key_path.read_text(encoding="utf-8").strip()
        if stored:
            return stored
    new_key = secrets.token_hex(32)
    settings.write_private_file(key_path, new_key)
    core.restrict_file_perms(str(key_path))       # صلاحيات المستخدم الحالي فقط
    return new_key


def _apply_migrations():
    """يجهّز جداول راصد (rasid_*) لو القاعدة متاحة. أي فشل بيتسجّل ومايوقفش التشغيل."""
    engine = _db.get_engine() if _db else None
    if engine is None:
        core.logger.warning("Rasid is not connected to a database yet — skipping migrations")
        return
    try:
        applied = migrate.upgrade(engine, log=core.logger.info)
        if applied:
            core.logger.info("migrations applied: %s", ", ".join(applied))
    except Exception as e:
        core.logger.error("migrations failed: %s", e)


def create_app() -> Flask:
    app = Flask(__name__)

    # تصحيح الـ IP الحقيقي خلف Tailscale Funnel (لازم يتلفّ حوالين wsgi_app بدري)
    app.wsgi_app = LoopbackProxyFix(app.wsgi_app)

    app.secret_key = _get_or_create_secret_key()

    # ── إعدادات الـ session ──
    app.config["SESSION_PERMANENT"]       = False
    app.config["SESSION_COOKIE_HTTPONLY"] = True
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
    # الإنتاج HTTPS دايمًا → كوكي الجلسة + CSRF لازم Secure. الاختبارات بتظبط FLASK_HTTPS=0.
    app.config["SESSION_COOKIE_SECURE"]   = os.environ.get("FLASK_HTTPS", "1") == "1"
    # ── حد أقصى لحجم الملف المرفوع (50 MB) ──
    app.config["MAX_CONTENT_LENGTH"]      = 50 * 1024 * 1024

    # الإضافات والأمان
    limiter.init_app(app)
    Compress(app)           # ضغط gzip تلقائي لكل الردود
    install_security(app)   # CSRF + الهيدرز الأمنية
    setup_wizard.install_guard(app)   # لحد ما الإعداد يخلص: كل حاجة بتحوّل لمعالج الإعداد

    @app.errorhandler(413)
    def file_too_large(_):
        return jsonify({"success": False, "message": "الملف أكبر من 50 MB المسموح بها"}), 413

    # تسجيل الـ blueprints (pages آخر واحد عشان الـ catch-all بتاعه ميغطّيش غيره)
    app.register_blueprint(bp_auth)
    app.register_blueprint(bp_account)
    app.register_blueprint(bp_data)
    app.register_blueprint(bp_admin)
    app.register_blueprint(setup_wizard.bp_setup)
    app.register_blueprint(bp_pages)

    _apply_migrations()
    setup_wizard.announce()
    return app


# تنظيف تلقائي لسجل الأوديت: بيمسح السجلات الأقدم من AUDIT_RETENTION_DAYS يوم مرة
# كل يوم، عشان الجدول ميكبرش لا نهائي (0 = يفضّل كل حاجة من غير تنظيف).
_AUDIT_RETENTION_DAYS = int(os.environ.get("AUDIT_RETENTION_DAYS", "365"))


def _audit_prune_loop():
    time.sleep(300)  # نستنى شوية بعد الإقلاع قبل أول تنظيف
    while True:
        try:
            if core._DB_READY and _AUDIT_RETENTION_DAYS > 0:
                engine = core._db.get_engine()
                if engine is not None:
                    with engine.begin() as conn:
                        r = conn.exec_driver_sql(
                            f"DELETE FROM {_db.AUDIT_TABLE} WHERE changed_at < (NOW() - INTERVAL %s DAY)",
                            (_AUDIT_RETENTION_DAYS,),
                        )
                        if r.rowcount:
                            core.logger.info("audit prune: حذف %s سجل أقدم من %s يوم",
                                             r.rowcount, _AUDIT_RETENTION_DAYS)
        except Exception as e:
            core.logger.warning("audit prune failed: %s", e)
        time.sleep(24 * 60 * 60)  # مرة كل يوم


def start_background_jobs():
    """المهام الخلفية (تنظيف الرفعات القديمة + تنظيف الأوديت + النسخة الاحتياطية اليومية) — في وضع السيرفر بس."""
    core.start_cleanup_job()
    threading.Thread(target=_audit_prune_loop, daemon=True).start()
    import backup
    threading.Thread(target=backup.auto_backup_loop, args=(_db.get_engine,), daemon=True).start()


app = create_app()


if __name__ == "__main__":
    # خادم التطوير (auto-reload). للإنتاج استخدم: python serve.py
    # debug=False متعمّد: الـ debugger التفاعلي بيسمح بتنفيذ كود عن بُعد.
    if os.environ.get("WERKZEUG_RUN_MAIN") == "true":
        start_background_jobs()
    app.run(host="127.0.0.1", port=5000, debug=False, use_reloader=True, threaded=True)
