import re


def is_ugly_id(value) -> bool:
    if value is None:
        return True
    text = str(value).strip()
    if not text or "@" in text:
        return True
    if re.search(r"@lid|@s\.whatsapp\.net", text, re.I):
        return True
    digits = re.sub(r"\D", "", text)
    if len(digits) >= 10 and len(digits) == len(re.sub(r"[\s+\-()]", "", text)):
        return True
    if text.isdigit():
        return True
    return False


def display_name(db: dict, user_id: str, fallback: str = "Player") -> str:
    if not user_id:
        return fallback
    users = (db or {}).get("users") or {}
    user = users.get(user_id)
    if user is None:
        num = re.sub(r"\D", "", str(user_id))
        for key, item in users.items():
            if not item:
                continue
            if re.sub(r"\D", "", str(key)) == num:
                user = item
                break
            if item.get("jid") and re.sub(r"\D", "", str(item["jid"])) == num:
                user = item
                break
            if item.get("lid") and re.sub(r"\D", "", str(item["lid"])) == num:
                user = item
                break
    if not user:
        return fallback
    for candidate in ((user.get("rpg") or {}).get("name"), user.get("username"), user.get("name")):
        if candidate and not is_ugly_id(candidate):
            return str(candidate)[:24]
    return fallback


def safe_char_name(char: dict, user: dict | None = None, fallback: str = "Adventurer") -> str:
    for candidate in ((char or {}).get("name"), (user or {}).get("username"), (user or {}).get("name")):
        if candidate and not is_ugly_id(candidate):
            return str(candidate)[:24]
    return fallback
