CREATE TABLE learning_document_chunks (
  id TEXT PRIMARY KEY,
  document_id TEXT NOT NULL REFERENCES learning_documents(id) ON DELETE CASCADE,
  user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  chunk_index INTEGER NOT NULL,
  content TEXT NOT NULL,
  UNIQUE(document_id,chunk_index)
);
CREATE INDEX learning_document_chunks_owner_idx ON learning_document_chunks(user_id,document_id,chunk_index);

CREATE TABLE ai_private_retrieval_sources (
  retrieval_id TEXT NOT NULL REFERENCES ai_retrieval_queries(id) ON DELETE CASCADE,
  chunk_id TEXT NOT NULL REFERENCES learning_document_chunks(id) ON DELETE CASCADE,
  rank INTEGER NOT NULL,
  relevance REAL NOT NULL,
  PRIMARY KEY(retrieval_id,chunk_id),
  UNIQUE(retrieval_id,rank)
);
CREATE INDEX ai_private_retrieval_chunk_idx ON ai_private_retrieval_sources(chunk_id,retrieval_id);
