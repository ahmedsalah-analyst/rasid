-- 0004: دمج app_activity_log جوّه audit_log (سجل موحّد) + إضافات الرقابة
--   source: 'trigger' = تغيير فعلي على صف | 'app' = ملخّص عملية من التطبيق
--   batch_id: يربط ملخّص العملية (app) بصفوف تفاصيلها (trigger)
--   rows_affected/status/error_msg: خاصة بملخّص العملية (بما فيها العمليات الفاشلة)
--   user_id: ربط بـ app_users لو معروف | ip_address: IP العميل (رقابة أمنية)
-- الصفوف الحالية بتاخد source='trigger' تلقائياً (الـ DEFAULT).

ALTER TABLE audit_log
  ADD COLUMN source        VARCHAR(20) NOT NULL DEFAULT 'trigger',
  ADD COLUMN batch_id      CHAR(36)    NULL,
  ADD COLUMN rows_affected INT         NULL,
  ADD COLUMN status        VARCHAR(20) NULL,
  ADD COLUMN error_msg     TEXT        NULL,
  ADD COLUMN user_id       INT         NULL,
  ADD COLUMN ip_address    VARCHAR(45) NULL;

CREATE INDEX idx_audit_source ON audit_log (source);
CREATE INDEX idx_audit_batch  ON audit_log (batch_id);

-- نقل بيانات app_activity_log القديمة كصفوف source='app'
INSERT INTO audit_log (source, table_name, operation, rows_affected, status, error_msg, user_id, changed_by, changed_at)
SELECT 'app', table_name, UPPER(operation), rows_affected, status, error_msg, user_id, username, created_at
FROM app_activity_log;

DROP TABLE app_activity_log;
