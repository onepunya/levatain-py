import asyncio
import random

from src.core.plugin import plugin
from src.wa.messages import msg

TALK_SECONDS = 180
VOTE_SECONDS = 120
GROUP_ONLY = {
    "buat",
    "create",
    "gabung",
    "join",
    "mulai",
    "start",
    "vote",
    "batal",
    "stop",
    "cancel",
    "status",
}
WORDS = [
    ("Kucing", "Anjing"),
    ("Kopi", "Teh"),
    ("Nasi Goreng", "Mie Goreng"),
    ("Hujan", "Gerimis"),
    ("Guru", "Dosen"),
    ("Handphone", "Tablet"),
    ("Motor", "Sepeda"),
    ("Bakso", "Mie Ayam"),
    ("Dokter", "Perawat"),
    ("Kereta", "Bus"),
    ("Gitar", "Ukulele"),
    ("Sungai", "Danau"),
    ("Roti", "Kue"),
    ("Laptop", "Komputer"),
    ("Pantai", "Laut"),
    ("Sepatu", "Sandal"),
    ("Payung", "Jas Hujan"),
    ("Gunung", "Bukit"),
    ("Dompet", "Tas"),
    ("Kipas Angin", "AC"),
]
HELP = (
    "🕵️ *IMPOSTOR (Word Wolf)*\n\n"
    "*.impostor create* - create a lobby\n"
    "*.impostor join* - join the lobby\n"
    "*.impostor start* - start (host, min. 3 players)\n"
    "*.impostor vote @person* - vote\n"
    "*.impostor status* - game status\n"
    "*.impostor cancel* - cancel (host/owner)\n"
    "*.impostor mykata* - see your word (DM the bot)"
)

games = {}


def number(jid):
    return str(jid).split("@")[0].split(":")[0]


def find_player(game, ids):
    wanted = {number(item) for item in ids if item}
    return next((player for player in game["players"] if player["ids"] & wanted), None)


def mentions(game):
    return [player["id"] for player in game["players"]]


def stop_timer(game):
    task = game.get("timer")
    if task and task is not asyncio.current_task():
        task.cancel()
    game["timer"] = None


def start_timer(game, seconds, action):
    async def wait():
        await asyncio.sleep(seconds)
        await action()

    stop_timer(game)
    game["timer"] = asyncio.create_task(wait())


async def reveal(ctx, game, result):
    stop_timer(game)
    games.pop(ctx.chat, None)
    listing = "\n".join(
        f"{'🕵️' if player['impostor'] else '🙂'} {player['name']} - _{player['word']}_"
        for player in game["players"]
    )
    await ctx.send(
        {"text": f"{result}\n\n📜 *Reveal:*\n{listing}", "mentions": mentions(game)}
    )


async def finalize(ctx):
    game = games.get(ctx.chat)
    if not game or game["status"] != "voting":
        return
    game["status"] = "done"
    tally = {}
    for target in game["votes"].values():
        tally[target] = tally.get(target, 0) + 1
    if not tally:
        await reveal(ctx, game, "😶 *Nobody voted.* Impostor wins!")
        return
    top = max(tally.values())
    leaders = [target for target, count in tally.items() if count == top]
    if len(leaders) > 1:
        await reveal(ctx, game, "🤝 *Vote tied!* Impostor wins!")
        return
    out = next(player for player in game["players"] if player["id"] == leaders[0])
    result = (
        "was the IMPOSTOR! *Villagers win!* 👏"
        if out["impostor"]
        else "was NOT the impostor. *Impostor wins!* 😈"
    )
    await reveal(ctx, game, f"*{out['name']}* got voted out and {result}")


async def open_voting(ctx):
    game = games.get(ctx.chat)
    if not game or game["status"] != "discussion":
        return
    game["status"] = "voting"
    game["votes"] = {}
    start_timer(game, VOTE_SECONDS, lambda: finalize(ctx))
    await ctx.send(
        {
            "text": "🗳️ *Time to vote!*\nType *.impostor vote @user*. Voting closes in 2 minutes.",
            "mentions": mentions(game),
        }
    )


def new_player(ctx, name):
    ids = {number(item) for item in [ctx.primary_id, *(ctx.sender_ids or [])] if item}
    return {"id": ctx.primary_id, "ids": ids, "name": name}


async def run(sock, ctx):
    parts = ctx.raw_args.split()
    sub = parts[0].lower() if parts else ""
    name = ctx.pushname or f"+{number(ctx.primary_id)}"
    ids = [ctx.primary_id, *(ctx.sender_ids or [])]

    if sub in ("kata", "mykata", "cek"):
        if ctx.is_group:
            await ctx.reply(f"🤫 DM me and type *.impostor mykata* there, {name}.")
            return
        words = []
        for game in games.values():
            player = find_player(game, ids)
            if player and game["status"] in ("discussion", "voting"):
                words.append(f"🕵️ Your secret word: *{player['word']}*")
        await ctx.reply("\n\n".join(words) if words else msg("impostor.not_in_game"))
        return
    if sub in GROUP_ONLY and not ctx.is_group:
        await ctx.reply(msg("sys.group_only_short"))
        return
    if sub in ("", "help", "menu"):
        await ctx.reply(HELP)
        return

    game = games.get(ctx.chat)
    if sub in ("buat", "create"):
        if game:
            await ctx.reply(msg("impostor.exists_status", {"status": game["status"]}))
            return
        games[ctx.chat] = {
            "status": "lobby",
            "host": ctx.primary_id,
            "players": [new_player(ctx, name)],
            "votes": {},
            "timer": None,
        }
        await ctx.reply(
            f"🕵️ *Lobby created by {name}!*\nType *.impostor join*. Need at least 3 players."
        )
        return
    if not game:
        key = {
            "status": "impostor.idle",
            "cancel": "impostor.no_game",
            "stop": "impostor.no_game",
            "batal": "impostor.no_game",
        }.get(sub, "impostor.no_lobby")
        await ctx.reply(msg(key))
        return
    if sub == "status":
        players = ", ".join(player["name"] for player in game["players"])
        await ctx.reply(
            f"ℹ️ Status: *{game['status']}*\nPlayers ({len(game['players'])}): {players}"
        )
    elif sub in ("cancel", "stop", "batal"):
        if game["host"] != ctx.primary_id and not ctx.is_owner:
            await ctx.reply(msg("impostor.host_cancel"))
            return
        stop_timer(game)
        games.pop(ctx.chat, None)
        await ctx.reply(msg("done.game_cancel"))
    elif sub in ("join", "gabung"):
        if game["status"] != "lobby":
            await ctx.reply(msg("impostor.started"))
        elif find_player(game, ids):
            await ctx.reply(msg("impostor.lobby"))
        else:
            game["players"].append(new_player(ctx, name))
            await ctx.reply(
                msg(
                    "done.joined_game",
                    {
                        "name": name,
                        "n": len(game["players"]),
                        "players": ", ".join(p["name"] for p in game["players"]),
                    },
                )
            )
    elif sub in ("start", "mulai"):
        if game["status"] != "lobby":
            await ctx.reply(msg("impostor.running"))
        elif game["host"] != ctx.primary_id and not ctx.is_owner:
            await ctx.reply(msg("impostor.host_start"))
        elif len(game["players"]) < 3:
            await ctx.reply(msg("impostor.min3_n", {"n": len(game["players"])}))
        else:
            common, odd = random.choice(WORDS)
            impostor = random.choice(game["players"])
            for player in game["players"]:
                player["impostor"] = player is impostor
                player["word"] = odd if player is impostor else common
            game["status"] = "discussion"
            start_timer(game, TALK_SECONDS, lambda: open_voting(ctx))
            await ctx.reply(
                {
                    "text": "🎮 *Game started!*\nDM me *.impostor mykata* to see your word. Discuss for 3 minutes.",
                    "mentions": mentions(game),
                }
            )
    elif sub == "vote":
        voter = find_player(game, ids)
        target = find_player(game, list(ctx.mentioned_jid or [])[:1])
        if game["status"] != "voting":
            await ctx.reply(msg("impostor.not_voting"))
        elif not voter:
            await ctx.reply(msg("impostor.not_player"))
        elif not ctx.mentioned_jid:
            await ctx.reply(msg("impostor.vote_tag"))
        elif not target:
            await ctx.reply(msg("impostor.not_target"))
        elif target is voter:
            await ctx.reply(msg("impostor.self_vote"))
        else:
            game["votes"][voter["id"]] = target["id"]
            await ctx.reply(
                f"🗳️ {name} voted. ({len(game['votes'])}/{len(game['players'])})"
            )
            if len(game["votes"]) >= len(game["players"]):
                await finalize(ctx)
    else:
        await ctx.reply(msg("impostor.unknown_sub"))


PLUGIN = (
    plugin("impostor", "wordwolf")
    .in_("fun")
    .desc("Word impostor game")
    .prefix_only()
    .signal(
        "User wants to play impostor or word wolf", ["impostor create", "impostor join"]
    )
    .run(run)
)
