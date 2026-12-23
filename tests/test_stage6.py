import asyncio
import sys
import tempfile
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from src.config import load_settings, set_config
from src.core import pipeline
from src.core.handler import handler

pipeline.cooldown_left = lambda *a, **k: 0


async def _no_limit(*args, **kwargs):
    return {"ok": True}


pipeline.check_and_consume = _no_limit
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
        print(f"FAIL {name} {str(detail)[:300]}")


class RSock(FakeSock):
    def __init__(self, settings):
        super().__init__(settings)
        self.client = SimpleNamespace(download_any=self._download)

    async def _download(self, media):
        return b""

    async def send_presence_update(self, state, jid):
        return None


def last_text(sock):
    return sock.sent[-1][1].get("text", "") if sock.sent else ""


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
        gemini_api_key="",
        deepseek_api_key="",
        dashboard_password="",
    )
    set_config(settings)
    dbmod.reset_db_cache()
    counters = load_plugins(settings.plugins_dir)
    check("plugins load", counters["fail"] == 0 and len(plugins) >= 170, f"{len(plugins)} cmds, {counters}")

    A = "628555555555"
    B = "628666666666"
    sock = RSock(settings)
    db = await dbmod.load_db()
    db["settings"]["praiseGate"] = {"enabled": False, "target": ""}

    sock.sent.clear()
    await handler(sock, make_event("!rpg", sender=A))
    check("rpg overview", "RPG" in last_text(sock) and "Classes" in last_text(sock), last_text(sock))

    D = "628888888888"
    E = "628999999999"
    sock.sent.clear()
    await handler(sock, make_event("!start swordman id", sender=D))
    check("start requires register", "register" in last_text(sock).lower() or "daftar" in last_text(sock).lower(), last_text(sock))

    for number, name in ((A, "Alice01"), (B, "Bobby01"), (E, "Dave01")):
        sock.sent.clear()
        await handler(sock, make_event(f"!register {name} 20 Jabar", sender=number))
        check(f"register {name}", "Registration successful" in last_text(sock), last_text(sock))

    sock.sent.clear()
    await handler(sock, make_event("!start swordman", sender=E))
    check("start needs lang", "id" in last_text(sock) and "en" in last_text(sock), last_text(sock))

    sock.sent.clear()
    await handler(sock, make_event("!start swordman id", sender=A))
    db = await dbmod.load_db()
    char_a = db["users"][f"{A}@s.whatsapp.net"]["rpg"]
    check("start ok", char_a["class"] == "swordman" and char_a["aether"] == 500 and "Karakter dibuat" in last_text(sock), last_text(sock))

    sock.sent.clear()
    await handler(sock, make_event("!start mage id", sender=A))
    check("start already", "sudah punya karakter" in last_text(sock).lower(), last_text(sock))

    sock.sent.clear()
    await handler(sock, make_event("!start mage id", sender=B))
    check("start B", "Karakter dibuat" in last_text(sock), last_text(sock))

    sock.sent.clear()
    await handler(sock, make_event("!profile", sender=A))
    check("profile", "PROFIL KARAKTER" in last_text(sock) and "Swordman" in last_text(sock), last_text(sock))

    sock.sent.clear()
    await handler(sock, make_event("!daily", sender=A))
    db = await dbmod.load_db()
    check("daily", db["users"][f"{A}@s.whatsapp.net"]["rpg"]["aether"] == 700, last_text(sock))

    sock.sent.clear()
    await handler(sock, make_event("!shop", sender=A))
    check("shop", "wooden_sword" in last_text(sock), last_text(sock))

    sock.sent.clear()
    await handler(sock, make_event("!buy wooden_sword", sender=A))
    db = await dbmod.load_db()
    check("buy", db["users"][f"{A}@s.whatsapp.net"]["rpg"]["aether"] == 640 and "Membeli" in last_text(sock), last_text(sock))

    sock.sent.clear()
    await handler(sock, make_event("!equip wooden_sword", sender=A))
    db = await dbmod.load_db()
    check("equip", db["users"][f"{A}@s.whatsapp.net"]["rpg"]["equipment"]["weapon"] == "wooden_sword", last_text(sock))

    sock.sent.clear()
    await handler(sock, make_event("!unequip weapon", sender=A))
    db = await dbmod.load_db()
    check("unequip", db["users"][f"{A}@s.whatsapp.net"]["rpg"]["equipment"]["weapon"] is None, last_text(sock))

    sock.sent.clear()
    await handler(sock, make_event("!inv", sender=A))
    check("inv", "Pedang Kayu" in last_text(sock) and "1/24" in last_text(sock), last_text(sock))

    sock.sent.clear()
    await handler(sock, make_event("!hunt slime", sender=A))
    db = await dbmod.load_db()
    char_a = db["users"][f"{A}@s.whatsapp.net"]["rpg"]
    check("hunt win", "MENANG" in last_text(sock) and char_a["lastHunt"] > 0 and char_a["exp"] > 0, last_text(sock))

    sock.sent.clear()
    await handler(sock, make_event("!hunt", sender=A))
    check("hunt cooldown", "cooldown hunt" in last_text(sock).lower(), last_text(sock))

    sock.sent.clear()
    await handler(sock, make_event("!hunt dragon", sender=B))
    check("hunt too weak", "terlalu lemah" in last_text(sock).lower(), last_text(sock))

    sock.sent.clear()
    await handler(sock, make_event("!bank deposit 100", sender=A))
    db = await dbmod.load_db()
    check("bank deposit", db["users"][f"{A}@s.whatsapp.net"]["rpg"]["bank"] == 100, last_text(sock))

    sock.sent.clear()
    await handler(sock, make_event("!balance", sender=A))
    check("balance", "Wallet" in last_text(sock) or "Dompet" in last_text(sock), last_text(sock))

    sock.sent.clear()
    await handler(sock, make_event("!bank withdraw all", sender=A))
    db = await dbmod.load_db()
    check("bank withdraw all", db["users"][f"{A}@s.whatsapp.net"]["rpg"]["bank"] == 0, last_text(sock))

    sock.sent.clear()
    await handler(sock, make_event("!judi coin 20 head", sender=A))
    text = last_text(sock)
    check("judi coin", "MENANG" in text or "KALAH" in text, text)

    sock.sent.clear()
    await handler(sock, make_event("!pay 628666666666 50", sender=A))
    db = await dbmod.load_db()
    check("pay", db["users"][f"{B}@s.whatsapp.net"]["rpg"]["aether"] == 550 and "Mengirim" in last_text(sock), last_text(sock))

    sock.sent.clear()
    await handler(sock, make_event("!give 628666666666 wooden_sword 1", sender=A))
    db = await dbmod.load_db()
    names_b = [entry["id"] for entry in db["users"][f"{B}@s.whatsapp.net"]["rpg"]["inventory"]]
    check("give", "wooden_sword" in names_b and "Memberi" in last_text(sock), last_text(sock))

    sock.sent.clear()
    await handler(sock, make_event("!quest", sender=A))
    check("quest list", "Pemburu Pemula" in last_text(sock), last_text(sock))

    sock.sent.clear()
    await handler(sock, make_event("!quest claim hunt_3", sender=A))
    check("quest incomplete", "belum selesai" in last_text(sock).lower(), last_text(sock))

    sock.sent.clear()
    await handler(sock, make_event("!party create", sender=A))
    check("party create", "Party dibuat" in last_text(sock), last_text(sock))

    sock.sent.clear()
    await handler(sock, make_event("!party invite 628666666666", sender=A))
    check("party invite", "Mengundang" in last_text(sock) and "Bobby01" in last_text(sock), last_text(sock))

    sock.sent.clear()
    await handler(sock, make_event("!party accept", sender=B))
    db = await dbmod.load_db()
    check("party accept", db["users"][f"{B}@s.whatsapp.net"]["rpg"]["partyId"] is not None and "Bergabung" in last_text(sock), last_text(sock))

    sock.sent.clear()
    await handler(sock, make_event("!party", sender=A))
    check("party info", "(2/4)" in last_text(sock) and "Bobby01" in last_text(sock), last_text(sock))

    sock.sent.clear()
    await handler(sock, make_event("!party leave", sender=B))
    db = await dbmod.load_db()
    check("party leave", db["users"][f"{B}@s.whatsapp.net"]["rpg"]["partyId"] is None, last_text(sock))

    C = "628777777777"
    sock.sent.clear()
    await handler(sock, make_event("!register Carol01 21 Jabar", sender=C))
    sock.sent.clear()
    await handler(sock, make_event("!start archer en", sender=C))
    sock.sent.clear()
    await handler(sock, make_event("!guild create Dragon", sender=C))
    db = await dbmod.load_db()
    check("guild create", db["users"][f"{C}@s.whatsapp.net"]["rpg"]["guildId"] is not None and "created" in last_text(sock), last_text(sock))

    sock.sent.clear()
    await handler(sock, make_event("!guild list", sender=C))
    check("guild list", "Dragon" in last_text(sock), last_text(sock))

    sock.sent.clear()
    await handler(sock, make_event("!guild leave", sender=C))
    check("guild leave", "Left the guild" in last_text(sock) or "Keluar dari guild" in last_text(sock), last_text(sock))

    sock.sent.clear()
    await handler(sock, make_event("!lb", sender=A))
    check("leaderboard", "Alice01" in last_text(sock) and "Bobby01" in last_text(sock), last_text(sock))

    sock.sent.clear()
    await handler(sock, make_event("!setlang en", sender=A))
    check("setlang", "English" in last_text(sock), last_text(sock))
    sock.sent.clear()
    await handler(sock, make_event("!profile", sender=A))
    check("profile english", "CHARACTER PROFILE" in last_text(sock), last_text(sock))

    print(f"\n{PASSED}/{PASSED + FAILED} passed")
    return 0 if FAILED == 0 else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
