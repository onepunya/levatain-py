import base64

import httpx

from src.config import config_ref
from src.util.logger import logger
from src.util.utils import fetch_buffer, upload_to_url

UA = (
    "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/137.0.0.0 Mobile Safari/537.36"
)


async def remove_bg(input_data, mimetype: str = "image/jpeg") -> bytes:
    if isinstance(input_data, (bytes, bytearray)):
        buffer = bytes(input_data)
    elif isinstance(input_data, str):
        buffer = await fetch_buffer(input_data, {"timeout": 30000})
    else:
        raise ValueError("removebg: input harus Buffer atau URL string")
    mime_map = {
        "image/jpeg": "image/jpeg",
        "image/jpg": "image/jpeg",
        "image/png": "image/png",
        "image/webp": "image/webp",
        "image/gif": "image/gif",
    }
    mime = mime_map.get(mimetype, "image/jpeg")
    ext = "jpg" if mime == "image/jpeg" else mime.split("/")[1]
    data_url = f"data:{mime};base64,{base64.b64encode(buffer).decode()}"
    payload = {"encodedImage": data_url, "title": f"image.{ext}", "mimeType": mime}
    headers = {
        "Content-Type": "application/json",
        "Origin": "https://background-remover.com",
        "Referer": "https://background-remover.com/upload",
        "Accept": "*/*",
        "User-Agent": UA,
    }
    async with httpx.AsyncClient(timeout=60, follow_redirects=True) as client:
        response = await client.post(
            "https://background-remover.com/removeImageBackground", json=payload, headers=headers
        )
    try:
        data = response.json()
    except Exception as exc:
        raise RuntimeError(f"Respons tidak valid (HTTP {response.status_code})") from exc
    encoded = data.get("encodedImageWithoutBackground")
    if not encoded:
        raise RuntimeError("Response tidak mengandung encodedImageWithoutBackground")
    if encoded.startswith("data:"):
        encoded = encoded.split(",", 1)[1]
    png = base64.b64decode(encoded)
    if len(png) < 100:
        raise RuntimeError("Hasil remove background invalid / terlalu kecil")
    return png


async def imagine(prompt: str) -> bytes:
    settings = config_ref()
    translated = prompt
    try:
        email = f"&de={settings.translate_email}" if settings.translate_email else ""
        from urllib.parse import quote

        url = f"https://api.mymemory.translated.net/get?q={quote(prompt)}&langpair=id|en{email}"
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.get(url)
        data = response.json()
        translated = (data.get("responseData") or {}).get("translatedText") or prompt
    except Exception as exc:
        logger.warn(f"[imagine] Translate failed, using original prompt: {exc}")
    from src.api.techgrapple import generate_techgrapple

    buffer = b""
    try:
        buffer = await generate_techgrapple(translated)
        if len(buffer) < 1000:
            raise RuntimeError("Hasil terlalu kecil")
    except Exception as exc:
        logger.warn(f"[imagine] Techgrapple gagal, fallback ke Pollinations: {exc}")
        buffer = await _generate_flux(translated)
    if len(buffer) < 1000:
        raise RuntimeError("Gambar hasil generate invalid.")
    return buffer


async def _generate_flux(prompt: str, retries: int = 2) -> bytes:
    from urllib.parse import quote

    last_error = None
    for attempt in range(retries + 1):
        try:
            seed = int.from_bytes(__import__("os").urandom(3), "big") % 1000000
            url = (
                f"https://image.pollinations.ai/prompt/{quote(prompt)}"
                f"?width=1024&height=768&model=flux&seed={seed}&nologo=true"
            )
            buffer = await fetch_buffer(
                url,
                {"timeout": 60000, "headers": {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36"}},
            )
            if len(buffer) < 1000:
                raise RuntimeError("NO_IMAGE_BUFFER: Hasil generate terlalu kecil / invalid")
            return buffer
        except Exception as exc:
            last_error = exc
            if attempt < retries:
                await __import__("asyncio").sleep(2)
    raise last_error or RuntimeError("Pollinations failed")


async def tourl(buffer: bytes, mimetype: str = "application/octet-stream") -> str:
    return await upload_to_url(buffer, mimetype)

async def tiktok(url: str) -> dict:
    """TikWM downloader matching the mediaApi.tiktok response shape."""
    import asyncio
    base = "https://www.tikwm.com"
    def absolute(value):
        return base + value if value and str(value).startswith("/") else value
    result = None
    headers = {"User-Agent": "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 Chrome/120.0.0.0 Mobile Safari/537.36"}
    async with httpx.AsyncClient(timeout=25, follow_redirects=True) as client:
        for attempt in range(3):
            response = await client.get(f"{base}/api/", params={"url": url}, headers=headers)
            result = response.json()
            if result and result.get("code") == 0 and result.get("data"):
                break
            if attempt < 2:
                await asyncio.sleep(1.5)
    if not result or result.get("code") != 0 or not result.get("data"):
        raise RuntimeError((result or {}).get("msg") or "Failed to download TikTok.")
    data = result["data"]
    media = absolute(data.get("play")) or absolute(data.get("hdplay"))
    if not media:
        raise RuntimeError("Video TikTok tidak ditemukan (kemungkinan postingan slideshow/foto).")
    author = data.get("author") or {}
    return {"title": data.get("title") or "", "author": author.get("nickname") or author.get("unique_id") or "",
            "duration": data.get("duration"), "format": "mp4", "media": media,
            "cover": absolute(data.get("cover")), "size": data.get("size") or "unknown"}

# Keep a single import surface equivalent to MD mediaApi.
async def ytdl(url, format="mp4", on_progress=None):
    from src.api.youtube import yt_download
    return await yt_download(url, format, on_progress)

async def ytplay(query, on_progress=None):
    from src.api.youtube import youtube_play
    return await youtube_play(query, on_progress)

removebg = remove_bg
