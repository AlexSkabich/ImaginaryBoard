from pathlib import Path
import secrets

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent

class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )
    database_url: str = "postgresql://imageboard:imageboard@localhost:5432/imageboard"
    upload_dir: Path = Path("uploads")
    max_upload_mb: int = 20
    threads_per_page: int = 10
    max_comment_len: int = 4000
    session_secret: str = "change-this-secret-before-public-deployment"
    session_ttl_hours: int = 12
    cookie_secure: bool = False
    ffmpeg_timeout: float = 60.0
    ffmpeg_parallel: int = 2
    max_video_seconds: int = 120

settings = Settings()
if not settings.session_secret or settings.session_secret in {
    "change-this-secret-before-public-deployment",
    "replace-this-with-a-long-random-secret",
}:
    settings.session_secret = secrets.token_urlsafe(48)
if not settings.upload_dir.is_absolute():
    settings.upload_dir = (BASE_DIR / settings.upload_dir).resolve()
