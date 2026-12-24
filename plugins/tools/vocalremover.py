from src.core.plugin import plugin
from src.media.mediaLimit import assert_buffer_under_limit, fetch_buffer_limited
from src.wa.messages import msg


async def run(sock, ctx):
    media = await ctx.download("audio", "document")
    if not media or not media.get("buffer"):
        await ctx.reply(msg("need.audio"))
        return
    buffer = media["buffer"]
    assert_buffer_under_limit(buffer, "upload")
    await ctx.typing()
    await ctx.reply("🎧 Separating vocals…")
    try:
        from src.api.vocalremover import remove_vocals

        name = "audio.mp3"
        mimetype = media.get("mimetype") or ""
        if "wav" in mimetype:
            name = "audio.wav"
        result = await remove_vocals(buffer, filename=name)
        sent = 0
        for file, file_name in (
            (result.get("music"), "musik.mp3"),
            (result.get("vocal"), "vokal.mp3"),
        ):
            if not file:
                continue
            url = file.get("url") if isinstance(file, dict) else None
            data = file.get("data") if isinstance(file, dict) else None
            if url:
                data = await fetch_buffer_limited(url)
            if not data:
                continue
            assert_buffer_under_limit(data, "download")
            await ctx.reply(
                {
                    "audio": data,
                    "mimetype": "audio/mpeg",
                    "filename": file_name,
                    "ptt": False,
                }
            )
            sent += 1
        if not sent:
            await ctx.reply("❌ No separated tracks returned.")
    except Exception as exc:
        await ctx.reply(f"❌ Failed to separate vocals: {exc}")


PLUGIN = (
    plugin("vocalremover", "hapusvokal")
    .in_("tools")
    .desc("Separate vocals and instrumental from an audio file")
    .prefix_only()
    .cooldown(30)
    .signal(
        "User asks to remove vocals or separate instrumental from a song",
        ["vocalremover", "pisah vokal", "separate vocals"],
    )
    .run(run)
)
