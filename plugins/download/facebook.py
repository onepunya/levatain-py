from src.api.download import facebook_download
from src.core.plugin import plugin
from src.media.mediaLimit import fetch_buffer_limited
from src.wa.messages import msg

UA = (
    "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/137.0.0.0 Mobile Safari/537.36"
)


async def run(sock, ctx):
    url = ctx.raw_args.strip()
    if not url:
        await ctx.reply(msg("need.url.fb"))
        return
    await ctx.typing()
    await ctx.reply(msg("wait.download_fb"))
    try:
        data = await facebook_download(url)
        if not data or not data.get("video"):
            await ctx.reply(msg("fail.link_fb"))
            return
        buffer = await fetch_buffer_limited(
            data["video"],
            timeout=60,
            headers={"User-Agent": UA, "Referer": "https://fget.io/"},
        )
        await ctx.reply(
            {"video": buffer, "mimetype": "video/mp4", "caption": "📸 *facebook*"}
        )
    except Exception as exc:
        await ctx.reply(msg("fail.generic", {"msg": exc}))


PLUGIN = (
    plugin("facebook", "fb")
    .in_("download")
    .desc("Download Facebook video/photo")
    .prefix_only()
    .signal(
        "User asks to download from Facebook with a URL",
        ["fb https://www.facebook.com/share/r/xxx/", "download facebook ini"],
    )
    .run(run)
)
