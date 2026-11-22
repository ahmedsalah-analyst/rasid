# P-Zone Cost Control

تطبيق ويب Flask + MySQL لإدارة تكاليف مشاريع المقاولات.
فرونت-إند HTML/CSS/JS عادي (بدون framework) — شِل رئيسي + iframes.

> **المرجع الكامل: `docs/DELIL.md`** — فيه كل التفاصيل (الجداول، الصلاحيات،
> الـ endpoints، الأمان، التشغيل). الملف ده ملخّص للبداية بس.
> تصميم الواجهة: `docs/DESIGN.md`. مخطط الداتابيز: `docs/pzone_schema_v2_fixed.dbml`.

## الأوامر

| المهمة | الأمر |
|--------|-------|
| تطوير محلي (auto-reload) | `python app.py` — بورت 5000 |
| إنتاج | `python serve.py` — waitress، بورت 5000 |
| إعادة تشغيل بعد تعديل | `restart.bat` — بيشغّل الاختبارات الأول، ولو فشلت بيسيب السيرفر القديم شغّال |
| الاختبارات | `python -m pytest tests -q` |
| حالة الـ migrations | `python migrate.py status` |
| تطبيق الـ migrations | `python migrate.py up` |
| triggers الأوديت | `python audit_setup.py install` (آمن يتكرّر) |

**أي تعديل في الباك-إند مش هيبان غير بعد إعادة تشغيل السيرفر.**

## بنية الكود

```
core.py         الأساس المشترك: _db, الثوابت, limiter, الصلاحيات, decorators, الأمان
                مبيستوردش أي blueprint (تفادي circular imports)
app.py          الـ application factory — بيجمّع الـ blueprints
serve.py        نقطة تشغيل الإنتاج (waitress)
pages.py        تقديم الصفحات والملفات الثابتة
auth.py         دخول/خروج/حالة        account.py      حساب المستخدم
reports.py      لوحة Cost (كاش + تحديث خلفي)
data_entry/     رفع إكسل + تعديل/حذف   admin_panel/    إدارة اليوزرات
crm.py          العملاء                subcontract.py  مقاولي الباطن
migrate.py      نظام migrations خفيف   audit_setup.py  triggers الأوديت
frontend/       admin/ cost/ crm/ customer/ data-entry/ home/ shared/ img/ vendor/ subcontract/
migrations/     ملفات .sql مرقّمة      tests/          pytest
```

الروابط العامة (`/shared` `/img` `/vendor` `/home`) ثابتة رغم إن الملفات
اتنقلت تحت `frontend/` — `pages.py` بيوجّهها.

## قواعد ثابتة

- **الاختبارات آمنة افتراضياً.** `tests/conftest.py` بيبني قاعدة مؤقتة
  (`project_costing_unittest`) وبيمسحها آخر الجلسة. متشغّلش الاختبارات
  على قاعدة الإنتاج، ومتظبّطش `PZ_DB_DATABASE` قبلها.
- **أي `ALTER` على أعمدة جدول** لازم يتبعه `python audit_setup.py install`
  عشان triggers الأوديت تشمل الأعمدة الجديدة.
- **تغيير الـ schema** بيتعمل في ملف `migrations/NNNN_وصف.sql` مرقّم، مش يدوي.
- **أسماء جداول الداتابيز عربية** — دي مقصودة، متترجمهاش.
- **التعليقات في الكود بالعربي** — امشي على نفس الأسلوب.
- الإنتاج خلف Tailscale Funnel، فكل الترافيك جاي من 127.0.0.1
  والـ IP الحقيقي بيتقري من `X-Forwarded-For` (`LoopbackProxyFix`).

## متغيرات البيئة

`PZ_DB_SERVER/DATABASE/PORT/USERNAME/PASSWORD` — الاتصال بالـ DB
`FLASK_SECRET_KEY` — توقيع الجلسات (يُفضّل env بدل ملف `.secret_key`)
`ADMIN_PANEL_PASSWORD` · `FLASK_HTTPS=1` (كوكي آمن، لازم مع HTTPS)
`IDLE_TIMEOUT_SECONDS` (افتراضي 1800) · `PORT` · `THREADS` (افتراضي 8) · `LOG_LEVEL`

اللوجات في `logs/app.log` — بتتدوّر عند 5MB × 10 ملفات.
