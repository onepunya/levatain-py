from src.api.youtube import youtube_play
from src.core.plugin import plugin
from src.api.youtube import MAX_FILE_SIZE as MAX_MEDIA_BYTES
from src.wa.progress import ProgressMessage
from src.wa.messages import msg


async def run(sock, ctx):
    query = ctx.raw_args.strip()
    if not query:
        await ctx.reply(msg("need.query") + "\nExample: *.play shape of you*")
        return
    await ctx.typing()
    bar = ProgressMessage(sock, ctx.chat, quoted=ctx.raw)
    await bar.start("🔍 Searching for song...", 10)
    try:
        data = await youtube_play(
            query, lambda pct: bar.update("⬇️ Downloading & converting...", pct)
        )
        size = len(data["data"])
        if size > MAX_MEDIA_BYTES:
            await bar.fail(msg("fail.media_large", {"mb": f"{size / 1024 / 1024:.1f}"}))
            return
        await bar.done(msg("wait.yt_send", {"title": data["title"]}))
        await ctx.reply(
            {
                "audio": data["data"],
                "mimetype": "audio/mpeg",
                "filename": f"{data['title']}.mp3",
                "ptt": False,
            }
        )
    except Exception as exc:
        await bar.fail(msg("fail.generic", {"msg": exc}))


PLUGIN = (
    plugin("play")
    .in_("download")
    .desc("Search & download a song as MP3 by title/artist")
    .prefix_only()
    .signal(
        "User asks to play a song or download music by title/artist",
        [
            "play shape of you",
            "play bohemian rhapsody",
            "download taylor swift song",
            "play ed sheeran perfect",
        ],
    )
    .run(run)
)
