import asyncio
import mimetypes
import os
import random
import re
import string
import time
import uuid
from pathlib import Path

import httpx

from src.util.logger import logger

VIDEO_EXT = re.compile(r"\.(mp4|mov|mkv|webm|3gp|m4v)(\?|$)", re.I)
IMAGE_EXT = re.compile(r"\.(jpe?g|png|webp|gif|bmp)(\?|$)", re.I)
AUDIO_EXT = re.compile(r"\.(mp3|ogg|wav|m4a|opus|aac)(\?|$)", re.I)


def unique_id(prefix: str = "id") -> str:
    return f"{prefix}-{int(time.time() * 1000)}-{uuid.uuid4().hex[:10]}"


def sleep(ms: float):
    return asyncio.sleep(ms / 1000)


def random_int(low: int, high: int) -> int:
    return random.randint(low, high)


def pick(items):
    return random.choice(list(items)) if items else None


def shuffle(items):
    out = list(items)
    random.shuffle(out)
    return out


def truncate(text: str = "", limit: int = 3500) -> str:
    if not text:
        return ""
    if len(text) > limit:
        return text[:limit] + f"\n… (truncated, {len(text) - limit} more characters)"
    return text


def ms_to_time(ms: float) -> dict:
    total_sec = int(ms // 1000)
    return {
        "days": total_sec // 86400,
        "hours": (total_sec % 86400) // 3600,
        "minutes": (total_sec % 3600) // 60,
        "seconds": total_sec % 60,
    }


def format_uptime(sec: float) -> str:
    parts = ms_to_time(sec * 1000)
    out = []
    if parts["days"]:
        out.append(f"{parts['days']}h")
    if parts["hours"]:
        out.append(f"{parts['hours']}j")
    if parts["minutes"]:
        out.append(f"{parts['minutes']}m")
    out.append(f"{parts['seconds']}d")
    return " ".join(out)


def format_duration_words(ms: float) -> str:
    parts = ms_to_time(ms)
    if parts["days"] > 0:
        return f"{parts['days']} days"
    if parts["hours"] > 0:
        return f"{parts['hours']} hours"
    if parts["minutes"] > 0:
        return f"{parts['minutes']} minutes"
    return f"{parts['seconds']} seconds"


def get_ext_from_mime(mime: str) -> str:
    clean = str(mime or "").lower().strip()
    type_part, _, subtype_part = clean.partition("/")
    subtype = subtype_part.split(";")[0].strip()
    mapping = {
        "jpeg": "jpg",
        "jpg": "jpg",
        "png": "png",
        "gif": "gif",
        "webp": "webp",
        "mp4": "mp4",
        "webm": "webm",
        "quicktime": "mov",
        "x-matroska": "mkv",
        "3gpp": "3gp",
        "mpeg": "mp3",
        "mp3": "mp3",
        "ogg": "ogg",
        "opus": "ogg",
        "wav": "wav",
        "x-wav": "wav",
        "mp4a-latm": "m4a",
        "m4a": "m4a",
        "aac": "aac",
        "flac": "flac",
        "pdf": "pdf",
        "zip": "zip",
    }
    if subtype in mapping:
        return mapping[subtype]
    if subtype:
        return subtype.removeprefix("x-")
    if type_part == "audio":
        return "mp3"
    if type_part == "video":
        return "mp4"
    if type_part == "image":
        return "jpg"
    return "bin"


def guess_media_type(url: str = "", hint: str = "") -> str:
    low = str(hint).lower()
    if "video" in low:
        return "video"
    if any(word in low for word in ("image", "photo", "picture")):
        return "image"
    if "audio" in low:
        return "audio"
    if VIDEO_EXT.search(url):
        return "video"
    if IMAGE_EXT.search(url):
        return "image"
    if AUDIO_EXT.search(url):
        return "audio"
    return "document"


async def fetch_json(url: str, options: dict | None = None):
    options = options or {}
    method = options.get("method", "GET")
    headers = dict(options.get("headers") or {})
    body = options.get("body")
    timeout = options.get("timeout", 30000) / 1000
    if body is not None:
        headers.setdefault("Content-Type", "application/json")
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=True) as client:
        response = await client.request(method, url, headers=headers, json=body)
        response.raise_for_status()
        return response.json()


async def fetch_buffer(url: str, options: dict | None = None) -> bytes:
    options = options or {}
    timeout = options.get("timeout", 30000) / 1000
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=True) as client:
        response = await client.get(url, headers=options.get("headers") or {})
        response.raise_for_status()
        return response.content


async def upload_to_url(buffer: bytes, mimetype: str = "application/octet-stream") -> str:
    safe_mime = mimetype.strip() if isinstance(mimetype, str) and mimetype.strip() else "application/octet-stream"
    ext = get_ext_from_mime(safe_mime)
    errors = []
    services = ("catbox", "0x0", "litterbox", "tmpfiles")
    for service in services:
        try:
            async with httpx.AsyncClient(timeout=20, follow_redirects=True) as client:
                if service == "catbox":
                    files = {"fileToUpload": (f"upload.{ext}", buffer, safe_mime)}
                    response = await client.post(
                        "https://catbox.moe/user.php",
                        data={"reqtype": "fileupload"},
                        files=files,
                    )
                    text = response.text.strip()
                    if not text.startswith("https://"):
                        raise RuntimeError(text[:80])
                    return text
                if service == "0x0":
                    files = {"file": (f"upload.{ext}", buffer, safe_mime)}
                    response = await client.post(
                        "https://0x0.st",
                        files=files,
                        headers={"User-Agent": "curl/8.0"},
                    )
                    text = response.text.strip()
                    if not (text.startswith("https://") or text.startswith("http://")):
                        raise RuntimeError(text[:80])
                    return text
                if service == "litterbox":
                    files = {"fileToUpload": (f"upload.{ext}", buffer, safe_mime)}
                    response = await client.post(
                        "https://litterbox.catbox.moe/resources/internals/api.php",
                        data={"reqtype": "fileupload", "time": "72h"},
                        files=files,
                    )
                    text = response.text.strip()
                    if not text.startswith("https://"):
                        raise RuntimeError(text[:80])
                    return text
                files = {"file": (f"{int(time.time())}.{ext}", buffer, safe_mime)}
                response = await client.post("https://tmpfiles.org/api/v1/upload", files=files)
                data = response.json()
                url = (data.get("data") or {}).get("url")
                if not url:
                    raise RuntimeError("tmpfiles: no url")
                return url.replace("tmpfiles.org/", "tmpfiles.org/dl/")
        except Exception as exc:
            logger.warn(f"[upload] {service} failed: {exc}")
            errors.append(f"{service}: {exc}")
    raise RuntimeError("All upload services failed: " + " | ".join(errors))


def clean_temp_files(max_age_ms: float = 10 * 60 * 1000) -> None:
    try:
        directory = Path(os.environ.get("TMPDIR", "/tmp"))
        now = time.time() * 1000
        for path in directory.iterdir():
            if not re.match(r"^(vn|fx|ff)-", path.name):
                continue
            try:
                if now - path.stat().st_mtime * 1000 > max_age_ms:
                    path.unlink(missing_ok=True)
            except Exception:
                pass
    except Exception as exc:
        logger.warn(f"[cleanTempFiles] {exc}")


def get_args(body: str, start: int = 1) -> str:
    return " ".join(str(body).split(" ")[start:]).strip()


def mime_from_name(name: str) -> str:
    guessed, _ = mimetypes.guess_type(name)
    return guessed or "application/octet-stream"


def base64_to_buffer(value: str) -> bytes:
    import base64

    return base64.b64decode(re.sub(r"^data:.*;base64,", "", str(value or "")))


def clean_command_name(value: str) -> str:
    return re.sub(r"^\W+", "", str(value or "")).lower()


async def run_ffmpeg_temp_file(buffer: bytes, in_ext: str = "bin", out_ext: str = "mp3", args: list | None = None) -> bytes:
    import subprocess
    import tempfile

    def _run():
        with tempfile.TemporaryDirectory() as tmp:
            in_file = os.path.join(tmp, f"in.{in_ext}")
            out_file = os.path.join(tmp, f"out.{out_ext}")
            with open(in_file, "wb") as handle:
                handle.write(buffer)
            cmd = ["ffmpeg", "-y", "-v", "error", "-i", in_file, *(args or []), out_file]
            try:
                subprocess.run(cmd, check=True, capture_output=True, timeout=180)
            except FileNotFoundError as exc:
                raise RuntimeError("ffmpeg not found. Install ffmpeg first.") from exc
            except subprocess.CalledProcessError as exc:
                lines = exc.stderr.decode(errors="replace").strip().splitlines()[-4:]
                raise RuntimeError(" ".join(lines) or "ffmpeg failed") from exc
            with open(out_file, "rb") as handle:
                return handle.read()

    return await asyncio.to_thread(_run)


def run_ffmpeg_temp_file_sync(buffer: bytes, in_ext: str = "bin", out_ext: str = "mp3", args: list | None = None) -> bytes:
    import subprocess
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        in_file = os.path.join(tmp, f"in.{in_ext}")
        out_file = os.path.join(tmp, f"out.{out_ext}")
        with open(in_file, "wb") as handle:
            handle.write(buffer)
        cmd = ["ffmpeg", "-y", "-v", "error", "-i", in_file, *(args or []), out_file]
        try:
            subprocess.run(cmd, check=True, capture_output=True, timeout=180)
        except FileNotFoundError as exc:
            raise RuntimeError("ffmpeg not found. Install ffmpeg first.") from exc
        except subprocess.CalledProcessError as exc:
            lines = exc.stderr.decode(errors="replace").strip().splitlines()[-4:]
            raise RuntimeError(" ".join(lines) or "ffmpeg failed") from exc
        with open(out_file, "rb") as handle:
            return handle.read()


async def apply_audio_filter(buffer: bytes, filter_chain: str) -> bytes:
    return await run_ffmpeg_temp_file(
        buffer,
        in_ext="bin",
        out_ext="mp3",
        args=["-vn", "-af", filter_chain, "-codec:a", "libmp3lame", "-b:a", "128k", "-f", "mp3"],
    )
