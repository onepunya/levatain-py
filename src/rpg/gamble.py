import math
import random
import time

GAMBLE_MIN = 10
GAMBLE_MAX = 500
GAMBLE_COOLDOWN_MS = 20_000
COIN_MULTIPLIER = 1.9
_last_gamble: dict[str, float] = {}


def can_gamble(primary_id: str) -> dict:
    left = GAMBLE_COOLDOWN_MS - (int(time.time() * 1000) - _last_gamble.get(primary_id, 0))
    if left > 0:
        return {"ok": False, "waitMs": left}
    return {"ok": True}


def mark_gamble(primary_id: str) -> None:
    _last_gamble[primary_id] = int(time.time() * 1000)


def parse_bet(raw, wallet) -> dict:
    try:
        amount = int(float(raw or 0))
    except (TypeError, ValueError):
        amount = 0
    if amount < GAMBLE_MIN:
        return {"ok": False, "reason": "MIN"}
    if amount > GAMBLE_MAX:
        return {"ok": False, "reason": "MAX"}
    if amount > int(wallet or 0):
        return {"ok": False, "reason": "NO_MONEY", "have": int(wallet or 0)}
    return {"ok": True, "amount": amount}


def coin_flip(char: dict, amount: int, pick) -> dict:
    side = str(pick or "").lower()
    valid = ("h", "head", "heads", "a", "angka", "t", "tail", "tails", "g", "gambar")
    if side not in valid:
        return {"ok": False, "reason": "BAD_PICK"}
    player_heads = side in ("h", "head", "heads", "a", "angka")
    result_heads = random.random() < 0.5
    win = player_heads == result_heads
    char["aether"] = int(char.get("aether") or 0) - amount
    payout = 0
    if win:
        payout = math.floor(amount * COIN_MULTIPLIER)
        char["aether"] += payout
    return {
        "ok": True,
        "win": win,
        "amount": amount,
        "payout": payout,
        "result": "heads" if result_heads else "tails",
        "pick": "heads" if player_heads else "tails",
        "wallet": char["aether"],
    }


def format_wait_short(ms: float) -> str:
    secs = math.ceil(ms / 1000)
    if secs >= 60:
        return f"{secs // 60}m {secs % 60}s"
    return f"{secs}s"
