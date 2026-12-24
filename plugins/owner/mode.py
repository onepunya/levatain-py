from src.core.plugin import plugin
from src.util.utils import get_args
from src.wa.messages import msg

VALID = ("public", "group", "private")
LABELS = {
    "public": "🌐 *Public* — bot responds to all chats (DM & group)",
    "group": "👥 *Group Only* — bot only responds in groups",
    "private": "🔒 *Private* — bot only responds to the owner",
}


async def run(sock, ctx):
    arg = get_args(ctx.body).lower()
    if not arg or arg not in VALID:
        current = ctx.gdb["settings"].get("mode") or "public"
        await ctx.reply(
            f"*Current bot mode:*\n{LABELS[current]}\n\n"
            "Change with:\n• .mode public\n• .mode group\n• .mode private"
        )
        return
    ctx.gdb["settings"]["mode"] = arg
    await ctx.save_db()
    await ctx.reply(msg("done.mode_set", {"mode": LABELS[arg]}))


PLUGIN = (
    plugin("mode")
    .in_("owner")
    .desc("Set bot mode: public (all chats), group (groups only), private (owner only)")
    .prefix_only()
    .owner_only()
    .run(run)
)
