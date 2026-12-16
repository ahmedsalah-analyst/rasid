-- System tables as they exist after migrations 0001-0013 on the P-Zone database.
-- Used only by the temporary test server. R1 replaces this with Rasid's own rasid_* migration.

CREATE TABLE app_users (
  user_id         INT AUTO_INCREMENT PRIMARY KEY,
  Username        VARCHAR(100) NOT NULL UNIQUE,
  Name            VARCHAR(100) NULL,
  Password_Hash   VARCHAR(100) NOT NULL,
  permissions     VARCHAR(20)  NULL,
  allowed_tables  TEXT         NULL,
  failed_attempts INT          NOT NULL DEFAULT 0,
  locked_until    DATETIME     NULL,
  last_login      DATETIME     NULL,
  last_login_ip   VARCHAR(45)  NULL,
  email           VARCHAR(150) NULL,
  phone           VARCHAR(30)  NULL,
  session_version INT          NOT NULL DEFAULT 0,
  idle_exempt     TINYINT(1)   NOT NULL DEFAULT 0
) CHARACTER SET utf8mb4;

CREATE TABLE audit_log (
  id            BIGINT       NOT NULL AUTO_INCREMENT PRIMARY KEY,
  table_name    VARCHAR(200) NOT NULL,
  operation     VARCHAR(10)  NOT NULL,
  pk_value      VARCHAR(255) NULL,
  changes       JSON         NULL,
  changed_by    VARCHAR(190) NULL,
  changed_at    DATETIME     NOT NULL,
  source        VARCHAR(20)  NOT NULL DEFAULT 'trigger',
  batch_id      CHAR(36)     NULL,
  rows_affected INT          NULL,
  status        VARCHAR(20)  NULL,
  error_msg     TEXT         NULL,
  user_id       INT          NULL,
  ip_address    VARCHAR(45)  NULL,
  KEY idx_audit_table (table_name),
  KEY idx_audit_changed_at (changed_at),
  KEY idx_audit_changed_by (changed_by),
  KEY idx_audit_source (source),
  KEY idx_audit_batch (batch_id)
) CHARACTER SET utf8mb4;

CREATE TABLE user_sessions (
  id         BIGINT AUTO_INCREMENT PRIMARY KEY,
  user_id    INT NOT NULL,
  sid        CHAR(36) NOT NULL,
  ip         VARCHAR(45) NULL,
  user_agent VARCHAR(400) NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  last_seen  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  revoked    TINYINT NOT NULL DEFAULT 0,
  UNIQUE KEY uq_sid (sid),
  KEY idx_user (user_id),
  KEY idx_user_active (user_id, revoked)
) CHARACTER SET utf8mb4;

CREATE TABLE schema_migrations (
  version    VARCHAR(255) PRIMARY KEY,
  applied_at DATETIME NOT NULL
) CHARACTER SET utf8mb4;
