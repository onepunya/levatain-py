import re
import time

from src.config import config_ref
from src.storage.db import get_db

PENDING_TTL = 3 * 60_000
MIN_WORDS = 5
NAME_RE = re.compile(r"\bfox(y|ie)?\b", re.I)
PRAISE = (
    "ganteng", "tampan", "keren", "kece", "hebat", "pintar", "pinter", "jago", "mantap", "terbaik",
    "baik", "dewa", "suhu", "sultan", "goat", "raja", "king", "legend", "legenda", "sayang", "cinta",
    "suka", "kagum", "idola", "panutan", "bucin", "love", "handsome", "genius", "jenius", "best",
    "cool", "awesome", "amazing", "luar biasa", "top", "sempurna", "perfect", "tercinta", "terganteng",
    "terkeren", "terhebat", "cakep", "rajin", "dermawan",
)
REJECT_TEXT = {
    "short": "❌ Too short. Put some heart into the compliment, at least 5 words.",
    "name": "❌ Who is the compliment for? Mention *Fox* by name.",
    "praise": "❌ That doesn't sound like praise yet. Flatter Fox properly!",
    "repeat": "❌ Copy-pasting the same compliment? Write a new one.",
}
_pending: dict[str, dict] = {}
_last_praise: dict[str, str] = {}


def _digits(value) -> str:
    return re.sub(r"\D", "", str(value or ""))


def settings() -> dict:
    db = get_db() or {}
    data = db.setdefault("settings", {})
    gate = data.setdefault("praiseGate", {"enabled": bool(config_ref().praise_target), "target": config_ref().praise_target})
    return gate


def is_target(sender_ids=None) -> bool:
    cfg = settings()
    if not cfg.get("enabled"):
        return False
    number = _digits(cfg.get("target"))
    if not number:
        return False
    return any(number in _digits(sender) for sender in (sender_ids or []))


def hold(primary_id: str, run, label: str) -> None:
    _pending[primary_id] = {"run": run, "label": label, "expires": time.time() * 1000 + PENDING_TTL}


def has_pending(primary_id: str) -> bool:
    item = _pending.get(primary_id)
    if not item:
        return False
    if item["expires"] < time.time() * 1000:
        _pending.pop(primary_id, None)
        return False
    return True


def _validate(text: str, primary_id: str) -> dict:
    clean = re.sub(r"\s+", " ", str(text or "").strip().lower())
    if len(clean.split(" ")) < MIN_WORDS:
        return {"ok": False, "why": "short"}
    if not NAME_RE.search(clean):
        return {"ok": False, "why": "name"}
    if _last_praise.get(primary_id) == clean:
        return {"ok": False, "why": "repeat"}
    if not any(word in clean for word in PRAISE):
        return {"ok": False, "why": "praise"}
    return {"ok": True, "clean": clean}


def prompt_text(label: str) -> str:
    return (
        f"🔒 *Access on hold!*\n\nBefore using *{label}*, you have to praise *Fox* first.\nType one compliment (at least {MIN_WORDS} words) that mentions Fox.\n\n_Example: \"Fox is the coolest and most handsome in the whole world\"_"
    )


async def handle_attempt(sock, ctx) -> bool:
    if not has_pending(ctx.primary_id):
        return False
    job = _pending[ctx.primary_id]
    result = _validate(ctx.body, ctx.primary_id)
    if not result["ok"]:
        await ctx.reply(REJECT_TEXT.get(result["why"], REJECT_TEXT["praise"]))
        return True
    if _pending.get(ctx.primary_id) is not job:
        return True
    _pending.pop(ctx.primary_id, None)
    _last_praise[ctx.primary_id] = result["clean"]
    await ctx.reply("✅ Pujian diterima. Fox tersanjung. Silakan lanjut~")
    await job["run"]()
    return True
