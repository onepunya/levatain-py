import asyncio
import json
import re
import time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from src.config import config_ref
from src.runtime.state import get_state
from src.util.logger import logger

TICK = 15
MAX_HORIZON = 366 * 86400
STALE_ONCE = 6 * 3600
UNITS = {"s": 1, "m": 60, "h": 3600, "d": 86400, "w": 604800}
ALIASES = {
    "s": "s", "sec": "s", "secs": "s", "second": "s", "seconds": "s", "detik": "s", "dtk": "s",
    "m": "m", "min": "m", "mins": "m", "minute": "m", "minutes": "m", "menit": "m", "mnt": "m",
    "h": "h", "hr": "h", "hrs": "h", "hour": "h", "hours": "h", "jam": "h",
    "d": "d", "day": "d", "days": "d", "hari": "d",
    "w": "w", "week": "w", "weeks": "w", "minggu": "w",
}
_data: dict | None = None
_task: asyncio.Task | None = None


def zone() -> ZoneInfo:
    return ZoneInfo(config_ref().timezone)


def format_local(ts: float) -> str:
    return datetime.fromtimestamp(ts, zone()).strftime("%a %d %b %Y %H:%M")


def _path():
    return config_ref().database_path.parent / "schedules.json"


def _load() -> dict:
    global _data
    if _data is None:
        try:
            _data = json.loads(_path().read_text(encoding="utf-8"))
        except FileNotFoundError:
            _data = {"nextId": 1, "items": []}
        except (OSError, ValueError) as exc:
            logger.error(f"[reminder] file corrupted, copied to .bak: {exc}")
            _path().replace(_path().with_suffix(".bak"))
            _data = {"nextId": 1, "items": []}
    return _data


def _save() -> None:
    path = _path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(_data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def parse_duration(text: str) -> int | None:
    value = re.sub(r"\band\b|\bdan\b", " ", str(text or "").lower().replace(",", " "))
    pattern = r"(\d+(?:\.\d+)?)\s*([a-z]+)"
    found = re.findall(pattern, value)
    if not found or re.sub(pattern, "", value).strip():
        return None
    total = 0.0
    for number, unit in found:
        if unit not in ALIASES:
            return None
        total += float(number) * UNITS[ALIASES[unit]]
    return round(total)


def parse_when(spec: str, now: float | None = None) -> float:
    now = now or time.time()
    value = " ".join(str(spec or "").split())
    match = re.fullmatch(r"(?:in|dalam)\s+(.+)", value, re.I)
    if match:
        seconds = parse_duration(match[1])
        if not seconds:
            raise ValueError('Could not read the duration. Example: "in 30m", "in 2h 15m".')
        return now + seconds
    match = re.fullmatch(r"(?:at|pada)\s+(\d{4})-(\d\d)-(\d\d)[ T](\d{1,2}):(\d\d)", value, re.I)
    if match:
        return datetime(*map(int, match.groups()), tzinfo=zone()).timestamp()
    match = re.fullmatch(r"(?:at|pada)\s+(\d{1,2}):(\d\d)", value, re.I)
    if match:
        current = datetime.fromtimestamp(now, zone())
        due = current.replace(hour=int(match[1]), minute=int(match[2]), second=0, microsecond=0)
        if due.timestamp() <= now:
            due += timedelta(days=1)
        return due.timestamp()
    raise ValueError('Unknown time format. Use "in 30m", "at 07:00", or "at 2026-12-31 07:00".')


def parse_repeat(spec: str) -> dict | None:
    value = str(spec or "").strip().lower()
    if not value:
        return None
    if value in ("daily", "harian", "every day", "setiap hari", "tiap hari"):
        return {"every": 86400, "label": "daily"}
    if value in ("weekly", "mingguan", "every week", "setiap minggu", "tiap minggu"):
        return {"every": 604800, "label": "weekly"}
    body = re.sub(r"^(every|setiap|tiap)\s+", "", value)
    seconds = parse_duration(body)
    if not seconds:
        raise ValueError('Unknown repeat value. Use "daily", "weekly", or "every 2h".')
    return {"every": seconds, "label": f"every {body}"}


def add_schedule(owner, chat, kind, text, due, repeat=None, is_owner=False, lang="en") -> dict:
    data = _load()
    text = str(text or "").strip()[:2000]
    now = time.time()
    if not text:
        raise ValueError("A message is required.")
    if due < now - 1:
        raise ValueError("That time has already passed.")
    if due - now > MAX_HORIZON:
        raise ValueError("Too far ahead (maximum 1 year).")
    if repeat and repeat["every"] < (60 if is_owner else 3600):
        raise ValueError(f"Minimum repeat interval is {'1 minute' if is_owner else '1 hour'}.")
    limit = 50 if is_owner else 10
    if sum(1 for item in data["items"] if item["owner"] == owner) >= limit:
        raise ValueError(f"Terlalu banyak pengingat aktif (maks {limit}).")
    item = {
        "id": data["nextId"], "owner": owner, "chat": chat, "type": kind, "text": text,
        "due": due, "repeat": repeat, "isOwner": bool(is_owner), "lang": lang,
    }
    data["nextId"] += 1
    data["items"].append(item)
    _save()
    return item


def list_schedules(owner: str) -> list[dict]:
    return sorted((i for i in _load()["items"] if i["owner"] == owner), key=lambda i: i["due"])


def cancel_schedule(owner: str, item_id: int, is_owner: bool = False) -> bool:
    data = _load()
    for item in data["items"]:
        if item["id"] == item_id and (is_owner or item["owner"] == owner):
            data["items"].remove(item)
            _save()
            return True
    return False


async def _deliver(sock, item: dict) -> None:
    mentions = []
    tag = ""
    if item["chat"].endswith("@g.us"):
        mentions = [item["owner"]]
        tag = f"@{item['owner'].split('@')[0].split(':')[0]} "
    if item["type"] == "task":
        from src.ai.loop import run_scheduled_task

        body = f"🗓️ *Tugas terjadwal #{item['id']}*\n\n{await run_scheduled_task(sock, item)}"
    else:
        body = f"⏰ *Pengingat*\n{item['text']}"
    await sock.send_message(item["chat"], {"text": tag + body, "mentions": mentions})


async def tick() -> None:
    data = _load()
    state = get_state()
    if not state["connected"] or state["sock"] is None:
        return
    now = time.time()
    for item in [i for i in data["items"] if i["due"] <= now]:
        if not item["repeat"] and now - item["due"] > STALE_ONCE:
            data["items"].remove(item)
            _save()
            continue
        try:
            await _deliver(state["sock"], item)
        except Exception as exc:
            logger.error(f"[reminder] #{item['id']}: {exc}")
            item["failures"] = item.get("failures", 0) + 1
            if item["failures"] < 3:
                item["due"] = now + 60
                _save()
                continue
        if item not in data["items"]:
            continue
        if item["repeat"]:
            every = item["repeat"]["every"]
            item["due"] += every * (int((now - item["due"]) // every) + 1)
            item["failures"] = 0
        else:
            data["items"].remove(item)
        _save()


async def _loop() -> None:
    while True:
        try:
            await tick()
        except Exception as exc:
            logger.error(f"[reminder] tick: {exc}")
        await asyncio.sleep(TICK)


def start_reminders() -> None:
    global _task
    if _task is None or _task.done():
        _task = asyncio.get_running_loop().create_task(_loop())
