import asyncio
import getpass
import re

from .auth import hash_password
from .db import create_pool, initialize_database

async def create_account(username: str, password: str) -> None:
    pool = await create_pool()
    try:
        await initialize_database(pool)
        async with pool.acquire() as conn:
            exists = await conn.fetchval(
                "SELECT 1 FROM moderators WHERE username = $1", username
            )
            if exists:
                raise ValueError(f"Moderator '{username}' already exists.")
            await conn.execute(
                "INSERT INTO moderators (username, passwd_hash) VALUES ($1, $2)",
                username,
                hash_password(password),
            )
    finally:
        await pool.close()

def main() -> None:
    print("Create an imageboard moderator account")
    username = input("Username (3-100 letters, digits, _ or -): ").strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]{3,100}", username):
        raise SystemExit("Invalid username format.")
    password = getpass.getpass("Password (at least 12 characters): ")
    confirmation = getpass.getpass("Repeat password: ")
    if len(password) < 12:
        raise SystemExit("Password must contain at least 12 characters.")
    if password != confirmation:
        raise SystemExit("Passwords do not match.")
    try:
        asyncio.run(create_account(username, password))
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
    print(f"Moderator '{username}' created successfully.")

if __name__ == "__main__":
    main()
