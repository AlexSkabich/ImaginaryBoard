CREATE TABLE board_theme (
    id   INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name VARCHAR(100) NOT NULL UNIQUE
);

CREATE TABLE boards (
    id         INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    theme_name VARCHAR(100) REFERENCES board_theme(name) ON DELETE NO ACTION,
    is_hidden  BOOLEAN      NOT NULL DEFAULT FALSE,
    uni_code   VARCHAR(100) NOT NULL UNIQUE,
    name       VARCHAR(255) NOT NULL
);

CREATE TABLE threads (
    id         INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    board_id   INTEGER   NOT NULL REFERENCES boards(id) ON DELETE NO ACTION,
    is_pinned  BOOLEAN   NOT NULL DEFAULT FALSE,
    created_at TIMESTAMP NOT NULL
);

CREATE TABLE posts (
    id         INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    thread_id  INTEGER       NOT NULL REFERENCES threads(id) ON DELETE NO ACTION,
    ip_addr    VARCHAR(45)   NOT NULL,
    created_at TIMESTAMP     NOT NULL,
    is_op      BOOLEAN       NOT NULL DEFAULT FALSE,
    file_path  VARCHAR(1024),
    comment    TEXT,
    is_hidden  BOOLEAN       NOT NULL DEFAULT FALSE
);

CREATE TABLE files (
    id      INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    post_id INTEGER NOT NULL REFERENCES posts(id) ON DELETE NO ACTION
);

CREATE TABLE file_hashes (
    id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    file_id INTEGER NOT NULL UNIQUE
        REFERENCES files(id),

    sha256 CHAR(64) NOT NULL,

    created_at TIMESTAMP NOT NULL DEFAULT LOCALTIMESTAMP
);

CREATE INDEX idx_file_hashes_sha256
    ON file_hashes(sha256);

CREATE TABLE bans (
    id         INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    ip_addr    VARCHAR(45) NOT NULL,
    reason     TEXT        NOT NULL,
    banned_at  TIMESTAMP   NOT NULL,
    expires_at TIMESTAMP,
    post_id    INTEGER REFERENCES posts(id) ON DELETE SET NULL
);

CREATE TABLE reports (
    id         INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    post_id    INTEGER     NOT NULL REFERENCES posts(id) ON DELETE NO ACTION,
    report_id  INTEGER,
    reason     TEXT        NOT NULL,
    status     VARCHAR(30) NOT NULL,
    created_at TIMESTAMP   NOT NULL
);

CREATE TABLE moderators (
    id          INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    username    VARCHAR(100) NOT NULL UNIQUE,
    passwd_hash VARCHAR(255) NOT NULL
);

CREATE TABLE mod_logs (
    id         INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    mod_id     INTEGER      NOT NULL REFERENCES moderators(id) ON DELETE NO ACTION,
    action     VARCHAR(100) NOT NULL,
    target_id  INTEGER,
    created_at TIMESTAMP    NOT NULL
);

CREATE INDEX idx_threads_board  ON threads (board_id, is_pinned DESC, created_at DESC);
CREATE INDEX idx_posts_thread   ON posts (thread_id, created_at);
CREATE INDEX idx_files_post     ON files (post_id);
CREATE INDEX idx_bans_ip        ON bans (ip_addr);
CREATE INDEX idx_reports_post   ON reports (post_id);
CREATE INDEX idx_posts_visible_thread ON posts (thread_id, is_hidden, created_at);
CREATE INDEX idx_reports_status_created ON reports (status, created_at);
