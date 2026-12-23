import asyncio
import time

from src.core.handler import handler
from src.runtime import events as runtime_events
from src.storage.db import load_db
from src.util.logger import logger
from src.wa.jid import jid_is_group, jid_to_string
from src.wa.msgCache import cache_message
from src.wa.sock import media_message, message_text

MAX_MSG_AGE_S = 60
SEEN_TTL_MS = 120_000
MAX_SEEN = 5000
MAX_ACTIVE = 5
MAX_QUEUED = 250

_seen: dict[str, float] = {}
_chat_queues: dict[str, dict] = {}
_ready: list[str] = []
_active = 0
_queued = 0
_last_warn = 0.0


def _is_duplicate(chat_key: str, message_id: str) -> bool:
    key = f"{chat_key}:{message_id}"
    now = time.time() * 1000
    if len(_seen) >= MAX_SEEN:
        for item, stamp in list(_seen.items()):
            if now - stamp > SEEN_TTL_MS:
                _seen.pop(item, None)
        while len(_seen) >= MAX_SEEN:
            _seen.pop(next(iter(_seen)))
    stamp = _seen.get(key)
    if stamp is not None and now - stamp < SEEN_TTL_MS:
        return True
    _seen[key] = now
    return False


def _drain() -> None:
    global _active, _queued
    while _active < MAX_ACTIVE and _ready:
        chat_key = _ready.pop(0)
        state = _chat_queues.get(chat_key)
        if not state or state["active"] or not state["jobs"]:
            continue
        state["queued"] = False
        state["active"] = True
        _active += 1

        async def run_state(current_key: str = chat_key, current=state):
            global _active, _queued
            try:
                while current["jobs"]:
                    job = current["jobs"].pop(0)
                    _queued -= 1
                    try:
                        await job()
                    except Exception as exc:
                        logger.error(f"[upsert] {type(exc).__name__}: {exc}")
            finally:
                current["active"] = False
                _active -= 1
                if current["jobs"] and not current["queued"]:
                    current["queued"] = True
                    _ready.append(current_key)
                elif not current["jobs"] and _chat_queues.get(current_key) is current:
                    _chat_queues.pop(current_key, None)
                _drain()

        asyncio.get_running_loop().create_task(run_state())


def enqueue_handler(chat_key: str, job) -> bool:
    global _queued, _last_warn
    if _queued >= MAX_QUEUED:
        now = time.time() * 1000
        if now - _last_warn > 30_000:
            _last_warn = now
            logger.warn(f"Message queue penuh ({MAX_QUEUED}); pesan baru sementara dilewati.")
        return False
    key = str(chat_key or "unknown")
    state = _chat_queues.get(key)
    if state is None:
        state = {"jobs": [], "active": False, "queued": False}
        _chat_queues[key] = state
    state["jobs"].append(job)
    _queued += 1
    if not state["active"] and not state["queued"]:
        state["queued"] = True
        _ready.append(key)
    _drain()
    return True


async def on_message(sock, event) -> None:
    try:
        source = event.Info.MessageSource
        if source.IsFromMe:
            return
        chat = jid_to_string(source.Chat)
        message_id = event.Info.ID
        stamp = int(getattr(event.Info, "Timestamp", 0) or 0)
        if stamp > 10**11:  # neonize mengirim milidetik
            stamp //= 1000
        if stamp and time.time() - stamp > MAX_MSG_AGE_S:
            return
        if message_id and _is_duplicate(chat, message_id):
            return
        cache_message(event)
        if await runtime_events.handle_message_revoke(sock, event):
            return
        text = message_text(event)
        from src.groups.groupEvents import handle_captcha_answer

        if await handle_captcha_answer(sock, event, text):
            return
        enqueue_handler(chat, lambda: handler(sock, event))
    except Exception as exc:
        logger.error(f"[upsert] {type(exc).__name__}: {exc}")
