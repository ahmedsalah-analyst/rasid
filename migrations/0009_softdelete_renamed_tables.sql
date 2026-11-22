-- soft-delete على الجداول بعد إعادة تسميتها:
--   data     -> شجرة الحسابات   (إضافة is_deleted)
--   التحليل  -> تحليل التكاليف   (تثبيت is_deleted كـ NOT NULL)
ALTER TABLE `شجرة الحسابات` ADD COLUMN is_deleted TINYINT(1) NOT NULL DEFAULT 0;

UPDATE `تحليل التكاليف` SET is_deleted = 0 WHERE is_deleted IS NULL;

ALTER TABLE `تحليل التكاليف` MODIFY COLUMN is_deleted TINYINT(1) NOT NULL DEFAULT 0
