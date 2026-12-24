-- Deliveries to outside services wait here, so requests never do.
CREATE TABLE outbox (
  id TEXT PRIMARY KEY,
  kind TEXT NOT NULL,
  payload TEXT NOT NULL,
  attempts INTEGER NOT NULL DEFAULT 0,
  next_attempt_at INTEGER NOT NULL,
  failed_at INTEGER,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX outbox_due_idx ON outbox(failed_at, next_attempt_at);

CREATE TABLE password_resets (
  token_hash TEXT PRIMARY KEY,
  user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  expires_at INTEGER NOT NULL
);
CREATE INDEX password_resets_user_idx ON password_resets(user_id);

CREATE INDEX notifications_user_idx ON notifications(user_id, created_at);

-- Safety reports must outlive the account that made them, so the reporter can now be empty.
CREATE TABLE moderation_reports_new (
  id TEXT PRIMARY KEY,
  reporter_id TEXT REFERENCES users(id),
  target_type TEXT NOT NULL,
  target_id TEXT NOT NULL,
  reason TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'open',
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  category TEXT NOT NULL DEFAULT 'other',
  owner_id TEXT REFERENCES users(id),
  snapshot TEXT NOT NULL DEFAULT '',
  resolved_by TEXT REFERENCES users(id),
  resolved_at TEXT
);
INSERT INTO moderation_reports_new(id,reporter_id,target_type,target_id,reason,status,created_at,category,owner_id,snapshot,resolved_by,resolved_at)
  SELECT id,reporter_id,target_type,target_id,reason,status,created_at,category,owner_id,snapshot,resolved_by,resolved_at FROM moderation_reports ORDER BY rowid;
DROP TABLE moderation_reports;
ALTER TABLE moderation_reports_new RENAME TO moderation_reports;
CREATE UNIQUE INDEX moderation_reports_once_idx ON moderation_reports(reporter_id,target_type,target_id);
CREATE INDEX moderation_reports_queue_idx ON moderation_reports(status,created_at);
