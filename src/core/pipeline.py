import time

from src.core.access import deny_reason
from src.core.maintenance import blocked
from src.core.praiseGate import hold, is_target, prompt_text
from src.limits.limit import build_limit_card, check_and_consume
from src.storage.db import save_db
from src.util.logger import logger
from src.wa.messages import msg

DEFAULT_COOLDOWN = 3
MAX_COOLDOWNS = 5000
COOLDOWN_TTL = 60 * 60 * 1000
LIMIT_EXEMPT = {
    "limit", "ceklimit", "register", "daftar", "plan", "beli", "harga", "setplan", "addlimit",
    "menu", "allmenu", "ping", "infobot", "about", "system", "sys", "lang", "sc", "script",
}
_cooldowns: dict[str, float] = {}


def _prune(now: float | None = None) -> None:
    now = now if now is not None else time.time() * 1000
    if len(_cooldowns) < MAX_COOLDOWNS:
        return
    for key, stamp in list(_cooldowns.items()):
        if now - stamp > COOLDOWN_TTL:
            _cooldowns.pop(key, None)
    while len(_cooldowns) >= MAX_COOLDOWNS:
        _cooldowns.pop(next(iter(_cooldowns)))


def cooldown_left(primary_id: str, command: str, interface: dict) -> int:
    _prune()
    key = f"{primary_id}:{command}"
    limit = interface.get("cooldown")
    if limit is None:
        limit = DEFAULT_COOLDOWN
    elapsed = (time.time() * 1000 - _cooldowns.get(key, 0)) / 1000
    left = int(limit) - int(elapsed)
    if left > 0:
        return left
    _cooldowns[key] = time.time() * 1000
    return 0


def limit_text(result: dict, name: str) -> str:
    card = build_limit_card(result["info"], name)
    return f"🚫 *Limit exhausted!*\n\n{card}\n\n💡 Type *.plan* to upgrade or wait for reset."


async def execute_command(sock, plugin, command: str, ctx, label: str | None = None, skip_gate: bool = False) -> None:
    label = label or command
    interface = plugin.meta.get("interface") or plugin.meta
    if not skip_gate and not ctx.is_owner and is_target(ctx.sender_ids):
        hold(ctx.primary_id, lambda: execute_command(sock, plugin, command, ctx, label, True), command)
        await ctx.reply(prompt_text(command))
        return
    denied = deny_reason(interface, {"isOwner": ctx.is_owner, "isAdmin": ctx.is_admin, "isGroup": ctx.is_group})
    if denied:
        await ctx.reply(msg(denied))
        return
    # Owner tetap bisa memakai, supaya bisa mengetes perbaikannya.
    if not ctx.is_owner and blocked(ctx.gdb, interface):
        await ctx.reply(f"🛠️ *{command}* is under maintenance, try again later.")
        return
    if not ctx.is_owner:
        left = cooldown_left(ctx.primary_id, command, interface)
        if left:
            await ctx.reply(msg("sys.cooldown", {"sec": left}))
            return
    user = ctx.user
    if command not in LIMIT_EXEMPT:
        result = await check_and_consume(user, command, ctx.is_owner)
        if not result["ok"]:
            await ctx.reply(limit_text(result, user.get("name") or ctx.pushname))
            return
    logger.cmd(ctx.primary_id, label)
    ctx.command = command
    try:
        # Reaction jam: tanda plugin sedang merespons.
        await ctx.react("⏳")
    except Exception:
        pass
    ok = True
    try:
        if interface.get("botAdmin") and not ctx.is_bot_admin:
            await ctx.reply(msg("sys.bot_admin"))
        else:
            await plugin.run(sock, ctx)
    except Exception as exc:
        ok = False
        logger.error(f"[CMD] {command}: {type(exc).__name__}: {exc}")
        try:
            await ctx.reply(msg("fail.generic", {"msg": f"{type(exc).__name__}: {exc}"}))
        except Exception:
            pass
    try:
        await ctx.react("✅" if ok else "❌")
    except Exception:
        pass
    user["hit"] = (user.get("hit", 0) or 0) + 1
    await save_db()
