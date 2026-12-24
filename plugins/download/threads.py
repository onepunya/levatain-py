from src.api.download import threads_download
from src.core.plugin import plugin
from src.media.mediaLimit import send_remote_media
from src.wa.messages import msg


async def run(sock, ctx):
    url = ctx.raw_args.strip()
    if not url:
        await ctx.reply(msg("need.url.threads"))
        return
    await ctx.typing()
    await ctx.reply(msg("wait.download_threads"))
    try:
        data = await threads_download(url)
        caption = f"🧵 *Threads* - @{data['username']}\n\n{data['text']}".strip()
        for item in data["items"]:
            await send_remote_media(
                sock, ctx.chat, item["url"], item["type"], caption, quoted=ctx.raw
            )
    except Exception as exc:
        await ctx.reply(msg("fail.generic", {"msg": exc}))


PLUGIN = (
    plugin("threads", "thread")
    .in_("download")
    .desc("Download photo/video from Threads")
    .prefix_only()
    .signal(
        "User asks to download media from Threads with a URL",
        ["threads https://www.threads.net/@user/post/xxx", "download threads ini"],
    )
    .run(run)
)
