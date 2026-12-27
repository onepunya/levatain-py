from src.core.plugin import plugin
from src.wa.messages import msg


async def run(sock, ctx):
    try:
        await sock.client.clear_chat(ctx.chat, ctx.raw.raw)
        await ctx.reply("🧹 Group chat history cleared (bot side).")
    except Exception as exc:
        await ctx.reply(msg("fail.clearchat", {"msg": exc}))


PLUGIN = (
    plugin("clearchat", "cleargc")
    .in_("group")
    .desc("Clear group chat history (admin view)")
    .prefix_only()
    .admin_only()
    .group_only()
    .signal(
        "User asks to clear/delete group chat history",
        ["clearchat", "bersihkan chat group ini"],
    )
    .run(run)
)
