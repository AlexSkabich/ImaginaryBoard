import base64
import hashlib
import hmac
import secrets
import time

from .config import settings

_PASSWORD_ITERATIONS = 310_000
_COOKIE_NAME = "imageboard_mod"

def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    derived = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt, _PASSWORD_ITERATIONS
    )
    return "pbkdf2_sha256${}${}${}".format(
        _PASSWORD_ITERATIONS,
        base64.urlsafe_b64encode(salt).decode("ascii"),
        base64.urlsafe_b64encode(derived).decode("ascii"),
    )

def verify_password(password: str, stored_hash: str) -> bool:
    try:
        algorithm, iterations, salt_text, expected_text = stored_hash.split("$", 3)
        if algorithm != "pbkdf2_sha256":
            return False
        salt = base64.urlsafe_b64decode(salt_text.encode("ascii"))
        expected = base64.urlsafe_b64decode(expected_text.encode("ascii"))
        actual = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), salt, int(iterations)
        )
        return hmac.compare_digest(actual, expected)
    except (ValueError, TypeError):
        return False

def create_session_token(moderator_id: int) -> tuple[str, str, int]:
    expires_at = int(time.time()) + settings.session_ttl_hours * 3600
    csrf_token = secrets.token_urlsafe(24)
    payload = f"{moderator_id}.{expires_at}.{csrf_token}"
    signature = hmac.new(
        settings.session_secret.encode("utf-8"),
        payload.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    raw = f"{payload}.{signature}".encode("utf-8")
    cookie = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    return cookie, csrf_token, expires_at

def read_session_token(cookie: str | None) -> tuple[int, str] | None:
    if not cookie:
        return None
    try:
        padding = "=" * (-len(cookie) % 4)
        raw = base64.urlsafe_b64decode((cookie + padding).encode("ascii"))
        moderator_id_text, expires_text, csrf_token, signature = raw.decode("utf-8").split(".", 3)
        payload = f"{moderator_id_text}.{expires_text}.{csrf_token}"
        expected = hmac.new(
            settings.session_secret.encode("utf-8"),
            payload.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
        if not hmac.compare_digest(signature, expected):
            return None
        if int(expires_text) <= int(time.time()):
            return None
        moderator_id = int(moderator_id_text)
        if moderator_id <= 0:
            return None
        return moderator_id, csrf_token
    except (ValueError, UnicodeDecodeError):
        return None


COOKIE_NAME = _COOKIE_NAME
