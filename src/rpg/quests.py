import time

from src.rpg.exp import add_exp

DAY_MS = 24 * 60 * 60 * 1000
QUEST_DEFS = (
    {"id": "hunt_3", "type": "hunt_wins", "target": 3, "exp": 40, "aether": 50, "name": {"en": "Hunter Novice", "id": "Pemburu Pemula"}, "desc": {"en": "Win 3 hunts", "id": "Menang 3x hunt"}},
    {"id": "hunt_10", "type": "hunt_wins", "target": 10, "exp": 120, "aether": 150, "name": {"en": "Monster Slayer", "id": "Pembasmi Monster"}, "desc": {"en": "Win 10 hunts", "id": "Menang 10x hunt"}},
    {"id": "earn_200", "type": "earn_aether", "target": 200, "exp": 60, "aether": 80, "name": {"en": "Aether Collector", "id": "Kolektor Aether"}, "desc": {"en": "Earn 200Æ from hunts", "id": "Dapat 200Æ dari hunt"}},
    {"id": "earn_500", "type": "earn_aether", "target": 500, "exp": 150, "aether": 200, "name": {"en": "Rich Adventurer", "id": "Petualang Kaya"}, "desc": {"en": "Earn 500Æ from hunts", "id": "Dapat 500Æ dari hunt"}},
)


def ensure_quests(char: dict) -> None:
    quests = char.get("quests")
    if not isinstance(quests, dict):
        quests = {}
        char["quests"] = quests
    day_key = int(time.time() * 1000) // DAY_MS
    if quests.get("dayKey") != day_key:
        quests.clear()
        quests.update({"dayKey": day_key, "progress": {}, "claimed": {}})
    progress = quests.setdefault("progress", {})
    claimed = quests.setdefault("claimed", {})
    for quest in QUEST_DEFS:
        progress.setdefault(quest["id"], 0)
        claimed.setdefault(quest["id"], False)


def track_quest(char: dict, quest_type: str, amount: int = 1) -> None:
    ensure_quests(char)
    quests = char["quests"]
    for quest in QUEST_DEFS:
        if quest["type"] != quest_type or quests["claimed"].get(quest["id"]):
            continue
        current = quests["progress"].get(quest["id"]) or 0
        quests["progress"][quest["id"]] = min(quest["target"], current + amount)


def claim_quest(char: dict, quest_id: str) -> dict:
    ensure_quests(char)
    quest = next((q for q in QUEST_DEFS if q["id"] == quest_id), None)
    if not quest:
        return {"ok": False, "reason": "INVALID"}
    if char["quests"]["claimed"].get(quest_id):
        return {"ok": False, "reason": "CLAIMED"}
    progress = char["quests"]["progress"].get(quest_id) or 0
    if progress < quest["target"]:
        return {"ok": False, "reason": "INCOMPLETE", "prog": progress, "target": quest["target"]}
    char["quests"]["claimed"][quest_id] = True
    char["aether"] = int(char.get("aether") or 0) + quest["aether"]
    level_result = add_exp(char, quest["exp"])
    return {"ok": True, "def": quest, "aether": quest["aether"], "exp": quest["exp"], "levelResult": level_result}


def build_quest_text(char: dict, lang: str = "id") -> str:
    ensure_quests(char)
    blocks = []
    for quest in QUEST_DEFS:
        progress = char["quests"]["progress"].get(quest["id"]) or 0
        done = char["quests"]["claimed"].get(quest["id"])
        bar = "✅" if done else ("🎁" if progress >= quest["target"] else "⬜")
        name = quest["name"].get(lang) or quest["name"]["en"]
        desc = quest["desc"].get(lang) or quest["desc"]["en"]
        blocks.append(f"{bar} *{name}*\n   {desc}\n   {progress}/{quest['target']} · +{quest['exp']} EXP · +{quest['aether']}Æ")
    return "\n\n".join(blocks)
