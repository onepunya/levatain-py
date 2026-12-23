import time

from src.groups.groupGuards import claim_revoke
from src.storage.db import load_db, save_db
from src.util.logger import logger
from src.wa.jid import jid_is_group, jid_number, jid_to_string
from src.wa.msgCache import cache_message, get_cached_message
from src.wa.sock import as_media_message, media_message, message_text, unwrap_message


def _tag(jid) -> str:
    return f"@{jid_number(jid)}"


async def _resend_deleted(sock, chat_key: str, message_id: str, actor=None) -> bool:
    if not jid_is_group(chat_key):
        return False
    db = await load_db()
    group = db.get("groups", {}).get(jid_to_string(chat_key))
    if not group or not group.get("antidelete"):
        return False
    cached = get_cached_message(jid_to_string(chat_key), message_id)
    sender = actor
    sender_text = f" from {_tag(sender)}" if sender else ""
    await sock.send_message(
        chat_key,
        {"text": f"🕵️ Deleted message{sender_text} recovered:", "mentions": [sender] if sender else []},
    )
    if cached is None:
        return True
    inner = unwrap_message(cached)
    found = media_message(_Wrap(cached))
    if found is not None:
        try:
            data = await sock.client.download_any(as_media_message(found["type"], found["media"]))
            payload = {found["type"]: data}
            if found["type"] in ("image", "video", "document"):
                payload["caption"] = message_text(_Wrap(cached))
            await sock.send_message(chat_key, payload)
            return True
        except Exception as exc:
            logger.warn(f"[antidelete] media resend failed: {exc}")
    text = message_text(_Wrap(cached))
    if text:
        await sock.send_message(chat_key, {"text": text, "mentions": [sender] if sender else []})
        return True
    return True


class _Wrap:
    def __init__(self, message):
        self.Message = message


async def handle_message_revoke(sock, event) -> bool:
    protocol = getattr(event.Message, "protocolMessage", None)
    if protocol is None or not protocol.ListFields() or protocol.key is None or not protocol.key.ID:
        return False
    if protocol.type not in (0,):
        return False
    key = protocol.key
    chat = key.remoteJID or jid_to_string(event.Info.MessageSource.Chat)
    message_id = key.ID
    if not claim_revoke(chat, message_id):
        return True
    actor = (key.participant or jid_to_string(getattr(event.Info.MessageSource, "Sender", "")))
    try:
        await _resend_deleted(sock, chat, message_id, actor)
    except Exception as exc:
        logger.warn(f"[antidelete] {exc}")
    return True


async def handle_call(sock, event) -> None:
    meta = event.basicCallMeta
    chat = getattr(meta, "from")
    if not jid_is_group(chat):
        return
    db = await load_db()
    group = db.get("groups", {}).get(jid_to_string(chat))
    if not group or not group.get("anticall"):
        return
    try:
        caller_jid = meta.callCreator if meta.callCreator and meta.callCreator.User else chat
        await sock.client.reject_call(caller_jid, meta.callID)
    except Exception as exc:
        logger.warn(f"[anticall] reject failed: {exc}")
        return
    caller = meta.callCreator if meta.callCreator and meta.callCreator.User else chat
    await sock.send_message(
        chat,
        {"text": f"📵 Calls are disabled in this group. Call from {_tag(caller)} rejected.", "mentions": [caller]},
    )


async def handle_group_info(sock, event) -> None:
    from src.groups.groupEvents import participants_update

    chat_key = jid_to_string(event.JID)
    db = await load_db()
    group = db.get("groups", {}).get(chat_key)
    name = getattr(getattr(event, "Name", None), "Name", "")
    if group is not None:
        if name:
            group["subject"] = name
        await participants_update(sock, event)
        await save_db()


async def handle_joined_group(sock, event) -> None:
    info = event.GroupInfo
    chat = info.JID
    chat_key = jid_to_string(chat)
    name = getattr(getattr(info, "GroupName", None), "Name", "") or "Unknown"
    db = await load_db()
    known = db["settings"].setdefault("knownGroups", [])
    if chat_key not in known:
        known.append(chat_key)
        if len(known) > 1000:
            known.pop(0)
        await save_db()
    if group_has_state(db, chat_key):
        return
    owner = sock.settings.owner_number
    if not owner:
        return
    try:
        await sock.client.send_message(
            sock.settings.owner_number,
            f"🤖 Bot joined a new group: *{name}*\nID: {chat_key}",
        )
    except Exception as exc:
        logger.warn(f"[groups.upsert] notify owner failed: {exc}")


def group_has_state(db: dict, chat_key: str) -> bool:
    return chat_key in (db.get("groups") or {})


async def handle_push_name(sock, event) -> None:
    """Padanan contacts.update: sinkronkan nama user yang sudah ada di DB."""
    name = event.NewPushName
    num = event.JID.User
    if not name or not num:
        return
    db = await load_db()
    for user_id, user in (db.get("users") or {}).items():
        ids = [jid_number(v) for v in (user_id, user.get("jid"), user.get("lid")) if v]
        if num in ids:
            if user.get("name") != name:
                user["name"] = name
                await save_db()
            return
