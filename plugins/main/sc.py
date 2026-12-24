from pathlib import Path

from src.core.plugin import plugin


async def run(sock, ctx):
    settings = ctx.settings
    txt = (
        f"*{settings.bot_name} AI-First WhatsApp Bot (contributions welcome)*\n\n"
        "> adalah WhatsApp Bot AI-First, Open Source, bot ini besar dan gratis gak perlu uang sepeserpun langsung jalan. "
        "Dilengkapi command lengkap, Docker & VPS Ready, Dashboard Admin, dan fitur lainya.\n\n"
        f"Coba: ketik _.menu_ ke {settings.community_url}\n\n"
        f"*🔗 Source code:* {settings.repo_url}\n\n"
        f"*Community:*\n{settings.community_url}\n"
        "🌐 http://onepunya.my.id\n\n"
        "Requires Python 3.10+"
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
