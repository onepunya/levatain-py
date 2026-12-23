from src.api.voice import generate_ptt
from src.core.plugin import plugin
from src.util.logger import logger
from src.wa.messages import msg


async def run(sock, ctx):
    text = (ctx.raw_args or "").strip()
    if not text and ctx.quoted:
        text = str(ctx.quoted.get("text") or "").strip()
    if not text:
        await ctx.reply(
            "🎙️ *Text to Speech*\n\n"
            "• `.tts Halo, ini tes suara`\n"
            "• `.tts Nova | Halo dunia`\n"
            "• Reply pesan lalu `.tts`\n\n"
            "_Voice: Naga TTS (Shimmer/Nova/…) — set NAGA_API_KEY_"
        )
        return

    voice = None
    head, sep, tail = text.partition("|")
    if sep and len(head.strip()) < 40 and tail.strip():
        voice, text = head.strip(), tail.strip()
    if not text:
        await ctx.reply(msg("need.text") if False else "❌ Teks kosong.")
        return
    if len(text) > 2000:
        text = text[:2000]
        await ctx.reply("_Teks dipotong 2000 karakter._")

    await ctx.typing()
    try:
        try:
            await sock.send_presence_update("recording", ctx.chat)
        except Exception:
            pass
        audio, mime = await generate_ptt(text, voice)
        payload = {"audio": audio, "ptt": True, "mimetype": mime}
        await ctx.reply(payload)
    except Exception as exc:
        logger.error(f"[tts] {type(exc).__name__}: {exc}")
        await ctx.reply(f"❌ Gagal TTS: {exc}")


PLUGIN = (
    plugin("tts", "vits", "suara", "vn")
    .in_("tools")
    .desc("Turn text into a voice note (Naga TTS)")
    .prefix_only()
    .signal(
        "User wants text to speech or a voice note",
        ["tts this text", "bikin vn", "ubah jadi suara"],
    )
    .run(run)
)
