import random

SLOTS = ("weapon", "armor", "accessory")
MAX_INVENTORY = 24
RARITY = {
    "common": {"en": "Common", "id": "Biasa", "color": "⬜"},
    "uncommon": {"en": "Uncommon", "id": "Tidak Biasa", "color": "🟩"},
    "rare": {"en": "Rare", "id": "Langka", "color": "🟦"},
    "epic": {"en": "Epic", "id": "Epik", "color": "🟪"},
}


def _item(id, emoji, en, ind, slot, rarity, req, stats, sell, drops, chance):
    return {
        "id": id,
        "emoji": emoji,
        "name": {"en": en, "id": ind},
        "type": "equipment" if slot else "material",
        "slot": slot,
        "rarity": rarity,
        "reqLevel": req,
        "stats": stats,
        "sell": sell,
        "dropFrom": drops,
        "dropChance": chance,
    }


ITEMS = {
    item["id"]: item
    for item in (
        _item("wooden_sword", "🗡️", "Wooden Sword", "Pedang Kayu", "weapon", "common", 1, {"str": 3, "dex": 1}, 20, ["slime", "wolf"], 0.18),
        _item("iron_sword", "⚔️", "Iron Sword", "Pedang Besi", "weapon", "uncommon", 5, {"str": 8, "dex": 2}, 80, ["goblin", "skeleton"], 0.12),
        _item("steel_blade", "🔪", "Steel Blade", "Bilah Baja", "weapon", "rare", 15, {"str": 15, "dex": 4, "crt": 2}, 250, ["orc", "skeleton"], 0.08),
        _item("dragon_fang", "🐲", "Dragon Fang", "Taring Naga", "weapon", "epic", 40, {"str": 28, "dex": 8, "crt": 5}, 800, ["wyvern", "demon", "dragon"], 0.05),
        _item("apprentice_staff", "🪄", "Apprentice Staff", "Tongkat Pemula", "weapon", "common", 1, {"int": 4, "dex": 1}, 20, ["slime", "wolf"], 0.15),
        _item("arcane_rod", "🔮", "Arcane Rod", "Tongkat Arkana", "weapon", "rare", 12, {"int": 14, "dex": 3}, 220, ["goblin", "skeleton", "orc"], 0.09),
        _item("hunter_bow", "🏹", "Hunter Bow", "Busur Pemburu", "weapon", "uncommon", 4, {"agi": 6, "dex": 5, "crt": 2}, 70, ["wolf", "goblin"], 0.12),
        _item("leather_vest", "🥋", "Leather Vest", "Rompi Kulit", "armor", "common", 1, {"vit": 4, "agi": 1}, 25, ["slime", "wolf"], 0.16),
        _item("chain_mail", "🛡️", "Chain Mail", "Baju Rantai", "armor", "uncommon", 8, {"vit": 10, "str": 2}, 100, ["goblin", "skeleton"], 0.11),
        _item("knight_plate", "🧱", "Knight Plate", "Zirah Ksatria", "armor", "rare", 18, {"vit": 18, "str": 4}, 300, ["orc", "wyvern"], 0.07),
        _item("shadow_cloak", "🧥", "Shadow Cloak", "Jubah Bayangan", "armor", "epic", 35, {"vit": 12, "agi": 10, "crt": 4}, 700, ["demon", "dragon", "wyvern"], 0.05),
        _item("copper_ring", "💍", "Copper Ring", "Cincin Tembaga", "accessory", "common", 1, {"crt": 2, "dex": 1}, 15, ["slime", "wolf", "goblin"], 0.14),
        _item("power_amulet", "📿", "Power Amulet", "Amulet Kekuatan", "accessory", "uncommon", 6, {"str": 4, "int": 4}, 90, ["goblin", "skeleton"], 0.10),
        _item("crit_charm", "✨", "Crit Charm", "Charm Critical", "accessory", "rare", 14, {"crt": 8, "agi": 3}, 280, ["orc", "skeleton", "wyvern"], 0.07),
        _item("aether_crystal", "💎", "Aether Crystal", "Kristal Aether", None, "uncommon", 1, {}, 40, ["wolf", "goblin", "skeleton", "orc", "wyvern", "demon", "dragon"], 0.20),
    )
}

ITEM_LIST = tuple(ITEMS.keys())


def get_item(item_id: str):
    return ITEMS.get(str(item_id or "").lower())


def roll_drops(monster_id: str) -> list[str]:
    drops = []
    for item_id in ITEM_LIST:
        item = ITEMS[item_id]
        if monster_id not in (item.get("dropFrom") or []):
            continue
        if random.random() < (item.get("dropChance") or 0):
            drops.append(item_id)
    return drops
