from src.api.download import instagram_download
from src.core.plugin import plugin
from src.media.mediaLimit import send_remote_media
from src.wa.messages import msg


async def run(sock, ctx):
    url = ctx.raw_args.strip()
    if not url:
        await ctx.reply(msg("need.url.ig"))
        return
    await ctx.typing()
    await ctx.reply(msg("wait.download_ig"))
    try:
        items = await instagram_download(url)
        for index, item in enumerate(items):
            caption = "📸 *Instagram Downloaded*" if index == 0 else ""
            await send_remote_media(
                sock, ctx.chat, item["url"], item["type"], caption, quoted=ctx.raw
            )
    except Exception as exc:
        await ctx.reply(msg("fail.generic", {"msg": exc}))


PLUGIN = (
    plugin("instagram", "ig")
    .in_("download")
    .desc("Download Instagram video/photo (including multi-media carousel)")
    .prefix_only()
    .signal(
        "User asks to download from Instagram with a URL",
        ["ig https://instagram.com/p/xxx", "download instagram ini"],
    )
    .run(run)
)
