-- 0002: جدول الأوديت المركزي — بيستقبل كل تعديل (Insert/Update/Delete) من كل الجداول
-- عن طريق triggers على مستوى الداتابيز (شوف audit_setup.py لتوليد وتركيب الـ triggers).
--   changes: JSON بصيغة {"اسم_العمود": {"old": ..., "new": ...}, ...}
--            INSERT -> old=null لكل عمود | DELETE -> new=null | UPDATE -> الأعمدة اللي اتغيّرت بس
--   changed_by: اسم مستخدم التطبيق (@app_user) أو 'direct:<db_user>' لو التعديل اتعمل مباشرة على القاعدة
CREATE TABLE IF NOT EXISTS audit_log (
    id          BIGINT       NOT NULL AUTO_INCREMENT PRIMARY KEY,
    table_name  VARCHAR(200) NOT NULL,
    operation   VARCHAR(10)  NOT NULL,
    pk_value    VARCHAR(255) NULL,
    changes     JSON         NULL,
    changed_by  VARCHAR(190) NULL,
    changed_at  DATETIME     NOT NULL,
    KEY idx_audit_table      (table_name),
    KEY idx_audit_changed_at (changed_at),
    KEY idx_audit_changed_by (changed_by)
) CHARACTER SET utf8mb4;
