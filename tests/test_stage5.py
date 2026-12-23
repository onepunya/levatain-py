import asyncio
import socket
import sys
import tempfile
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import httpx

import src.ai as ai_mod
from src.ai import memory as ai_memory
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
    def __init__(self, settings, media: bytes = b""):
        super().__init__(settings)
        self.media = media
        self.client = SimpleNamespace(download_any=self._download)

    async def _download(self, media):
        return self.media

    async def send_presence_update(self, state, jid):
        return None


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


async def main():
    tmp = Path(tempfile.mkdtemp())
    port = free_port()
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
        gemini_api_key="",
        deepseek_api_key="",
        dashboard_port=port,
        dashboard_password="secret",
        dashboard_public=False,
        tunnel_enabled=False,
    )
    set_config(settings)
    dbmod.reset_db_cache()
    await ai_memory.reset_memory_cache()
    counters = load_plugins(settings.plugins_dir)
    check("plugins load", counters["fail"] == 0 and len(plugins) >= 150, f"{len(plugins)} cmds, {counters}")

    sock = MediaSock(settings)
    db = await dbmod.load_db()
    db["settings"]["praiseGate"] = {"enabled": False, "target": ""}

    ai_calls = []

    async def fake_chat(messages, system=None):
        ai_calls.append(messages)
        return f"jawaban:{messages[-1]['content']}"

    ai_mod.chat = fake_chat
    ai_mod.ai_available = lambda: True
    plugins["ai"].run.__globals__["chat"] = fake_chat

    sock.sent.clear()
    await handler(sock, make_event("halo apa kabar", sender="628222222222", msg_id="A1"))
    check(
        "ai private auto reply",
        sock.sent and sock.sent[-1][1].get("text") == "jawaban:halo apa kabar",
        str(sock.sent[-1:]),
    )
    history = await ai_memory.get_history("628222222222@s.whatsapp.net")
    check("ai memory saved", len(history) == 2 and history[0]["content"] == "halo apa kabar", str(history))

    sock.sent.clear()
    await handler(sock, make_event("pesan kedua", sender="628222222222", msg_id="A2"))
    check("ai history reused", len(ai_calls[-1]) == 3, str(len(ai_calls[-1])))

    sock.sent.clear()
    await handler(sock, make_event("halo semua", sender="628222222222", group=True, msg_id="A3"))
    check("ai group ignored without trigger", not sock.sent, str(sock.sent))

    sock.sent.clear()
    await handler(sock, make_event("lev apa kabar", sender="628222222222", group=True, msg_id="A4"))
    check(
        "ai group trigger word",
        sock.sent and sock.sent[-1][1].get("text") == "jawaban:apa kabar",
        str(sock.sent[-1:]),
    )

    sock.sent.clear()
    await handler(sock, make_event("!tidakada", sender="628222222222", msg_id="A5"))
    check("unknown command ignored by ai", not sock.sent, str(sock.sent))

    sock.sent.clear()
    await handler(sock, make_event("!ai reset", sender="628222222222", msg_id="A6"))
    history = await ai_memory.get_history("628222222222@s.whatsapp.net")
    check("ai reset command", sock.sent and "reset" in sock.sent[-1][1]["text"].lower() and not history, str(sock.sent[-1:]))

    sock.sent.clear()
    await handler(sock, make_event("!ai siapa einstein", sender="628333333333", msg_id="A7"))
    check("ai plugin", sock.sent and sock.sent[-1][1].get("text") == "jawaban:siapa einstein", str(sock.sent[-1:]))

    sock.sent.clear()
    await handler(sock, make_event("!memory", sender="628222222222", msg_id="A8"))
    check("memory plugin", sock.sent and "AI MEMORY" in sock.sent[-1][1]["text"], str(sock.sent[-1:]))

    async def fake_translate(text, target):
        return f"[{target}] {text}"

    for item in plugins.values():
        if "terjemah" in ((item.meta or {}).get("interface") or {}).get("cmd", ()):
            item.run.__globals__["translate"] = fake_translate
            break

    sock.sent.clear()
    await handler(sock, make_event("!tr en selamat pagi", sender="628222222222", msg_id="A9"))
    check(
        "translate plugin",
        sock.sent and "[English] selamat pagi" in sock.sent[-1][1]["text"],
        str(sock.sent[-1:]),
    )

    sock.sent.clear()
    await handler(sock, make_event("!imagine", sender="628222222222", msg_id="A10"))
    check("imagine needs prompt", sock.sent and "prompt" in sock.sent[-1][1]["text"].lower(), str(sock.sent[-1:]))

    sock.media = b"audio-bytes"

    async def fake_filter(buffer, chain):
        return b"filtered:" + chain.encode()

    for item in plugins.values():
        if "bassboost" in item.meta["interface"]["cmd"]:
            item.run.__globals__["apply_audio_filter"] = fake_filter
            break

    sock.sent.clear()
    await handler(sock, make_event("!bassboost", sender="628222222222", msg_id="E1"))
    check(
        "audiochanger without media",
        sock.sent and "audio/video" in sock.sent[-1][1]["text"].lower(),
        str(sock.sent[-1:]),
    )

    from neonize.proto.waE2E.WAWebProtobufsE2E_pb2 import AudioMessage, ContextInfo, ExtendedTextMessage
    from neonize.proto.waE2E.WAWebProtobufsE2E_pb2 import Message as ProtoMessage

    ctx_info = ContextInfo(
        quotedMessage=ProtoMessage(audioMessage=AudioMessage(mimetype="audio/mpeg")),
        stanzaID="Q5",
        participant="628222222222@s.whatsapp.net",
    )
    ev = make_event("!bassboost", sender="628444444444", msg_id="E2")
    ev.Message.CopyFrom(
        ProtoMessage(extendedTextMessage=ExtendedTextMessage(text="!bassboost", contextInfo=ctx_info))
    )
    sock.sent.clear()
    await handler(sock, ev)
    check(
        "audiochanger applies filter",
        sock.sent
        and sock.sent[-1][1].get("audio", b"").startswith(b"filtered:")
        and sock.sent[-1][1].get("filename") == "bassboost.mp3",
        str(sock.sent[-1:]),
    )
    check("audiochanger plugins registered", all(name in plugins for name in ("8d", "nightcore", "vaporwave", "robot")))

    from src.dashboard.dashboard import start_dashboard, stop_dashboard
    from src.runtime import state as runtime_state

    runtime_state.set_runtime(SimpleNamespace(started_at=0), sock)
    server = start_dashboard(port)
    check("dashboard started", server is not None)
    async with httpx.AsyncClient(timeout=5) as client:
        unauth = await client.get(f"http://127.0.0.1:{port}/api/status")
        check("dashboard requires auth", unauth.status_code == 401, str(unauth.status_code))
        auth = ("admin", "secret")
        status = await client.get(f"http://127.0.0.1:{port}/api/status", auth=auth)
        data = status.json() if status.status_code == 200 else {}
        check(
            "dashboard status api",
            status.status_code == 200
            and data.get("botName")
            and data.get("plugins", 0) >= 150
            and "recentLogs" in data
            and data.get("server", {}).get("hostname"),
            str(data)[:200],
        )
        page = await client.get(f"http://127.0.0.1:{port}/", auth=auth)
        check("dashboard index html", page.status_code == 200 and "dashboard-client" in page.text, str(page.status_code))
        css = await client.get(f"http://127.0.0.1:{port}/dashboard-client/styles.css", auth=auth)
        check("dashboard static file", css.status_code == 200 and len(css.text) > 1000, str(css.status_code))
    stop_dashboard()

    print(f"\n{PASSED}/{PASSED + FAILED} passed")
    return 0 if FAILED == 0 else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
