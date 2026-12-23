import asyncio
import json
import time
from pathlib import Path

from src.config import config_ref

MAX_HISTORY = 30
FOLD_AT = 24
FOLD_COUNT = 12
_folding: set[str] = set()
_lock = asyncio.Lock()
_cache: dict | None = None


def _path() -> Path:
    return config_ref().database_path.parent / "ai_memory.json"


def _default() -> dict:
    return {"history": {}, "users": {}, "summaries": {}}


async def _load() -> dict:
    global _cache
    if _cache is not None:
        return _cache
    path = _path()
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                data.setdefault("history", {})
                data.setdefault("users", {})
                data.setdefault("summaries", {})
                _cache = data
                return _cache
        except Exception:
            pass
    _cache = _default()
    return _cache


async def _save() -> None:
    if _cache is None:
        return
    path = _path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(_cache, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(path)


async def get_history(primary_id: str) -> list[dict]:
    async with _lock:
        data = await _load()
        return list((data["history"].get(primary_id) or []))


async def add_messages(primary_id: str, *messages: dict) -> None:
    async with _lock:
        data = await _load()
        history = data["history"].setdefault(primary_id, [])
        for item in messages:
            history.append({"role": item["role"], "content": item["content"], "at": int(time.time() * 1000)})
        if len(history) > MAX_HISTORY:
            del history[: len(history) - MAX_HISTORY]
        await _save()


async def clear_history(primary_id: str) -> None:
    async with _lock:
        data = await _load()
        data["history"].pop(primary_id, None)
        data.setdefault("summaries", {}).pop(primary_id, None)
        await _save()


async def get_user_memory(primary_id: str) -> dict:
    async with _lock:
        data = await _load()
        return dict(data["users"].get(primary_id) or {})


async def set_user_memory(primary_id: str, key: str, value: str) -> None:
    async with _lock:
        data = await _load()
        data["users"].setdefault(primary_id, {})[str(key)] = str(value)
        await _save()


async def clear_user_memory(primary_id: str) -> None:
    async with _lock:
        data = await _load()
        data["users"].pop(primary_id, None)
        await _save()


async def reset_memory_cache() -> None:
    global _cache
    async with _lock:
        _cache = None
        await _load()


async def get_summary(primary_id: str) -> str:
    async with _lock:
        data = await _load()
        return data.setdefault("summaries", {}).get(primary_id, "")


async def fold_history(primary_id: str, summarize) -> bool:
    async with _lock:
        data = await _load()
        history = data["history"].get(primary_id) or []
        if len(history) < FOLD_AT or primary_id in _folding:
            return False
        old = [dict(item) for item in history[:FOLD_COUNT]]
        previous = data.setdefault("summaries", {}).get(primary_id, "")
        _folding.add(primary_id)
    try:
        merged = str(await summarize(previous, old) or "").strip()[:900]
        async with _lock:
            data = await _load()
            history = data["history"].get(primary_id) or []
            if not merged or history[:FOLD_COUNT] != old:
                return False
            del history[:FOLD_COUNT]
            data["summaries"][primary_id] = merged
            await _save()
        return True
    finally:
        _folding.discard(primary_id)
