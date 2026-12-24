import asyncio
import re
import time

from src.util.logger import logger

sessions: dict[str, dict] = {}
DEFAULT_TIMEOUT = 3 * 60_000


def _schedule(jid: str, session: dict) -> None:
    old = session.get("timer")
    if old is not None and not old.done():
        old.cancel()

    async def _run():
        try:
            await asyncio.sleep(session["timeout"] / 1000)
        except asyncio.CancelledError:
            return
        sessions.pop(jid, None)
        callback = session.get("onTimeout")
        if callback is not None:
            try:
                await callback(session)
            except Exception as exc:
                logger.error(f"[session] onTimeout {jid}: {exc}")

    session["timer"] = asyncio.get_running_loop().create_task(_run())


def start_session(jid: str, data: dict, timeout: int = DEFAULT_TIMEOUT, on_input=None, on_timeout=None) -> dict:
    end_session(jid)
    session = dict(data or {})
    session.update({"timeout": timeout, "onInput": on_input, "onTimeout": on_timeout, "timer": None})
    sessions[jid] = session
    _schedule(jid, session)
    return session


def get_session(jid: str):
    return sessions.get(jid)


def update_session(jid: str, patch: dict):
    session = sessions.get(jid)
    if not session:
        return None
    session.update(patch)
    _schedule(jid, session)
    return session


def end_session(jid: str) -> None:
    session = sessions.pop(jid, None)
    if session:
        timer = session.get("timer")
        if timer is not None and not timer.done():
            timer.cancel()


async def route_session_input(sock, jid: str, body: str, ctx) -> bool:
    session = sessions.get(jid)
    if not session:
        return False
    if re.match(r"^(batal|cancel|stop)$", (body or "").strip(), re.I):
        end_session(jid)
        await ctx.reply("❌ Session cancelled.")
        return True
    try:
        handled = await session["onInput"](sock, body, ctx, session)
        return handled is not False
    except Exception as exc:
        logger.error(f"[session] onInput {jid}: {exc}")
        end_session(jid)
        await ctx.reply(f"❌ Error: {exc}")
        return True
