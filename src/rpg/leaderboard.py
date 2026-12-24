import math

from src.rpg.battle import player_atk, player_def, player_max_hp
from src.rpg.currency import format_aether
from src.rpg.inventory import get_effective_stats
from src.rpg.names import safe_char_name
from src.rpg.schema import CLASSES


def calc_power(char: dict) -> int:
    atk = player_atk(char)
    defense = player_def(char)
    hp = player_max_hp(char)
    stats = get_effective_stats(char)
    stat_sum = sum(stats.values())
    return math.floor(atk * 2 + defense * 1.5 + hp * 0.15 + stat_sum + char.get("level", 1) * 5)


def collect_players(db: dict) -> list[dict]:
    players = []
    for user_id, user in ((db or {}).get("users") or {}).items():
        char = (user or {}).get("rpg")
        if not char or not char.get("class"):
            continue
        players.append(
            {
                "id": user_id,
                "name": safe_char_name(char, user, "Player"),
                "class": char.get("class"),
                "level": int(char.get("level") or 1),
                "aether": int(char.get("aether") or 0),
                "power": calc_power(char),
                "lang": char.get("lang") or "en",
            }
        )
    return players


def rank_by(players: list[dict], key: str, limit: int = 10) -> list[dict]:
    return sorted(players, key=lambda item: (-item[key], item["name"].lower()))[:limit]


def build_leaderboard_text(db: dict, board_type: str = "all", lang: str = "en") -> str:
    players = collect_players(db)
    if not players:
        return "_No players yet_" if lang == "en" else "_Belum ada player_"
    medals = ("🥇", "🥈", "🥉")

    def section(title, key, formatter):
        lines = []
        for index, player in enumerate(rank_by(players, key, 10)):
            medal = medals[index] if index < 3 else f"*{index + 1}.*"
            emoji = (CLASSES.get(player["class"]) or {}).get("emoji", "⚔️")
            lines.append(f"{medal} {emoji} *{player['name']}* — {formatter(player)}")
        return f"*{title}*\n" + "\n".join(lines)

    if board_type == "aether":
        return section("💰 Top Aether", "aether", lambda p: format_aether(p["aether"]))
    if board_type == "level":
        return section("📊 Top Level", "level", lambda p: f"Lv {p['level']}")
    if board_type == "power":
        return section("⚡ Top Power", "power", lambda p: f"{p['power']} PWR")
    return "\n".join(
        [
            "🏆 *Leaderboard*" if lang == "en" else "🏆 *Papan Peringkat*",
            "━━━━━━━━━━━━━━━━",
            section("💰 Aether", "aether", lambda p: format_aether(p["aether"])),
            "",
            section("📊 Level", "level", lambda p: f"Lv {p['level']}"),
            "",
            section("⚡ Power", "power", lambda p: f"{p['power']} PWR"),
            "━━━━━━━━━━━━━━━━",
            "*.lb aether* · *.lb level* · *.lb power*",
        ]
    )


def find_player_rank(db: dict, primary_id: str):
    players = collect_players(db)
    me = next((player for player in players if player["id"] == primary_id), None)
    if not me:
        return None
    total = len(players)
    by_level = rank_by(players, "level", total)
    by_aether = rank_by(players, "aether", total)
    by_power = rank_by(players, "power", total)
    return {
        "me": me,
        "level": next((i + 1 for i, p in enumerate(by_level) if p["id"] == primary_id), total),
        "aether": next((i + 1 for i, p in enumerate(by_aether) if p["id"] == primary_id), total),
        "power": next((i + 1 for i, p in enumerate(by_power) if p["id"] == primary_id), total),
        "total": total,
    }
