import math
import random
import time

from src.rpg.exp import add_exp
from src.rpg.inventory import add_item, get_effective_stats
from src.rpg.items import roll_drops
from src.rpg.monsters import pick_monster, scale_monster

HUNT_COOLDOWN_MS = 45_000
_active_hunts: set[str] = set()


def is_hunting(primary_id: str) -> bool:
    return primary_id in _active_hunts


def set_hunting(primary_id: str, value: bool) -> None:
    if value:
        _active_hunts.add(primary_id)
    else:
        _active_hunts.discard(primary_id)


def can_hunt(char: dict) -> dict:
    now = int(time.time() * 1000)
    left = HUNT_COOLDOWN_MS - (now - int(char.get("lastHunt") or 0))
    if left > 0:
        return {"ok": False, "waitMs": left}
    return {"ok": True}


def player_atk(char: dict) -> int:
    stats = get_effective_stats(char)
    cls = char.get("class")
    if cls == "swordman":
        base = stats["str"] * 1.15 + stats["dex"] * 0.3
    elif cls == "mage":
        base = stats["int"] * 1.25 + stats["dex"] * 0.25
    elif cls == "archer":
        base = stats["agi"] * 1.0 + stats["dex"] * 0.85
    elif cls == "guardian":
        base = stats["str"] * 0.9 + stats["vit"] * 0.35
    else:
        base = stats["str"] * 0.9 + stats["int"] * 0.5
    return math.floor(base + char.get("level", 1) * 1.5)


def player_def(char: dict) -> int:
    stats = get_effective_stats(char)
    return math.floor(stats["vit"] * 0.65 + char.get("level", 1) * 1.3)


def player_max_hp(char: dict) -> int:
    stats = get_effective_stats(char)
    return math.floor(70 + stats["vit"] * 5.5 + char.get("level", 1) * 11)


def _roll_crit(char: dict) -> bool:
    crt = get_effective_stats(char)["crt"]
    chance = min(40, 5 + crt * 1.2)
    return random.random() * 100 < chance


def _damage_range(atk: int, defense: int) -> int:
    raw = max(1, atk - defense * 0.22)
    variance = 0.8 + random.random() * 0.4
    return max(1, math.floor(raw * variance))


def resolve_battle(char: dict, preferred_id: str | None = None) -> dict:
    picked = pick_monster(char.get("level", 1), preferred_id)
    if picked.get("error") == "TOO_WEAK":
        return {"error": "TOO_WEAK", "monster": picked["monster"]}
    monster = scale_monster(picked["monster"], char.get("level", 1))
    p_atk = player_atk(char)
    p_def = player_def(char)
    p_hp = player_max_hp(char)
    m_hp = monster["hp"]
    turns = 0
    log = []
    while p_hp > 0 and m_hp > 0 and turns < 24:
        turns += 1
        crit = _roll_crit(char)
        dmg = _damage_range(p_atk, math.floor(monster["atk"] * 0.12))
        if crit:
            dmg = math.floor(dmg * 1.55)
        m_hp -= dmg
        log.append({"actor": "player", "dmg": dmg, "crit": crit, "mHp": max(0, m_hp)})
        if m_hp <= 0:
            break
        m_dmg = _damage_range(monster["atk"], p_def)
        p_hp -= m_dmg
        log.append({"actor": "monster", "dmg": m_dmg, "pHp": max(0, p_hp)})
    won = m_hp <= 0 and p_hp > 0
    fled = turns >= 24 and m_hp > 0 and p_hp > 0
    exp_gain = 0
    aether_gain = 0
    drops = []
    if won:
        exp_gain = monster["exp"]
        aether_gain = random.randint(monster["aetherMin"], monster["aetherMax"])
        char["aether"] = int(char.get("aether") or 0) + aether_gain
        level_result = add_exp(char, exp_gain)
        from src.rpg.quests import track_quest

        track_quest(char, "hunt_wins", 1)
        track_quest(char, "earn_aether", aether_gain)
        for item_id in roll_drops(monster["id"]):
            result = add_item(char, item_id, 1)
            if result.get("ok"):
                drops.append(item_id)
    elif fled:
        exp_gain = int(monster["exp"] * 0.15)
        level_result = add_exp(char, exp_gain)
    else:
        exp_gain = int(monster["exp"] * 0.1)
        level_result = add_exp(char, exp_gain)
    char["lastHunt"] = int(time.time() * 1000)
    return {
        "won": won,
        "fled": fled,
        "monster": monster,
        "expGain": exp_gain,
        "aetherGain": aether_gain,
        "levelResult": level_result,
        "turns": turns,
        "log": log,
        "drops": drops,
        "playerHpLeft": max(0, p_hp),
        "playerHpMax": player_max_hp(char),
    }


def format_wait_short(ms: float) -> str:
    secs = math.ceil(ms / 1000)
    if secs >= 60:
        return f"{secs // 60}m {secs % 60}s"
    return f"{secs}s"
