# راصد (Rasid)

برنامج عام لإدارة بيانات الشركة (MySQL 8 / MariaDB 10.6+) وروابط تقاريرها.
Flask + waitress، وفرونت-إند HTML/CSS/JS عادي (شِل رئيسي + iframes)، وPWA.
كل تثبيت = شركة واحدة. الترخيص GPLv3.

> `docs/DELIL.md` و`docs/DESIGN.md` لسه بيوصفوا النسخة القديمة (P-Zone) — هيتكتبوا من جديد في R6.
> المرجع الحالي هو الكود + الملف ده + `tests/README.md`.

## الأوامر

| المهمة | الأمر |
|--------|-------|
| تطوير محلي (auto-reload) | `python app.py` — 127.0.0.1:5000 |
| إنتاج | `python serve.py` — waitress |
| الاختبارات | `pytest` (بتشغّل MySQL/MariaDB مؤقت على الجهاز — شوف `tests/README.md`) |
| جداول راصد | `python migrate.py status` / `up` (بتتطبّق تلقائياً عند التشغيل) |
| أول أدمن | `python migrate.py create-admin <name>` |
| triggers الأوديت | `python audit_setup.py install` |

## بنية الكود

```
settings.py     مجلد البيانات (RASID_DATA_DIR أو ./instance) + إعدادات الاتصال + إعدادات البرنامج (rasid_settings)
db_conn.py      الاتصال بالقاعدة (pool واحد) + محرك الرفع/التعديل/الحذف من Excel
migrate.py      خطوات جداول راصد: migrations/NNNN_*.py فيها up(conn)
lookups.py      أعمدة الـlookup والقوائم المرجعية — من الـ Foreign Keys + تعديلات الأدمن
config.py       التحقق من الدخول وقفل الحساب
core.py         الأساس المشترك: الثوابت، limiter، الصلاحيات، decorators، الأمان، الهوية
app.py          الـ application factory     serve.py   تشغيل الإنتاج
auth.py         دخول/خروج/حالة               account.py الحساب + ملخّص الأدمن
data_entry/     إدارة البيانات               admin_panel/ لوحة الأدمن
pages.py        الصفحات والملفات الثابتة + manifest + brand.js
frontend/       home/ data-entry/ admin/ shared/ img/ vendor/
tools/          make_icon.py (أيقونة راصد الافتراضية)
```

## قواعد ثابتة

- **ممنوع أي اتصال بسيرفر شركة أو قاعدة إنتاج أثناء التطوير أو الاختبار.** الاختبارات
  عندها حارس شبكة بيرفض أي اتصال بره الجهاز.
- **جداول راصد نفسه بتبدأ بـ `rasid_`**، وأي تغيير فيها بيتعمل كخطوة جديدة في `migrations/`
  تكون آمنة لو اتشغّلت مرتين (MySQL بيعمل commit لأي DDL فوراً).
- **جداول الشركة مش بتاعتنا:** راصد ما يغيّرش بنيتها إلا بطلب صريح من الأدمن (مثلاً تفعيل
  الحذف القابل للاسترجاع)، وبعد نسخة احتياطية وتأكيد.
- **مفيش أسماء جداول أو بيانات لشركة معيّنة في الكود.** `tests/test_rasid_core.py` بيتأكد من ده.
- **التعليقات في الكود بالعربي** — امشي على نفس الأسلوب.

## متغيرات البيئة

`RASID_DATA_DIR` — مجلد البيانات (config.json، .secret_key، logs، cache)
`RASID_DB_HOST/PORT/NAME/USER/PASSWORD` — الاتصال بالقاعدة (بتغلب config.json)
`FLASK_SECRET_KEY` · `ADMIN_PANEL_PASSWORD` · `FLASK_HTTPS=1` (كوكي آمن، لازم مع HTTPS)
`IDLE_TIMEOUT_SECONDS` (افتراضي 1800) · `HOST` · `PORT` · `THREADS` (افتراضي 8) · `LOG_LEVEL`

اللوجات في `<مجلد البيانات>/logs/app.log` — بتتدوّر عند 5MB × 10 ملفات.
