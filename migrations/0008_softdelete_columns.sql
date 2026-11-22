-- soft-delete: إضافة is_deleted لجدول المشاريع (الجدول الوحيد الثابت الناقص للعمود)
-- ملاحظة: data و التحليل بيتعاد بناؤهم بواسطة عملية ETL خارجية (pandas to_sql replace)
-- فبتمسح أي is_deleted يُضاف لهم — اتشالوا من هنا لحد ما نفهم/نظبط الـ ETL.
ALTER TABLE `المشاريع` ADD COLUMN is_deleted TINYINT(1) NOT NULL DEFAULT 0
