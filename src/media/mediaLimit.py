"""Media size limits and helpers for remote media send/download."""

from __future__ import annotations

import httpx

from src.util.logger import logger

def _limits() -> tuple[int, int]:
    try:
        from src.config import config_ref

        mb = max(1, int(getattr(config_ref(), "media_max_mb", 15) or 15))
    except Exception:
        mb = 15
    return mb * 1024 * 1024, mb


MAX_MEDIA_BYTES = 15 * 1024 * 1024
MAX_MEDIA_MB = 15
DEFAULT_UA = (
    "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/137.0.0.0 Mobile Safari/537.36"
)


class MediaTooLargeError(Exception):
    def __init__(self, size_bytes: int = 0, kind: str = "download"):
        _, limit_mb = _limits()
        mb = f"{format_mb(size_bytes)}MB" if size_bytes else f"over {limit_mb}MB"
        super().__init__(f"File too large ({mb}). {kind} media limit is {limit_mb}MB.")
        self.size_bytes = size_bytes
        self.kind = kind
        self.name = "MediaTooLargeError"


def format_mb(bytes_count: int | float = 0) -> str:
    return f"{(float(bytes_count) / 1024 / 1024):.1f}"


def max_media_bytes() -> int:
    limit, _ = _limits()
    return limit


def assert_buffer_under_limit(buf, kind: str = "upload") -> int:
    size = 0
    if buf is None:
        size = 0
    elif isinstance(buf, (bytes, bytearray, memoryview)):
        size = len(buf)
    else:
        size = getattr(buf, "length", None) or getattr(buf, "byteLength", None) or 0
        try:
            size = int(size)
        except (TypeError, ValueError):
            size = 0
    if size > MAX_MEDIA_BYTES:
        raise MediaTooLargeError(size, kind)
    return size


async def head_content_length(url: str, headers: dict | None = None) -> int:
    if not url:
        return 0
    try:
        async with httpx.AsyncClient(timeout=15, follow_redirects=True) as client:
            response = await client.head(url, headers=headers or {})
            length = response.headers.get("content-length")
            if length is not None:
                return int(length)
    except Exception:
        return 0
    return 0


async def ensure_url_under_limit(url: str, headers: dict | None = None) -> int:
    if not url:
        return 0
    length = await head_content_length(url, headers)
    if not length:
        try:
            async with httpx.AsyncClient(timeout=15, follow_redirects=True) as client:
                response = await client.head(url, headers=headers or {})
                if 200 <= response.status_code < 400:
                    length = int(response.headers.get("content-length") or 0)
        except Exception:
            length = 0
    if length > MAX_MEDIA_BYTES:
        raise MediaTooLargeError(length, "download")
    return length


async def _fetch_media(url: str, headers: dict | None = None, timeout: float = 60.0) -> tuple[bytes, str]:
    """Unduh media (ikut redirect), batasi ukuran, tolak balasan yang bukan media."""
    hdrs = dict(headers or {})
    if not any(key.lower() == "user-agent" for key in hdrs):
        hdrs["User-Agent"] = DEFAULT_UA
    chunks: list[bytes] = []
    size = 0
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=True) as client:
        async with client.stream("GET", url, headers=hdrs) as response:
            response.raise_for_status()
            content_type = response.headers.get("content-type", "").lower()
            if "text/html" in content_type or "application/json" in content_type:
                raise RuntimeError(f"Invalid source (response {content_type}, not a media file)")
            async for chunk in response.aiter_bytes():
                size += len(chunk)
                if size > MAX_MEDIA_BYTES:
                    raise MediaTooLargeError(size, "download")
                chunks.append(chunk)
    if not size:
        raise RuntimeError("Failed to download file: empty result.")
    return b"".join(chunks), content_type


async def fetch_buffer_limited(
    url: str,
    *,
    headers: dict | None = None,
    timeout: float = 60.0,
    referer: str | None = None,
) -> bytes:
    hdrs = dict(headers or {})
    if referer:
        hdrs["Referer"] = referer
    await ensure_url_under_limit(url, hdrs)
    data, _ = await _fetch_media(url, hdrs, timeout)
    return data


async def send_remote_media(
    sock,
    jid,
    url: str,
    type: str = "video",
    caption: str = "",
    quoted=None,
    mimetype: str | None = None,
    file_name: str | None = None,
):
    """Send media by URL (neonize accepts URL strings). Signature matches plugin call sites."""
    if not url:
        raise ValueError("URL media kosong.")
    data, content_type = await _fetch_media(url)
    # sama seperti sendAnyMedia di JS: tipe asli dari server menang atas tebakan
    real = content_type.split("/")[0]
    type = real if real in ("image", "video", "audio") else (type or "video").lower()
    if type == "video":
        payload = {"video": data, "caption": caption or ""}
    elif type == "image":
        payload = {"image": data, "caption": caption or ""}
    elif type == "audio":
        payload = {"audio": data, "mimetype": mimetype or "audio/mpeg"}
        if file_name:
            payload["filename"] = file_name
    else:
        name = file_name or url.split("/")[-1].split("?")[0] or "file"
        payload = {"document": data, "caption": caption or "", "filename": name}

    return await sock.send_message(jid, payload, quoted=quoted)
