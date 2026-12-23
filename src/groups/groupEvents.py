import asyncio
import time

from src.groups.groupGuards import is_blacklisted, tag
from src.storage.db import load_db, save_db
from src.util.logger import logger
from src.util.utils import random_int
from src.wa.jid import jid_number, jid_to_string

CAPTCHA_TIMEOUT = 120_000
_captcha_timers: dict[str, asyncio.Task] = {}
_sweep_task: asyncio.Task | None = None


def _clear_timer(user_key: str) -> None:
    task = _captcha_timers.pop(user_key, None)
    if task is not None and not task.done():
        task.cancel()


async def _expire_captcha(sock, group_id: str, user_key: str) -> None:
    _clear_timer(user_key)
    db = await load_db()
    group = db.get("groups", {}).get(group_id)
    if not group:
        return
    pending = group.setdefault("captchaPending", {})
    if user_key not in pending:
        return
    pending.pop(user_key, None)
    await save_db()
    try:
        await sock.send_message(
            group_id,
            {"text": f"⏰ @{jid_number(user_key)} did not solve captcha. Removed.", "mentions": [user_key]},
        )
        await sock.kick(group_id, user_key)
    except Exception as exc:
        logger.warn(f"[captcha] kick failed: {exc}")


def _schedule_captcha(sock, group_id: str, user_key: str, until: float) -> None:
    _clear_timer(user_key)
    delay = max(0, (until - time.time() * 1000) / 1000)
    task = asyncio.get_running_loop().create_task(
        _delayed_expire(sock, group_id, user_key, delay),
    )
    _captcha_timers[user_key] = task


async def _delayed_expire(sock, group_id: str, user_key: str, delay: float) -> None:
    try:
        await asyncio.sleep(delay)
        await _expire_captcha(sock, group_id, user_key)
    except asyncio.CancelledError:
        pass
    except Exception as exc:
        logger.warn(f"[captcha] {exc}")


async def start_captcha(sock, group_id: str, user_jid, group: dict) -> None:
    a = random_int(1, 10)
    b = random_int(1, 10)
    key = jid_to_string(user_jid)
    until = time.time() * 1000 + CAPTCHA_TIMEOUT
    group.setdefault("captchaPending", {})[key] = {"answer": str(a + b), "until": until}
    await save_db()
    _schedule_captcha(sock, group_id, key, until)
    await sock.send_message(
        group_id,
        {
            "text": f"🔐 Halo @{jid_number(key)}! Solve this: what is *{a} + {b}*? (2 minutes)",
            "mentions": [key],
        },
    )


async def handle_captcha_answer(sock, event, body: str) -> bool:
    source = event.Info.MessageSource
    from_key = jid_to_string(source.Chat)
    user_key = jid_to_string(source.Sender)
    db = await load_db()
    group = db.get("groups", {}).get(from_key)
    pending = (group or {}).get("captchaPending", {}).get(user_key)
    if not pending:
        return False
    passed = body.strip() == str(pending.get("answer"))
    if passed:
        _clear_timer(user_key)
        group["captchaPending"].pop(user_key, None)
        await save_db()
    await sock.send_message(
        source.Chat,
        {
            "text": f"✅ @{jid_number(user_key)} passed!" if passed else f"❌ @{jid_number(user_key)} wrong, try again!",
            "mentions": [user_key],
        },
    )
    return True


async def sweep_captchas(sock) -> None:
    db = await load_db()
    now = time.time() * 1000
    for group_id, group in (db.get("groups") or {}).items():
        for user_key, entry in list((group.get("captchaPending") or {}).items()):
            if (entry.get("until") or 0) <= now:
                await _expire_captcha(sock, group_id, user_key)
            elif user_key not in _captcha_timers:
                _schedule_captcha(sock, group_id, user_key, entry.get("until") or now + CAPTCHA_TIMEOUT)


def start_captcha_sweep(sock) -> None:
    global _sweep_task
    if _sweep_task is not None and not _sweep_task.done():
        _sweep_task.cancel()
    _sweep_task = asyncio.get_running_loop().create_task(_sweep_loop(sock))


async def _sweep_loop(sock) -> None:
    while True:
        try:
            await sweep_captchas(sock)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.warn(f"[captcha] sweep: {exc}")
        await asyncio.sleep(30)


def _render_left_text(template: str, number: str, metadata) -> str:
    subject = getattr(getattr(metadata, "GroupName", None), "Name", "") if metadata is not None else ""
    topic = getattr(getattr(metadata, "GroupTopic", None), "Topic", "") if metadata is not None else ""
    return (
        template.replace("@user", f"@{number}")
        .replace("@group", subject or "group ini")
        .replace("@subject", subject or "group ini")
        .replace("@desc", topic or "")
    )


async def participants_update(sock, event) -> None:
    from_key = jid_to_string(event.JID)
    db = await load_db()
    group = db.get("groups", {}).get(from_key)
    if not group:
        return
    sock.bust_group_cache(event.JID)
    metadata = None

    async def get_meta():
        nonlocal metadata
        if metadata is None:
            try:
                metadata = await sock.get_group_info(event.JID)
            except Exception:
                metadata = None
        return metadata

    try:
        for action, jids in (("add", event.Join), ("remove", event.Leave), ("promote", event.Promote), ("demote", event.Demote)):
            for user_jid in jids:
                user_key = jid_to_string(user_jid)
                number = jid_number(user_key)
                if action == "add":
                    if is_blacklisted(user_key, group):
                        await sock.send_message(
                            event.JID,
                            {"text": f"🚫 @{number} is on the blacklist. Removed.", "mentions": [user_key]},
                        )
                        try:
                            await sock.kick(event.JID, user_key)
                        except Exception:
                            pass
                        continue
                    if group.get("captcha"):
                        await start_captcha(sock, from_key, user_key, group)
                    if group.get("welcome"):
                        meta = await get_meta()
                        count = len(meta.Participants) if meta is not None else 0
                        subject = getattr(getattr(meta, "GroupName", None), "Name", "") if meta is not None else "this group"
                        await sock.send_message(
                            event.JID,
                            {
                                "text": f"👋 Welcome @{number}!\nYou are member #{count} in *{subject or 'this group'}*",
                                "mentions": [user_key],
                            },
                        )
                elif action == "remove":
                    _clear_timer(user_key)
                    if (group.get("captchaPending") or {}).get(user_key):
                        group["captchaPending"].pop(user_key, None)
                        await save_db()
                    if group.get("welcome"):
                        meta = await get_meta() if group.get("leftText") else None
                        text = (
                            _render_left_text(group["leftText"], number, meta)
                            if group.get("leftText")
                            else f"👋 Goodbye @{number}!"
                        )
                        await sock.send_message(event.JID, {"text": text, "mentions": [user_key]})
                elif action in ("promote", "demote"):
                    if not group.get("welcome"):
                        continue
                    text = (
                        f"👑 @{number} promoted to admin."
                        if action == "promote"
                        else f"⬇️ @{number} demoted from admin."
                    )
                    await sock.send_message(event.JID, {"text": text, "mentions": [user_key]})
    except Exception as exc:
        logger.error(f"[participantsUpdate] {exc}")
