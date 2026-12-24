from src.core.plugin import plugin
from src.util.sticker import make_sticker, parse_sticker_mode
from src.wa.messages import msg


async def run(sock, ctx):
    result = await ctx.download("image", "video")
    if not result:
        await ctx.reply(msg("need.image_video"))
        return
    await ctx.typing()
    try:
        buffer = await make_sticker(
            result["buffer"],
            sticker_type=result["type"],
            mimetype=result.get("mimetype") or "",
            pack=ctx.settings.sticker_pack,
            author=ctx.pushname or ctx.settings.sticker_author,
            mode=parse_sticker_mode(ctx.raw_args),
        )
        await ctx.send({"sticker": buffer})
    except Exception as exc:
        await ctx.reply(msg("fail.generic", {"msg": exc}))


PLUGIN = (
    plugin("sticker", "s")
    .in_("tools")
    .desc("Convert image/video to a WhatsApp sticker")
    .prefix_only()
    .signal(
        "User asks to make a sticker from a sent image or video",
        ["make this a sticker", "sticker from this image"],
    )
    .run(run)
)
