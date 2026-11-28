-- Product workflows that extend the learning workspace beyond courses.
CREATE TABLE curated_answers (
  id TEXT PRIMARY KEY,
  subject TEXT NOT NULL,
  topic TEXT NOT NULL,
  question TEXT NOT NULL,
  restatement TEXT NOT NULL,
  prerequisites TEXT NOT NULL DEFAULT '[]',
  assumptions TEXT NOT NULL DEFAULT '[]',
  steps TEXT NOT NULL DEFAULT '[]',
  final_takeaway TEXT NOT NULL,
  pitfalls TEXT NOT NULL DEFAULT '[]',
  sources TEXT NOT NULL DEFAULT '[]',
  tags TEXT NOT NULL DEFAULT '[]',
  verification_status TEXT NOT NULL DEFAULT 'unverified' CHECK (verification_status IN ('unverified','ai_reviewed','community_verified','expert_verified')),
  confidence REAL NOT NULL DEFAULT 0.5 CHECK (confidence >= 0 AND confidence <= 1),
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX curated_answers_rank_idx ON curated_answers(verification_status, confidence, subject, topic);
CREATE TABLE answer_feedback (
  answer_id TEXT NOT NULL REFERENCES curated_answers(id) ON DELETE CASCADE,
  user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  vote INTEGER NOT NULL CHECK (vote IN (-1,1)),
  note TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY(answer_id,user_id)
);
CREATE TABLE subject_guides (
  id TEXT PRIMARY KEY,
  subject TEXT NOT NULL,
  title TEXT NOT NULL,
  level TEXT NOT NULL DEFAULT 'All levels',
  guide TEXT NOT NULL DEFAULT '{}',
  sort_order INTEGER NOT NULL DEFAULT 0,
  is_active INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE practical_labs (
  id TEXT PRIMARY KEY,
  subject TEXT NOT NULL,
  title TEXT NOT NULL,
  question TEXT NOT NULL,
  materials TEXT NOT NULL DEFAULT '[]',
  steps TEXT NOT NULL DEFAULT '[]',
  safety_notes TEXT NOT NULL DEFAULT '[]',
  reflection_prompts TEXT NOT NULL DEFAULT '[]',
  is_active INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE lab_runs (
  id TEXT PRIMARY KEY,
  lab_id TEXT NOT NULL REFERENCES practical_labs(id) ON DELETE CASCADE,
  user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  prediction TEXT NOT NULL DEFAULT '',
  observations TEXT NOT NULL DEFAULT '',
  conclusion TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX lab_runs_user_idx ON lab_runs(user_id,created_at);
CREATE TABLE learning_documents (
  id TEXT PRIMARY KEY,
  user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  title TEXT NOT NULL,
  subject TEXT NOT NULL DEFAULT '',
  tags TEXT NOT NULL DEFAULT '[]',
  storage_key TEXT NOT NULL,
  byte_size INTEGER NOT NULL,
  page_count INTEGER NOT NULL DEFAULT 0,
  extracted_text TEXT NOT NULL DEFAULT '',
  extraction_status TEXT NOT NULL DEFAULT 'queued' CHECK (extraction_status IN ('queued','complete','failed')),
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX learning_documents_user_idx ON learning_documents(user_id,created_at);
CREATE TABLE document_responses (
  id TEXT PRIMARY KEY,
  document_id TEXT NOT NULL REFERENCES learning_documents(id) ON DELETE CASCADE,
  user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  page_number INTEGER,
  prompt TEXT NOT NULL DEFAULT '',
  selected_text TEXT NOT NULL DEFAULT '',
  response TEXT NOT NULL,
  insights TEXT NOT NULL DEFAULT '{}',
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX document_responses_user_idx ON document_responses(user_id,document_id,created_at);
CREATE TABLE generated_artifacts (
  id TEXT PRIMARY KEY,
  user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  artifact_type TEXT NOT NULL CHECK (artifact_type IN ('mind_map','flashcards','summary','knowledge_graph','tool')),
  title TEXT NOT NULL,
  source_kind TEXT NOT NULL DEFAULT 'prompt',
  source_id TEXT,
  content TEXT NOT NULL,
  verification_status TEXT NOT NULL DEFAULT 'unverified',
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX generated_artifacts_user_idx ON generated_artifacts(user_id,artifact_type,created_at);
ALTER TABLE live_sessions ADD COLUMN title TEXT NOT NULL DEFAULT 'Study session';
ALTER TABLE live_sessions ADD COLUMN description TEXT NOT NULL DEFAULT '';
ALTER TABLE live_sessions ADD COLUMN ends_at TEXT;
ALTER TABLE live_sessions ADD COLUMN capacity INTEGER NOT NULL DEFAULT 30;
ALTER TABLE live_sessions ADD COLUMN status TEXT NOT NULL DEFAULT 'scheduled' CHECK (status IN ('scheduled','live','completed','cancelled'));
