import asyncio
import re
import time

from src.ai import handle_ai
from src.wa.rich import detect_device
from src.core.context import Context
from src.core.identity import (
    build_quoted,
    merge_alternate_user,
    mentions_bot,
    resolve_identity,
    resolve_permissions,
)
from src.core.loader import plugins
from src.core.owner_shell import run_owner_shell
from src.core.pipeline import execute_command
from src.core.praiseGate import handle_attempt, is_target
from src.groups import groupGuards
from src.groups import groupEvents
from src.groups.groupGuards import detect_auto_download, process_afk
from src.storage.db import ensure_group, ensure_user, load_db, save_db
from src.util.logger import logger
from src.wa.jid import jid_is_broadcast, jid_is_group, jid_to_string
from src.wa.messages import msg
from src.wa.msgCache import cache_message
from src.wa.sock import media_message, message_text, mentioned_jids, unwrap_message
from src.wa.session import route_session_input

PREFIX_PATTERN = re.compile(r"^[°•π÷×¶∆£¢€¥®™+✓_=|~!?@#$%^&.©^<>:;\\/(){}\[\]\-]")
MAX_MSG_AGE = 60

__all__ = ["handler", "participants_update"]


async def participants_update(sock, event):
    await groupEvents.participants_update(sock, event)


def extract_body(event) -> str:
    return message_text(event)


def parse_command(body: str) -> tuple[bool, str, str]:
    match = PREFIX_PATTERN.match(body)
    if not match:
        return False, "", ""
    prefix = match.group(0)
    rest = body[len(prefix):].strip()
    command = rest.split()[0].lower() if rest else ""
    return True, command, prefix


def _is_media(event) -> bool:
    found = media_message(event, ("image", "video", "sticker", "audio", "document"))
    return found is not None


def _false_bool(value) -> bool:
    return str(value).strip().lower() in ("false", "0", "off", "no")


async def handler(sock, event) -> None:
    source = event.Info.MessageSource
    from_jid = source.Chat
    from_key = jid_to_string(from_jid)
    try:
        cache_message(event)
    except Exception:
        pass
    if source.IsFromMe:
        return
    if jid_is_broadcast(from_jid):
        return
    body = extract_body(event)
    if not body and not _is_media(event):
        return

    is_group = jid_is_group(from_jid)
    is_cmd, command, prefix = parse_command(body)
    identity = resolve_identity(sock, event)
    primary_id = identity["primary_id"]
    if not primary_id:
        return

    db = await load_db()
    for bad in ("null", "undefined"):
        db["users"].pop(bad, None)
        db["groups"].pop(bad, None)
    if identity["lid"]:
        # Data lama tersimpan sebagai <lid>@s.whatsapp.net akibat bug konversi JID.
        merge_alternate_user(db, primary_id, identity["lid"].replace("@lid", "@s.whatsapp.net"))
    merge_alternate_user(db, primary_id, identity["alt_id"])
    ensure_user(db, primary_id, event)
    if identity["jid"]:
        db["users"][primary_id]["jid"] = identity["jid"]
    if identity["lid"]:
        db["users"][primary_id]["lid"] = identity["lid"]
    if event.Info.Pushname:
        db["users"][primary_id]["pushname"] = event.Info.Pushname
    if is_group:
        ensure_group(db, from_key)

    if is_group and (body or _is_media(event)):
        group = db["groups"][from_key]
        activity = group.setdefault("activity", {})
        slot = activity.get(primary_id) or {"count": 0, "lastAt": 0, "firstAt": int(time.time() * 1000)}
        slot["count"] = slot.get("count", 0) + 1
        slot["firstAt"] = slot.get("firstAt") or int(time.time() * 1000)
        slot["lastAt"] = int(time.time() * 1000)
        activity[primary_id] = slot
        await save_db()

    group_metadata = None
    participants = []
    admin_entries = []
    if is_group:
        try:
            group_metadata = await sock.get_group_info(from_jid)
            participants = list(group_metadata.Participants)
            admin_entries = [
                p for p in participants if getattr(p, "IsAdmin", False) or getattr(p, "IsSuperAdmin", False)
            ]
        except Exception:
            group_metadata = None
    admin_ids = [jid_to_string(p.JID) for p in admin_entries]
    permissions = resolve_permissions(
        sock.settings,
        identity["sender_ids"],
        identity["bot_number"],
        admin_entries,
        is_group,
    )
    is_owner = permissions["is_owner"]
    is_admin = permissions["is_admin"]
    is_bot_admin = permissions["is_bot_admin"]
    mentioned = mentioned_jids(event)
    quoted = build_quoted(event, identity["bot_nums"])
    ctx = Context(
        sock=sock,
        bot=getattr(sock, "bot", None),
        raw=event,
        body=body,
        chat=from_key,
        from_jid=from_jid,
        pushname=event.Info.Pushname or "User",
        db=db,
        gdb=db,
        user=db["users"][primary_id],
        grp=db["groups"].get(from_key) if is_group else None,
        is_group=is_group,
        is_owner=is_owner,
        is_admin=is_admin,
        is_bot_admin=is_bot_admin,
        is_mentioned=mentions_bot(mentioned, identity["bot_nums"]),
        participants=participants,
        admins=admin_ids,
        group_metadata=group_metadata,
        sender_ids=identity["sender_ids"],
        primary_id=primary_id,
        bot_number=identity["bot_number"],
        bot_nums=identity["bot_nums"],
        mentioned_jid=mentioned,
        quoted=quoted,
        prefix=prefix,
        command=command,
        raw_args="".join(body[len(prefix):].strip().split(None, 1)[1:]).strip() if is_cmd else "",
        save_db=save_db,
        device=detect_device(event),
        raw_message=event.Message,
    )

    user = ctx.user
    if user.get("banned") and not is_owner:
        if is_cmd:
            await ctx.send(msg("sys.banned"))
        return
    if is_group and ctx.grp and ctx.grp.get("mute") and not is_owner and not is_admin:
        return
    if db["settings"].get("maintenance") and not is_owner:
        await ctx.send(msg("sys.maintenance"))
        return
    mode = db["settings"].get("mode") or "public"
    if mode == "private" and not is_owner:
        return
    if mode == "group" and not is_group and not is_owner:
        return

    if is_group and ctx.grp:
        group = ctx.grp
        if not is_owner and not is_admin:
            if group.get("antilink") and await groupGuards.enforce_antilink(sock, ctx, group, is_bot_admin):
                return
            if group.get("antispam") and await groupGuards.enforce_spam(sock, ctx, group, is_bot_admin):
                return
            if group.get("antitoxic") and await groupGuards.enforce_toxic(sock, ctx, group, is_bot_admin):
                return
            if group.get("antitagsw") and await groupGuards.enforce_tagall(sock, ctx, group, is_bot_admin):
                return
            if group.get("antiforward") and await groupGuards.enforce_forward(sock, ctx, is_bot_admin):
                return
            if group.get("antimedia") and await groupGuards.enforce_media(sock, ctx, _is_media(event), is_bot_admin):
                return
        guards = [k for k in ("antilink", "antispam", "antitoxic", "antitagsw", "antiforward", "antimedia") if group.get(k)]
        if guards and (is_owner or is_admin or not is_bot_admin):
            logger.info(f"[guard] aktif={guards} owner={is_owner} admin={is_admin} botAdmin={is_bot_admin}")
        await process_afk(sock, ctx, group)

    if not is_owner and body and is_target(ctx.sender_ids) and not (is_cmd and command in plugins):
        if await handle_attempt(sock, ctx):
            return

    if (body or _is_media(event)) and await route_session_input(
        sock, primary_id, body, ctx
    ):
        user["hit"] = (user.get("hit", 0) or 0) + 1
        await save_db()
        return

    if await _handle_sticker_command(sock, ctx):
        return

    if is_owner and await run_owner_shell(sock, from_key, body, {
        "sock": sock, "ctx": ctx, "m": event, "raw": event, "chat": from_key, "body": body,
        "db": db, "is_owner": is_owner, "is_admin": is_admin, "is_group": is_group,
        "participants": participants, "group_metadata": group_metadata, "plugins": plugins,
    }):
        return

    if is_cmd and command in plugins:
        await execute_command(sock, plugins[command], command, ctx)
        return

    if not is_cmd and is_group and body and ctx.grp and ctx.grp.get("autodl"):
        auto = detect_auto_download(body)
        if auto and auto["command"] in plugins:
            ctx.body = f"{auto['command']} {auto['url']}"
            ctx.raw_args = auto["url"]
            await execute_command(
                sock, plugins[auto["command"]], auto["command"], ctx, label=f"[autodl] {auto['command']}"
            )
            return

    if body:
        logger.chat(primary_id, body, is_group=is_group, group_name=getattr(getattr(group_metadata, "GroupName", None), "Name", ""))
    try:
        await handle_ai(sock, event, ctx)
    except Exception as exc:
        logger.error(f"[AI] {type(exc).__name__}: {exc}")


async def _handle_sticker_command(sock, ctx) -> bool:
    inner = unwrap_message(ctx.raw.Message)
    sticker = getattr(inner, "stickerMessage", None) if inner is not None else None
    if sticker is None or not sticker.ListFields():
        return False
    raw_hash = getattr(sticker, "fileSHA256", None) or getattr(sticker, "fileSha256", None) or b""
    digest = bytes(raw_hash).hex()
    mapping = (ctx.db.get("settings") or {}).get("stickerCmds") or {}
    command = mapping.get(digest)
    if not command:
        return False
    plugin = plugins.get(command)
    if not plugin:
        return False
    ctx.raw_args = ""
    ctx.body = f".{command}"
    await execute_command(sock, plugin, command, ctx, label=f"[stiker] {command}")
    return True
