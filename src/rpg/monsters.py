import random


def _mon(id, emoji, en, ind, min_lv, max_lv, hp, atk, exp, aether):
    return {
        "id": id,
        "emoji": emoji,
        "name": {"en": en, "id": ind},
        "minLevel": min_lv,
        "maxLevel": max_lv,
        "hp": hp,
        "atk": atk,
        "exp": exp,
        "aether": aether,
    }


MONSTERS = {
    m["id"]: m
    for m in (
        _mon("slime", "🟢", "Slime", "Slime", 1, 8, 100, 14, 18, (5, 15)),
        _mon("wolf", "🐺", "Wolf", "Serigala", 3, 12, 160, 22, 32, (10, 25)),
        _mon("goblin", "👺", "Goblin", "Goblin", 5, 18, 230, 30, 48, (15, 35)),
        _mon("skeleton", "💀", "Skeleton", "Tengkorak", 10, 25, 320, 40, 70, (20, 50)),
        _mon("orc", "👹", "Orc", "Orc", 15, 35, 480, 52, 110, (30, 70)),
        _mon("wyvern", "🐉", "Wyvern", "Wyvern", 25, 50, 750, 72, 180, (50, 120)),
        _mon("demon", "😈", "Demon", "Iblis", 40, 70, 1150, 100, 280, (80, 200)),
        _mon("dragon", "🔥", "Dragon", "Naga", 60, 100, 1800, 135, 450, (150, 400)),
    )
}
MONSTER_LIST = tuple(MONSTERS.keys())


def get_monsters_for_level(level: int) -> list[dict]:
    return [m for m in MONSTERS.values() if level >= m["minLevel"] and level <= m["maxLevel"] + 5]


def pick_monster(level: int, preferred_id: str | None) -> dict:
    if preferred_id and preferred_id in MONSTERS:
        monster = MONSTERS[preferred_id]
        if level < monster["minLevel"]:
            return {"error": "TOO_WEAK", "monster": monster}
        return {"monster": monster}
    pool = get_monsters_for_level(level)
    if not pool:
        return {"monster": MONSTERS["slime"]}
    return {"monster": random.choice(pool)}


def scale_monster(base: dict, player_level: int) -> dict:
    span = max(1, base["maxLevel"] - base["minLevel"])
    ratio_t = max(0.0, min(1.0, (player_level - base["minLevel"]) / span))
    ratio = 0.8 + ratio_t * 0.45
    enraged = random.random() < 0.12
    boost = 1.3 if enraged else 1
    out = dict(base)
    out.update(
        {
            "hp": int(base["hp"] * ratio * boost),
            "atk": int(base["atk"] * ratio * boost),
            "exp": int(base["exp"] * (0.9 + ratio_t * 0.3) * (1.4 if enraged else 1)),
            "aetherMin": base["aether"][0],
            "aetherMax": base["aether"][1],
            "enraged": enraged,
        }
    )
    return out
