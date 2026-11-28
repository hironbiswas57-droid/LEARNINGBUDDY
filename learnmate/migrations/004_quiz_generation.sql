ALTER TABLE assessments ADD COLUMN created_by TEXT REFERENCES users(id) ON DELETE CASCADE;
ALTER TABLE assessments ADD COLUMN source_notes TEXT NOT NULL DEFAULT '';
CREATE INDEX assessments_owner_idx ON assessments(created_by,created_at);
