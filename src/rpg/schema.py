CURRENCY = {"name": "Aether", "symbol": "Æ"}

CLASSES = {
    "swordman": {
        "id": "swordman",
        "name": {"en": "Swordman", "id": "Swordman"},
        "emoji": "⚔️",
        "desc": {
            "en": "Balanced melee fighter. Strong physical attacks.",
            "id": "A balanced close-range fighter. Strong physical attacks.",
        },
        "base_stats": {"str": 12, "agi": 8, "vit": 10, "int": 4, "dex": 7, "crt": 5},
    },
    "mage": {
        "id": "mage",
        "name": {"en": "Mage", "id": "Mage"},
        "emoji": "🔮",
        "desc": {"en": "Master of elemental magic. High intelligence.", "id": "Ahli sihir elemen. Kecerdasan tinggi."},
        "base_stats": {"str": 4, "agi": 6, "vit": 6, "int": 14, "dex": 8, "crt": 6},
    },
    "archer": {
        "id": "archer",
        "name": {"en": "Archer", "id": "Archer"},
        "emoji": "🏹",
        "desc": {"en": "Ranged specialist. High agility and critical.", "id": "A long-range specialist. High agility and critical."},
        "base_stats": {"str": 7, "agi": 12, "vit": 7, "int": 5, "dex": 11, "crt": 9},
    },
    "guardian": {
        "id": "guardian",
        "name": {"en": "Guardian", "id": "Guardian"},
        "emoji": "🛡️",
        "desc": {"en": "Sturdy tank. High vitality and defense.", "id": "A sturdy tank. High vitality and defense."},
        "base_stats": {"str": 9, "agi": 5, "vit": 14, "int": 4, "dex": 5, "crt": 4},
    },
}

CLASS_LIST = tuple(CLASSES.keys())
STARTING_AETHER = 500
DAILY_AETHER = 200
MAX_LEVEL = 100


def exp_to_next(level: int) -> int:
    if level >= MAX_LEVEL:
        return 0
    return int(50 * level * (1 + level * 0.15))


def create_character_schema(class_id: str, lang: str = "en", name: str = "Adventurer") -> dict:
    cls = CLASSES.get(class_id)
    if not cls:
        raise ValueError(f"Unknown class: {class_id}")
    import time

    return {
        "class": class_id,
        "name": str(name)[:24],
        "lang": "en" if lang == "en" else "id",
        "level": 1,
        "exp": 0,
        "aether": STARTING_AETHER,
        "bank": 0,
        "stats": dict(cls["base_stats"]),
        "lastDaily": 0,
        "createdAt": int(time.time() * 1000),
        "inventory": [],
        "equipment": {},
        "quests": {},
        "partyId": None,
        "guildId": None,
        "lastHunt": 0,
    }
