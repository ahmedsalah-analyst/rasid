-- جدول ملاحظات القيود: ملاحظة نصّية لكل (رقم القيد + كود المشروع) في شاشة مطابقة القيود.
-- بيتعرض ويتعدّل من الشاشة؛ الـview pvt_بالقيد نفسه مبيتغيّرش (view مش جدول).
-- المفتاح الفريد (قيد+مشروع) بيخلّي كل صف مطابقة له ملاحظة واحدة (upsert).

CREATE TABLE `ملاحظات_القيود` (
  `id` INT NOT NULL AUTO_INCREMENT,
  `رقم القيد` INT NOT NULL,
  `كود المشروع` INT NOT NULL,
  `ملاحظة` TEXT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci,
  `created_by` INT NULL,
  `created_at` DATETIME NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_by` INT NULL,
  `updated_at` DATETIME NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_qayd_mashroo` (`رقم القيد`, `كود المشروع`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
