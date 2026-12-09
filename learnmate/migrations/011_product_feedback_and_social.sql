ALTER TABLE discussions ADD COLUMN updated_at TEXT;

CREATE TABLE community_post_comments (
  id TEXT PRIMARY KEY,
  discussion_id TEXT NOT NULL REFERENCES discussions(id) ON DELETE CASCADE,
  user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  body TEXT NOT NULL,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX community_comments_discussion_idx ON community_post_comments(discussion_id,created_at);

CREATE TABLE community_post_reactions (
  discussion_id TEXT NOT NULL REFERENCES discussions(id) ON DELETE CASCADE,
  user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  reaction TEXT NOT NULL DEFAULT 'like' CHECK (reaction IN ('like')),
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY(discussion_id,user_id,reaction)
);
CREATE TABLE community_post_reposts (
  discussion_id TEXT NOT NULL REFERENCES discussions(id) ON DELETE CASCADE,
  user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  caption TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY(discussion_id,user_id)
);
CREATE TABLE community_follows (
  community_id TEXT NOT NULL REFERENCES communities(id) ON DELETE CASCADE,
  follower_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  followed_user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY(community_id,follower_id,followed_user_id),
  CHECK(follower_id<>followed_user_id)
);
CREATE INDEX community_follows_target_idx ON community_follows(followed_user_id,community_id);

CREATE TABLE product_feedback (
  id TEXT PRIMARY KEY,
  user_id TEXT REFERENCES users(id) ON DELETE SET NULL,
  category TEXT NOT NULL CHECK(category IN ('idea','bug','content','other')),
  rating INTEGER NOT NULL CHECK(rating BETWEEN 1 AND 5),
  message TEXT NOT NULL,
  source TEXT NOT NULL DEFAULT 'learnmate' CHECK(source IN ('learnmate','tally')),
  external_id TEXT UNIQUE,
  integration_consent INTEGER NOT NULL DEFAULT 0,
  status TEXT NOT NULL DEFAULT 'new' CHECK(status IN ('new','reviewed','planned','closed')),
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX product_feedback_queue_idx ON product_feedback(status,created_at);

CREATE TABLE learning_document_topics (
  id TEXT PRIMARY KEY,
  document_id TEXT NOT NULL REFERENCES learning_documents(id) ON DELETE CASCADE,
  user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  topic TEXT NOT NULL,
  frequency INTEGER NOT NULL DEFAULT 1,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE(document_id,topic)
);
CREATE INDEX learning_document_topics_user_idx ON learning_document_topics(user_id,document_id);
