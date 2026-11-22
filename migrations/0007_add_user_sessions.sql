-- تتبّع الجلسات النشطة + إبطال كل الجلسات (خروج من كل الأجهزة)
ALTER TABLE app_users ADD COLUMN session_version INT NOT NULL DEFAULT 0;

CREATE TABLE IF NOT EXISTS user_sessions (
  id BIGINT AUTO_INCREMENT PRIMARY KEY,
  user_id INT NOT NULL,
  sid CHAR(36) NOT NULL,
  ip VARCHAR(45) NULL,
  user_agent VARCHAR(400) NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  last_seen DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  revoked TINYINT NOT NULL DEFAULT 0,
  UNIQUE KEY uq_sid (sid),
  KEY idx_user (user_id),
  KEY idx_user_active (user_id, revoked)
)
