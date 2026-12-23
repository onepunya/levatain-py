from src.core.plugin import plugin
from src.wa.messages import msg


async def run(sock, ctx):
    if not ctx.quoted:
        await ctx.reply(msg("need.viewonce"))
        return
    try:
        media = await ctx.download("image", "video", "audio")
        if not media:
            await ctx.reply(msg("need.viewonce"))
            return
        await ctx.typing()
        if media["type"] not in ("image", "video", "audio"):
            await ctx.reply(msg("fail.unsupported"))
        elif media["type"] == "audio":
            await ctx.reply({"audio": media["buffer"], "ptt": True})
            await ctx.reply(msg("done.viewonce"))
        else:
            await ctx.reply({media["type"]: media["buffer"], "caption": msg("done.viewonce")})
    except Exception as exc:
        await ctx.reply(msg("fail.viewonce", {"msg": exc}))


PLUGIN = plugin("rvo", "readviewonce", "readvo", "viewonce").in_("tools").desc("Open a view once message").prefix_only().cooldown(3).signal(
    "User asks to open a view once message", ["rvo", "open this view once"]
).run(run)
