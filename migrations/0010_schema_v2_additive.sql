-- تطبيق مخطط v2 — الجزء الإضافي الآمن فقط (جداول + أعمدة جديدة).
-- مش بيشيل أي أعمدة قديمة (النص/الحالات) عشان ما يكسرش views/تقارير/uploader.
-- التطبيع (backfill نص->id + حذف النص) خطوة منفصلة لاحقًا.

-- ── جداول lookup ──
CREATE TABLE IF NOT EXISTS `Pzone_Role` (
  `id` INT AUTO_INCREMENT PRIMARY KEY,
  `Pzone_Role` VARCHAR(100)
);

CREATE TABLE IF NOT EXISTS `حاله المشروع` (
  `id` INT AUTO_INCREMENT PRIMARY KEY,
  `حاله المشروع` VARCHAR(100)
);

CREATE TABLE IF NOT EXISTS `نوع اليومية` (
  `id` INT AUTO_INCREMENT PRIMARY KEY,
  `نوع اليومية` VARCHAR(50)
);

CREATE TABLE IF NOT EXISTS `حالة الاعتماد` (
  `id` INT AUTO_INCREMENT PRIMARY KEY,
  `حاله الاعتماد` VARCHAR(50)
);

CREATE TABLE IF NOT EXISTS `المقاولين` (
  `كود المقاول` INT AUTO_INCREMENT PRIMARY KEY,
  `اسم المقاول` VARCHAR(150),
  `تخصص المقاولين` VARCHAR(80)
);

CREATE TABLE IF NOT EXISTS `الوحدة` (
  `id` INT AUTO_INCREMENT PRIMARY KEY,
  `الوحدة` VARCHAR(20)
);

CREATE TABLE IF NOT EXISTS `النشاط` (
  `id` INT AUTO_INCREMENT PRIMARY KEY,
  `النشاط` VARCHAR(20)
);

-- ── client_invoice (مستخلصات العملاء) ──
CREATE TABLE IF NOT EXISTS `client_invoice` (
  `id` INT AUTO_INCREMENT PRIMARY KEY,
  `project_code` INT NOT NULL,
  `Submitted_Date` DATE,
  `abstract_no` INT NOT NULL,
  `سابق تحت الاعتماد` DECIMAL(15,2) DEFAULT 0.00,
  `حالي تحت الاعتماد` DECIMAL(15,2) DEFAULT 0.00,
  `إجمالي تحت الاعتماد` DECIMAL(15,2) DEFAULT 0.00,
  `صافي الاستقطاعات تحت الاعتماد` DECIMAL(15,2) DEFAULT 0.00,
  `سابق بعد الاستقطاعات تحت الاعتماد` DECIMAL(15,2) DEFAULT 0.00,
  `حالي بعد الاستقطاعات تحت الاعتماد` DECIMAL(15,2) DEFAULT 0.00,
  `إجمالي بعد الاستقطاعات تحت الاعتماد` DECIMAL(15,2) DEFAULT 0.00,
  `سابق معتمد` DECIMAL(15,2) DEFAULT 0.00,
  `حالي معتمد` DECIMAL(15,2) DEFAULT 0.00,
  `إجمالي معتمد` DECIMAL(15,2) DEFAULT 0.00,
  `صافي الاستقطاعات معتمد` DECIMAL(15,2) DEFAULT 0.00,
  `سابق بعد الاستقطاعات معتمد` DECIMAL(15,2) DEFAULT 0.00,
  `حالي بعد الاستقطاعات معتمد` DECIMAL(15,2) DEFAULT 0.00,
  `إجمالي بعد الاستقطاعات معتمد` DECIMAL(15,2) DEFAULT 0.00,
  `كود حاله المستخلص` INT,
  `تاريخ الاعتماد` DATE,
  `النسبه من العقد حتي آخر مستخلص` DECIMAL(5,2),
  `تحصيلات الشهر` DECIMAL(15,2) DEFAULT 0.00,
  `note` TEXT,
  `is_deleted` TINYINT(1) NOT NULL DEFAULT 0,
  UNIQUE KEY `uq_client_invoice` (`project_code`, `abstract_no`)
);

-- ── جدول مقاولات الباطن (أضفت is_deleted للاتساق مع soft-delete) ──
CREATE TABLE IF NOT EXISTS `جدول مقاولات الباطن` (
  `id` INT AUTO_INCREMENT PRIMARY KEY,
  `تاريخ` DATE,
  `رقم المستخلص` INT,
  `كود المقاول` INT,
  `كود النشاط` INT,
  `كود المشروع` INT,
  `اسم العنصر` VARCHAR(150),
  `نطاق الأعمال` VARCHAR(150),
  `كود الوحدة` INT,
  `السعر` DECIMAL(18,4),
  `الكمية` DECIMAL(18,4),
  `الكمية الصافية` DECIMAL(18,4),
  `نسبة الانجاز` DECIMAL(5,2),
  `حجم الاعمال الحالي` DECIMAL(18,4),
  `الصافي بعد الضريبة 1%` DECIMAL(18,4),
  `الاجمالي شامل ضريبة القيمة المضافة` DECIMAL(18,4),
  `ملاحظات الضرائب` VARCHAR(150),
  `ملاحظات` TEXT,
  `قيمة العقد` DECIMAL(18,4),
  `is_deleted` TINYINT(1) NOT NULL DEFAULT 0
);

-- ── أعمدة الأكواد الجديدة على المشاريع (nullable — إضافية، النص القديم باقٍ) ──
ALTER TABLE `المشاريع`
  ADD COLUMN `id_project_Status` INT NULL,
  ADD COLUMN `id_Contract_Status` INT NULL,
  ADD COLUMN `id_Pzone_Role` INT NULL
