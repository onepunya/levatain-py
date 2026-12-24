import asyncio
import json
import random
import re
import time

from src.api.aisongmaker import AisongMakerError, client, extract_id
from src.core.plugin import plugin
from src.wa.progress import ProgressMessage

RANDOM_STYLES = [
    "Pop",
    "Pop Rock",
    "Acoustic Pop",
    "Lo-Fi",
    "R&B",
    "Jazz",
    "EDM",
    "Hip-Hop",
    "Indie Folk",
    "Ballad",
    "Synthwave",
    "Alternative Rock",
]
INTRO_TEXT = "🎵 *AI SONG MAKER — GUIDE*\n━━━━━━━━━━━━━━━━━━━━\nGenerate a full song automatically from lyrics or as an instrumental!\n\n*How to use:*\nCopy the format below, fill it in, and send:\n\n`.buatlagu\ntitle: Sunset in the City\nstyle: Pop Acoustic\ninstrumental: false\nexclude:\nvoice:\nlyrics:\nAt the end of the day I wait for you\nSoft wind whispers across the quiet night`\n\n*Fields:*\n• *title:* Song title _(empty = random)_\n• *style:* Music genre/style _(empty = random)_\n• *instrumental:* `true` / `false` _(auto `true` if lyrics are empty)_\n• *exclude:* Styles to exclude _(optional)_\n• *voice:* AI voice ID/name _(optional)_\n• *lyrics:* Song lyrics, supports multiple lines _(empty = instrumental)_\n━━━━━━━━━━━━━━━━━━━━"
KEYS = {
    "judul": "title",
    "title": "title",
    "style": "styles",
    "styles": "styles",
    "genre": "styles",
    "instrumental": "instrumental",
    "exclude": "excludeStyles",
    "excludestyles": "excludeStyles",
    "voice": "voice",
    "lirik": "lyrics",
    "lyrics": "lyrics",
}


def parse_song_input(raw: str) -> dict:
    result = {
        "title": "",
        "styles": "",
        "instrumental": None,
        "excludeStyles": "",
        "voice": "",
        "lyrics": "",
    }
    lyrics, in_lyrics = [], False
    for line in raw.splitlines():
        match = (
            None
            if in_lyrics
            else re.match(r"^\s*(%s)\s*:\s*(.*)$" % "|".join(KEYS), line, re.I)
        )
        if not match:
            if in_lyrics or line.strip():
                lyrics.append(line)
            continue
        key, value = KEYS[match.group(1).lower()], match.group(2).strip()
        if key == "lyrics":
            in_lyrics = True
            if value:
                lyrics.append(value)
        elif key == "instrumental":
            if re.match(r"^(true|yes|ya|1)$", value, re.I):
                result[key] = True
            elif re.match(r"^(false|no|tidak|0)$", value, re.I):
                result[key] = False
        else:
            result[key] = value
    result["lyrics"] = "\n".join(lyrics).strip()
    if not result["lyrics"]:
        result["lyrics"], result["instrumental"] = "[Instrumental]", True
    elif result["instrumental"] is None:
        result["instrumental"] = False
    result["styles"] = result["styles"] or random.choice(RANDOM_STYLES)
    result["title"] = result["title"] or f"AI Song {random.randint(1000, 9999)}"
    return result


def extract_audio_items(data) -> list[dict]:
    found = []

    def push(item):
        if not isinstance(item, dict):
            return
        for key in (
            "audio_url",
            "audioUrl",
            "url",
            "mp3_url",
            "mp3Url",
            "song_url",
            "songUrl",
        ):
            if item.get(key):
                if str(item[key]).startswith("http"):
                    found.append(
                        {
                            "url": item[key],
                            "title": item.get("title") or item.get("name"),
                        }
                    )
                return

    if isinstance(data, list):
        data = {"data": data}
    if isinstance(data, dict):
        group = next(
            (
                data[k]
                for k in ("data", "songs", "result")
                if isinstance(data.get(k), list)
            ),
            None,
        )
        if group is not None:
            for item in group:
                push(item)
        else:
            push(data.get("data"))
        push(data)
    return found


async def run(sock, ctx):
    raw = re.sub(r"^\S+[ \t]*", "", ctx.body or "").strip()
    if not raw:
        await ctx.reply(INTRO_TEXT)
        return
    song = parse_song_input(raw)
    flag = "true" if song["instrumental"] else "false"
    header = (
        f"⏳ *Generating your song...*\n\n• *Title:* {song['title']}\n• *Style:* {song['styles']}\n"
        f"• *Instrumental:* {flag}\n_This usually takes about 30–120 seconds._"
    )
    await ctx.typing()
    bar = ProgressMessage(sock, ctx.chat, quoted=ctx.raw)
    await bar.start(header)
    started = time.monotonic()

    async def spin():
        while True:
            await asyncio.sleep(3)
            await bar.stage(
                f"Generating song... ({int(time.monotonic() - started)}s)\n\n{header}"
            )

    timer = asyncio.create_task(spin())
    try:
        # Login otomatis (bikin akun baru bila sesi kosong / kredit habis).
        await client.ensure_session(on_status=lambda text: bar.stage(str(text)))
        try:
            data = await client.generate_song(**song)
        except AisongMakerError as exc:
            if "enough credit" not in str(exc).lower():
                raise
            await bar.stage("Out of credits, creating a new account")
            fresh = await client.ensure_session(
                force_new=True, on_status=lambda text: bar.stage(str(text))
            )
            if fresh.get("email"):
                await bar.stage(f"Akun baru: {fresh['email']}")
            data = await client.generate_song(**song)
        items = extract_audio_items(data)
        song_id = extract_id(data)
        if not items and song_id:
            items = extract_audio_items(await client.get_song_by_id(song_id))
        for attempt in range(10):
            if items:
                break
            if attempt:
                await asyncio.sleep(3)
            items = extract_audio_items(await client.get_songs(2))
        timer.cancel()
        if not items:
            await bar.done(f"{header}\n\n❌ Audio not found")
            await ctx.reply(
                f"⚠️ Song generation finished, but no audio URL was found.\n```{json.dumps(data)[:500]}```"
            )
            return
        await bar.done(f"{header}\n\n✅ Done, sending the song")
        for item in items:
            title = item["title"] or song["title"]
            await ctx.reply(
                {
                    "audio": item["url"],
                    "mimetype": "audio/mpeg",
                    "ptt": False,
                    "filename": re.sub(r"[^\w\s-]", "_", title) + ".mp3",
                }
            )
            await ctx.reply(
                f"🎵 *{title}*\n• *Style:* {song['styles']}\n• *Instrumental:* {flag}"
            )
    except Exception as exc:
        timer.cancel()
        hint = (
            " Account credits are used up, wait for the reset or top up."
            if "enough credit" in str(exc).lower()
            else ""
        )
        await bar.fail(f"{exc}{hint}")
    finally:
        timer.cancel()


PLUGIN = (
    plugin("buatlagu", "songmaker", "createsong")
    .in_("ai")
    .desc("Generate an AI song from lyrics or instrumental prompt")
    .prefix_only()
    .signal(
        "User asks to generate/create a song from lyrics or instrumental",
        ["buatlagu title: Sunset style: Pop lyrics: ..."],
    )
    .run(run)
)
