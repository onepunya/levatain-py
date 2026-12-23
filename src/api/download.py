import asyncio
import base64
import json
import re
from urllib.parse import urlparse

import httpx
from bs4 import BeautifulSoup

UA = (
    "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/137.0.0.0 Mobile Safari/537.36"
)


async def tiktok_download(url: str) -> dict:
    tikwm = "https://www.tikwm.com"

    def absolute(value):
        if value and str(value).startswith("/"):
            return tikwm + str(value)
        return value

    last = {}
    async with httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
        for attempt in range(3):
            response = await client.get(
                f"{tikwm}/api/",
                params={"url": url},
                headers={"User-Agent": "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 Chrome/120.0.0.0 Mobile Safari/537.36"},
            )
            last = response.json()
            if last.get("code") == 0 and last.get("data"):
                break
            if attempt < 2:
                await asyncio.sleep(1.5)
    if last.get("code") != 0 or not last.get("data"):
        raise RuntimeError(last.get("msg") or "Failed to download TikTok.")
    data = last["data"]
    media = absolute(data.get("play")) or absolute(data.get("hdplay"))
    if not media:
        raise RuntimeError("Video TikTok tidak ditemukan (kemungkinan postingan slideshow/foto).")
    author = data.get("author") or {}
    return {
        "title": data.get("title") or "",
        "author": author.get("nickname") or author.get("unique_id") or "",
        "duration": data.get("duration"),
        "format": "mp4",
        "media": media,
        "cover": absolute(data.get("cover")),
        "size": data.get("size") or "unknown",
    }


async def instagram_download(url: str) -> list[dict]:
    async with httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
        response = await client.post(
            "https://api.downloadgram.org/media",
            headers={
                "accept": "*/*",
                "content-type": "application/x-www-form-urlencoded",
                "referer": "https://downloadgram.org/",
                "user-agent": UA,
            },
            data={"url": url, "v": "3", "lang": "en"},
        )
    if response.status_code >= 400:
        raise RuntimeError(f"Failed to reach server (Status: {response.status_code})")
    items: list[dict] = []
    seen: set[str] = set()
    for match in re.finditer(r"https://cdn\.downloadgram\.org/\?token=([A-Za-z0-9\-_]+\.[A-Za-z0-9\-_]+\.[A-Za-z0-9\-_]+)", response.text):
        full_url, token = match.group(0), match.group(1)
        try:
            payload_b64 = token.split(".")[1]
            payload_b64 += "=" * (-len(payload_b64) % 4)
            payload = json.loads(base64.urlsafe_b64decode(payload_b64).decode("utf-8"))
        except Exception:
            continue
        filename = payload.get("filename")
        if filename and filename not in seen:
            seen.add(filename)
            items.append({"url": full_url, "type": "video" if filename.endswith(".mp4") else "image"})
    if not items:
        raise RuntimeError("Media not found. Ensure the URL is correct and the account is not private.")
    return items


async def facebook_download(url: str) -> dict:
    async with httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
        response = await client.post(
            "https://fget.io/process",
            headers={
                "accept": "*/*",
                "hx-request": "true",
                "hx-target": "target",
                "origin": "https://fget.io",
                "referer": "https://fget.io/id",
                "user-agent": UA,
            },
            data={"id": url, "locale": "id"},
        )
    if response.status_code >= 400:
        raise RuntimeError(f"Server rejected request ({response.status_code})")
    soup = BeautifulSoup(response.text, "html.parser")
    title_el = soup.select_one(".result-title")
    thumb_el = soup.select_one(".result-thumbnail img")
    hd_el = soup.select_one("a.download-result.hd")
    sd_el = soup.select_one("a.download-result.sd")
    audio_el = soup.select_one("a.download-result.mp3, a.mp3")
    hd = (hd_el.get("href") if hd_el else "") or ""
    sd = (sd_el.get("href") if sd_el else "") or ""
    if not hd and not sd:
        raise RuntimeError("Video link not found or private.")
    return {
        "title": title_el.get_text(strip=True) if title_el else "-",
        "thumbnail": thumb_el.get("src") if thumb_el else "",
        "video": hd or sd,
        "hd": hd,
        "sd": sd,
        "audio": audio_el.get("href") if audio_el else "",
    }


async def twitter_download(url: str) -> dict:
    async with httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
        response = await client.post(
            "https://twmate.com/en2/twitter-photo-downloader/",
            headers={
                "accept": "*/*",
                "content-type": "application/x-www-form-urlencoded; charset=UTF-8",
                "origin": "https://twmate.com",
                "referer": "https://twmate.com/en2/twitter-photo-downloader/",
                "user-agent": UA,
                "x-requested-with": "XMLHttpRequest",
            },
            data={"page": url, "ftype": "all", "ajax": "1"},
        )
    soup = BeautifulSoup(response.text, "html.parser")
    row = soup.select_one(".files-table tbody tr")
    if row is not None:
        link = row.select_one("a.btn-dl")
        href = link.get("href") if link else None
        if not href:
            raise RuntimeError("Video link not found.")
        title_el = soup.select_one(".video-info h4")
        return {"type": "video", "title": title_el.get_text(strip=True) if title_el else "Twitter Video", "links": [href]}
    cards = soup.select(".card.icard")
    if cards:
        links = []
        for card in cards:
            link = card.select_one("a.btn-dl")
            if link and link.get("href"):
                links.append(link.get("href"))
        if not links:
            raise RuntimeError("Photo link not found.")
        return {"type": "photo", "title": "Twitter Photo", "links": links}
    raise RuntimeError("Media not found. Ensure the URL is valid and the tweet is public.")


async def threads_download(url: str) -> dict:
    async with httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
        response = await client.post(
            "https://www.threadsdl.app/api/threads",
            headers={
                "accept": "*/*",
                "accept-language": "id-ID,id;q=0.9,en-US;q=0.8,en;q=0.7",
                "content-type": "application/json",
                "origin": "https://www.threadsdl.app",
                "referer": "https://www.threadsdl.app/id/",
                "user-agent": UA,
            },
            json={"url": url},
        )
    if response.status_code >= 400:
        raise RuntimeError(f"Failed to reach server (Status: {response.status_code})")
    data = response.json()
    medias = (data or {}).get("medias") or []
    if not medias:
        raise RuntimeError("Media not found or invalid URL")
    items = []
    for item in medias:
        videos = item.get("videos") or []
        images = item.get("images") or []
        media_url = ""
        is_video = False
        if videos:
            media_url = videos[0].get("url") or ""
            is_video = True
        elif images:
            media_url = (images[0].get("url") if isinstance(images[0], dict) else images[0]) or ""
        if media_url:
            items.append({"url": media_url, "type": "video" if is_video else "image"})
    if not items:
        raise RuntimeError("Media not found or invalid URL")
    return {
        "username": data.get("username") or "user",
        "text": data.get("text") or "",
        "items": items,
    }


async def snackvideo_download(url: str) -> str:
    async with httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
        response = await client.post(
            "https://dvsnackvideo.com/download.php",
            headers={
                "accept": "*/*",
                "origin": "https://dvsnackvideo.com",
                "referer": "https://dvsnackvideo.com/id/",
                "user-agent": UA,
            },
            files={"url": (None, url), "locale": (None, "id"), "type": (None, "video"), "service": (None, "snackvideo")},
        )
    if response.status_code >= 400:
        raise RuntimeError(f"Server DV SnackVideo error (Status: {response.status_code})")
    html = response.text
    hd = re.search(r'data-url="([^"]+)"[^>]*>Download Without Watermark \[HD\]', html, re.I)
    normal = re.search(r'data-url="([^"]+)"[^>]*>Download Without Watermark', html, re.I)
    video_url = (hd.group(1) if hd else normal.group(1) if normal else None)
    if not video_url:
        raise RuntimeError("Failed to find video link on the page.")
    return video_url.replace("&amp;", "&")


async def search_wallhaven(query: str) -> list[dict]:
    q = str(query or "").strip() or "anime"
    async with httpx.AsyncClient(timeout=20, follow_redirects=True) as client:
        response = await client.get(
            "https://wallhaven.cc/api/v1/search",
            params={"q": q, "categories": "010", "purity": "100"},
            headers={"User-Agent": UA, "Accept": "application/json"},
        )
    if response.status_code >= 400:
        raise RuntimeError(f"HTTP {response.status_code}")
    data = (response.json() or {}).get("data") or []
    out = []
    for item in data:
        thumbs = item.get("thumbs") or {}
        out.append(
            {
                "id": item.get("id"),
                "resolution": item.get("resolution"),
                "thumb_url": thumbs.get("large") or thumbs.get("original") or "",
                "hd_url": item.get("path"),
                "page_url": item.get("url"),
            }
        )
    return out
