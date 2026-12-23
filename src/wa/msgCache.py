import time

from src.wa.jid import jid_to_string

MAX_ENTRIES = 2000
MESSAGE_TTL = 20 * 60 * 1000
_store: dict[str, tuple[object, float]] = {}
_by_id: dict[str, tuple[object, float]] = {}


def _chat(chat) -> str:
    if chat is None:
        return ""
    if hasattr(chat, "User"):
        return jid_to_string(chat)
    return str(chat)


def _key(key) -> str:
    if hasattr(key, "ID"):
        return f"{_chat(key.remoteJID)}:{key.ID}"
    if isinstance(key, dict):
        return f"{_chat(key.get('remoteJid'))}:{key.get('id', '')}"
    return str(key)


def _prune(now: float | None = None) -> None:
    now = now if now is not None else time.time() * 1000
    for store in (_store, _by_id):
        for key, (_, stamp) in list(store.items()):
            if now - stamp > MESSAGE_TTL:
                store.pop(key, None)
    while len(_store) > MAX_ENTRIES:
        _store.pop(next(iter(_store)))


def cache_message(event) -> None:
    try:
        message_id = event.Info.ID
        chat = _chat(event.Info.MessageSource.Chat)
    except Exception:
        return
    if not message_id or not event.Message.ListFields():
        return
    stamp = time.time() * 1000
    key = f"{chat}:{message_id}"
    _store.pop(key, None)
    _store[key] = (event.Message, stamp)
    # View-once quoted sering kehilangan chat JID, jadi simpan indeks per ID.
    _by_id.pop(message_id, None)
    _by_id[message_id] = (event.Message, stamp)
    if len(_store) > MAX_ENTRIES or len(_by_id) > MAX_ENTRIES:
        _prune()
        while len(_by_id) > MAX_ENTRIES:
            _by_id.pop(next(iter(_by_id)))
    return None


def get_cached_message(chat, message_id: str):
    if not message_id:
        return None
    now = time.time() * 1000
    for store, key in ((_store, f"{_chat(chat)}:{message_id}"), (_by_id, message_id)):
        entry = store.get(key)
        if not entry:
            continue
        message, stamp = entry
        if now - stamp > MESSAGE_TTL:
            store.pop(key, None)
            continue
        return message
    return None


def clear_cache() -> None:
    _store.clear()
    _by_id.clear()
