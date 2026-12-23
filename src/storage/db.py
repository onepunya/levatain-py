import asyncio
import json
import time
from pathlib import Path

from src.config import config_ref
from src.util.logger import logger

_remote_sha: str | None = None

_db: dict | None = None
_dirty = False
_timer: asyncio.Task | None = None


def user_schema(event=None) -> dict:
    pushname = "User"
    if event is not None:
        try:
            pushname = event.Info.Pushname or "User"
        except Exception:
            pushname = "User"
    return {
        "jid": "",
        "lid": "",
        "name": pushname,
        "hit": 0,
        "banned": False,
        "bannedReason": "",
        "lastChat": int(time.time() * 1000),
        "warns": 0,
        "registered": False,
        "username": "",
        "age": 0,
        "province": "",
        "plan": "free",
        "planExpiry": 0,
        "limitUsed": 0,
        "lastLimitReset": 0,
        "lang": "",
    }


def group_schema() -> dict:
    return {
        "welcome": False,
        "antilink": False,
        "antilinkMode": "kick",
        "antilinkWhitelist": [],
        "antispam": False,
        "antitagsw": False,
        "antitoxic": False,
        "antidelete": False,
        "anticall": False,
        "antiforward": False,
        "antimedia": False,
        "mute": False,
        "captcha": False,
        "captchaPending": {},
        "autodl": False,
        "blacklist": [],
        "badwords": [],
        "warns": {},
        "warnMeta": {},
        "afk": {},
        "leftText": "",
        "lastActivity": int(time.time() * 1000),
        "gempa": False,
    }


def settings_schema() -> dict:
    return {
        "maintenance": False,
        "mode": "public",
        "stickerCmds": {},
        "knownGroups": [],
    }


def _db_path() -> Path:
    return config_ref().database_path


def apply_defaults(target: dict, defaults: dict) -> bool:
    changed = False
    for key, value in defaults.items():
        if key not in target:
            target[key] = value
            changed = True
    return changed


async def load_db() -> dict:
    global _db, _remote_sha
    if _db is not None:
        return _db
    path = _db_path()
    # Prefer remote GitHub DB when configured
    try:
        from src.storage import remote_db

        remote = await remote_db.fetch_remote_db()
        if remote and isinstance(remote.get("data"), dict):
            _db = remote["data"]
            _remote_sha = remote.get("sha")
            try:
                path.parent.mkdir(parents=True, exist_ok=True)
                await asyncio.to_thread(
                    path.write_text,
                    json.dumps(_db, ensure_ascii=False, indent=2),
                    "utf-8",
                )
            except Exception:
                pass
    except Exception as exc:
        logger.warn(f"[DB] Remote load skipped: {exc}")
    if _db is None:
        try:
            _db = await asyncio.to_thread(lambda: json.loads(path.read_text(encoding="utf-8")))
        except Exception:
            _db = {"users": {}, "groups": {}, "settings": settings_schema()}
    if not isinstance(_db, dict):
        _db = {"users": {}, "groups": {}, "settings": settings_schema()}
    _db.setdefault("users", {})
    _db.setdefault("groups", {})
    _db.setdefault("settings", settings_schema())
    apply_defaults(_db["settings"], settings_schema())
    return _db


async def _write_local() -> None:
    if _db is None:
        return
    path = _db_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        data = json.dumps(_db, ensure_ascii=False, indent=2)
        await asyncio.to_thread(path.write_text, data, "utf-8")
    except Exception as exc:
        logger.error(f"[DB] Save failed: {exc}")


async def _delayed_write() -> None:
    global _dirty, _timer
    await asyncio.sleep(1.5)
    _timer = None
    if not _dirty or _db is None:
        return
    _dirty = False
    await _write_local()


async def save_db() -> None:
    global _dirty, _timer
    _dirty = True
    if _timer is not None and not _timer.done():
        return
    try:
        loop = asyncio.get_running_loop()
        _timer = loop.create_task(_delayed_write())
    except RuntimeError:
        _dirty = False
        await _write_local()


async def flush_db() -> None:
    global _dirty, _timer, _remote_sha
    if _db is None:
        return
    if _timer is not None and not _timer.done():
        _timer.cancel()
    _timer = None
    _dirty = False
    await _write_local()
    try:
        from src.storage import remote_db

        ok = await remote_db.push_remote_db(_db, _remote_sha)
        if ok:
            # refresh sha after push
            current = await remote_db.fetch_remote_db()
            if current:
                _remote_sha = current.get("sha")
    except Exception as exc:
        logger.warn(f"[DB] Remote push skipped: {exc}")


async def init_db() -> dict:
    global _dirty
    db = await load_db()
    if "self" in db["settings"] and isinstance(db["settings"]["self"], bool):
        if db["settings"]["self"]:
            db["settings"]["mode"] = "private"
        db["settings"].pop("self", None)
    _dirty = True
    await flush_db()
    return db


def ensure_user(db: dict, primary_id: str, event=None) -> None:
    global _dirty
    defaults = user_schema(event)
    user = db["users"].setdefault(primary_id, {})
    apply_defaults(user, defaults)
    user["lastChat"] = int(time.time() * 1000)
    _dirty = True


def ensure_group(db: dict, group_id: str) -> None:
    global _dirty
    group = db["groups"].setdefault(group_id, {})
    if apply_defaults(group, group_schema()):
        _dirty = True


def get_db() -> dict | None:
    return _db


def reset_db_cache() -> None:
    global _db, _dirty, _timer, _remote_sha
    _db = None
    _dirty = False
    _timer = None
    _remote_sha = None
