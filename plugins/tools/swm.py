from src.core.plugin import plugin
from src.util.sticker import inject_exif, make_sticker
from src.wa.messages import msg


async def run(sock, ctx):
    text = ctx.raw_args.strip()
    if not text:
        await ctx.reply(
            "❌ Provide the sticker author name.\n\n"
            "Format:\n"
            "*.swm nama author* (reply/send image, video, or sticker)\n"
            "Alias: *.wm nama author*"
        )
        return
    result = await ctx.download("image", "video", "sticker")
    if not result:
        await ctx.reply("❌ Send or reply to an image/video/sticker first.")
        return
    await ctx.typing()
    try:
        pack = ctx.settings.sticker_pack
        buffer = result["buffer"]
        is_webp = len(buffer) > 12 and buffer[:4] == b"RIFF" and buffer[8:12] == b"WEBP"
        if is_webp:
            sticker = inject_exif(buffer, pack, text)
        else:
            sticker = await make_sticker(
                buffer,
                sticker_type=result["type"],
                mimetype=result.get("mimetype") or "",
                pack=pack,
                author=text,
                mode="orig",
            )
        # Neonize menulis ulang EXIF saat kirim sticker, jadi kirim name/packname
        # dari sini supaya author benar-benar berubah.
        await ctx.send({"sticker": sticker, "name": pack, "packname": text})
    except Exception as exc:
        await ctx.reply(msg("fail.generic", {"msg": exc}))


PLUGIN = (
    plugin("swm", "wm")
    .in_("tools")
    .desc(
        "Set the sticker author watermark (pack name + author shown under the sticker)"
    )
    .prefix_only()
    .signal(
        "User asks to set or change the author watermark under a sticker",
        ["swm @username", "wm my name"],
    )
    .run(run)
)
