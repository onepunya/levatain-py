import time

from src.rpg.bank import ensure_bank
from src.rpg.currency import format_aether
from src.rpg.exp import exp_progress
from src.rpg.i18n import t
from src.rpg.inventory import build_equipment_text, ensure_inv, get_effective_stats
from src.rpg.names import safe_char_name
from src.rpg.schema import CLASSES, CLASS_LIST, DAILY_AETHER, create_character_schema


def get_character(user: dict):
    rpg = (user or {}).get("rpg")
    return rpg if rpg and rpg.get("class") else None


def has_character(user: dict) -> bool:
    return get_character(user) is not None


def create_character(user: dict, class_id: str, lang: str, name: str) -> dict:
    if class_id not in CLASS_LIST:
        raise ValueError("INVALID_CLASS")
    char = create_character_schema(class_id, lang, safe_char_name({}, user, "Adventurer") if name is None else name)
    user["rpg"] = char
    return char


def set_language(char: dict, lang: str) -> str:
    char["lang"] = "en" if lang == "en" else "id"
    return char["lang"]


def claim_daily(char: dict) -> dict:
    now = int(time.time() * 1000)
    day_ms = 24 * 60 * 60 * 1000
    elapsed = now - int(char.get("lastDaily") or 0)
    if elapsed < day_ms:
        return {"ok": False, "waitMs": day_ms - elapsed}
    char["aether"] = int(char.get("aether") or 0) + DAILY_AETHER
    char["lastDaily"] = now
    return {"ok": True, "amount": DAILY_AETHER, "total": char["aether"]}


def format_wait(ms: float) -> str:
    hours = int(ms // 3_600_000)
    minutes = int((ms % 3_600_000) // 60_000)
    if hours > 0:
        return f"{hours}h {minutes}m"
    return f"{minutes}m"


def build_profile(char: dict, display_name: str) -> str:
    lang = char.get("lang") or "id"
    cls = CLASSES.get(char.get("class"))
    class_name = cls["name"].get(lang) if cls else char.get("class")
    emoji = (cls or {}).get("emoji", "⚔️")
    prog = exp_progress(char)
    stats = get_effective_stats(char)
    ensure_inv(char)
    ensure_bank(char)
    lines = [
        t("profile_title", lang),
        "━━━━━━━━━━━━━━━━",
        f"{emoji} *{safe_char_name(char, {'name': display_name, 'username': display_name}, 'Adventurer')}*",
        f"🏷️ Class  : *{class_name}*",
        f"📊 Level  : *{char.get('level', 1)}*",
        f"✨ EXP    : {prog['current']} / {prog['needed']} ({prog['percent']}%)",
        f"💰 Aether : *{format_aether(char.get('aether', 0))}*",
        f"🏦 Bank   : *{format_aether(char.get('bank', 0))}*",
        "",
        "*Stats*",
        f"STR {stats['str']}  AGI {stats['agi']}  VIT {stats['vit']}",
        f"INT {stats['int']}  DEX {stats['dex']}  CRT {stats['crt']}",
        "",
        "*Equipment*",
        build_equipment_text(char, lang),
        "━━━━━━━━━━━━━━━━",
        f"🌐 Lang: {'English' if lang == 'en' else 'Indonesia'}  ·  *.setlang en/id*",
    ]
    return "\n".join(lines)
