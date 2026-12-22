CREATE TABLE math_reference_chunks (
  id INTEGER PRIMARY KEY,
  record_index INTEGER NOT NULL,
  chunk_index INTEGER NOT NULL,
  prompt TEXT NOT NULL,
  content TEXT NOT NULL,
  UNIQUE(record_index, chunk_index)
);
CREATE TABLE math_reference_imports (
  source TEXT PRIMARY KEY,
  digest TEXT NOT NULL,
  records INTEGER NOT NULL,
  chunks INTEGER NOT NULL,
  imported_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE VIRTUAL TABLE math_reference_fts USING fts5(
  prompt, content, content='math_reference_chunks', content_rowid='id',
  tokenize='unicode61 remove_diacritics 2'
);
CREATE TRIGGER math_reference_insert AFTER INSERT ON math_reference_chunks BEGIN
  INSERT INTO math_reference_fts(rowid,prompt,content) VALUES(new.id,new.prompt,new.content);
END;
CREATE TRIGGER math_reference_delete AFTER DELETE ON math_reference_chunks BEGIN
  INSERT INTO math_reference_fts(math_reference_fts,rowid,prompt,content) VALUES('delete',old.id,old.prompt,old.content);
END;
CREATE TABLE ai_math_retrieval_sources (
  retrieval_id TEXT NOT NULL REFERENCES ai_retrieval_queries(id) ON DELETE CASCADE,
  chunk_id INTEGER NOT NULL REFERENCES math_reference_chunks(id) ON DELETE CASCADE,
  rank INTEGER NOT NULL,
  relevance REAL NOT NULL,
  PRIMARY KEY(retrieval_id,chunk_id)
);
