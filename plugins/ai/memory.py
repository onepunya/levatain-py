from src.ai import memory
from src.core.plugin import plugin


async def run(sock, ctx):
    args = (ctx.raw_args or "").strip().lower()
    if (ctx.command or "").lower() == "aiclear" or args in (
        "clear",
        "reset",
        "hapus",
        "delete",
    ):
        await memory.clear_history(ctx.primary_id)
        await memory.clear_user_memory(ctx.primary_id)
        await ctx.reply(
            "🗑️ *Memory reset!*\n\nAll chat history deleted. Starting fresh!"
        )
        return
    history = await memory.get_history(ctx.primary_id)
    mem = await memory.get_user_memory(ctx.primary_id)
    lines = [
        f"🧠 *AI MEMORY — {ctx.pushname}*",
        "",
        f"📜 *History:* {len(history)} messages",
    ]
    if history:
        last_text = str(history[-1].get("content", ""))[:50]
        lines.append(f'   └ Terakhir: "{last_text}..."')
    lines.append("")
    lines.append("💡 *What I remember about you:*")
    if not mem:
        lines.append("   └ No info stored yet.")
    else:
        for key, value in mem.items():
            lines.append(f"   • {key}: {value}")
    lines.append("")
    lines.append("_Type *.memory clear* to wipe everything._")
    await ctx.reply("\n".join(lines))


PLUGIN = (
    plugin("memory", "aiclear")
    .in_("ai")
    .desc("View or clear AI memory")
    .show_all_aliases()
    .run(run)
)
