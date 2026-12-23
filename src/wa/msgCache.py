import time

MAX_ENTRIES = 2000
MESSAGE_TTL = 20 * 60 * 1000
_store: dict[str, tuple[object, float]] = {}


def _key(key) -> str:
    if hasattr(key, "ID"):
        return f"{key.remoteJID}:{key.ID}"
    if isinstance(key, dict):
        return f"{key.get('remoteJid', '')}:{key.get('id', '')}"
    return str(key)


def _prune(now: float | None = None) -> None:
    now = now if now is not None else time.time() * 1000
    for key, (_, stamp) in list(_store.items()):
        if now - stamp > MESSAGE_TTL:
            _store.pop(key, None)
    while len(_store) > MAX_ENTRIES:
        _store.pop(next(iter(_store)))


def cache_message(event) -> None:
    try:
        message_id = event.Info.ID
        chat = str(event.Info.MessageSource.Chat)
    except Exception:
        return
    if not message_id or not event.Message.ListFields():
        return
    key = f"{chat}:{message_id}"
    _store.pop(key, None)
    _store[key] = (event.Message, time.time() * 1000)
    if len(_store) > MAX_ENTRIES:
        _prune()


def get_cached_message(chat, message_id: str):
    key = f"{chat}:{message_id}"
    entry = _store.get(key)
    if not entry:
        return None
    message, stamp = entry
    if time.time() * 1000 - stamp > MESSAGE_TTL:
        _store.pop(key, None)
        return None
    return message


def clear_cache() -> None:
    _store.clear()
