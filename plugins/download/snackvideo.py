from src.api.download import snackvideo_download
from src.core.plugin import plugin
from src.media.mediaLimit import send_remote_media
from src.wa.messages import msg


async def run(sock, ctx):
    url = ctx.raw_args.strip()
    if not url:
        await ctx.reply(msg("need.url.snack"))
        return
    await ctx.typing()
    await ctx.reply(msg("wait.download_snack"))
    try:
        video_url = await snackvideo_download(url)
        await send_remote_media(
            sock,
            ctx.chat,
            video_url,
            "video",
            "🍿 *SnackVideo Downloader*",
            quoted=ctx.raw,
        )
    except Exception as exc:
        await ctx.reply(msg("fail.generic", {"msg": exc}))


PLUGIN = (
    plugin("snackvideo")
    .in_("download")
    .desc("Download SnackVideo without watermark")
    .prefix_only()
    .signal(
        "User asks to download a SnackVideo with a URL",
        ["snackvideo https://sck.io/p/xxx", "download snack ini"],
    )
    .run(run)
)
