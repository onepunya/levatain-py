from src.rpg.schema import MAX_LEVEL, exp_to_next

GROWTH = {
    "swordman": {"str": 2, "vit": 1, "agi": 1},
    "mage": {"int": 2, "dex": 1, "vit": 1},
    "archer": {"agi": 2, "dex": 1, "crt": 1},
    "guardian": {"vit": 2, "str": 1, "dex": 1},
}


def _grow_stats(char: dict) -> None:
    stats = char.setdefault("stats", {})
    for key, value in GROWTH.get(char.get("class"), {"str": 1, "vit": 1}).items():
        stats[key] = (stats.get(key) or 0) + value


def add_exp(char: dict, amount) -> dict:
    old_level = char.get("level", 1)
    remaining = max(0, int(amount))
    while remaining > 0 and char["level"] < MAX_LEVEL:
        need = exp_to_next(char["level"])
        if char.get("exp", 0) + remaining < need:
            char["exp"] = char.get("exp", 0) + remaining
            remaining = 0
            break
        remaining -= need - char.get("exp", 0)
        char["exp"] = 0
        char["level"] += 1
        _grow_stats(char)
    if char["level"] >= MAX_LEVEL:
        char["level"] = MAX_LEVEL
        char["exp"] = 0
    return {
        "leveled": char["level"] > old_level,
        "levelsGained": char["level"] - old_level,
        "newLevel": char["level"],
        "oldLevel": old_level,
    }


def exp_progress(char: dict) -> dict:
    if char.get("level", 1) >= MAX_LEVEL:
        return {"current": 0, "needed": 0, "percent": 100}
    needed = exp_to_next(char["level"])
    percent = min(100, int((char.get("exp", 0) / needed) * 100)) if needed else 100
    return {"current": char.get("exp", 0), "needed": needed, "percent": percent}
