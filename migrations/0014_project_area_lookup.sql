-- المرحلة 1 من تطبيع «المنطقة»: إنشاء جدول مرجعي «المناطق» + عمود كود في المشاريع.
-- بنسيب عمود Project_Area النصّي زي ما هو (مرحلة 2 لاحقاً تمسحه). الربط دلوقتي
-- بالكود (id_Project_Area) مع إبقاء النص متزامن عبر cascade القوائم المرجعية.

-- 1) جدول القائمة المرجعية «المناطق» (كود + اسم فريد)
CREATE TABLE `المناطق` (
  `id` INT NOT NULL AUTO_INCREMENT,
  `المنطقة` VARCHAR(150) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_mntqa` (`المنطقة`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 2) عمود الكود في المشاريع (جنب النص، يسمح NULL للصفوف الفاضية/المتوسّخة)
ALTER TABLE `المشاريع` ADD COLUMN `id_Project_Area` INT NULL AFTER `Project_Area`;

-- 3) زرع القائمة بالقيم الحالية المميّزة زي ما هي (التنضيف لاحقاً)
INSERT INTO `المناطق` (`المنطقة`)
SELECT DISTINCT `Project_Area` FROM `المشاريع`
WHERE `Project_Area` IS NOT NULL AND `Project_Area` <> '';

-- 4) backfill: ملء الكود لكل مشروع بمطابقة نصّه بالقائمة
UPDATE `المشاريع` p
JOIN `المناطق` m ON m.`المنطقة` = p.`Project_Area`
SET p.`id_Project_Area` = m.`id`;

-- 5) مسح VIEW «المشاريع_عرض» — محدش بيستخدمها (أكّده المستخدم)
DROP VIEW IF EXISTS `المشاريع_عرض`;
