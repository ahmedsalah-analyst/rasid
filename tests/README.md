# تشغيل الاختبارات

```
pip install -r requirements-dev.txt
pytest
```

- كل تشغيل بيبدأ **سيرفر قاعدة بيانات مؤقت** على `127.0.0.1` بمنفذ عشوائي ومجلد بيانات جديد، ويمسحه في الآخر.
  مفيش أي ملف إعدادات أو خدمة MySQL متثبّتة بتتلمس.
- فيه **حارس شبكة** بيرفض أي اتصال أو بحث عن اسم سيرفر بره الجهاز، فمستحيل اختبار يوصل لسيرفر شركة حتى بالغلط.
- الافتراضي MySQL 8. اتجرّبت كمان على MariaDB 11.4.5 (نفس النتيجة). لـ MariaDB:
  `set RASID_TEST_DB=mariadb` و`set RASID_MARIADBD=<مسار mariadbd.exe>`
  (النسخة المستخدمة محفوظة في `.tools/mariadb-11.4.5-winx64/bin/mariadbd.exe` — مش جزء من المستودع).
- لو `mysqld.exe` مش في مكانه الافتراضي (`C:\Program Files\MySQL\MySQL Server 8.0\bin`)، حدّد مكانه بـ `RASID_MYSQLD`.
- اختبارات المتصفح: `set E2E=1` ثم `pytest tests/e2e`. بتستخدم Edge المثبّت على ويندوز (مش محتاجة تنزيل متصفح)؛
  لمتصفح تاني: `set RASID_E2E_BROWSER=chrome`. ولحفظ صور الشاشة: `set RASID_E2E_SHOTS=<مجلد>`.

ملفات الأساس:
- `tests/_dbserver.py`: تشغيل وإيقاف السيرفر المؤقت.
- `tests/fixtures/demo_schema.sql`: قاعدة شركة وهمية صغيرة (وحدات، تصنيفات، منتجات بـ Foreign Keys وحذف قابل للاسترجاع، تقويم).
  جداول راصد نفسها (`rasid_*`) مش هنا — التطبيق بيعملها بنفسه زي أي تثبيت جديد.
- `tests/conftest.py`: حارس الشبكة، و`login_as` / `ensure_user` (جلسات حقيقية متسجّلة في `rasid_sessions`).
