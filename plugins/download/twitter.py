from src.api.download import twitter_download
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
        await ctx.reply(msg("need.url.twitter"))
        return
    await ctx.typing()
    await ctx.reply(msg("wait.download_tw"))
    try:
        result = await twitter_download(url)
        if result["type"] == "video":
            buffer = await fetch_buffer_limited(
                result["links"][0],
                timeout=60,
                headers={"User-Agent": UA, "Referer": "https://twmate.com/"},
            )
            await ctx.reply(
                {
                    "video": buffer,
                    "mimetype": "video/mp4",
                    "caption": f"🐦 *{result['title']}*",
                }
            )
            return
        for index, link in enumerate(result["links"]):
            buffer = await fetch_buffer_limited(
                link,
                timeout=60,
                headers={"User-Agent": UA, "Referer": "https://twmate.com/"},
            )
            await ctx.reply(
                {
                    "image": buffer,
                    "caption": f"🐦 *{result['title']}*" if index == 0 else "",
                }
            )
    except Exception as exc:
        await ctx.reply(msg("fail.generic", {"msg": exc}))


PLUGIN = (
    plugin("twitter", "twi", "x")
    .in_("download")
    .desc("Download photo/video from Twitter (X)")
    .prefix_only()
    .signal(
        "User asks to download photo or video from Twitter/X with a URL",
        ["tw https://x.com/user/status/xxx", "download twitter ini"],
    )
    .run(run)
)
