-- إضافة حقول الملف الشخصي (اختيارية) للمستخدمين
ALTER TABLE app_users
  ADD COLUMN email VARCHAR(150) NULL,
  ADD COLUMN phone VARCHAR(30) NULL
