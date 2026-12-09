CREATE TABLE training_temp (
  id TEXT PRIMARY KEY,
  title TEXT NOT NULL,
  subject TEXT NOT NULL DEFAULT 'Science',
  excerpt TEXT NOT NULL,
  source_url TEXT NOT NULL,
  keywords TEXT NOT NULL DEFAULT '',
  accessed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  expires_at INTEGER NOT NULL
);
CREATE INDEX idx_training_temp_expiry ON training_temp(expires_at);
