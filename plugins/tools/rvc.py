import asyncio
import json
import tempfile
import time
from pathlib import Path

import httpx

from src.api.aisongmaker import AisongMakerError, client
from src.api.voicemodels import find_voice_model, list_voice_models
from src.core.plugin import plugin
from src.media.mediaLimit import assert_buffer_under_limit, fetch_buffer_limited
from src.wa.progress import ProgressMessage

_last_logs: dict[str, dict] = {}


async def to_mp3(data: bytes) -> bytes:
    with tempfile.TemporaryDirectory() as tmp:
        src, dst = Path(tmp, "in.bin"), Path(tmp, "out.mp3")
        src.write_bytes(data)
        proc = await asyncio.create_subprocess_exec(
            "ffmpeg",
            "-y",
            "-i",
            str(src),
            "-vn",
            "-c:a",
            "libmp3lame",
            "-b:a",
            "128k",
            str(dst),
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
        )
        if await asyncio.wait_for(proc.wait(), 180) != 0:
            raise RuntimeError("ffmpeg failed to convert the audio")
        return dst.read_bytes()


async def send_log(ctx, log: dict):
    await ctx.reply(
        {
            "document": json.dumps(log, indent=2, default=str).encode(),
            "mimetype": "application/json",
            "filename": "rvc-last-log.json",
        }
    )


async def run(sock, ctx):
    text = (ctx.raw_args or "").strip()
    first = text.split()[0].lower() if text else ""
    if not text or first == "list":
        rows = [
            f"• {m['title']} ({m.get('tag', '')})"
            for m in list_voice_models(text[4:].strip())
        ]
        await ctx.reply(
            "Reply to an audio with .rvc <name>\n\n"
            + ("\n".join(rows) or "Model not found.")
        )
        return
    if text.lower() == "log":
        last = _last_logs.get(ctx.chat)
        if last:
            await send_log(ctx, last)
        else:
            await ctx.reply("No RVC log in this chat yet.")
        return
    voice = find_voice_model(text)
    if not voice:
        await ctx.reply("Model not found. Check .rvc list")
        return
    media = await ctx.download("audio")
    if not media:
        await ctx.reply(f"Reply to an audio with .rvc {voice['title']}")
        return
    await ctx.typing()
    bar = ProgressMessage(sock, ctx.chat, quoted=ctx.raw)
    log = {
        "voice": voice["title"],
        "start": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "steps": [],
    }
    _last_logs[ctx.chat] = log

    def note(step, info=None):
        log["steps"].append(
            {"at": time.strftime("%H:%M:%S"), "step": step, "info": info}
        )

    async def show(step, percent):
        await bar.update(
            f"🎤 Voice cover: {voice['title']}\n{step}", percent, force=True
        )

    await bar.start(f"🎤 Voice cover: {voice['title']}\nMenyiapkan audio", 5)
    try:
        assert_buffer_under_limit(media["buffer"], "upload")
        await show("Checking the AisongMaker session", 8)
        await client.ensure_session(
            min_credit=10,
            on_status=lambda status: show(str(status), 10),
        )
        note("session", {"user": client.user_id})
        try:
            profile = await client.get_profile()
            note(
                "credit",
                (profile or {}).get("credit") if isinstance(profile, dict) else profile,
            )
        except Exception as exc:
            note("credit_check_failed", str(exc))
        await show("Mengunggah audio", 15)
        url = await client.upload_audio(await to_mp3(media["buffer"]))
        note("upload", url)
        await show("Membuat job cover", 30)
        try:
            created = await client.create_cover(url, voice)
        except AisongMakerError as exc:
            if "enough credit" not in str(exc).lower():
                raise
            note("credit_empty", str(exc))
            await show("Out of credits, creating a new account", 33)
            fresh = await client.ensure_session(
                force_new=True,
                on_status=lambda status: show(str(status), 33),
            )
            note("relogin", {"email": fresh.get("email")})
            created = await client.create_cover(url, voice)
        note("create", created)
        cover_id = (
            created
            if isinstance(created, str)
            else next(
                (
                    created.get(k)
                    for k in ("id", "generationId", "songId")
                    if (created or {}).get(k)
                ),
                None,
            )
        )
        if not cover_id:
            raise RuntimeError("Missing cover ID")
        await show("Processing voice (estimate)", 40)
        data = await client.wait_cover(cover_id, voice, lambda res: note("poll", res))
        inner = data.get("data") if isinstance(data.get("data"), dict) else {}
        audio_url = next(
            (
                src[k]
                for src in (data, inner)
                for k in ("url", "audioUrl", "audio_url")
                if src.get(k)
            ),
            None,
        )
        if not str(audio_url or "").startswith("http"):
            raise RuntimeError(
                f"Cover finished, but no audio URL was found: {json.dumps(data)[:500]}"
            )
        await show("Mengunduh hasil", 90)
        output = await to_mp3(await fetch_buffer_limited(audio_url, timeout=120))
        await show("Sending audio to WhatsApp", 95)
        await ctx.reply(
            {
                "audio": output,
                "mimetype": "audio/mpeg",
                "ptt": False,
                "filename": f"Cover {voice['title']}.mp3",
            }
        )
        await bar.done(f"🎤 Voice cover: {voice['title']}\n✅ Done, audio sent")
    except Exception as exc:
        note("error", str(exc))
        await bar.fail(f"Failed to create the cover: {exc}")
        await send_log(ctx, log)


PLUGIN = (
    plugin("rvc", "vcover")
    .in_("tools")
    .desc("AI voice cover with fictional character voices")
    .prefix_only()
    .cooldown(60)
    .signal(
        "User asks to make a voice cover from audio with a fictional character voice",
        [".rvc miku", ".rvc list"],
    )
    .run(run)
)
