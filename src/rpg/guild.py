import re
import secrets
import time

from src.rpg.names import display_name

MAX_GUILD = 20
GUILD_CREATE_COST = 500


def ensure_guilds(db: dict) -> None:
    if not isinstance(db.get("guilds"), dict):
        db["guilds"] = {}


def get_guild(db: dict, char: dict):
    ensure_guilds(db)
    guild_id = char.get("guildId")
    if not guild_id:
        return None
    return db["guilds"].get(guild_id)


def create_guild(db: dict, leader_id: str, leader_char: dict, name: str) -> dict:
    ensure_guilds(db)
    if leader_char.get("guildId") and db["guilds"].get(leader_char["guildId"]):
        return {"ok": False, "reason": "IN_GUILD"}
    name = str(name or "").strip()[:20]
    if len(name) < 3 or not re.fullmatch(r"[a-zA-Z0-9 _\-]+", name):
        return {"ok": False, "reason": "BAD_NAME"}
    for guild in db["guilds"].values():
        if str(guild.get("name", "")).lower() == name.lower():
            return {"ok": False, "reason": "NAME_TAKEN"}
    if int(leader_char.get("aether") or 0) < GUILD_CREATE_COST:
        return {"ok": False, "reason": "NO_MONEY", "need": GUILD_CREATE_COST}
    leader_char["aether"] = int(leader_char.get("aether") or 0) - GUILD_CREATE_COST
    guild_id = "g_" + secrets.token_hex(4)
    db["guilds"][guild_id] = {
        "id": guild_id,
        "name": name,
        "leader": leader_id,
        "members": [leader_id],
        "createdAt": int(time.time() * 1000),
    }
    leader_char["guildId"] = guild_id
    return {"ok": True, "guild": db["guilds"][guild_id]}


def join_guild(db: dict, user_id: str, char: dict, guild_name: str) -> dict:
    ensure_guilds(db)
    if char.get("guildId") and db["guilds"].get(char["guildId"]):
        return {"ok": False, "reason": "IN_GUILD"}
    name = str(guild_name or "").strip().lower()
    guild = next((item for item in db["guilds"].values() if str(item.get("name", "")).lower() == name), None)
    if not guild:
        return {"ok": False, "reason": "NOT_FOUND"}
    if len(guild.get("members") or []) >= MAX_GUILD:
        return {"ok": False, "reason": "FULL"}
    guild["members"].append(user_id)
    char["guildId"] = guild["id"]
    return {"ok": True, "guild": guild}


def leave_guild(db: dict, user_id: str, char: dict) -> dict:
    ensure_guilds(db)
    guild = get_guild(db, char)
    if not guild:
        return {"ok": False, "reason": "NO_GUILD"}
    guild["members"] = [member for member in guild.get("members", []) if member != user_id]
    char["guildId"] = None
    if not guild["members"]:
        db["guilds"].pop(guild["id"], None)
        return {"ok": True, "disbanded": True}
    if guild.get("leader") == user_id:
        guild["leader"] = guild["members"][0]
    return {"ok": True, "disbanded": False, "guild": guild}


def list_guilds(db: dict) -> list[dict]:
    ensure_guilds(db)
    return sorted(db["guilds"].values(), key=lambda item: (-len(item.get("members") or []), str(item.get("name", "")).lower()))


def build_guild_text(db: dict, guild, lang: str = "id") -> str:
    if not guild:
        if lang == "en":
            return f"_Not in a guild_\n*.guild create <name>* ({GUILD_CREATE_COST}Æ)\n*.guild join <name>*\n*.guild list*"
        return f"_Tidak dalam guild_\n*.guild create <nama>* ({GUILD_CREATE_COST}Æ)\n*.guild join <nama>*\n*.guild list*"
    leader_name = display_name(db, guild.get("leader"), "Player")
    lines = []
    members = guild.get("members") or []
    for index, member_id in enumerate(members[:15]):
        name = display_name(db, member_id, "Player")
        tag = " 👑" if member_id == guild.get("leader") else ""
        lines.append(f"  {index + 1}. *{name}*{tag}")
    if len(members) > 15:
        lines.append(f"  … +{len(members) - 15}")
    return "\n".join(
        [
            f"🏰 *{guild.get('name')}*",
            f"Members: {len(members)}/{MAX_GUILD}",
            f"Leader: *{leader_name}*",
            "",
            "*Members*" if lang == "en" else "*Anggota*",
            *lines,
        ]
    )


def build_guild_list_text(db: dict, lang: str = "id") -> str:
    guilds = list_guilds(db)
    if not guilds:
        return "_No guilds yet_\n*.guild create <name>*" if lang == "en" else "_Belum ada guild_\n*.guild create <nama>*"
    lines = []
    for index, guild in enumerate(guilds[:20]):
        leader_name = display_name(db, guild.get("leader"), "Player")
        lines.append(
            f"*{index + 1}.* 🏰 *{guild.get('name')}* — {len(guild.get('members') or [])}/{MAX_GUILD}\n    👑 {leader_name}"
        )
    footer = (
        f"*.guild join <name>* · Total: {len(guilds)}" if lang == "en" else f"*.guild join <nama>* · Total: {len(guilds)}"
    )
    return "\n".join(["🏰 *Guild List*" if lang == "en" else "🏰 *Daftar Guild*", "━━━━━━━━━━━━━━━━", *lines, "━━━━━━━━━━━━━━━━", footer])
