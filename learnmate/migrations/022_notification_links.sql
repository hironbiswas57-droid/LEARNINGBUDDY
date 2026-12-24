-- Where a notification leads inside the workspace, such as /communities/<id>/chat.
ALTER TABLE notifications ADD COLUMN link TEXT NOT NULL DEFAULT '';
