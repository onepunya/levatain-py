from src.core.plugin import plugin
from src.wa.messages import msg


async def run(sock, ctx):
    if not ctx.quoted:
        await ctx.reply(msg("need.reply_delete"))
        return
    try:
        sender = str(ctx.quoted.get("sender") or "")
        await sock.send_message(
            ctx.chat,
            {"delete": (ctx.chat, sender, ctx.quoted.get("stanzaId") or "")},
        )
    except Exception as exc:
        await ctx.reply(msg("fail.delete", {"msg": exc}))


PLUGIN = (
    plugin("delete", "del")
    .in_("group")
    .desc("Delete the replied message (admin only)")
    .prefix_only()
    .admin_only()
    .group_only()
    .bot_admin()
    .signal(
        "User asks to delete a specific message in a group, usually by replying to it",
        ["del", "delete", "hapus pesan ini"],
    )
    .run(run)
)
