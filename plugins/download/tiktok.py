from src.core.plugin import plugin
from src.media.mediaLimit import fetch_buffer_limited
from src.wa.messages import msg


async def run(sock, ctx):
    url = ctx.raw_args.strip()
    if not url:
        await ctx.reply(msg("need.url.tiktok"))
        return
    await ctx.typing()
    await ctx.reply(msg("wait.download_tiktok"))
    try:
        from src.api.download import tiktok_download

        data = await tiktok_download(url)
        await ctx.typing()
        buffer = await fetch_buffer_limited(
            data["media"], timeout=90, headers={"User-Agent": "Mozilla/5.0"}
        )
        caption = f"🎵 *{data['title'] or 'TikTok Video'}*\n👤 {data['author'] or ''}"
        await ctx.reply({"video": buffer, "mimetype": "video/mp4", "caption": caption})
    except Exception as exc:
        await ctx.reply(msg("fail.generic", {"msg": exc}))


PLUGIN = (
    plugin("tiktok", "tt")
    .in_("download")
    .desc("Download TikTok video without watermark")
    .prefix_only()
    .signal(
        "User asks to download a TikTok video with a URL",
        ["tiktok https://tiktok.com/xxx", "download this tiktok"],
    )
    .run(run)
)
