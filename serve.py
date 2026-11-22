"""
نقطة تشغيل الإنتاج — تشغّل التطبيق على خادم waitress (WSGI حقيقي) بدل خادم
التطوير بتاع Flask (app.run) اللي مش مناسب للإنتاج.

التشغيل:
    python serve.py

الإعدادات (اختيارية) عن طريق متغيرات البيئة:
    PORT      المنفذ                    (افتراضي 5000)
    THREADS   عدد الخيوط المتزامنة      (افتراضي 8)

ملاحظة: خلف Tailscale Funnel كل الترافيك بييجي من 127.0.0.1، والتطبيق بيصلّح
الـ IP الحقيقي من هيدر X-Forwarded-For (شوف _LoopbackProxyFix في app.py).
"""
import logging
import os

from waitress import serve

from app import app, start_background_jobs

logger = logging.getLogger("serve")


def main():
    # 127.0.0.1 بس: الفَنل (Tailscale) بيتصل محليًا فيفضل HTTPS شغّال، والوصول
    # عبر LAN بـ http://<ip>:5000 (بلا TLS) بيتقفل تمامًا — أمان الكوكي.
    host = os.environ.get("HOST", "127.0.0.1")
    port = int(os.environ.get("PORT", "5000"))
    threads = int(os.environ.get("THREADS", "8"))

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
    )
    logger.info("Starting production server (waitress) on %s:%s with %s threads", host, port, threads)

    start_background_jobs()   # تنظيف الرفعات القديمة + تحديث كاش التقارير

    # ident: بيغيّر اسم السيرفر اللي بيظهر في هيدر Server (بدل waitress الافتراضي)
    serve(app, host=host, port=port, threads=threads, ident="PZone-CostControl")


if __name__ == "__main__":
    main()
