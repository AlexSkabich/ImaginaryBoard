ALTER TABLE posts
    ADD COLUMN IF NOT EXISTS is_hidden BOOLEAN NOT NULL DEFAULT FALSE;

CREATE INDEX IF NOT EXISTS idx_posts_visible_thread
    ON posts (thread_id, is_hidden, created_at);

CREATE INDEX IF NOT EXISTS idx_reports_status_created
    ON reports (status, created_at);
