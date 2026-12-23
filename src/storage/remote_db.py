"""GitHub-backed remote database (port of MD remoteDb.js)."""
from __future__ import annotations

import base64
import json
from datetime import datetime, timezone

import httpx

from src.config import config_ref
from src.util.logger import logger

GITHUB_API = "https://api.github.com"


def _enabled() -> bool:
    s = config_ref()
    return bool(s.github_token and s.github_repo)


def _headers() -> dict:
    s = config_ref()
    return {
        "Authorization": f"Bearer {s.github_token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "Levatain-PY",
    }


def _contents_url() -> str:
    s = config_ref()
    path = (s.github_db_path or "database/db.json").lstrip("/")
    return f"{GITHUB_API}/repos/{s.github_repo}/contents/{path}"


async def fetch_remote_db() -> dict | None:
    if not _enabled():
        return None
    try:
        async with httpx.AsyncClient(timeout=60) as client:
            res = await client.get(_contents_url(), headers=_headers())
        if res.status_code == 404:
            logger.info("[RemoteDB] File not found on GitHub yet (will be created on first save).")
            return None
        if res.status_code >= 400:
            raise RuntimeError(f"GitHub API {res.status_code}: {res.text[:200]}")
        data = res.json()
        content = data.get("content")
        if not content:
            logger.warn("[RemoteDB] Empty content from GitHub.")
            return None
        raw = base64.b64decode(content.replace("\n", "")).decode("utf-8")
        parsed = json.loads(raw)
        logger.success("[RemoteDB] Loaded database from GitHub.")
        return {"data": parsed, "sha": data.get("sha")}
    except Exception as exc:
        logger.error(f"[RemoteDB] Fetch failed: {exc}")
        return None


async def push_remote_db(db: dict, known_sha: str | None = None) -> bool:
    if not _enabled() or not db:
        return False
    try:
        sha = known_sha
        if not sha:
            current = await fetch_remote_db()
            sha = (current or {}).get("sha")
        content = base64.b64encode(json.dumps(db, ensure_ascii=False, indent=2).encode("utf-8")).decode("ascii")
        body = {
            "message": f"chore(db): sync database {datetime.now(timezone.utc).isoformat()}",
            "content": content,
        }
        if sha:
            body["sha"] = sha
        async with httpx.AsyncClient(timeout=60) as client:
            res = await client.put(_contents_url(), headers={**_headers(), "Content-Type": "application/json"}, json=body)
        if res.status_code >= 400:
            raise RuntimeError(f"GitHub API {res.status_code}: {res.text[:200]}")
        logger.success("[RemoteDB] Pushed database to GitHub.")
        return True
    except Exception as exc:
        logger.error(f"[RemoteDB] Push failed: {exc}")
        return False
