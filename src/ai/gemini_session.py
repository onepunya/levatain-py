"""Sesi web Gemini memakai GEMINI_COOKIE (port gemini-session.js)."""
import asyncio
import hashlib
import json
import os
import random
import re
import time
from urllib.parse import urljoin, urlparse

import httpx

from src.config import BASE_DIR
from src.util.logger import logger

BASE = "https://gemini.google.com"
STREAM_URL = BASE + "/_/BardChatUi/data/assistant.lamda.BardFrontendService/StreamGenerate"
USER_AGENT = (
    "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/137.0.0.0 Mobile Safari/537.36"
)
FALLBACK_BL = "boq_gemini-web-uiserver_20261113.11_p0"
FALLBACK_SID = "-4966488158871472830"
TTL = 6 * 60 * 60
CACHE_FILE = BASE_DIR / ".levatain" / "gemini-session.json"
LANG = "id-ID,id;q=0.9,en-US;q=0.8,en;q=0.7"

_memory = None
_lock = asyncio.Lock()
_counter = random.randint(100000, 999999)


class GeminiError(RuntimeError):
    def __init__(self, message: str, retryable: bool = False):
        super().__init__(message)
        self.retryable = retryable


async def _request(method: str, url: str, headers: dict, data=None, timeout: float = 30) -> httpx.Response:
    # Default IPv4, sama seperti GEMINI_IP_FAMILY di MD.
    local = "0.0.0.0" if os.environ.get("GEMINI_IP_FAMILY", "4") == "4" else None
    transport = httpx.AsyncHTTPTransport(local_address=local)
    headers = dict(headers)
    async with httpx.AsyncClient(transport=transport, timeout=timeout) as client:
        for _ in range(6):
            response = await client.request(method, url, headers=headers, data=data)
            location = response.headers.get("location")
            if response.status_code not in (301, 302, 303, 307, 308) or not location:
                return response
            url = urljoin(url, location)
            host = urlparse(url).hostname or ""
            if host != "google.com" and not host.endswith(".google.com"):
                headers.pop("cookie", None)
            if response.status_code in (301, 302, 303) and method == "POST":
                method, data = "GET", None
                headers.pop("content-type", None)
    raise GeminiError("Terlalu banyak redirect")


async def get_session(cookie: str, force: bool = False) -> dict:
    global _memory
    key = hashlib.sha256(cookie.encode()).hexdigest()[:16]

    def fresh(s):
        return bool(s) and s.get("key") == key and s.get("snlm0e") and time.time() - s.get("fetched_at", 0) < TTL

    async with _lock:
        if not force:
            if fresh(_memory):
                return _memory
            try:
                cached = json.loads(CACHE_FILE.read_text())
                if fresh(cached):
                    _memory = cached
                    return cached
            except (OSError, ValueError):
                pass
        response = await _request(
            "GET", BASE + "/app",
            {"cookie": cookie, "user-agent": USER_AGENT, "accept": "text/html,*/*;q=0.8", "accept-language": LANG},
        )
        if response.status_code >= 400:
            raise GeminiError(f"Handshake HTTP {response.status_code}")

        def pick(pattern):
            match = re.search(pattern, response.text)
            return match.group(1) if match else ""

        token = pick(r'"SNlM0e":"([^"]+)"')
        if not token:
            raise GeminiError("Token SNlM0e tidak ditemukan (cookie kedaluwarsa / belum login)")
        _memory = {
            "key": key,
            "snlm0e": token,
            "bl": pick(r'"cfb2h":"([^"]+)"') or pick(r'"bl":"([^"]+)"') or FALLBACK_BL,
            "sid": pick(r'"FdrFJe":"([^"]+)"') or FALLBACK_SID,
            "fetched_at": time.time(),
        }
        try:
            CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
            CACHE_FILE.touch(mode=0o600, exist_ok=True)
            CACHE_FILE.write_text(json.dumps(_memory))
        except OSError:
            pass
        return _memory


def _invalidate() -> None:
    global _memory
    _memory = None
    CACHE_FILE.unlink(missing_ok=True)


def parse_stream(raw: str) -> str:
    best = ""
    for line in str(raw or "").split("\n"):
        line = line.strip()
        if not line.startswith("[") or '"wrb.fr"' not in line:
            continue
        try:
            for item in json.loads(line):
                if not (isinstance(item, list) and len(item) > 2 and item[0] == "wrb.fr" and isinstance(item[2], str)):
                    continue
                inner = json.loads(item[2])
                candidates = inner[4] if len(inner) > 4 and isinstance(inner[4], list) else []
                for candidate in candidates:
                    try:
                        text = candidate[1][0]
                    except (IndexError, TypeError, KeyError):
                        continue
                    if isinstance(text, str) and len(text) > len(best):
                        best = text
        except (ValueError, TypeError):
            continue
    return re.sub(r"\n*https?://googleusercontent\.com/\w+_content/\S+", "", best).strip()


async def _once(cookie: str, session: dict | None, prompt: str, files: list | None) -> str:
    global _counter
    _counter += 100000
    session = session or {}
    params = httpx.QueryParams(
        {"bl": session.get("bl", FALLBACK_BL), "f.sid": session.get("sid", FALLBACK_SID),
         "hl": "id", "_reqid": str(_counter), "rt": "c"}
    )
    inner = [[prompt, 0, None, files or None, None, None, 0], ["id"], ["", "", "", None, None, None, None, None, None, ""]]
    data = {"f.req": json.dumps([None, json.dumps(inner)])}
    if session.get("snlm0e"):
        data["at"] = session["snlm0e"]
    response = await _request(
        "POST", f"{STREAM_URL}?{params}",
        {
            "accept": "*/*", "accept-language": LANG, "origin": BASE, "referer": BASE + "/",
            "content-type": "application/x-www-form-urlencoded;charset=UTF-8",
            "user-agent": USER_AGENT, "x-same-domain": "1", "cookie": cookie,
        },
        data=data,
        timeout=max(30, float(os.environ.get("LLM_TIMEOUT_MS") or 180000) / 1000),
    )
    if response.status_code in (402, 429):
        raise GeminiError("Rate limit tercapai.")
    if response.status_code >= 400:
        raise GeminiError(f"HTTP {response.status_code}", response.status_code in (400, 401, 403))
    text = parse_stream(response.text)
    if not text:
        raise GeminiError("Gemini tidak mengembalikan teks", True)
    return text


async def generate(cookie: str, prompt: str, files: list | None = None) -> str:
    for attempt in range(2):
        session = None
        try:
            session = await get_session(cookie, attempt > 0)
        except (GeminiError, httpx.HTTPError) as exc:
            logger.warn(f"[gemini] handshake gagal ({exc}), pakai mode lama")
        try:
            return await _once(cookie, session, prompt, files)
        except GeminiError as exc:
            if attempt or not exc.retryable:
                raise
            _invalidate()
