from pathlib import Path

from src.core.plugin import plugin


async def run(sock, ctx):
    settings = ctx.settings
    txt = (
        f"*{settings.bot_name} AI-First WhatsApp Bot (contributions welcome)*\n\n> An AI-first, open source WhatsApp bot. It is big, completely free, and runs right away. It comes with a full command set, Docker & VPS support, an admin dashboard, and more.\n\nTry it: type _.menu_ at {settings.community_url}\n\n*🔗 Source code:* {settings.repo_url}\n\n*Community:*\n{settings.community_url}\n🌐 http://onepunya.my.id\n\nRequires Python 3.10+"
    )
    image_path = settings.base_dir / "assets" / "sc.jpg"
    if image_path.exists():
        await ctx.reply({"image": image_path.read_bytes(), "caption": txt})
    else:
        await ctx.reply(txt)


PLUGIN = (
    plugin("script", "sc", "infobot", "about")
    .in_("main")
    .desc("Bot source code / repo info")
    .prefix_only()
    .signal(
        "User asks for the bot script, source code, or about the bot",
        ["sc", "script", "infobot", "about"],
    )
    .run(run)
)
