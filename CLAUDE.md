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
setup_wizard.py معالج الإعداد (/setup/) — محلي بس + رمز الإعداد، وبيقفل كل حاجة لحد ما يخلص
report_links.py روابط التقارير ومين يشوف كل واحد (/report/<id> بيعرض التقرير في إطار)
backup.py       نسخ احتياطي/استرجاع (جداول راصد، أو القاعدة كلها للقاعدة المدمجة) + نسخة يومية
updates.py      «فيه إصدار جديد؟» من GitHub Releases   version.py  رقم الإصدار
config.py       التحقق من الدخول وقفل الحساب
core.py         الأساس المشترك: الثوابت، limiter، الصلاحيات، decorators، الأمان، الهوية
app.py          الـ application factory     serve.py   تشغيل الإنتاج
auth.py         دخول/خروج/حالة               account.py الحساب + ملخّص الأدمن
data_entry/     إدارة البيانات (/data/)      admin_panel/ لوحة الأدمن (/admin/): مستخدمين، تقارير،
                                             هوية، حماية البيانات، نسخ احتياطي، سجل
pages.py        الصفحات والملفات الثابتة + manifest + brand.js
frontend/       home/ data-entry/ admin/ report/ setup/ shared/ img/ vendor/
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
`FLASK_SECRET_KEY` · `FLASK_HTTPS=1` (كوكي آمن، لازم مع HTTPS)
`RASID_TRUST_PROXY=1` — بس لو فيه proxy موثوق قدّام راصد بيضيف X-Forwarded-For بنفسه
`SESSION_MAX_HOURS` (افتراضي 12) · `IDLE_TIMEOUT_SECONDS` (افتراضي 1800) · `REAUTH_WINDOW_SECONDS` (افتراضي 900)
`LOGIN_LOCKOUT_THRESHOLD` (5) · `LOGIN_LOCKOUT_MINUTES` (15) · `HOST` · `PORT` · `THREADS` (8) · `LOG_LEVEL`

## الأمان باختصار

- لوحة الأدمن على `/admin/`: حساب بدور admin + إعادة كتابة كلمة مروره (صالحة ربع ساعة من آخر استخدام).
- كل طلب API بيتراجع على `rasid_sessions` و`session_version`؛ لو القاعدة مش بترد الطلب بيترفض.
- قفل المحاولات الغلط بيطبّق على الأجهزة الغريبة بس (كوكي `rasid_dev` بعد أي دخول ناجح).
- الأخطاء غير المتوقّعة: `core.server_error(e)` — رقم مرجع للمستخدم والتفاصيل في اللوج.
- أي ملف Excel بيطلع من راصد: `core.write_excel` / `core.excel_bytes` (النص اللي بيبدأ بـ = بيفضل نص).

اللوجات في `<مجلد البيانات>/logs/app.log` — بتتدوّر عند 5MB × 10 ملفات.
