from pathlib import Path

from src.core.loader import plugins
from src.core.plugin import plugin


async def run(sock, ctx):
    settings = ctx.settings
    txt = (
        f"*{settings.bot_name}* (Levatain-PY)\n\n"
        "> Bot WhatsApp AI-First versi Python, gratis dan open source. "
        f"Ada {len(set(map(id, plugins.values())))} fitur, AI agent berbasis Gemini, dan dashboard admin.\n\n"
        "Coba: ketik _.menu_\n\n"
        f"*🔗 Source code:* {settings.repo_url}\n\n"
        f"*Community:*\n{settings.community_url}\n"
        "🌐 http://onepunya.my.id\n\n"
        "Python 3.10+ • neonize • Lisensi MIT"
    )
    image_path = settings.base_dir / "assets" / "sc.jpg"
    if image_path.exists():
        await ctx.reply({"image": image_path.read_bytes(), "caption": txt})
    else:
        await ctx.reply(txt)


PLUGIN = plugin("script", "sc", "about").in_("main").desc("Bot source code / repo info").prefix_only().signal(
    "User asks for the bot script, source code, or about the bot", ["sc", "script", "about"]
).run(run)
