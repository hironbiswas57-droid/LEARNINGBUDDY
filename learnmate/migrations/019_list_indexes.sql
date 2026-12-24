CREATE INDEX discussions_community_idx ON discussions(community_id, created_at);
CREATE INDEX community_reposts_discussion_idx ON community_post_reposts(discussion_id, created_at);
