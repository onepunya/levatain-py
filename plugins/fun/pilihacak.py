import asyncio
import random

from src.core.plugin import plugin
from src.wa.messages import msg


def label_of(ctx, jid):
    user = (ctx.db.get("users") or {}).get(jid) or {}
    return user.get("name") or f"+{jid.split('@')[0]}"


async def run(sock, ctx):
    if not ctx.raw_args:
        await ctx.reply(
            "❌ Provide names separated by commas, or tag people.\n\nExample:\n*.pilihnama Andi, Budi, Citra*"
        )
        return
    queue = [str(jid) for jid in ctx.mentioned_jid or []]
    entries = {}
    for part in (item.strip() for item in ctx.raw_args.split(",")):
        if not part:
            continue
        if part.startswith("@"):
            if queue:
                jid = queue.pop(0)
                entries[jid] = (label_of(ctx, jid), jid)
        else:
            entries[f"text:{part.lower()}"] = (part, None)
    if len(entries) < 2:
        await ctx.reply(msg("need.names_min2"))
        return
    items = list(entries.values())
    mentions = [jid for _, jid in items if jid]
    names = " • ".join(label for label, _ in items)
    await ctx.reply(
        {
            "text": f"🎯 Randomizing from {len(items)} names...\n_{names}_",
            "mentions": mentions,
        }
    )
    await asyncio.sleep(1.2)
    label, jid = random.choice(items)
    await ctx.reply(
        {"text": f"🎉 Picked: *{label}*!", "mentions": [jid] if jid else []}
    )


PLUGIN = (
    plugin("pilihnama", "spinnama")
    .in_("fun")
    .desc("Randomly pick one name or person from a list")
    .prefix_only()
    .signal(
        "User asks to randomly pick one name or person from a list",
        ["pilihnama Andi, Budi, Citra"],
    )
    .run(run)
)
