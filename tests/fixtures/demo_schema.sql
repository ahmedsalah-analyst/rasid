-- A small made-up company database for the tests: two reference lists, one table that
-- points at them with foreign keys (soft delete enabled), and a calendar table.
-- Rasid's own tables (rasid_*) are NOT here: the app creates them itself (migrate.py).

CREATE TABLE units (
  id   INT AUTO_INCREMENT PRIMARY KEY,
  name VARCHAR(50) NOT NULL UNIQUE
) CHARACTER SET utf8mb4;
INSERT INTO units (name) VALUES ('قطعة'), ('كجم');

CREATE TABLE categories (
  id   INT AUTO_INCREMENT PRIMARY KEY,
  name VARCHAR(80) NOT NULL
) CHARACTER SET utf8mb4;
INSERT INTO categories (name) VALUES ('أدوات'), ('خامات');

CREATE TABLE products (
  id          INT NOT NULL PRIMARY KEY,
  name        VARCHAR(100) NOT NULL,
  unit_id     INT NULL,
  category_id INT NULL,
  price       DECIMAL(12,2) NULL,
  added_on    DATE NULL,
  is_deleted  TINYINT(1) NOT NULL DEFAULT 0,
  CONSTRAINT fk_products_unit FOREIGN KEY (unit_id) REFERENCES units (id),
  CONSTRAINT fk_products_category FOREIGN KEY (category_id) REFERENCES categories (id)
) CHARACTER SET utf8mb4;
INSERT INTO products VALUES (1, 'مفك', 1, 1, 25.50, '2026-01-10', 0),
                            (2, 'أسمنت', 2, 2, 3.75, '2026-02-01', 0),
                            (3, 'منتج محذوف', 1, 1, 1.00, '2026-03-01', 1);

CREATE TABLE calendar (
  date_key INT NOT NULL PRIMARY KEY,
  d        DATE NOT NULL
) CHARACTER SET utf8mb4;
INSERT INTO calendar VALUES (20260101, '2026-01-01'), (20260102, '2026-01-02');
