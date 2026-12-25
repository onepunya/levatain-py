import asyncio
import json
import re
import tempfile
import time
import logging
from pathlib import Path
from urllib.parse import urljoin

import httpx

from src.api import ytdl
from src.media.mediaLimit import max_media_bytes
from src.util.logger import logger

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
HUB_BASE = "https://ytdownloaderhub.com"
HUB_HEADERS = {"user-agent": UA, "accept": "*/*", "origin": HUB_BASE, "referer": HUB_BASE + "/"}
MAX_FILE_SIZE = 15 * 1024 * 1024


def _limit() -> int:
    return min(MAX_FILE_SIZE, max_media_bytes())


def extract_video_id(url: str):
    if not url:
        return None
    value = str(url)
    for pattern in (
        r"youtube\.com/shorts/([A-Za-z0-9_-]{11})",
        r"youtu\.be/([A-Za-z0-9_-]{11})",
        r"[?&]v=([A-Za-z0-9_-]{11})",
        r"youtube\.com/(?:embed|live|v)/([A-Za-z0-9_-]{11})",
    ):
        match = re.search(pattern, value)
        if match:
            return match.group(1)
    return None


def _pick_option(options: list, fmt: str) -> dict:
    if fmt == "mp3":
        for opt in options:
            fid = str(opt.get("format_id", "")).lower()
            if fid.startswith("audio:") and (fid.endswith(":mp3") or str(opt.get("ext", "")).lower() == "mp3"):
                return opt
        raise RuntimeError("No mp3 format available")
    videos = [o for o in options if str(o.get("format_id", "")).startswith("video:")]
    if not videos:
        raise RuntimeError("No video format available")
    height = lambda o: o.get("quality_height") or 0
    limit_mb = _limit() / (1024 * 1024)
    fits = [o for o in videos if height(o) <= 720 and float(o.get("filesize_mb") or 0) <= limit_mb]
    return max(fits, key=height) if fits else min(videos, key=height)


async def _hub_json(client: httpx.AsyncClient, method: str, path: str, **kwargs) -> dict:
    response = await client.request(method, HUB_BASE + path, **kwargs)
    try:
        payload = response.json()
    except ValueError:
        raise RuntimeError(f"HTTP {response.status_code}: server did not return JSON") from None
    if response.status_code >= 400 or not payload.get("ok"):
        raise RuntimeError(payload.get("error") or f"HTTP {response.status_code}")
    return payload


async def hub_download_link(video_url: str, fmt: str, poll_seconds: float = 3.0, max_wait: float = 240.0) -> dict:
    async with httpx.AsyncClient(timeout=120, follow_redirects=True, headers=HUB_HEADERS) as client:
        info = await _hub_json(client, "POST", "/api/info", json={"url": video_url})
        option = _pick_option(info.get("options") or [], fmt)
        started = await _hub_json(
            client, "POST", "/api/download", json={"url": video_url, "format_id": option["format_id"]}
        )
        job_id = str((started.get("job") or {}).get("id", ""))
        if not re.fullmatch(r"[a-f0-9]{32}", job_id):
            raise RuntimeError("Server returned an invalid job id")
        deadline = time.monotonic() + max_wait
        while True:
            job = (await _hub_json(client, "GET", f"/api/jobs/{job_id}")).get("job") or {}
            status = job.get("status")
            if status == "completed":
                break
            if status in ("error", "failed", "cancelled"):
                raise RuntimeError(job.get("error") or f"Download {status}")
            if time.monotonic() > deadline:
                raise RuntimeError("Timed out waiting for the download job")
            await asyncio.sleep(poll_seconds)
    download_url = str(job.get("download_url") or "")
    if not download_url:
        raise RuntimeError("Server did not return a download URL")
    return {
        "title": info.get("title") or "YouTube",
        "thumbnail": info.get("thumbnail"),
        "download_url": urljoin(HUB_BASE, download_url),
        "backend": "ytdownloaderhub",
    }


async def youtube_html_search(query: str) -> list[dict]:
    async with httpx.AsyncClient(timeout=20, follow_redirects=True) as client:
        response = await client.get(
            "https://www.youtube.com/results",
            params={"search_query": query},
            headers={"accept-language": "en-US,en;q=0.9", "user-agent": UA},
        )
    html = response.text
    match = re.search(r"var ytInitialData = (\{.*?\});", html, re.S) or re.search(
        r"var ytInitialData\s*=\s*(\{.*?\});\s*var", html, re.S
    )
    if not match:
        raise RuntimeError("Failed to parse YouTube search data")
    data = json.loads(match.group(1))
    contents = None
    try:
        contents = (
            data["contents"]["twoColumnSearchResultsRenderer"]["primaryContents"]["sectionListRenderer"]["contents"][0][
                "itemSectionRenderer"
            ]["contents"]
        )
    except (KeyError, IndexError, TypeError):
        return []
    results = []
    for item in contents:
        video = item.get("videoRenderer")
        if not video:
            continue
        video_id = video.get("videoId")
        if not video_id:
            continue
        results.append(
            {
                "id": video_id,
                "url": f"https://www.youtube.com/watch?v={video_id}",
                "title": ((video.get("title") or {}).get("runs") or [{}])[0].get("text", ""),
                "author": ((video.get("ownerText") or {}).get("runs") or [{}])[0].get("text", ""),
                "duration": (video.get("lengthText") or {}).get("simpleText", ""),
                "thumbnail": f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg",
            }
        )
    return results


async def _yt_dlp_search(query: str, limit: int = 5) -> list[dict]:
    def _extract():
        try:
            from yt_dlp import YoutubeDL
        except ImportError as exc:
            raise RuntimeError("yt-dlp fallback is unavailable") from exc
        options = {
            "quiet": True,
            "no_warnings": True,
            "skip_download": True,
            "extract_flat": "in_playlist",
            "noplaylist": True,
            "socket_timeout": 15,
        }
        with YoutubeDL(options) as ydl:
            info = ydl.extract_info(f"ytsearch{limit}:{query}", download=False)
        results = []
        for item in (info or {}).get("entries") or []:
            if not item:
                continue
            video_id = item.get("id")
            url = item.get("webpage_url") or (f"https://www.youtube.com/watch?v={video_id}" if video_id else None)
            if not url:
                continue
            results.append({
                "id": video_id,
                "url": url,
                "title": item.get("title") or "",
                "author": item.get("channel") or item.get("uploader") or "YouTube",
                "duration": item.get("duration_string") or "-",
                "thumbnail": item.get("thumbnail") or (f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg" if video_id else ""),
                "views": item.get("view_count"),
            })
        return results
    return await asyncio.to_thread(_extract)


async def resolve_video_meta(query: str) -> dict:
    text = str(query or "").strip()
    if re.match(r"^https?://(www\.)?(youtube\.com|youtu\.be)/", text, re.I):
        video_id = extract_video_id(text)
        return {
            "id": video_id,
            "url": text,
            "title": "YouTube",
            "author": "YouTube",
            "duration": "-",
            "thumbnail": f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg" if video_id else "",
        }
    try:
        results = await youtube_html_search(text)
        if results:
            return results[0]
    except Exception as exc:
        logger.warn(f"[yt:search] html scrape failed: {exc}")
    try:
        fallback = await _yt_dlp_search(text, 1)
        if fallback:
            return fallback[0]
    except Exception as exc:
        logger.warn(f"[yt:search] yt-dlp fallback failed: {exc}")
    raise RuntimeError("No results found.")


async def get_download_link(video_url: str, fmt: str) -> dict:
    try:
        return await hub_download_link(video_url, fmt)
    except Exception as exc:
        reason = str(exc) or type(exc).__name__
        logger.warn(f"[yt] ytdownloaderhub failed: {reason}")
        raise RuntimeError(f"Download backend failed: {reason}") from exc


async def _faststart(data: bytes) -> bytes:
    with tempfile.TemporaryDirectory() as tmp:
        src, dst = Path(tmp, "in.mp4"), Path(tmp, "out.mp4")
        src.write_bytes(data)
        try:
            proc = await asyncio.create_subprocess_exec(
                "ffmpeg", "-y", "-i", str(src), "-c", "copy", "-movflags", "+faststart", str(dst),
                stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL,
            )
            if await asyncio.wait_for(proc.wait(), 120) == 0 and dst.stat().st_size:
                return dst.read_bytes()
        except (OSError, asyncio.TimeoutError) as exc:
            logger.warn(f"[yt] faststart skipped: {exc}")
    return data


async def _hub_fetch(youtube_url: str, fmt: str, on_progress=None) -> tuple[dict, bytes]:
    link = await get_download_link(youtube_url, fmt)
    limit = _limit()
    async with httpx.AsyncClient(timeout=120, follow_redirects=True) as client:
        async with client.stream("GET", link["download_url"], headers=HUB_HEADERS) as response:
            if response.status_code >= 400:
                raise RuntimeError(f"Download failed: HTTP {response.status_code}")
            content_type = response.headers.get("content-type", "").lower()
            if "text/html" in content_type or "application/json" in content_type:
                raise RuntimeError(f"Invalid source (response {content_type}, not a media file)")
            total = int(response.headers.get("content-length") or 0)
            if total and total > limit:
                raise RuntimeError(f"File size ({total / 1024 / 1024:.1f}MB) exceeds {limit // (1024 * 1024)}MB limit.")
            chunks = []
            loaded = 0
            async for chunk in response.aiter_bytes(65536):
                loaded += len(chunk)
                if loaded > limit:
                    raise RuntimeError(f"File size exceeds {limit // (1024 * 1024)}MB limit.")
                chunks.append(chunk)
                if on_progress and total > 0:
                    try:
                        await on_progress(min(99, round(loaded / total * 100)))
                    except Exception:
                        pass
    data = b"".join(chunks)
    if not data:
        raise RuntimeError("Failed to download file: empty result.")
    return link, data


async def _to_mp3(data: bytes) -> bytes:
    with tempfile.TemporaryDirectory() as tmp:
        src, dst = Path(tmp, "in.audio"), Path(tmp, "out.mp3")
        src.write_bytes(data)
        proc = await asyncio.create_subprocess_exec(
            "ffmpeg", "-y", "-i", str(src), "-vn", "-b:a", "128k", str(dst),
            stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL,
        )
        try:
            code = await asyncio.wait_for(proc.wait(), 180)
        except asyncio.TimeoutError:
            proc.kill()
            raise RuntimeError("ffmpeg timed out") from None
        if code != 0 or not dst.exists():
            raise RuntimeError("ffmpeg failed to convert to mp3")
        return dst.read_bytes()


async def _ytdl_fetch(youtube_url: str, fmt: str) -> tuple[dict, bytes]:
    info = await asyncio.to_thread(ytdl.get_info, youtube_url)
    limit = _limit()
    if fmt == "mp3":
        chosen = ytdl.pick_format(info, "audio", "128", ext="m4a")
        max_bytes = limit * 3
    else:
        muxed = [f for f in info.get("muxed") or [] if f.get("ext") == "mp4"]
        fits = [f for f in muxed if (f.get("height") or 0) <= 720 and (f.get("size") or 0) <= limit]
        if not fits:
            raise RuntimeError("No mp4 with audio fits the size limit")
        chosen = fits[0]
        max_bytes = limit
    result = await asyncio.to_thread(
        ytdl.download_bytes, chosen["url"], max_bytes=max_bytes, expected_length=chosen.get("size") or 0
    )
    data = result["data"]
    if not data:
        raise RuntimeError("Empty download")
    if fmt == "mp3":
        data = await _to_mp3(data)
    if len(data) > limit:
        raise RuntimeError(f"File size exceeds {limit // (1024 * 1024)}MB limit.")
    return {"title": info.get("title"), "thumbnail": info.get("thumbnail"), "backend": f"ytdl-{info['provider']}"}, data


async def yt_download(youtube_url: str, format_req: str = "mp4", on_progress=None) -> dict:
    fmt = "mp3" if format_req == "mp3" else "mp4"
    try:
        link, data = await _hub_fetch(youtube_url, fmt, on_progress)
    except Exception as exc:
        logger.warn(f"[yt] primary failed, switching to ytdl: {exc}")
        try:
            link, data = await _ytdl_fetch(youtube_url, fmt)
        except Exception as second:
            raise RuntimeError(f"{exc} | ytdl: {second}") from second
    limit = _limit()
    if fmt == "mp4":
        data = await _faststart(data)
        if len(data) > limit:
            raise RuntimeError(f"File size exceeds {limit // (1024 * 1024)}MB limit.")
    return {
        "title": link.get("title") or "YouTube",
        "thumbnail": link.get("thumbnail"),
        "format": fmt,
        "data": data,
        "size": len(data),
        "backend": link.get("backend"),
    }


async def youtube_search(query: str) -> list[dict]:
    try:
        results = await youtube_html_search(query)
        if results:
            return [
                {
                    "title": item["title"],
                    "url": item["url"],
                    "timestamp": item["duration"],
                    "views": None,
                    "author": item["author"],
                    "thumbnail": item["thumbnail"],
                }
                for item in results[:5]
            ]
    except Exception as exc:
        logger.warn(f"[yt:search] scrape failed, fallback yt-dlp: {exc}")
    fallback = await _yt_dlp_search(query, 5)
    if not fallback:
        raise RuntimeError("Video not found.")
    return [
        {
            "title": item["title"],
            "url": item["url"],
            "timestamp": item["duration"],
            "views": item.get("views"),
            "author": item["author"],
            "thumbnail": item["thumbnail"],
        }
        for item in fallback[:5]
    ]


async def youtube_play(query: str, on_progress=None) -> dict:
    video = await resolve_video_meta(query)
    download = await yt_download(video["url"], "mp3", on_progress)
    return {
        "title": download["title"] if download["title"] != "YouTube" else video["title"],
        "channel": video["author"],
        "duration": video["duration"],
        "thumbnail": download.get("thumbnail") or video["thumbnail"],
        "data": download["data"],
        "size": download["size"],
        "source_video": video["url"],
        "backend": download["backend"],
    }
