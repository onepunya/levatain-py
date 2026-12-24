from src.core.plugin import plugin
from src.menu.menuText import ensure_menu_text, menu_text_status, refresh_menu_text

ensure_menu_text()


async def run(sock, ctx):
    await ctx.reply("⏳ Generating menu text via LLM...")
    result = await refresh_menu_text(force=True)
    status = menu_text_status()
    lines = [
        "✅ Refresh complete" if result.get("ok") else "❌ Refresh failed",
        f"Slots filled: {status.get('filled', 0)}/{status.get('total', 0)}",
        f"Last error: {result['error']}" if result.get("error") else "",
        f"Sample morning greeting: {status['sample']}" if status.get("sample") else "",
    ]
    await ctx.reply("\n".join(line for line in lines if line))


PLUGIN = (
    plugin("menurefresh", "menutext")
    .in_("owner")
    .desc("Force regenerate menu text via LLM and show status")
    .prefix_only()
    .owner_only()
    .run(run)
)
