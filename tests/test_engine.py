import asyncio
import sys
import tempfile
import time
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from neonize.proto.waE2E.WAWebProtobufsE2E_pb2 import ExtendedTextMessage, Message
from neonize.proto.Neonize_pb2 import Message as MessageEv, MessageInfo, MessageSource
from neonize.utils import build_jid

from src.config import load_settings, set_config
from src.core.handler import handler
from src.core.loader import load_plugins, plugins
from src.storage import db as dbmod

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


def make_group_info():
    jid_proto = lambda value: build_jid(value, "s.whatsapp.net")
    return SimpleNamespace(
        JID=build_jid("1203630001", "g.us"),
        OwnerJID=jid_proto("628111111111"),
        GroupName=SimpleNamespace(Name="Test Group"),
        GroupTopic=SimpleNamespace(Topic="Topic"),
        GroupAnnounce=SimpleNamespace(IsAnnounce=False),
        GroupLocked=SimpleNamespace(isLocked=False),
        Participants=[
            SimpleNamespace(JID=jid_proto("628000000000"), PhoneNumber=jid_proto("628000000000"), LID=build_jid("", "lid"), IsAdmin=True, IsSuperAdmin=False, DisplayName="Bot"),
            SimpleNamespace(JID=jid_proto("628111111111"), PhoneNumber=jid_proto("628111111111"), LID=build_jid("", "lid"), IsAdmin=True, IsSuperAdmin=False, DisplayName="Admin"),
            SimpleNamespace(JID=jid_proto("628222222222"), PhoneNumber=jid_proto("628222222222"), LID=build_jid("", "lid"), IsAdmin=False, IsSuperAdmin=False, DisplayName="Member"),
        ],
    )


class FakeSock:
    def __init__(self, settings):
        self.settings = settings
        self.sent = []
        self.group_actions = []
        self.bot = SimpleNamespace(started_at=time.time(), attempt_connected=True)
        self.group_info = make_group_info()

    def bot_number(self):
        return "628000000000"

    def bot_numbers(self):
        return ["628000000000"]

    async def send_message(self, to, content, quoted=None):
        self.sent.append((to, content, quoted))
        return None

    async def get_group_info(self, jid):
        return self.group_info

    def bust_group_cache(self, jid):
        return None

    async def kick(self, group, target):
        self.group_actions.append(("kick", group, target))

    async def promote(self, group, target):
        self.group_actions.append(("promote", group, target))

    async def demote(self, group, target):
        self.group_actions.append(("demote", group, target))

    async def get_about(self, jid):
        return "Hello"


def make_event(text, sender="628111111111", group=False, msg_id="MSG1", from_me=False):
    chat = build_jid("1203630001", "g.us") if group else build_jid(sender, "s.whatsapp.net")
    sender_jid = build_jid(sender, "s.whatsapp.net")
    source = MessageSource(Chat=chat, Sender=sender_jid, SenderAlt=sender_jid, IsFromMe=from_me, IsGroup=group)
    return MessageEv(
        Info=MessageInfo(MessageSource=source, ID=msg_id, Pushname="Tester", Timestamp=int(time.time())),
        Message=Message(conversation=text),
    )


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
    check("new plugin loader", len(plugins) >= 25 and counters["fail"] == 0, f"{len(plugins)} cmds, errors {counters}")

    sock = FakeSock(settings)
    db = await dbmod.load_db()
    db["settings"]["praiseGate"] = {"enabled": False, "target": ""}

    client = SimpleNamespace()
    await sock.send_message("628111111111", {"text": "!ping"})
    sock.sent.clear()
    await handler(sock, make_event("!ping"))
    check("ping replies", len(sock.sent) >= 1 and "Pong" in sock.sent[0][1]["text"], str(sock.sent))

    sock.sent.clear()
    await handler(sock, make_event("!menu"))
    check("menu replies", sock.sent and "commands" in str(sock.sent[-1][1].get("text", "")), str(sock.sent[-1:]))

    sock.sent.clear()
    await handler(sock, make_event("!limit"))
    check("limit card", sock.sent and "Limit Status" in sock.sent[-1][1]["text"], str(sock.sent))

    sock.sent.clear()
    await handler(sock, make_event("!register levatain 20 West Java"))
    check("register", sock.sent and "Registration successful" in sock.sent[-1][1]["text"], str(sock.sent))

    sock.sent.clear()
    await handler(sock, make_event("!setantilink", sender="628222222222", group=True))
    check("settings deny member", sock.sent and "admin" in sock.sent[-1][1]["text"].lower(), str(sock.sent))

    sock.sent.clear()
    await handler(sock, make_event("!setantilink on", sender="628111111111", group=True))
    db = await dbmod.load_db()
    check("settings toggle", db["groups"]["1203630001@g.us"]["antilink"] is True and sock.sent, str(sock.sent))

    sock.sent.clear()
    await handler(sock, make_event("!tagall hello", sender="628111111111", group=True))
    check("tagall", sock.sent and "@628222222222" in sock.sent[-1][1]["text"], str(sock.sent))

    sock.sent.clear()
    await handler(sock, make_event("!infogroup", sender="628222222222", group=True))
    check("infogroup", sock.sent and "Test Group" in sock.sent[-1][1]["text"], str(sock.sent))

    sock.sent.clear()
    await handler(sock, make_event("!mode public", sender="628111111111"))
    check("mode", sock.sent and "Public" in sock.sent[-1][1]["text"], str(sock.sent))

    sock.sent.clear()
    await handler(sock, make_event("!mode public", sender="628222222222"))
    check("mode owner only", sock.sent and "Owner only" in sock.sent[-1][1]["text"], str(sock.sent))

    sock.sent.clear()
    await handler(sock, make_event("!sys", sender="628222222222"))
    check("sys info", sock.sent and "System Info" in sock.sent[-1][1]["text"], str(sock.sent))

    sock.sent.clear()
    await handler(sock, make_event("!warn 628222222222 spam", sender="628111111111", group=True))
    db = await dbmod.load_db()
    check("warn add", sock.sent and "warned" in sock.sent[-1][1]["text"], str(sock.sent))

    sock.sent.clear()
    await handler(sock, make_event("!warnlist", sender="628111111111", group=True))
    check("warnlist", sock.sent and "WARN LIST" in sock.sent[-1][1]["text"], str(sock.sent))

    print(f"\n{PASSED}/{PASSED + FAILED} passed")
    return 0 if FAILED == 0 else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
