from src.api.youtube import yt_download
from src.core.plugin import plugin
from src.api.youtube import MAX_FILE_SIZE as MAX_MEDIA_BYTES
from src.wa.progress import ProgressMessage
from src.wa.messages import msg


async def run(sock, ctx):
    url = ctx.raw_args.strip()
    fmt = "mp3" if ctx.command == "ytmp3" else "mp4"
    if not url:
        await ctx.reply(msg("need.url.yt"))
        return
    await ctx.typing()
    bar = ProgressMessage(sock, ctx.chat, quoted=ctx.raw)
    await bar.start(msg("wait.yt_dl", {"format": fmt.upper()}), 10)
    try:
        data = await yt_download(
            url,
            fmt,
            lambda pct: bar.update(msg("wait.yt_dl", {"format": fmt.upper()}), pct),
        )
        size = len(data["data"])
        if size > MAX_MEDIA_BYTES:
            await bar.fail(msg("fail.media_large", {"mb": f"{size / 1024 / 1024:.1f}"}))
            return
        await bar.done(msg("wait.yt_send", {"title": data["title"]}))
        if fmt == "mp3":
            await ctx.reply(
                {
                    "audio": data["data"],
                    "mimetype": "audio/mpeg",
                    "filename": f"{data['title']}.mp3",
                    "ptt": False,
                }
            )
        else:
            await ctx.reply(
                {
                    "video": data["data"],
                    "mimetype": "video/mp4",
                    "caption": f"🎬 {data['title']}",
                }
            )
    except Exception as exc:
        await bar.fail(msg("fail.generic", {"msg": exc}))


PLUGIN = (
    plugin("ytmp3", "ytmp4", "ytv", "ytvideo")
    .in_("download")
    .desc("Download audio/video from a YouTube URL")
    .show_all_aliases()
    .signal(
        "User asks to download from YouTube with a URL, ytmp3 or ytmp4",
        [
            "ytmp3 https://youtu.be/xxx",
            "ytmp4 https://youtu.be/xxx",
            "download youtube as mp4",
        ],
    )
    .run(run)
)
