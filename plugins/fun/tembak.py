import asyncio
import random

from src.core.identity import resolve_target
from src.core.plugin import plugin
from src.wa.jid import jid_to_string
from src.wa.messages import msg

TIMEOUT_SECONDS = 300

ACCEPTED = [
    "Two honest hearts finally met on the same path. Congratulations on this new chapter. 💞",
    "Sometimes all it takes is one brave moment and one yes.",
]
REJECTED = [
    "Some say the biggest regret is not trying at all.",
    "An honest heart does not need fancy words, only the courage to speak.",
]

pending = {}


def number(jid):
    return str(jid).split("@")[0].split(":")[0]


def name_of(ctx, jid, fallback=None):
    user = (ctx.db.get("users") or {}).get(jid) or {}
    return user.get("name") or fallback or f"+{number(jid)}"


async def expire(ctx, key, target_name, from_name):
    await asyncio.sleep(TIMEOUT_SECONDS)
    if pending.pop(key, None):
        await ctx.send(
            msg("tembak.timeout", {"target": target_name, "from": from_name})
        )


async def answer(ctx):
    entry = pending.pop((ctx.chat, number(ctx.primary_id)), None)
    if not entry:
        await ctx.reply("❓ Nobody is proposing to you here.")
        return
    entry["task"].cancel()
    accepted = ctx.command == "terima"
    verb = "accepted" if accepted else "rejected"
    text = (
        f"{'💌' if accepted else '💔'} *{name_of(ctx, ctx.primary_id, ctx.pushname)}* {verb} the proposal from "
        f"*{name_of(ctx, entry['from_id'])}*!\n\n_{random.choice(ACCEPTED if accepted else REJECTED)}_"
    )
    await ctx.reply({"text": text, "mentions": [ctx.primary_id, entry["from_id"]]})


async def run(sock, ctx):
    if ctx.command in ("terima", "tolak"):
        await answer(ctx)
        return
    found = resolve_target(ctx)
    if not found:
        await ctx.reply(msg("need.tag"))
        return
    target = jid_to_string(found["id"])
    if number(target) == number(ctx.primary_id):
        await ctx.reply(msg("tembak.self"))
        return
    if number(target) in {number(item) for item in ctx.bot_nums}:
        await ctx.reply(msg("tembak.bot"))
        return
    key = (ctx.chat, number(target))
    if key in pending:
        await ctx.reply(msg("tembak.busy"))
        return
    from_name = ctx.pushname or "Someone"
    target_name = name_of(ctx, target)
    pending[key] = {
        "from_id": ctx.primary_id,
        "task": asyncio.create_task(expire(ctx, key, target_name, from_name)),
    }
    await ctx.reply(
        {
            "text": f"💘 *{from_name}* is proposing to *{target_name}*!\n\nReply with *.terima* or *.tolak* within 5 minutes.",
            "mentions": [ctx.primary_id, target],
        }
    )


PLUGIN = (
    plugin("tembak", "lamar", "terima", "tolak")
    .in_("fun")
    .desc("Propose to someone in a group")
    .show_all_aliases()
    .group_only()
    .cooldown(10)
    .signal(
        "User wants to confess feelings or propose to someone in a group",
        ["tembak @user", "terima", "tolak"],
    )
    .run(run)
)
