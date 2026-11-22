-- 0003: قفل الحساب بعد محاولات دخول فاشلة متتالية (حماية ضد التخمين/brute-force)
--   failed_attempts: عدد المحاولات الفاشلة المتتالية (بيتصفّر مع أول دخول ناجح)
--   locked_until: لو مليان بتاريخ في المستقبل، الحساب متوقّف لحد الوقت ده
-- العمودين دول مستبعدين من الأوديت (شوف EXCLUDE_COLUMNS في audit_setup.py) عشان
-- محاولات الدخول ماتعملش ضوضاء في سجل التعديلات.
ALTER TABLE app_users ADD COLUMN failed_attempts INT NOT NULL DEFAULT 0;
ALTER TABLE app_users ADD COLUMN locked_until DATETIME NULL;
