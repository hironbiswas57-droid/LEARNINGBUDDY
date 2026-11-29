CREATE TABLE ai_retrieval_queries (
  id TEXT PRIMARY KEY,
  conversation_id TEXT NOT NULL REFERENCES ai_conversations(id) ON DELETE CASCADE,
  user_message_id TEXT NOT NULL REFERENCES ai_messages(id) ON DELETE CASCADE,
  assistant_message_id TEXT NOT NULL REFERENCES ai_messages(id) ON DELETE CASCADE,
  query_text TEXT NOT NULL,
  retrieval_text TEXT NOT NULL,
  subject_filter TEXT NOT NULL DEFAULT '',
  retrieval_method TEXT NOT NULL DEFAULT 'lexical_rank_v1',
  result_count INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX ai_retrieval_queries_conversation_idx ON ai_retrieval_queries(conversation_id,created_at);
CREATE TABLE ai_retrieval_sources (
  retrieval_id TEXT NOT NULL REFERENCES ai_retrieval_queries(id) ON DELETE CASCADE,
  material_id TEXT NOT NULL REFERENCES learning_materials(id) ON DELETE CASCADE,
  rank INTEGER NOT NULL,
  relevance REAL NOT NULL,
  PRIMARY KEY(retrieval_id,material_id),
  UNIQUE(retrieval_id,rank)
);
CREATE INDEX ai_retrieval_sources_material_idx ON ai_retrieval_sources(material_id,retrieval_id);
