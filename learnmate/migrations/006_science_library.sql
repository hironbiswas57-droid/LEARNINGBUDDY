CREATE TABLE learning_materials (
  id TEXT PRIMARY KEY,
  subject TEXT NOT NULL CHECK (subject IN ('Biology','Physics','Chemistry')),
  title TEXT NOT NULL,
  topic TEXT NOT NULL DEFAULT '',
  subtopic TEXT NOT NULL DEFAULT '',
  level TEXT NOT NULL DEFAULT 'Unspecified',
  summary TEXT NOT NULL,
  explanation TEXT NOT NULL,
  structured_content TEXT NOT NULL DEFAULT '{}',
  source_title TEXT NOT NULL DEFAULT '',
  source_url TEXT NOT NULL DEFAULT '',
  source_dataset TEXT NOT NULL,
  source_record INTEGER NOT NULL,
  verification_status TEXT NOT NULL DEFAULT 'dataset_unverified',
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX learning_materials_subject_topic_idx ON learning_materials(subject,topic,title);
CREATE TABLE science_dataset_imports (
  source_dataset TEXT PRIMARY KEY,
  subject TEXT NOT NULL,
  received_records INTEGER NOT NULL DEFAULT 0,
  imported_records INTEGER NOT NULL DEFAULT 0,
  excluded_records INTEGER NOT NULL DEFAULT 0,
  import_status TEXT NOT NULL CHECK (import_status IN ('ready','needs_review')),
  review_note TEXT NOT NULL DEFAULT '',
  updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
