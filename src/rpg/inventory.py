from src.rpg.items import ITEMS, MAX_INVENTORY, RARITY, SLOTS, get_item

SLOT_LABELS = {
    "weapon": {"en": "Weapon", "id": "Senjata"},
    "armor": {"en": "Armor", "id": "Armor"},
    "accessory": {"en": "Accessory", "id": "Aksesori"},
}


def ensure_inv(char: dict) -> None:
    if not isinstance(char.get("inventory"), list):
        char["inventory"] = []
    if not isinstance(char.get("equipment"), dict):
        char["equipment"] = {"weapon": None, "armor": None, "accessory": None}
    for slot in SLOTS:
        char["equipment"].setdefault(slot, None)


def inv_count(char: dict) -> int:
    ensure_inv(char)
    return sum(int(entry.get("qty") or 1) for entry in char["inventory"])


def find_inv_entry(char: dict, item_id: str):
    ensure_inv(char)
    for entry in char["inventory"]:
        if entry.get("id") == item_id:
            return entry
    return None


def add_item(char: dict, item_id: str, qty: int = 1) -> dict:
    ensure_inv(char)
    item = get_item(item_id)
    if not item:
        return {"ok": False, "reason": "INVALID"}
    space = MAX_INVENTORY - inv_count(char)
    if space <= 0:
        return {"ok": False, "reason": "FULL"}
    add = min(int(qty), space)
    entry = find_inv_entry(char, item_id)
    if entry:
        entry["qty"] = int(entry.get("qty") or 1) + add
    else:
        char["inventory"].append({"id": item_id, "qty": add})
    return {"ok": True, "added": add, "item": item}


def remove_item(char: dict, item_id: str, qty: int = 1) -> dict:
    ensure_inv(char)
    entry = find_inv_entry(char, item_id)
    if not entry or int(entry.get("qty") or 1) < qty:
        return {"ok": False, "reason": "NOT_FOUND"}
    entry["qty"] = int(entry.get("qty") or 1) - qty
    if entry["qty"] <= 0:
        char["inventory"] = [item for item in char["inventory"] if item.get("id") != item_id]
    return {"ok": True}


def equip_item(char: dict, item_id: str) -> dict:
    ensure_inv(char)
    item = get_item(item_id)
    if not item or item.get("type") != "equipment" or not item.get("slot"):
        return {"ok": False, "reason": "NOT_EQUIPMENT"}
    if int(char.get("level") or 1) < int(item.get("reqLevel") or 1):
        return {"ok": False, "reason": "LEVEL", "req": item.get("reqLevel")}
    if not find_inv_entry(char, item_id):
        return {"ok": False, "reason": "NOT_FOUND"}
    slot = item["slot"]
    previous = char["equipment"].get(slot)
    if previous:
        if inv_count(char) >= MAX_INVENTORY:
            return {"ok": False, "reason": "FULL"}
        add_item(char, previous, 1)
    remove_item(char, item_id, 1)
    char["equipment"][slot] = item_id
    return {"ok": True, "item": item, "previous": previous, "slot": slot}


def unequip_slot(char: dict, slot: str) -> dict:
    ensure_inv(char)
    if slot not in SLOTS:
        return {"ok": False, "reason": "BAD_SLOT"}
    current = char["equipment"].get(slot)
    if not current:
        return {"ok": False, "reason": "EMPTY"}
    if inv_count(char) >= MAX_INVENTORY:
        return {"ok": False, "reason": "FULL"}
    add_item(char, current, 1)
    char["equipment"][slot] = None
    return {"ok": True, "itemId": current, "slot": slot}


def get_equipment_bonuses(char: dict) -> dict:
    ensure_inv(char)
    bonus: dict[str, int] = {}
    for item_id in char["equipment"].values():
        if not item_id:
            continue
        item = get_item(item_id)
        if not item:
            continue
        for key, value in (item.get("stats") or {}).items():
            bonus[key] = bonus.get(key, 0) + value
    return bonus


def get_effective_stats(char: dict) -> dict:
    base = dict(char.get("stats") or {})
    bonus = get_equipment_bonuses(char)
    return {key: int(base.get(key) or 0) + int(bonus.get(key) or 0) for key in ("str", "agi", "vit", "int", "dex", "crt")}


def build_inventory_text(char: dict, lang: str = "id") -> str:
    ensure_inv(char)
    lines = []
    if not char["inventory"]:
        lines.append("_Empty inventory_" if lang == "en" else "_Inventory kosong_")
    else:
        for entry in char["inventory"]:
            item = get_item(entry.get("id"))
            if not item:
                continue
            rar = RARITY.get(item["rarity"], RARITY["common"])
            name = item["name"].get(lang) or item["name"]["en"]
            qty = f" x{entry['qty']}" if int(entry.get("qty") or 1) > 1 else ""
            slot_tag = f" [{item['slot']}]" if item.get("slot") else ""
            lines.append(f"{rar['color']}{item['emoji']} *{name}*{qty}{slot_tag}")
    return "\n".join(lines)


def build_equipment_text(char: dict, lang: str = "id") -> str:
    ensure_inv(char)
    lines = []
    for slot in SLOTS:
        item_id = char["equipment"].get(slot)
        label = SLOT_LABELS[slot].get(lang) or SLOT_LABELS[slot]["en"]
        item = get_item(item_id) if item_id else None
        if not item:
            lines.append(f"• {label}: _—_")
            continue
        name = item["name"].get(lang) or item["name"]["en"]
        lines.append(f"• {label}: {item['emoji']} *{name}*")
    return "\n".join(lines)
