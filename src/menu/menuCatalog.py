import time
from datetime import datetime
from zoneinfo import ZoneInfo

from src.config import config_ref
from src.core.loader import plugins
from src.menu.menuText import pick_text, register_slots
from src.util.utils import format_uptime, pick

TAG_META = {
    "ai": {"emoji": "🤖", "label": "AI & Assistant"},
    "tools": {"emoji": "🛠️", "label": "Tools"},
    "fun": {"emoji": "💌", "label": "Fun & Games"},
    "audiochanger": {"emoji": "🎚️", "label": "Audio Changer"},
    "download": {"emoji": "📥", "label": "Download"},
    "group": {"emoji": "👥", "label": "Group"},
    "limit": {"emoji": "⚡", "label": "Limit & Plan"},
    "owner": {"emoji": "👑", "label": "Owner"},
    "main": {"emoji": "⚙️", "label": "Main"},
    "general": {"emoji": "📋", "label": "Other"},
}

KNOWN_TAG_ORDER = ["ai", "download", "tools", "audiochanger", "fun", "group", "limit", "owner", "main", "general"]

register_slots(
    {
        **{
            f"cat_{tag}": {
                "desc": f'Short blurb for the "{meta["label"]}" category in a WhatsApp bot (do not name the category).',
                "count": 5,
                "max": 38,
            }
            for tag, meta in TAG_META.items()
        },
        "greet_pagi": {"desc": "Short greeting/encouragement for morning (04-11), max 60 chars.", "max": 60},
        "greet_siang": {"desc": "Short greeting/encouragement for afternoon (11-15), max 60 chars.", "max": 60},
        "greet_sore": {"desc": "Short greeting/encouragement for evening (15-18), max 60 chars.", "max": 60},
        "greet_malam": {"desc": "Short greeting/encouragement for night (18-04), max 60 chars.", "max": 60},
        "teaser": {"desc": "One short line inviting the user to type a command or chat with the bot.", "max": 70},
        "hint_home": {"desc": "Invite the user to open the category list or type *.allmenu*.", "max": 90},
        "hint_back": {"desc": "Invite going back to *.menu* or viewing all commands with *.allmenu*.", "max": 90},
        "hint_end": {"desc": "Invite picking a category by typing *.menu*.", "max": 70},
    }
)


def back_hint() -> str:
    return f"_{pick_text('hint_back', 'Type *.menu* to go back · *.allmenu* for all commands')}_"


def unique_cmds(cmds) -> list[str]:
    items = cmds if isinstance(cmds, (list, tuple)) else [cmds]
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        value = str(item or "").lower().strip()
        if not value or value in seen:
            continue
        seen.add(value)
        out.append(value)
    return out


def longest_cmd(cmds) -> str:
    items = unique_cmds(cmds)
    return sorted(items, key=lambda value: (-len(value), value))[0] if items else ""


def shown_cmds(meta: dict) -> list[str]:
    items = unique_cmds(meta.get("cmd"))
    if not items:
        return []
    if meta.get("aliasOnly", True) is not False:
        return [longest_cmd(items)]
    return sorted(items, key=lambda value: (-len(value), value))


def labelize(tag: str) -> str:
    return tag[:1].upper() + tag[1:]


def resolve_tag_order(used_tags) -> list[str]:
    used = set(used_tags)
    known = [tag for tag in KNOWN_TAG_ORDER if tag != "general"]
    unknown = sorted(tag for tag in used if tag not in KNOWN_TAG_ORDER)
    return [*known, *unknown, "general"]


def collect_grouped(is_owner: bool) -> dict:
    seen_meta: set[int] = set()
    grouped: dict[str, list[dict]] = {}
    unique: list[dict] = []
    for plugin in plugins.values():
        interface = plugin.meta.get("interface") or plugin.meta
        key = id(interface)
        if key in seen_meta:
            continue
        seen_meta.add(key)
        unique.append(interface)
        tag = interface.get("tag") or "general"
        if tag == "owner" and not is_owner:
            continue
        grouped.setdefault(tag, []).append(interface)
    for items in grouped.values():
        items.sort(key=lambda meta: longest_cmd(meta.get("cmd")))
    ordered = [tag for tag in resolve_tag_order(grouped.keys()) if grouped.get(tag)]
    total_shown = sum(
        len(shown_cmds(meta)) for meta in unique if not (meta.get("tag") == "owner" and not is_owner)
    )
    return {"grouped": grouped, "orderedTags": ordered, "totalShown": total_shown}


def _hour() -> int:
    try:
        zone = ZoneInfo("Asia/Jakarta")
    except Exception:
        zone = ZoneInfo("UTC")
    return datetime.now(zone).hour


def greeting() -> str:
    hour = _hour()
    if 4 <= hour < 11:
        return "Good morning"
    if 11 <= hour < 15:
        return "Good afternoon"
    if 15 <= hour < 18:
        return "Good evening"
    return "Good night"


GREETING_PHRASES = {
    "pagi": ["Ready to start the day! ☀️", "Let's make today count 💪", "Don't skip breakfast 🍳"],
    "siang": ["Remember to rest & grab lunch 🍽️", "Hope your day is going well! ✨", "Had lunch yet? 😄"],
    "sore": ["How's your day going so far? 🌇", "Time for a short break ☕", "Evening vibes, take it easy 😌"],
    "malam": ["Time to wind down, but explore a bit first 🌙", "Don't stay up too late 😴", "A calm night to relax ✨"],
}


def greeting_phrase() -> str:
    hour = _hour()
    key = "malam"
    if 4 <= hour < 11:
        key = "pagi"
    elif 11 <= hour < 15:
        key = "siang"
    elif 15 <= hour < 18:
        key = "sore"
    return pick_text(f"greet_{key}", pick(GREETING_PHRASES[key]))


def build_category_text(tag: str, items: list[dict]) -> str:
    meta = TAG_META.get(tag) or {"emoji": "📋", "label": labelize(tag)}
    body = f"┏───•❲ {meta['emoji']} *{meta['label']}* ❳\n"
    for item in items:
        for command in shown_cmds(item):
            body += f"│ • *.{command}*\n"
    return body + "┗────────────────··"


def build_all_menu_text(pushname: str, is_owner: bool) -> str:
    data = collect_grouped(is_owner)
    settings = config_ref()
    teaser = f"✦ *{settings.bot_name}* ✦\n\n"
    teaser += f"{greeting()}, *{pushname or 'there'}* 👋\n"
    teaser += f"_{greeting_phrase()}_\n"
    teaser += pick_text("teaser", "Type a command, or just chat naturally.")
    body = ""
    for tag in data["orderedTags"]:
        body += f"{build_category_text(tag, data['grouped'][tag])}\n\n"
    body += "┏───•❲ 📊 *Info* ❳\n"
    body += f"│ • {data['totalShown']} commands available\n"
    body += f"│ • Uptime {format_uptime(time.time() - getattr(config_ref(), '_started', time.time()))}\n"
    body += "│ • Media limit *15MB* (upload & download)\n"
    body += f"│ • Usage limit reset every *{settings.limit_reset_hours:g} hours*\n"
    body += "│ • .limit · .register · .plan\n"
    body += "┗────────────────··\n\n"
    body += f"_{pick_text('hint_end', 'Type *.menu* to pick a category.')}_"
    return f"{teaser}\n\n{'\u200e' * 4001}\n{body}"


def build_home_caption(pushname: str, device: str, is_owner: bool) -> str:
    data = collect_grouped(is_owner)
    settings = config_ref()
    text = f"✦ *{settings.bot_name}* ✦\n" if device != "android" else ""
    text += f"{greeting()}, *{pushname or 'there'}* 👋\n"
    text += f"_{greeting_phrase()}_\n\n"
    text += f"{data['totalShown']} command\nmedia limit 15MB\nusage limit reset every 3h\n.limit · .register · .plan\n"
    if device == "ios":
        text += "\n*Pick a category* (iPhone — type a number or command):\n\n"
        for index, tag in enumerate(data["orderedTags"], start=1):
            meta = TAG_META.get(tag) or {"emoji": "📋", "label": labelize(tag)}
            count = sum(len(shown_cmds(item)) for item in data["grouped"][tag])
            text += f"{index}. {meta['emoji']} *{meta['label']}* ({count})\n   type *.menu {tag}*\n"
        text += "\n0. 📋 *All Menu* — type *.allmenu*"
    else:
        text += "\n" + pick_text("hint_home", "Open the *Pick a category* list below, or type *.allmenu*.")
    return text


def build_list_sections(is_owner: bool) -> list[dict]:
    data = collect_grouped(is_owner)
    rows = []
    for tag in data["orderedTags"]:
        meta = TAG_META.get(tag) or {"emoji": "📋", "label": labelize(tag)}
        count = sum(len(shown_cmds(item)) for item in data["grouped"][tag])
        blurb = pick_text(f"cat_{tag}", "")
        rows.append(
            {
                "header": "",
                "title": f"{meta['emoji']} {meta['label']}",
                "description": " · ".join(part for part in (f"{count} command", blurb) if part),
                "id": f".menu {tag}",
            }
        )
    rows.append({"header": "", "title": "All Menu", "description": "Show all commands", "id": ".allmenu"})
    return [{"title": "Category", "rows": rows}]


def resolve_menu_arg(arg: str, is_owner: bool) -> dict:
    value = str(arg or "").lower().strip()
    if not value:
        return {"type": "home"}
    if value in ("all", "allmenu", "0"):
        return {"type": "all"}
    data = collect_grouped(is_owner)
    if value.isdigit():
        index = int(value)
        tags = data["orderedTags"]
        if 1 <= index <= len(tags):
            return {"type": "tag", "tag": tags[index - 1]}
        return {"type": "home"}
    if value in data["orderedTags"] or value in TAG_META:
        return {"type": "tag", "tag": value}
    for tag in data["orderedTags"]:
        label = (TAG_META.get(tag) or {}).get("label", tag).lower()
        if label == value or value in label or value in tag:
            return {"type": "tag", "tag": tag}
    return {"type": "home"}
