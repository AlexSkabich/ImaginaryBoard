import asyncio
import logging
import shutil
import tempfile
import uuid
from pathlib import Path

from fastapi import HTTPException, UploadFile

from .config import settings

log = logging.getLogger("uvicorn.error")

IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp"}
VIDEO_EXT = {".gif", ".mp4", ".webm", ".mov"}
ALLOWED_EXT = IMAGE_EXT | VIDEO_EXT

_slots = asyncio.Semaphore(settings.ffmpeg_parallel)

def _signature_ok(ext: str, head: bytes) -> bool:
    if ext in (".jpg", ".jpeg"):
        return head.startswith(b"\xff\xd8\xff")
    if ext == ".png":
        return head.startswith(b"\x89PNG\r\n\x1a\n")
    if ext == ".gif":
        return head[:6] in (b"GIF87a", b"GIF89a")
    if ext == ".webp":
        return head[:4] == b"RIFF" and head[8:12] == b"WEBP"
    if ext in (".mp4", ".mov"):
        return head[4:8] in (b"ftyp", b"moov", b"mdat", b"free", b"wide")
    if ext == ".webm":
        return head.startswith(b"\x1a\x45\xdf\xa3")
    return False

def _build_cmd(src: Path, dst: Path, is_video: bool) -> list[str]:
    cmd = [
        "ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y",
        "-protocol_whitelist", "file",
        "-i", str(src),
        "-map_metadata", "-1",
    ]
    if is_video:
        cmd += [
            "-map", "0:v:0", "-map", "0:a:0?",
            "-t", str(settings.max_video_seconds),
            "-vf", "scale='trunc(min(1280,iw)/2)*2':-2",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "28", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "96k",
            "-movflags", "+faststart",
        ]
    else:
        cmd += [
            "-frames:v", "1",
            "-vf", "scale='min(2000,iw)':-1",
            "-c:v", "libwebp", "-quality", "80",
        ]
    return cmd + [str(dst)]

async def _run_ffmpeg(cmd: list[str]) -> None:
    async with _slots:
        try:
            proc = await asyncio.create_subprocess_exec(
                *cmd, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE
            )
        except FileNotFoundError:
            log.error("ffmpeg is not installed or not in PATH")
            raise HTTPException(503, "Media processing is unavailable.")
        try:
            _, err = await asyncio.wait_for(proc.communicate(), settings.ffmpeg_timeout)
        except asyncio.TimeoutError:
            proc.kill()
            await proc.wait()
            raise HTTPException(504, "Processing the file took too long.")
    if proc.returncode != 0:
        log.warning("ffmpeg failed: %s", err.decode(errors="replace")[-500:])
        raise HTTPException(400, "The file could not be processed (corrupt or unsupported).")

async def save_image(file: UploadFile | None) -> str | None:
    if file is None or not file.filename:
        return None
    ext = "." + file.filename.rsplit(".", 1)[-1].lower() if "." in file.filename else ""
    if ext not in ALLOWED_EXT:
        raise HTTPException(400, "Allowed: jpg, png, webp, gif, mp4, webm, mov.")
    limit = settings.max_upload_mb  * 1024 * 1024
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, f"File is larger than {settings.max_upload_mb} MB.")
    if not _signature_ok(ext, data[:16]):
        raise HTTPException(400, "File content does not match its extension.")
    is_video = ext in VIDEO_EXT
    out_ext = ".mp4" if is_video else ".webp"
    settings.upload_dir.mkdir(parents=True, exist_ok=True)
    final = settings.upload_dir / f"{uuid.uuid4().hex}{out_ext}"
    with tempfile.TemporaryDirectory() as tmp:
        src, dst = Path(tmp) / f"in{ext}", Path(tmp) / f"out{out_ext}"
        await asyncio.to_thread(src.write_bytes, data)
        await _run_ffmpeg(_build_cmd(src, dst, is_video))
        await asyncio.to_thread(shutil.move, str(dst), str(final))
    return f"/uploads/{final.name}"

def delete_image(public_path: str | None) -> None:
    if public_path:
        (settings.upload_dir / public_path.rsplit("/", 1)[-1]).unlink(missing_ok=True)
