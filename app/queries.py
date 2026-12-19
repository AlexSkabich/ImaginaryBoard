import asyncpg

async def list_boards(conn: asyncpg.Connection):
    return await conn.fetch(
        """
        SELECT b.id, b.uni_code, b.name, b.theme_name
        FROM boards AS b
        WHERE NOT b.is_hidden
        ORDER BY b.uni_code
        """
    )

async def get_board(conn: asyncpg.Connection, uni_code: str):
    return await conn.fetchrow(
        """
        SELECT id, uni_code, name, theme_name, is_hidden
        FROM boards
        WHERE uni_code = $1
        """,
        uni_code,
    )

async def count_threads(conn: asyncpg.Connection, board_id: int) -> int:
    return await conn.fetchval(
        """
        SELECT count(*)
        FROM threads AS t
        WHERE t.board_id = $1
          AND EXISTS (
              SELECT 1 FROM posts AS p
              WHERE p.thread_id = t.id AND p.is_op AND NOT p.is_hidden
          )
        """,
        board_id,
    )

async def list_threads(
    conn: asyncpg.Connection, board_id: int, limit: int, offset: int
):
    return await conn.fetch(
        """
        SELECT t.id, t.is_pinned, t.created_at,
               (SELECT count(*) FROM posts AS p
                WHERE p.thread_id = t.id AND NOT p.is_hidden) AS post_count
        FROM threads AS t
        WHERE t.board_id = $1
          AND EXISTS (
              SELECT 1 FROM posts AS op
              WHERE op.thread_id = t.id AND op.is_op AND NOT op.is_hidden
          )
        ORDER BY t.is_pinned DESC,
                 (SELECT max(p.created_at) FROM posts AS p
                  WHERE p.thread_id = t.id AND NOT p.is_hidden) DESC,
                 t.id DESC
        LIMIT $2 OFFSET $3
        """,
        board_id, limit, offset,
    )

async def get_thread(
    conn: asyncpg.Connection, board_id: int, thread_id: int
):
    return await conn.fetchrow(
        """
        SELECT id, board_id, is_pinned, created_at
        FROM threads
        WHERE id = $1 AND board_id = $2
          AND EXISTS (
              SELECT 1 FROM posts AS op
              WHERE op.thread_id = threads.id AND op.is_op AND NOT op.is_hidden
          )
        """,
        thread_id, board_id,
    )

async def list_ops(conn: asyncpg.Connection, thread_ids: list[int]):
    if not thread_ids:
        return []
    return await conn.fetch(
        """
        SELECT id, thread_id, created_at, file_path, comment, is_op
        FROM posts
        WHERE is_op AND NOT is_hidden AND thread_id = ANY($1::int[])
        """,
        thread_ids,
    )

async def list_posts(conn: asyncpg.Connection, thread_id: int):
    return await conn.fetch(
        """
        SELECT id, is_op, created_at, file_path, comment
        FROM posts
        WHERE thread_id = $1 AND NOT is_hidden
        ORDER BY created_at, id
        """,
        thread_id,
    )

async def _insert_post(
    conn: asyncpg.Connection,
    thread_id: int,
    ip: str,
    is_op: bool,
    comment: str | None,
    file_path: str | None,
) -> int:
    post_id = await conn.fetchval(
        """
        INSERT INTO posts (
            thread_id, ip_addr, created_at, is_op, file_path, comment
        )
        VALUES ($1, $2, LOCALTIMESTAMP, $3, $4, $5)
        RETURNING id
        """,
        thread_id, ip, is_op, file_path, comment,
    )

    if file_path:
        await conn.execute(
            "INSERT INTO files (post_id) VALUES ($1)",
            post_id,
        )
    return post_id

async def create_thread(
    conn: asyncpg.Connection,
    board_id: int,
    ip: str,
    comment: str | None,
    file_path: str | None,
) -> int:
    async with conn.transaction():
        thread_id = await conn.fetchval(
            """
            INSERT INTO threads (board_id, created_at)
            VALUES ($1, LOCALTIMESTAMP)
            RETURNING id
            """,
            board_id,
        )
        await _insert_post(
            conn, thread_id, ip, True, comment, file_path
        )
    return thread_id

async def create_reply(
    conn: asyncpg.Connection,
    thread_id: int,
    ip: str,
    comment: str | None,
    file_path: str | None,
) -> int:
    async with conn.transaction():
        return await _insert_post(
            conn, thread_id, ip, False, comment, file_path
        )

async def active_ban(conn: asyncpg.Connection, ip: str):
    return await conn.fetchrow(
        """
        SELECT id, reason, expires_at
        FROM bans
        WHERE ip_addr = $1
          AND (expires_at IS NULL OR expires_at > LOCALTIMESTAMP)
        ORDER BY expires_at DESC NULLS FIRST
        LIMIT 1
        """,
        ip,
    )

async def create_ban(
    conn: asyncpg.Connection,
    ip: str,
    reason: str,
    post_id: int | None = None,
    hours: int | None = None,
) -> int:
    return await conn.fetchval(
        """
        INSERT INTO bans (ip_addr, reason, banned_at, expires_at, post_id)
        VALUES (
            $1, $2, LOCALTIMESTAMP,
            CASE WHEN $4::int IS NULL THEN NULL
                 ELSE LOCALTIMESTAMP + make_interval(hours => $4::int)
            END,
            $3
        )
        RETURNING id
        """,
        ip, reason, post_id, hours,
    )

async def create_report(
    conn: asyncpg.Connection, post_id: int, reason: str
) -> int:
    return await conn.fetchval(
        """
        INSERT INTO reports (post_id, reason, status, created_at)
        VALUES ($1, $2, 'open', LOCALTIMESTAMP)
        RETURNING id
        """,
        post_id, reason,
    )

async def list_open_reports(conn: asyncpg.Connection):
    return await conn.fetch(
        """
        SELECT r.id, r.post_id, r.reason, r.created_at,
               p.comment, p.file_path, p.thread_id, p.ip_addr,
               p.is_op, p.is_hidden, b.uni_code, b.name AS board_name
        FROM reports AS r
        JOIN posts AS p ON p.id = r.post_id
        JOIN threads AS t ON t.id = p.thread_id
        JOIN boards AS b ON b.id = t.board_id
        WHERE r.status = 'open'
        ORDER BY r.created_at, r.id
        """
    )

async def get_post_in_board(
    conn: asyncpg.Connection, board_id: int, post_id: int
):
    return await conn.fetchrow(
        """
        SELECT p.id, p.thread_id, p.comment, p.file_path, p.ip_addr
        FROM posts AS p
        JOIN threads AS t ON t.id = p.thread_id
        WHERE p.id = $1 AND t.board_id = $2 AND NOT p.is_hidden
        """,
        post_id, board_id,
    )

async def get_moderator(conn: asyncpg.Connection, username: str):
    return await conn.fetchrow(
        """
        SELECT id, username, passwd_hash
        FROM moderators
        WHERE username = $1
        """,
        username,
    )

async def log_mod_action(
    conn: asyncpg.Connection,
    mod_id: int,
    action: str,
    target_id: int | None,
):
    await conn.execute(
        """
        INSERT INTO mod_logs (mod_id, action, target_id, created_at)
        VALUES ($1, $2, $3, LOCALTIMESTAMP)
        """,
        mod_id, action, target_id,
    )

async def get_moderator_by_id(conn: asyncpg.Connection, moderator_id: int):
    return await conn.fetchrow(
        "SELECT id, username FROM moderators WHERE id = $1",
        moderator_id,
    )

async def list_recent_threads_for_mod(conn: asyncpg.Connection, limit: int = 30):
    return await conn.fetch(
        """
        SELECT t.id, t.is_pinned, t.created_at,
               b.uni_code, b.name AS board_name,
               op.id AS op_id, op.comment AS op_comment, op.is_hidden AS op_hidden
        FROM threads AS t
        JOIN boards AS b ON b.id = t.board_id
        LEFT JOIN posts AS op ON op.thread_id = t.id AND op.is_op
        ORDER BY t.created_at DESC, t.id DESC
        LIMIT $1
        """,
        limit,
    )

async def list_hidden_posts(conn: asyncpg.Connection, limit: int = 50):
    return await conn.fetch(
        """
        SELECT p.id, p.thread_id, p.comment, p.file_path, p.created_at,
               p.is_op, b.uni_code, b.name AS board_name
        FROM posts AS p
        JOIN threads AS t ON t.id = p.thread_id
        JOIN boards AS b ON b.id = t.board_id
        WHERE p.is_hidden
        ORDER BY p.created_at DESC, p.id DESC
        LIMIT $1
        """,
        limit,
    )

async def get_post_for_moderation(conn: asyncpg.Connection, post_id: int):
    return await conn.fetchrow(
        """
        SELECT p.id, p.thread_id, p.ip_addr, p.is_op, p.is_hidden,
               b.uni_code, t.board_id
        FROM posts AS p
        JOIN threads AS t ON t.id = p.thread_id
        JOIN boards AS b ON b.id = t.board_id
        WHERE p.id = $1
        """,
        post_id,
    )

async def set_post_hidden(
    conn: asyncpg.Connection, post_id: int, is_hidden: bool
) -> bool:
    result = await conn.execute(
        "UPDATE posts SET is_hidden = $2 WHERE id = $1",
        post_id, is_hidden,
    )
    return result.endswith("1")

async def update_report_status(
    conn: asyncpg.Connection, report_id: int, status: str
) -> bool:
    result = await conn.execute(
        "UPDATE reports SET status = $2 WHERE id = $1 AND status = 'open'",
        report_id, status,
    )
    return result.endswith("1")

async def get_report(conn: asyncpg.Connection, report_id: int):
    return await conn.fetchrow(
        """
        SELECT r.id, r.post_id, r.status, p.ip_addr, p.thread_id
        FROM reports AS r
        JOIN posts AS p ON p.id = r.post_id
        WHERE r.id = $1
        """,
        report_id,
    )

async def set_thread_pinned(
    conn: asyncpg.Connection, thread_id: int, is_pinned: bool
) -> bool:
    result = await conn.execute(
        "UPDATE threads SET is_pinned = $2 WHERE id = $1",
        thread_id, is_pinned,
    )
    return result.endswith("1")

async def list_active_bans(conn: asyncpg.Connection, limit: int = 50):
    return await conn.fetch(
        """
        SELECT id, ip_addr, reason, banned_at, expires_at
        FROM bans
        WHERE expires_at IS NULL OR expires_at > LOCALTIMESTAMP
        ORDER BY banned_at DESC, id DESC
        LIMIT $1
        """,
        limit,
    )

async def revoke_ban(conn: asyncpg.Connection, ban_id: int) -> bool:
    result = await conn.execute("DELETE FROM bans WHERE id = $1", ban_id)
    return result.endswith("1")
