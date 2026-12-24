-- Existing accounts may have been stored as adults without being asked, so everyone confirms once.
ALTER TABLE users ADD COLUMN age_confirmed INTEGER NOT NULL DEFAULT 0;
ALTER TABLE users ADD COLUMN social_suspended INTEGER NOT NULL DEFAULT 0;
ALTER TABLE sessions ADD COLUMN previous_refresh_hash TEXT;
ALTER TABLE sessions ADD COLUMN rotated_at INTEGER NOT NULL DEFAULT 0;

CREATE TABLE user_blocks (
  blocker_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  blocked_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY(blocker_id,blocked_id),
  CHECK(blocker_id<>blocked_id)
);
CREATE INDEX user_blocks_blocked_idx ON user_blocks(blocked_id);

-- A row here means the content is not shown. Restoring deletes the row.
CREATE TABLE content_moderation (
  target_type TEXT NOT NULL,
  target_id TEXT NOT NULL,
  status TEXT NOT NULL CHECK(status IN ('pending_review','hidden')),
  updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY(target_type,target_id)
);

ALTER TABLE moderation_reports ADD COLUMN category TEXT NOT NULL DEFAULT 'other';
ALTER TABLE moderation_reports ADD COLUMN owner_id TEXT REFERENCES users(id);
ALTER TABLE moderation_reports ADD COLUMN snapshot TEXT NOT NULL DEFAULT '';
ALTER TABLE moderation_reports ADD COLUMN resolved_by TEXT REFERENCES users(id);
ALTER TABLE moderation_reports ADD COLUMN resolved_at TEXT;
CREATE UNIQUE INDEX moderation_reports_once_idx ON moderation_reports(reporter_id,target_type,target_id);
CREATE INDEX moderation_reports_queue_idx ON moderation_reports(status,created_at);
ALTER TABLE audit_logs ADD COLUMN detail TEXT NOT NULL DEFAULT '';

-- Bring reports made under the old curiosity-room flow into the shared queue.
INSERT OR IGNORE INTO moderation_reports(id,reporter_id,target_type,target_id,reason,created_at,owner_id,snapshot)
  SELECT r.id,r.reporter_id,'curiosity_message',r.message_id,r.reason,r.created_at,m.user_id,substr(m.body,1,2000)
  FROM curiosity_message_reports r JOIN curiosity_room_messages m ON m.id=r.message_id;

-- rowid follows insertion order, which created_at (one-second resolution) cannot.
ALTER TABLE ai_messages ADD COLUMN seq INTEGER NOT NULL DEFAULT 0;
UPDATE ai_messages SET seq=(SELECT COUNT(*) FROM ai_messages p WHERE p.conversation_id=ai_messages.conversation_id AND p.rowid<=ai_messages.rowid);
CREATE UNIQUE INDEX ai_messages_sequence_idx ON ai_messages(conversation_id,seq);

ALTER TABLE study_sessions ADD COLUMN paused_at TEXT;
ALTER TABLE study_sessions ADD COLUMN paused_seconds INTEGER NOT NULL DEFAULT 0;

ALTER TABLE session_participants ADD COLUMN last_seen_at TEXT;
ALTER TABLE session_participants ADD COLUMN timed_out INTEGER NOT NULL DEFAULT 0;
ALTER TABLE live_sessions ADD COLUMN last_active_at TEXT;
CREATE TABLE session_transcript_consents (
  session_id TEXT NOT NULL REFERENCES live_sessions(id) ON DELETE CASCADE,
  user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  granted INTEGER NOT NULL CHECK(granted IN (0,1)),
  updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY(session_id,user_id)
);
