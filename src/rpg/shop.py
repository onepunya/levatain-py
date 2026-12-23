from src.rpg.inventory import MAX_INVENTORY, add_item, ensure_inv, find_inv_entry, inv_count, remove_item
from src.rpg.items import ITEMS, ITEM_LIST, RARITY, get_item

BUY_MULTIPLIER = 3


def get_buy_price(item: dict) -> int:
    return int((item.get("sell") or 10) * BUY_MULTIPLIER)


def get_shop_catalog() -> list[dict]:
    catalog = [ITEMS[i] for i in ITEM_LIST if ITEMS[i].get("type") == "equipment" or ITEMS[i]["id"] == "aether_crystal"]
    return sorted(catalog, key=get_buy_price)


def buy_item(char: dict, item_id: str, qty: int = 1) -> dict:
    ensure_inv(char)
    item = get_item(item_id)
    if not item:
        return {"ok": False, "reason": "INVALID"}
    if item.get("type") != "equipment" and item["id"] != "aether_crystal":
        return {"ok": False, "reason": "NOT_FOR_SALE"}
    qty = max(1, min(10, int(qty or 1)))
    price = get_buy_price(item) * qty
    if int(char.get("aether") or 0) < price:
        return {"ok": False, "reason": "NO_MONEY", "need": price, "have": int(char.get("aether") or 0)}
    if MAX_INVENTORY - inv_count(char) < qty:
        return {"ok": False, "reason": "FULL"}
    result = add_item(char, item_id, qty)
    if not result.get("ok"):
        return result
    char["aether"] = int(char.get("aether") or 0) - price
    return {"ok": True, "item": item, "qty": qty, "price": price, "balance": char["aether"]}


def sell_item(char: dict, item_id: str, qty: int = 1) -> dict:
    ensure_inv(char)
    item = get_item(item_id)
    if not item:
        return {"ok": False, "reason": "INVALID"}
    qty = max(1, int(qty or 1))
    entry = find_inv_entry(char, item_id)
    if not entry or int(entry.get("qty") or 1) < qty:
        return {"ok": False, "reason": "NOT_FOUND"}
    gain = int(item.get("sell") or 1) * qty
    result = remove_item(char, item_id, qty)
    if not result.get("ok"):
        return result
    char["aether"] = int(char.get("aether") or 0) + gain
    return {"ok": True, "item": item, "qty": qty, "gain": gain, "balance": char["aether"]}


def build_shop_text(lang: str = "id") -> str:
    blocks = []
    for item in get_shop_catalog():
        rar = RARITY.get(item["rarity"], RARITY["common"])
        name = item["name"].get(lang) or item["name"]["en"]
        price = get_buy_price(item)
        stats = " ".join(f"{key.upper()}+{value}" for key, value in (item.get("stats") or {}).items() if value)
        stat_str = f" · {stats}" if stats else ""
        blocks.append(
            f"{rar['color']}{item['emoji']} *{item['id']}*\n   {name} — {price}Æ (Lv{item.get('reqLevel') or 1}){stat_str}"
        )
    return "\n\n".join(blocks)


def transfer_aether(from_char: dict, to_char: dict, amount) -> dict:
    amount = int(float(amount or 0))
    if amount <= 0:
        return {"ok": False, "reason": "BAD_AMOUNT"}
    if int(from_char.get("aether") or 0) < amount:
        return {"ok": False, "reason": "NO_MONEY", "have": int(from_char.get("aether") or 0)}
    from_char["aether"] = int(from_char.get("aether") or 0) - amount
    to_char["aether"] = int(to_char.get("aether") or 0) + amount
    return {"ok": True, "amount": amount, "fromBal": from_char["aether"], "toBal": to_char["aether"]}


def transfer_item(from_char: dict, to_char: dict, item_id: str, qty: int = 1) -> dict:
    ensure_inv(from_char)
    ensure_inv(to_char)
    qty = max(1, int(qty or 1))
    item = get_item(item_id)
    if not item:
        return {"ok": False, "reason": "INVALID"}
    entry = find_inv_entry(from_char, item_id)
    if not entry or int(entry.get("qty") or 1) < qty:
        return {"ok": False, "reason": "NOT_FOUND"}
    if MAX_INVENTORY - inv_count(to_char) < qty:
        return {"ok": False, "reason": "TARGET_FULL"}
    remove_item(from_char, item_id, qty)
    add_item(to_char, item_id, qty)
    return {"ok": True, "item": item, "qty": qty}
