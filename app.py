"""
app.py — الـ Application Factory: بيجمّع الـ blueprints والإضافات والأمان مع بعض.

البنية:
    core.py         الأساس المشترك (db, ثوابت, limiter, صلاحيات, decorators, أمان)
    auth.py         تسجيل الدخول/الخروج + الحالة
    reports.py      بيانات لوحة Cost (كاش + تحديث خلفي)
    data_entry.py   واجهات Cost Entry (insert/update/delete/... عبر decorators)
    admin_panel.py  صفحة إدارة اليوزرات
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
import reports
from core import limiter, cache, install_security, LoopbackProxyFix, _db, _excel_cache  # noqa: F401
from flask_compress import Compress
from auth import bp_auth
from account import bp_account
from reports import bp_reports
from data_entry import bp_data
from admin_panel import bp_admin
from crm import bp_crm
from subcontract import bp_subcontract
from reconcile import bp_reconcile
from export_api import bp_export
from pages import bp_pages


# ── مفتاح سري: من متغير البيئة، وإلا يتولّد عشوائي مرة واحدة ويتخزن محلياً ──
def _get_or_create_secret_key() -> str:
    env_key = os.environ.get("FLASK_SECRET_KEY")
    if env_key:
        return env_key
    key_path = os.path.join(core.BASE_DIR, ".secret_key")
    if os.path.exists(key_path):
        core.restrict_file_perms(key_path)   # نتأكد إنه مقفول كل مرة
        with open(key_path, "r", encoding="utf-8") as f:
            stored = f.read().strip()
            if stored:
                return stored
    new_key = secrets.token_hex(32)
    with open(key_path, "w", encoding="utf-8") as f:
        f.write(new_key)
    core.restrict_file_perms(key_path)       # صلاحيات المستخدم الحالي فقط
    return new_key


def create_app() -> Flask:
    app = Flask(__name__)

    # تصحيح الـ IP الحقيقي خلف Tailscale Funnel (لازم يتلفّ حوالين wsgi_app بدري)
    app.wsgi_app = LoopbackProxyFix(app.wsgi_app)

    app.secret_key = _get_or_create_secret_key()

    # ── إعدادات الـ session ──
    app.config["SESSION_PERMANENT"]       = False
    app.config["SESSION_COOKIE_HTTPONLY"] = True
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
    # الإنتاج HTTPS دايمًا (Tailscale Funnel) → كوكي الجلسة + CSRF لازم Secure.
    # الاختبارات بتظبط FLASK_HTTPS=0 عشان تشتغل على http.
    app.config["SESSION_COOKIE_SECURE"]   = os.environ.get("FLASK_HTTPS", "1") == "1"
    # ── حد أقصى لحجم الملف المرفوع (50 MB) ──
    app.config["MAX_CONTENT_LENGTH"]      = 50 * 1024 * 1024

    # الإضافات والأمان
    limiter.init_app(app)
    cache.init_app(app)     # كاش التقارير (FileSystemCache)
    Compress(app)           # ضغط gzip تلقائي لكل الردود (بدل الضغط اليدوي)
    install_security(app)   # CSRF + الهيدرز الأمنية + فلتر الـ IP

    @app.errorhandler(413)
    def file_too_large(_):
        return jsonify({"success": False, "message": "الملف أكبر من 50 MB المسموح بها"}), 413

    # تسجيل الـ blueprints (pages آخر واحد عشان الـ catch-all بتاعه ميغطّيش غيره)
    app.register_blueprint(bp_auth)
    app.register_blueprint(bp_account)
    app.register_blueprint(bp_reports)
    app.register_blueprint(bp_data)
    app.register_blueprint(bp_admin)
    app.register_blueprint(bp_crm)
    app.register_blueprint(bp_subcontract)
    app.register_blueprint(bp_reconcile)
    app.register_blueprint(bp_export)
    app.register_blueprint(bp_pages)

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
                        exists = conn.exec_driver_sql(
                            "SELECT COUNT(*) FROM INFORMATION_SCHEMA.TABLES "
                            "WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='audit_log'"
                        ).scalar()
                        if exists:
                            r = conn.exec_driver_sql(
                                "DELETE FROM audit_log WHERE changed_at < (NOW() - INTERVAL %s DAY)",
                                (_AUDIT_RETENTION_DAYS,),
                            )
                            if r.rowcount:
                                core.logger.info("audit prune: حذف %s سجل أقدم من %s يوم",
                                                 r.rowcount, _AUDIT_RETENTION_DAYS)
        except Exception as e:
            core.logger.warning("audit prune failed: %s", e)
        time.sleep(24 * 60 * 60)  # مرة كل يوم


def start_background_jobs():
    """المهام الخلفية (تنظيف الرفعات القديمة + كاش التقارير + تنظيف الأوديت) —
    بتشتغل في وضع السيرفر بس (مش وقت الاختبارات)."""
    core.start_cleanup_job()
    reports.start_reports_jobs(app)
    threading.Thread(target=_audit_prune_loop, daemon=True).start()


app = create_app()


if __name__ == "__main__":
    # خادم التطوير (auto-reload). للإنتاج استخدم: python serve.py
    # debug=False متعمّد: الـ debugger التفاعلي بيسمح بتنفيذ كود عن بُعد.
    # مع use_reloader الاسكربت بيتنفّذ مرتين (parent + child) — نشغّل المهام الخلفية
    # في العملية الفعلية بس (WERKZEUG_RUN_MAIN) عشان الخيوط ماتتكررش.
    if os.environ.get("WERKZEUG_RUN_MAIN") == "true":
        start_background_jobs()
    app.run(host="0.0.0.0", port=5000, debug=False, use_reloader=True, threaded=True)
