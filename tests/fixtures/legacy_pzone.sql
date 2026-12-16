-- Minimal stand-ins for the P-Zone business tables that the legacy tests read.
-- Synthetic data only. This file is deleted in R1 together with the P-Zone modules and tests.

CREATE TABLE `شجرة الحسابات` (
  `كود تفاصيل التكاليف` INT NOT NULL PRIMARY KEY,
  `تفاصيل التكاليف` VARCHAR(100) NOT NULL,
  `نوع التكلفة` VARCHAR(100) NULL,
  `التكلفة` VARCHAR(100) NULL,
  is_deleted TINYINT(1) NOT NULL DEFAULT 0
) CHARACTER SET utf8mb4;
INSERT INTO `شجرة الحسابات` VALUES (1, 'بند تجريبي 1', 'نوع 1', 'تكلفة 1', 0),
                                    (2, 'بند تجريبي 2', 'نوع 1', 'تكلفة 2', 0),
                                    (3, 'بند محذوف', 'نوع 2', 'تكلفة 3', 1);

CREATE TABLE `المناطق` (
  id INT AUTO_INCREMENT PRIMARY KEY,
  `المنطقة` VARCHAR(150) NOT NULL UNIQUE
) CHARACTER SET utf8mb4;
INSERT INTO `المناطق` (`المنطقة`) VALUES ('منطقة أ'), ('منطقة ب');

CREATE TABLE `المشاريع` (
  `كود المشروع` INT NOT NULL PRIMARY KEY,
  `اسم المشروع` VARCHAR(100) NOT NULL,
  Status VARCHAR(70) NULL,
  Contract_Value DECIMAL(19,4) NULL,
  Total_Contract DECIMAL(19,4) NULL,
  Owner_Main_Contract VARCHAR(150) NULL,
  Finish_Date_Actual DATE NULL,
  id_Project_Area INT NULL,
  is_deleted TINYINT(1) NOT NULL DEFAULT 0
) CHARACTER SET utf8mb4;
INSERT INTO `المشاريع` VALUES (101, 'مشروع تجريبي', 'Running', 1000, 1000, 'عميل أ', NULL, 1, 0),
                               (102, 'مشروع منتهي', 'Finished', 500, 500, 'عميل ب', '2026-01-31', 2, 0);

CREATE TABLE `التحليل النهائي` (
  `كود المشروع` INT NULL,
  `اجمالي التكلفة` DECIMAL(18,2) NULL,
  `كود تفاصيل التكاليف` INT NULL,
  `تاريخ القيد` DATE NULL
) CHARACTER SET utf8mb4;
INSERT INTO `التحليل النهائي` VALUES (101, 250.00, 1, '2026-03-01');

CREATE TABLE dimdate (
  DateKey INT NOT NULL PRIMARY KEY,
  `Date` DATE NOT NULL UNIQUE,
  `Year` INT NOT NULL,
  `Month` INT NOT NULL
) CHARACTER SET utf8mb4;
INSERT INTO dimdate VALUES (20260101, '2026-01-01', 2026, 1), (20260102, '2026-01-02', 2026, 1);

CREATE TABLE `العملة` (id INT AUTO_INCREMENT PRIMARY KEY, `العملة` VARCHAR(20)) CHARACTER SET utf8mb4;
INSERT INTO `العملة` (`العملة`) VALUES ('EGP'), ('USD');

CREATE TABLE client_invoice (
  id INT AUTO_INCREMENT PRIMARY KEY,
  project_code INT NOT NULL,
  abstract_no INT NOT NULL,
  `إجمالي تحت الاعتماد` DECIMAL(15,2) DEFAULT 0.00,
  is_deleted TINYINT(1) NOT NULL DEFAULT 0
) CHARACTER SET utf8mb4;
