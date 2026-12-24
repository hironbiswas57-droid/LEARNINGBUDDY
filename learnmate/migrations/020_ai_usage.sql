-- How many questions each person asked the AI today. Cleaned up after a month.
CREATE TABLE ai_usage_people (
  user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  day TEXT NOT NULL,
  questions INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY(user_id, day)
);
-- Totals only. Nothing here identifies a person or repeats what they wrote.
CREATE TABLE ai_usage_daily (
  day TEXT NOT NULL,
  model TEXT NOT NULL,
  purpose TEXT NOT NULL,
  calls INTEGER NOT NULL DEFAULT 0,
  failures INTEGER NOT NULL DEFAULT 0,
  input_tokens INTEGER NOT NULL DEFAULT 0,
  output_tokens INTEGER NOT NULL DEFAULT 0,
  total_ms INTEGER NOT NULL DEFAULT 0,
  slowest_ms INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY(day, model, purpose)
);
ALTER TABLE questions ADD COLUMN source_quote TEXT NOT NULL DEFAULT '';
