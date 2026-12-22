CREATE TABLE stem_guide_imports (
  source TEXT PRIMARY KEY,
  digest TEXT NOT NULL,
  records INTEGER NOT NULL,
  imported_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE stem_guide_profiles (
  subject TEXT NOT NULL,
  intent TEXT NOT NULL,
  examples INTEGER NOT NULL,
  feature_counts TEXT NOT NULL,
  PRIMARY KEY(subject,intent)
);
CREATE TABLE ai_answer_quality_events (
  message_id TEXT NOT NULL REFERENCES ai_messages(id) ON DELETE CASCADE,
  origin TEXT NOT NULL CHECK(origin IN ('reviewer','learner')),
  reporter_id TEXT NOT NULL DEFAULT '',
  subject TEXT NOT NULL,
  intent TEXT NOT NULL,
  issue TEXT NOT NULL,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY(message_id,origin,reporter_id)
);
CREATE INDEX ai_quality_topic_idx ON ai_answer_quality_events(subject,intent,created_at);
