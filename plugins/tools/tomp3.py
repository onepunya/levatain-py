from src.core.plugin import plugin
from src.util.utils import run_ffmpeg_temp_file
from src.wa.messages import msg


async def run(sock, ctx):
    result = await ctx.download("audio", "video")
    if not result:
        await ctx.reply(msg("need.audio_video"))
        return
    await ctx.typing()
    try:
        out = await run_ffmpeg_temp_file(
            result["buffer"],
            in_ext="mp4" if result["type"] == "video" else "bin",
            out_ext="mp3",
            args=["-vn", "-codec:a", "libmp3lame", "-b:a", "128k", "-f", "mp3"],
        )
        await ctx.reply(
            {"audio": out, "mimetype": "audio/mpeg", "filename": "audio.mp3"}
        )
    except Exception as exc:
        await ctx.reply(msg("fail.audio", {"msg": exc}))


PLUGIN = (
    plugin("tomp3", "toaudio")
    .in_("tools")
    .desc("Convert video/audio to mp3")
    .prefix_only()
    .signal(
        "User asks to convert a video or audio to mp3",
        ["tomp3", "convert this video to mp3", "jadiin audio dong"],
    )
    .run(run)
)
