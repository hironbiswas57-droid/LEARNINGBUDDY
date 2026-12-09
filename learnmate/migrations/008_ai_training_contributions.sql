ALTER TABLE learning_materials ADD COLUMN is_active INTEGER NOT NULL DEFAULT 1;
CREATE INDEX learning_materials_active_idx ON learning_materials(is_active,subject,topic,title);

CREATE TABLE ai_training_contributions (
  id TEXT PRIMARY KEY,
  user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  document_id TEXT NOT NULL REFERENCES learning_documents(id) ON DELETE CASCADE,
  consent_version TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'pending_review' CHECK (status IN ('pending_review','approved_for_retrieval','rejected','revoked')),
  shared_material_id TEXT REFERENCES learning_materials(id) ON DELETE SET NULL,
  reviewer_id TEXT REFERENCES users(id),
  review_note TEXT NOT NULL DEFAULT '',
  consented_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  reviewed_at TEXT,
  revoked_at TEXT,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE(user_id,document_id)
);
CREATE INDEX ai_training_contributions_status_idx ON ai_training_contributions(status,created_at);
CREATE INDEX ai_training_contributions_user_idx ON ai_training_contributions(user_id,created_at);

CREATE TABLE ai_training_examples (
  id TEXT PRIMARY KEY,
  contribution_id TEXT NOT NULL REFERENCES ai_training_contributions(id) ON DELETE CASCADE,
  response_id TEXT NOT NULL REFERENCES document_responses(id) ON DELETE CASCADE,
  prompt TEXT NOT NULL,
  completion TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'pending_review' CHECK (status IN ('pending_review','approved','rejected','revoked')),
  reviewer_id TEXT REFERENCES users(id),
  review_note TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  reviewed_at TEXT,
  UNIQUE(response_id)
);
CREATE INDEX ai_training_examples_status_idx ON ai_training_examples(status,created_at);

ALTER TABLE ai_retrieval_queries ADD COLUMN subject_plan TEXT NOT NULL DEFAULT '{}';
CREATE TABLE ai_tutor_plan_feedback (
  message_id TEXT NOT NULL REFERENCES ai_messages(id) ON DELETE CASCADE,
  user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  helpful INTEGER NOT NULL CHECK (helpful IN (0,1)),
  note TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY(message_id,user_id)
);
CREATE INDEX ai_tutor_plan_feedback_created_idx ON ai_tutor_plan_feedback(created_at);
