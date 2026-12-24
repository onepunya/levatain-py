from src.api.photiu import upscale_image
from src.core.plugin import plugin
from src.media.mediaLimit import send_remote_media
from src.wa.messages import msg


async def run(sock, ctx):
    result = await ctx.download("image")
    if not result:
        await ctx.reply(msg("need.image"))
        return
    await ctx.typing()
    await ctx.reply(msg("wait.upscale"))
    try:
        output = await upscale_image(
            result["buffer"], result.get("mimetype") or "image/jpeg"
        )
        caption = "✅ Image upscaled successfully!"
        if isinstance(output, (bytes, bytearray)):
            await ctx.reply({"image": bytes(output), "caption": caption})
        else:
            await send_remote_media(
                sock, ctx.chat, str(output), "image", caption, quoted=ctx.raw
            )
    except Exception as exc:
        await ctx.reply(msg("fail.upscale_hint", {"msg": exc}))


PLUGIN = (
    plugin("upscale", "hd", "enhance")
    .in_("tools")
    .desc("Upscale image resolution/quality (HD enhance)")
    .prefix_only()
    .cooldown(15)
    .signal(
        "User asks to upscale an image, increase resolution, or enhance photo quality buram",
        ["upscale this photo", "hd enhance this", "enhance this image"],
    )
    .run(run)
)
