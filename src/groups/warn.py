import time

from src.wa.jid import jid_number
from src.wa.messages import msg

MAX_WARN = 3
WARN_TTL_MS = 7 * 24 * 60 * 60 * 1000


def _tag(jid) -> str:
    return f"@{jid_number(jid)}"


def prune_warns(group: dict, now: float | None = None) -> bool:
    now = now if now is not None else time.time() * 1000
    group.setdefault("warnMeta", {})
    group.setdefault("warns", {})
    changed = False
    for jid, meta in list(group["warnMeta"].items()):
        if now - (meta.get("at") or 0) > WARN_TTL_MS:
            group["warnMeta"].pop(jid, None)
            group["warns"].pop(jid, None)
            changed = True
    return changed


async def add_warn(
    sock,
    from_jid,
    group: dict,
    target,
    by=None,
    reason: str = "",
    is_bot_admin: bool = False,
) -> dict:
    prune_warns(group)
    group.setdefault("warns", {})
    group.setdefault("warnMeta", {})
    key = str(target)
    count = int(group["warns"].get(key, 0) or 0) + 1
    if count >= MAX_WARN:
        group["warns"].pop(key, None)
        group["warnMeta"].pop(key, None)
        if is_bot_admin:
            await sock.send_message(
                from_jid,
                {"text": msg("done.warn_kick", {"tag": _tag(target), "max": MAX_WARN}), "mentions": [target]},
            )
            try:
                await sock.kick(from_jid, target)
            except Exception:
                pass
            return {"count": MAX_WARN, "kicked": True}
        await sock.send_message(
            from_jid,
            {"text": msg("warn.kick_fail", {"tag": _tag(target), "max": MAX_WARN}), "mentions": [target]},
        )
        return {"count": 0, "kicked": False}
    group["warns"][key] = count
    group["warnMeta"][key] = {"by": str(by) if by else None, "at": int(time.time() * 1000), "reason": reason}
    base = msg("warn.hit", {"tag": _tag(target), "n": count, "max": MAX_WARN})
    text = f"{base}\n📝 {reason}" if reason else base
    await sock.send_message(from_jid, {"text": text, "mentions": [target]})
    return {"count": count, "kicked": False}


def remove_warn(group: dict, target) -> int:
    prune_warns(group)
    group.setdefault("warns", {})
    key = str(target)
    count = max(0, int(group["warns"].get(key, 0) or 0) - 1)
    if count:
        group["warns"][key] = count
    else:
        group["warns"].pop(key, None)
        group.setdefault("warnMeta", {}).pop(key, None)
    return count
