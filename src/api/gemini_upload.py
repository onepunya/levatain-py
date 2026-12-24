"""Upload image to Gemini push storage (port of MD gemini-upload.js)."""
from __future__ import annotations

import re

import httpx

from src.config import config_ref

UPLOAD_URL = "https://push.clients6.google.com/upload/"
TENANT_ID = "bard-storage"
USER_AGENT = (
    "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/137.0.0.0 Mobile Safari/537.36"
)


def _cookie() -> str:
    return (config_ref().gemini_cookie or "").strip()


def _push_id() -> str:
    return (config_ref().gemini_push_id or "feeds/mcudyrk2a4khkz").strip()


def safe_file_name(name: str) -> str:
    cleaned = re.sub(r"[^\w.\-]+", "_", str(name or "image.jpg"))[:60]
    return cleaned or "image.jpg"


def _headers(cookie: str) -> dict:
    return {
        "cookie": cookie,
        "origin": "https://gemini.google.com",
        "referer": "https://gemini.google.com/",
        "accept-language": "id-ID,id;q=0.9,en-US;q=0.8,en;q=0.7",
        "push-id": _push_id(),
        "x-tenant-id": TENANT_ID,
        "user-agent": USER_AGENT,
    }


async def upload_gemini_image(buffer: bytes, filename: str = "image.jpg", cookie: str | None = None) -> str:
    cookie = (cookie or _cookie()).strip()
    if not cookie:
        raise RuntimeError("GEMINI_COOKIE is empty in .env")
    name = safe_file_name(filename)
    headers = _headers(cookie)
    async with httpx.AsyncClient(timeout=90, follow_redirects=True) as client:
        start = await client.post(
            UPLOAD_URL,
            headers={
                **headers,
                "content-type": "application/x-www-form-urlencoded;charset=utf-8",
                "x-goog-upload-command": "start",
                "x-goog-upload-protocol": "resumable",
                "x-goog-upload-header-content-length": str(len(buffer)),
            },
            content=f"File name: {name}",
        )
        upload_url = start.headers.get("x-goog-upload-url")
        if start.status_code >= 400 or not upload_url:
            detail = (start.text or "").replace("\n", " ")[:160]
            raise RuntimeError(f"Upload start failed ({start.status_code}){': ' + detail if detail else ''}")
        done = await client.post(
            upload_url,
            headers={
                **headers,
                "content-type": "application/x-www-form-urlencoded;charset=utf-8",
                "x-goog-upload-command": "upload, finalize",
                "x-goog-upload-offset": "0",
            },
            content=buffer,
        )
        text = (done.text or "").strip()
        if done.status_code >= 400 or not text.startswith("/contrib_service/"):
            raise RuntimeError(f"Upload failed ({done.status_code}): {text[:160]}")
        return text
