"""Adult video download via Dirpy (port of MD porndl.js)."""

from __future__ import annotations

import asyncio
import re
from html import unescape
from urllib.parse import urljoin

import httpx

from src.core.plugin import plugin
from src.wa.messages import msg

BASE = "https://dirpy.com"
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"


class DirpyError(RuntimeError):
    def __init__(self, code: str, message: str, status=None):
        super().__init__(message)
        self.code = code
        self.status = status
        self.name = "DirpyError"


def _attrs(tag: str) -> dict:
    out = {}
    body = re.sub(r"^<[\w-]+", "", tag)
    body = re.sub(r"/?>$", "", body)
    for m in re.finditer(
        r"""([^\s"'=<>/]+)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'>]+)))?""", body
    ):
        out[m.group(1).lower()] = unescape(m.group(2) or m.group(3) or m.group(4) or "")
    return out


def _find_tags(html: str, name: str):
    pattern = re.compile(rf"<{name}(?:\s(?:\"[^\"]*\"|'[^']*'|[^'\">])*)?>", re.I)
    return [
        {"attr": _attrs(m.group(0)), "index": m.start(), "raw": m.group(0)}
        for m in pattern.finditer(html)
    ]


async def download(url: str, type: str = "video") -> dict:
    if not url:
        raise DirpyError("NO_URL", "URL kosong")
    headers = {"User-Agent": UA, "Accept": "text/html,application/xhtml+xml"}
    async with httpx.AsyncClient(
        timeout=90, follow_redirects=True, headers=headers
    ) as client:
        # Resolve via Dirpy share form
        page = await client.get(f"{BASE}/", params={"url": url})
        html = page.text
        # Try API-style endpoints used by Dirpy studio
        # Fallback: scrape download form if present
        form = None
        for tag in _find_tags(html, "form"):
            if (
                tag["attr"].get("id") == "downloadForm"
                or "download" in (tag["attr"].get("action") or "").lower()
            ):
                form = tag
                break
        # Direct status/download flow via POST /studio when panel exists
        csrf = None
        m = re.search(r'name=["\']csrf_token["\']\s+value=["\']([^"\']+)', html)
        if m:
            csrf = m.group(1)
        # Attempt studio submit
        data = {
            "url": url,
            "file_type": type,
            "csrf_token": csrf or "",
        }
        begin = await client.post(f"{BASE}/studio", data=data)
        try:
            payload = begin.json()
        except Exception:
            payload = {}
        request_id = payload.get("request_id")
        if not request_id:
            # Try parse location / alternate
            loc = begin.headers.get("location")
            if loc and loc.startswith("http"):
                return {
                    "url": loc,
                    "title": "",
                    "quality": "auto",
                    "fileName": "video.mp4" if type == "video" else "audio.mp3",
                    "mimetype": "video/mp4" if type == "video" else "audio/mpeg",
                }
            raise DirpyError("BAD_RESPONSE", "Dirpy tidak mengembalikan ID proses.")

        for _ in range(40):
            status = await client.post(
                f"{BASE}/download/status",
                data={"request_id": request_id, "csrf_token": csrf or ""},
            )
            try:
                js = status.json()
            except Exception:
                js = {}
            state = str(js.get("file_status") or "").upper()
            if state == "COMPLETE":
                break
            if state and state not in (
                "PROCESSING",
                "PENDING",
                "QUEUED",
                "WAITING",
                "STARTED",
                "",
            ):
                raise DirpyError(
                    "JOB_FAILED", js.get("message") or "Konversi Dirpy gagal."
                )
            await asyncio.sleep(2)
        else:
            raise DirpyError("TIMEOUT", "Timeout menunggu Dirpy.")

        file_res = await client.post(
            f"{BASE}/download/file",
            data={
                "request_id": request_id,
                "csrf_token": csrf or "",
                "file_type": type,
            },
        )
        location = file_res.headers.get("location")
        if not location:
            try:
                js = file_res.json()
                location = js.get("url") or js.get("download_url") or js.get("location")
            except Exception:
                location = None
        if not location:
            raise DirpyError("NO_DOWNLOAD_LINK", "Dirpy tidak memberi tautan unduhan.")
        link = urljoin(BASE, location)
        if not link.startswith("https://"):
            raise DirpyError("UNSAFE_URL", "Tautan unduhan tidak aman.")
        return {
            "url": link,
            "title": "",
            "quality": "MP4" if type == "video" else "MP3",
            "fileName": "video.mp4" if type == "video" else "audio.mp3",
            "mimetype": "video/mp4" if type == "video" else "audio/mpeg",
        }


async def run(sock, ctx):
    url = ctx.raw_args.strip()
    if not url:
        try:
            await ctx.reply(msg("need.url.porn"))
        except Exception:
            await ctx.reply("❌ Kirim URL video dewasa yang didukung.")
        return
    await ctx.typing()
    try:
        await ctx.reply(msg("wait.video_info"))
    except Exception:
        await ctx.reply("⏳ Mengambil info video…")
    try:
        data = await download(url, type="video")
        if not data.get("url"):
            await ctx.reply(msg("fail.link"))
            return
        caption_parts = []
        if data.get("title"):
            caption_parts.append(f"🎬 *{data['title']}*")
        if data.get("quality"):
            caption_parts.append(f"📊 *Quality:* {data['quality']}")
        caption = "\n".join(caption_parts)
        await ctx.reply(
            {
                "video": data["url"],
                "mimetype": data.get("mimetype") or "video/mp4",
                "filename": data.get("fileName") or "video.mp4",
                "caption": caption,
            }
        )
    except Exception as exc:
        await ctx.reply(msg("fail.generic", {"msg": str(exc)}))


PLUGIN = (
    plugin("porn")
    .in_("download")
    .desc("Download video from supported adult sites")
    .prefix_only()
    .signal(
        "User asks for adult video download links",
        ["porn url video dewasa", "download video porno ini"],
    )
    .run(run)
)
