> ⚠️ الدليل ده بيوصف نسخة P-Zone القديمة (الوسم `v0-pzone`). هيتكتب من جديد لراصد في المرحلة R6.

# دليل نظام P-Zone Cost Control

> المرجع الشامل + كتيّب التعليمات + الملخّص التقني للموقع.
> آخر تحديث: 2026-08-13.

---

## 1. نظرة عامة

تطبيق ويب (Flask + MySQL) لإدارة والتحكم في تكاليف مشاريع المقاولات لشركة P-Zone.
بيقدّم: لوحات تقارير (تكاليف/عملاء)، إدارة بيانات (رفع إكسل + تعديل/حذف)، CRM
(عرض عملاء ومقاولين باطن)، ولوحة أدمن لإدارة المستخدمين.

- **الباك-إند:** Flask (app-factory + Blueprints) + SQLAlchemy/PyMySQL.
- **الفرونت-إند:** HTML/CSS/JS عادي (بدون framework)، شِل رئيسي + iframes.
- **الإنتاج:** waitress (WSGI) عبر `serve.py` على بورت 5000، خلف Tailscale Funnel.
- **قاعدة البيانات:** MySQL، الجداول بأسماء عربية.

---

## 2. التشغيل والصيانة

| المهمة | الأمر |
|--------|-------|
| تشغيل إنتاج | `python serve.py` (waitress، بورت 5000) |
| إعادة تشغيل (بعد اختبارات) | `restart.bat` — بيشغّل الاختبارات الأول، وبعدين `serve.py` |
| تثبيت كخدمة ويندوز | `install_service.bat` (على سيرفر الشركة، NSSM) |
| تطوير محلي (auto-reload) | `python app.py` (بورت 5000) — **مش للإنتاج** |
| حالة الـ migrations | `python migrate.py status` |
| تطبيق migrations | `python migrate.py up` |
| تركيب/تحديث triggers الأوديت | `python audit_setup.py install` (آمن يتكرّر) |

> **مهم:** أي تعديل في الباك-إند لازم **إعادة تشغيل السيرفر** عشان يبان.
> وأي `ALTER` على أعمدة جدول → شغّل `audit_setup.py install` تاني عشان triggers الأوديت تشمل الأعمدة الجديدة.

### متغيرات البيئة المهمة
- `PZ_DB_SERVER/DATABASE/PORT/USERNAME/PASSWORD` — الاتصال بالـDB.
- `FLASK_SECRET_KEY` — مفتاح توقيع الجلسات (يُفضّل env بدل ملف `.secret_key`).
- `ADMIN_PANEL_PASSWORD` — باسورد لوحة الأدمن (يُعمل له hash في الذاكرة).
- `FLASK_HTTPS=1` — يفعّل كوكي الجلسة الآمن (لازم مع HTTPS).
- `IDLE_TIMEOUT_SECONDS` — مهلة الخمول (افتراضي 1800 = 30 دقيقة).

---

## 3. هيكل المجلدات (بعد التنظيم)

```
cost control web/
├── *.py                    ← كود الباك-إند (شوف الخريطة تحت)
├── index.html              ← الصفحة الرئيسية (الشِل)
├── frontend/               ← كل الواجهات (منظّمة)
│   ├── cost/               ← لوحة التكاليف        (URL: /dashboard/)
│   ├── customer/           ← تقرير العملاء        (URL: /customer/)
│   ├── crm/                ← CRM                  (URL: /crm/)
│   ├── data-entry/         ← إدارة البيانات       (URL: /cost-entry/)
│   ├── home/               ← أصول الصفحة الرئيسية (URL: /home/)
│   ├── admin/              ← لوحة الأدمن          (URL: /<slug>/)
│   ├── shared/             ← JS/CSS مشترك         (URL: /shared/)
│   ├── img/                ← صور + فيديو          (URL: /img/)
│   └── vendor/             ← خطوط/أيقونات/leaflet (URL: /vendor/)
├── migrations/             ← ملفات .sql مرقّمة لتغييرات الـschema
├── tests/                  ← اختبارات pytest + e2e
├── logs/                   ← لوجات (بتتدوّر تلقائيًا)
└── docs/                   ← المستندات (الدليل ده + مخطط الـschema)
```

> **قاعدة مهمة:** أسماء المجلدات في الديسك اتغيّرت، لكن **الروابط (URLs) ثابتة زي ما هي**
> (`/dashboard/`, `/shared/`, `/img/` …). التوجيه بيتعمل في `pages.py`، فلو نقلت مجلد
> تاني لازم تحدّث الثابت المقابل في `core.py` بس.

---

## 4. خريطة «أعدّل فين؟»

| عايز تعدّل | الملف |
|-----------|-------|
| دخول/خروج/جلسة | `auth.py` + `account.py` |
| صلاحيات / CSRF / decorators / ثوابت المسارات | `core.py` |
| لوحة الأدمن (يوزرات) | `admin_panel.py` + `frontend/admin/panel.{js,html}` |
| رفع/تعديل/حذف الإكسل والجداول | `data_entry.py` + `frontend/data-entry/code.js` |
| بيانات لوحة التكاليف | `reports.py` + `frontend/cost/` |
| تقرير العملاء | `reports.py::customer_invoices` + `frontend/customer/` |
| CRM | `crm.py` + `frontend/crm/` |
| الاتصال بالـDB / منطق رفع الإكسل | `../excel_sqlserver-uploader/db_conn.py` |
| الصفحة الرئيسية | `index.html` + `frontend/home/{index.js,main.css}` |

---

## 5. المكوّنات (Blueprints)

| Blueprint | الملف | المسؤولية |
|-----------|-------|-----------|
| `bp_auth` | `auth.py` | دخول/خروج، `/api/me`، heartbeat، تغيير الباسورد |
| `bp_account` | `account.py` | سجل نشاطي، الجلسات، إنفاذ الجلسة (خمول + إبطال) |
| `bp_reports` | `reports.py` | بيانات التقارير (كاش + gzip)، إحصائيات الرئيسية |
| `bp_data` | `data_entry.py` | رفع/فحص/إدخال/تعديل/حذف/تراجع + معاينة الجداول |
| `bp_admin` | `admin_panel.py` | إدارة المستخدمين (رابط سرّي + باسورد منفصل) |
| `bp_crm` | `crm.py` | بروفايلات العملاء والمقاولين (عرض فقط) |
| `bp_pages` | `pages.py` | تقديم الصفحات والأصول الثابتة |
| (الأساس) | `core.py` | db، ثوابت، limiter، صلاحيات، decorators، أمان |

---

## 6. الأمان (ملخّص)

- **الباسورد:** bcrypt. تعقيد مفروض على الجديد/المعدّل (8+ حرف: كبير+صغير+رقم+رمز).
- **قفل الحساب:** بعد 5 محاولات فاشلة → قفل 15 دقيقة (`config.verify_user`).
- **لوحة الأدمن:** باسورد منفصل (bcrypt hash في `.admin_panel_password_hash`)، خلف رابط سرّي، قفل per-IP + حاجز عام.
- **الجلسة:** إبطال فوري لو المستخدم اتحذف أو اتغيّرت صلاحياته (`session_version`)؛ خمول 30 دقيقة (إلا الأدمن و`idle_exempt`).
- **CSRF:** توكن في كوكي + هيدر `X-CSRF-Token`، بيتجدّد بعد الدخول.
- **حقن SQL:** كله parameterized أو whitelisted من `information_schema`.
- **ملفات سرّية:** `.secret_key` و`.admin_panel_password_hash` صلاحياتها مقفولة على المستخدم الحالي (icacls) ومتجاهلة في git.
- **الأوديت:** triggers على كل الجداول (INSERT/UPDATE/DELETE) → جدول `audit_log` مركزي؛ + تسجيل ذاتي على مستوى الصف للجداول من غير triggers عشان زر التراجع يشتغل.

> ثغرات مفتوحة عمدًا: IP whitelist مقفولة (بسبب الـIT)، والأمان بيعتمد على HTTPS (Tailscale Funnel). آمن كنظام داخلي على شبكة موثوقة، مش متصلّب لتعريض عام.

---

## 7. قاعدة البيانات

- مخطط الـschema الكامل: [pzone_schema_v2_fixed.dbml](pzone_schema_v2_fixed.dbml) (افتحه على dbdiagram.io).
- جداول النظام: `app_users`, `audit_log`, `schema_migrations`, `user_sessions`.
- الحذف **ناعم** (`is_deleted=1`) في الجداول اللي فيها العمود ده — مش حذف فعلي.
- **الـmigrations:** كل تغيير schema = ملف `migrations/NNNN_وصف.sql` + `python migrate.py up`.

---

## 8. ملاحظات للمطوّر (ولـ Claude لاحقًا)

- **الاختبار المحلي:** يوزر bcrypt مؤقت + `testserve.py` على بورت 5001 (بيقرأ `PZ_DB_*` من ريجستري HKCU) — من غير ما نلمس السيرفر الشغّال (5000). نظّف بعد الاختبار.
- **CSRF في الاختبار:** لازم تجيب كوكي `csrf_token` (GET الأول) وتبعته في هيدر `X-CSRF-Token` (الفرونت بيعملها تلقائي عبر wrapper لـ`fetch`).
- **تطبيق سطح المكتب** (`../excel_sqlserver-uploader/inter_face.py`): بقى **مشغّل pywebview** بيفتح واجهة الويب الفعلية في نافذة سطح مكتب (شكل مطابق للموقع 100%). الرابط في `desktop_config.json` (`server_url`). تخزين دائم للجلسة في `.webview_data/`. الكود القديم (customtkinter) اتأرشف في `_old_tkinter/`. المتطلبات: `pip install pywebview`. `db_conn.py` فضل مكانه (الويب بيعتمد عليه).
- **الكاش:** بيانات التقارير بتتحدّث كل 20 دقيقة + فورًا بعد أي كتابة ناجحة؛ لو الـDB وقع بيخدم آخر نسخة محفوظة.
