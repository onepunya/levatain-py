from src.core.plugin import plugin
from src.wa.jid import to_jid
from src.wa.messages import msg
from src.wa.rich import detect_device
from src.wa.webui import MAX_BYTES, build_webui, game_html


def game(commands, name, title, description):
    async def run(sock, ctx):
        if detect_device(ctx.raw) == "ios":
            await ctx.reply("📵 This feature is only available for Android users.")
            return
        await ctx.reply(msg("game.open_panel"))
        html = game_html(name, ctx.pushname or "Player")
        if len(html.encode()) > MAX_BYTES:
            await ctx.reply(msg("fail.panel_big"))
            return
        try:
            await sock.client.send_message(to_jid(ctx.chat), build_webui(html, title))
        except Exception as exc:
            await ctx.reply(msg("fail.generic", {"msg": exc}))

    return (
        plugin(*commands)
        .in_("fun")
        .desc(description)
        .prefix_only()
        .signal(description, list(commands))
        .run(run)
    )


PLUGINS = [
    game(("ular", "snake"), "ular", "🐍 Snake", "Play the snake game"),
    game(
        ("pesawat", "plane", "shooter"),
        "pesawat",
        "🚀 Plane",
        "Play the plane shooter game",
    ),
    game(("runner", "lari"), "runner", "🏃 Runner", "Play the runner game"),
]
