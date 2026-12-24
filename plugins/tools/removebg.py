from src.api.media import remove_bg
from src.core.plugin import plugin
from src.wa.messages import msg


async def run(sock, ctx):
    result = await ctx.download("image")
    if not result:
        await ctx.reply(msg("need.image"))
        return
    await ctx.typing()
    await ctx.reply(msg("wait.removebg"))
    try:
        output = await remove_bg(
            result["buffer"], result.get("mimetype") or "image/jpeg"
        )
        await ctx.reply(
            {
                "image": output,
                "mimetype": "image/png",
                "caption": msg("done.bg_removed"),
            }
        )
    except Exception as exc:
        await ctx.reply(msg("fail.generic", {"msg": exc}))


PLUGIN = (
    plugin("removebg", "rmbg")
    .in_("tools")
    .desc("Remove background from an image")
    .prefix_only()
    .signal(
        "User asks to remove image background or make it transparent",
        ["remove background foto ini", "removebg"],
    )
    .run(run)
)
