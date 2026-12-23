import asyncio
import base64
import json
import sys
import tempfile
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from src.config import load_settings, set_config
from src.core.handler import handler
from src.core.loader import load_plugins, plugins
from src.storage import db as dbmod
from test_engine import FakeSock, make_event

PASSED = 0
FAILED = 0


def check(name, condition, detail=""):
    global PASSED, FAILED
    if condition:
        PASSED += 1
        print(f"PASS {name}")
    else:
        FAILED += 1
        print(f"FAIL {name} {detail}")


class MediaSock(FakeSock):
    def __init__(self, settings):
        super().__init__(settings)
        self.client = SimpleNamespace(download_any=self._download)

    async def _download(self, media):
        return b""

    async def send_presence_update(self, state, jid):
        return None


async def main():
    tmp = Path(tempfile.mkdtemp())
    settings = load_settings(ROOT)
    settings = replace(
        settings,
        database_path=tmp / "db.json",
        owner_number="628111111111",
        owner_numbers=("628111111111",),
        owner_lid="",
        pairing_mode="qr",
        pairing_number="",
        praise_target="",
        bot_mode="public",
        plugins_dir=ROOT / "plugins",
    )
    set_config(settings)
    dbmod.reset_db_cache()
    counters = load_plugins(settings.plugins_dir)
    check("plugins load", counters["fail"] == 0 and len(plugins) >= 110, f"{len(plugins)} cmds, {counters}")

    from src.api import download as dl
    from src.api import youtube as yt
    from plugins.download import play as play_plugin
    from plugins.download import youtube as yt_plugin

    check("yt extract id", yt.extract_video_id("https://youtu.be/jNQXAC9IVRw") == "jNQXAC9IVRw")
    check(
        "yt extract id watch",
        yt.extract_video_id("https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=10") == "dQw4w9WgXcQ",
    )
    check(
        "yt extract id shorts",
        yt.extract_video_id("https://youtube.com/shorts/abcdefghijk") == "abcdefghijk",
    )

    sock = MediaSock(settings)
    db = await dbmod.load_db()
    db["settings"]["praiseGate"] = {"enabled": False, "target": ""}

    async def fake_yt(url, fmt="mp4", on_progress=None):
        return {"title": "Test Song", "thumbnail": None, "format": fmt, "data": b"ID3fake", "size": 7, "backend": "fake"}

    async def fake_play(query, on_progress=None):
        return {
            "title": "Test Song",
            "channel": "Ch",
            "duration": "3:00",
            "thumbnail": None,
            "data": b"ID3fake",
            "size": 7,
            "source_video": "https://youtu.be/x",
            "backend": "fake",
        }

    plugins["ytmp3"].run.__globals__["yt_download"] = fake_yt
    plugins["play"].run.__globals__["youtube_play"] = fake_play

    sock.sent.clear()
    await handler(sock, make_event("!ytmp3 https://youtu.be/jNQXAC9IVRw"))
    check(
        "ytmp3 plugin",
        sock.sent and sock.sent[-1][1].get("audio") == b"ID3fake" and sock.sent[-1][1].get("mimetype") == "audio/mpeg",
        str(list(sock.sent[-1][1].keys())),
    )

    sock.sent.clear()
    await handler(sock, make_event("!ytmp4 https://youtu.be/jNQXAC9IVRw"))
    check("ytmp4 plugin", sock.sent and sock.sent[-1][1].get("video") == b"ID3fake", str(list(sock.sent[-1][1].keys())))

    sock.sent.clear()
    await handler(sock, make_event("!ytmp3"))
    check("ytmp3 needs url", sock.sent and "YouTube link" in sock.sent[-1][1]["text"], str(sock.sent[-1:]))

    sock.sent.clear()
    await handler(sock, make_event("!play shape of you"))
    check("play plugin", sock.sent and sock.sent[-1][1].get("audio") == b"ID3fake", str(list(sock.sent[-1][1].keys())))

    sock.sent.clear()
    await handler(sock, make_event("!play"))
    check("play needs query", sock.sent and "keyword" in sock.sent[-1][1]["text"], str(sock.sent[-1:]))

    payload = {"filename": "abc.mp4"}
    token = "x." + base64.urlsafe_b64encode(json.dumps(payload).encode()).decode().rstrip("=") + ".y"

    async def fake_ig(url):
        return [{"url": f"https://cdn.downloadgram.org/?token={token}", "type": "video"}]

    from plugins.download import instagram as ig_plugin
    from plugins.download import tiktok as tt_plugin

    async def fake_send(sock_, jid, url, media_type, caption="", quoted=None):
        sock_.sent.append((jid, {"remote": url, "type": media_type, "caption": caption}, quoted))

    plugins["instagram"].run.__globals__["instagram_download"] = fake_ig
    plugins["instagram"].run.__globals__["send_remote_media"] = fake_send
    sock.sent.clear()
    await handler(sock, make_event("!ig https://instagram.com/p/x"))
    check(
        "instagram plugin",
        sock.sent and sock.sent[-1][1].get("type") == "video" and "Instagram Downloaded" in sock.sent[-1][1].get("caption", ""),
        str(sock.sent[-1:]),
    )

    check("tiktok registered", "tiktok" in plugins and "threads" in plugins and "wallpaper" in plugins and "snackvideo" in plugins)

    async def fake_snack(url):
        return "https://example.com/v.mp4"

    from plugins.download import snackvideo as snack_plugin

    snack_plugin.snackvideo_download = fake_snack

    plugins["snackvideo"].run.__globals__["snackvideo_download"] = fake_snack
    plugins["snackvideo"].run.__globals__["send_remote_media"] = fake_send
    sock.sent.clear()
    await handler(sock, make_event("!snackvideo https://sck.io/p/x"))
    check("snackvideo plugin", sock.sent and sock.sent[-1][1].get("remote") == "https://example.com/v.mp4", str(sock.sent[-1:]))

    sock.sent.clear()
    await handler(sock, make_event("!snackvideo"))
    check("snackvideo needs url", sock.sent and "SnackVideo URL" in sock.sent[-1][1]["text"], str(sock.sent[-1:]))

    print(f"\n{PASSED}/{PASSED + FAILED} passed")
    return 0 if FAILED == 0 else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
