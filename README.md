> ⚠️ الـ README ده قديم (بيوصف ملفات مش موجودة). هيتكتب من جديد لراصد في المرحلة R6 — المرجع الحالي `CLAUDE.md`.

# Generic App — نسخة جينيريك (أي schema)

نسخة مستقلة من نظام Rasid، **schema-agnostic**: بتشتغل على أي قاعدة MySQL بأي
جداول/أعمدة. الجزء المخصّص (تقارير التكاليف/العملاء/CRM) **اتشال**، والتقارير بقت
**خانات قابلة للإعداد** (Power BI embed أو HTML مخصّص أو فاضية).

## اللي فيها (جينيريك)
- تسجيل دخول + مستخدمين + صلاحيات + قفل حساب + خمول.
- **إدارة البيانات** (رفع إكسل، إضافة/تعديل/حذف/معاينة أي جدول) — بتقرأ الأعمدة من `information_schema`.
- **أوديت** كامل (triggers على أي جدول عبر `audit_setup.py`).
- **PWA** (تثبيت موبايل) + دعم تطبيق سطح المكتب.
- **خانات تقارير** config-driven.

## التشغيل
```bash
pip install -r requirements.txt
python migrate.py up          # ينشئ جداول النظام (app_users/audit_log/...) في الـDB
python audit_setup.py install # triggers الأوديت على كل الجداول
python serve.py               # إنتاج (waitress) — بورت 5000
```

## الإعداد

### 1) قاعدة البيانات — `db_config.json` (أو متغيرات البيئة `PZ_DB_*`)
```json
{ "server": "...", "database": "...", "port": 3306, "username": "...", "password": "..." }
```

### 2) الواجهة والتقارير — `app_config.json`
- **`workspace`**: أيقونات الصفحة الرئيسية (كل واحدة label/label_ar/icon/url).
- **`reports`**: كل خانة بـ`slug` ونوع `mode`:
  - `"html"`  → حط صفحتك في `frontend/report/<slug>/index.html`.
  - `"empty"` → خانة «قريباً».
  - `"powerbi"` → Power BI embed (شوف تحت).
- **`lookup_map`**: (اختياري) ربط أعمدة بجداول lookup لإدخال الصف اليدوي — نفس شكل النسخة الأصلية.

### 3) Power BI (embed آمن — كود جاهز، محتاج إعداد Azure)
> ⚠️ الكود مكتوب حسب توثيق Power BI REST API بس **متجرّبش** — محتاج service principal حقيقي.

في `app_config.json`:
```json
"powerbi": { "tenant_id": "...", "client_id": "...", "client_secret": "..." },
"reports": {
  "sales": { "mode":"powerbi", "title_ar":"المبيعات",
             "workspace_id":"<GUID>", "report_id":"<GUID>", "embed_url":"" }
}
```
خطوات Azure: سجّل تطبيق (service principal) → فعّله في Power BI (Tenant settings: Service principals can use Power BI APIs) → ضيفه للـWorkspace كـMember → انشر التقرير.
كمان: نزّل مكتبة `powerbi-client` محليًا في `frontend/vendor/powerbi/powerbi.min.js` (الـCSP بيمنع CDN).

الخانة بتولّد الـembed token من السيرفر (`powerbi.py`) فالأسرار مبتوصلش للمتصفح.

## ملاحظات
- باسورد لوحة الأدمن بيتولّد أول تشغيل ويتطبع في اللوج مرة واحدة (أو حطّه في `ADMIN_PANEL_PASSWORD`).
- HTTPS شرط للـPWA وللأمان (كوكيز الجلسة).
- النسخة دي **مستقلة تمامًا** — نسختها الخاصة من `db_conn.py` و`db_config.json`.
