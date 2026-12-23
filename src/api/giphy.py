"""Giphy sticker search used for mood stickers and related tools."""

from __future__ import annotations

import random

import httpx

from src.config import config_ref
from src.util.logger import logger
from src.util.utils import fetch_buffer

UA = "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36"


async def scrape_giphy_stickers(query: str, limit: int = 25) -> list[dict]:
    key = (config_ref().giphy_api_key or "").strip()
    if not key:
        logger.warn("[giphy] GIPHY_API_KEY is not set")
        return []
    q = httpx.QueryParams({"api_key": key, "q": query.lower().strip(), "limit": str(limit)})
    url = f"https://api.giphy.com/v1/stickers/search?{q}"
    try:
        async with httpx.AsyncClient(timeout=15, headers={"User-Agent": UA}) as client:
            response = await client.get(url)
            response.raise_for_status()
            data = response.json()
    except Exception as exc:
        logger.error(f'[giphy] API request failed ("{query}"): {exc}')
        return []
    results = []
    for item in data.get("data") or []:
        images = item.get("images") or {}
        original = images.get("original") or {}
        gif_url = original.get("url")
        if not gif_url:
            continue
        results.append(
            {
                "id": item.get("id"),
                "title": item.get("title") or "No Title",
                "gifUrl": gif_url,
                "pageUrl": item.get("url") or "",
            }
        )
    return results


async def get_random_mood_sticker(mood: str) -> bytes | None:
    results = await scrape_giphy_stickers(mood)
    if not results:
        return None
    chosen = random.choice(results)
    try:
        return await fetch_buffer(chosen["gifUrl"], {"timeout": 20000, "headers": {"User-Agent": UA}})
    except Exception as exc:
        logger.warn(f"[giphy] download failed: {exc}")
        return None
