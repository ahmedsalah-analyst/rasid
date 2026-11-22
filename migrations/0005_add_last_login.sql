-- تتبّع آخر تسجيل دخول (الوقت + الـ IP) لكل مستخدم — يُعرض في قائمة الحساب كميزة أمان.
ALTER TABLE app_users
    ADD COLUMN last_login    DATETIME    NULL,
    ADD COLUMN last_login_ip VARCHAR(45) NULL;
