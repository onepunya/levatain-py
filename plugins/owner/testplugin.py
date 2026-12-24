"""Owner plugin test helpers (expanded)."""

from __future__ import annotations

from src.core.loader import plugins
from src.core.plugin import plugin


async def run(sock, ctx):
    if not ctx.is_owner:
        await ctx.reply("❌ Owner only.")
        return
    args = (ctx.raw_args or "").strip()
    low = args.lower()
    names = sorted(plugins.keys()) if isinstance(plugins, dict) else []

    if not low or low in ("list", "ls"):
        sample = ", ".join(names[:50])
        await ctx.reply(
            f"🧩 *Plugins:* {len(names)}\n{sample}{'…' if len(names) > 50 else ''}"
        )
        return
    if low.startswith("has "):
        key = low[4:].strip()
        await ctx.reply(f"{'✅' if key in plugins else '❌'} `{key}`")
        return
    if low.startswith("tag ") or low.startswith("cat "):
        tag = low.split(maxsplit=1)[1].strip().lower()
        matched = []
        for key, plug in plugins.items():
            iface = (getattr(plug, "meta", None) or {}).get("interface") or {}
            if str(iface.get("tag") or "").lower() == tag:
                matched.append(key)
        await ctx.reply(
            f"📂 *{tag}*: {len(matched)}\n"
            + (", ".join(sorted(set(matched))[:80]) or "-")
        )
        return
    if low in ("count", "stats"):
        tags: dict[str, int] = {}
        for plug in plugins.values():
            iface = (getattr(plug, "meta", None) or {}).get("interface") or {}
            tag = str(iface.get("tag") or "general")
            tags[tag] = tags.get(tag, 0) + 1
        lines = [f"• {k}: {v}" for k, v in sorted(tags.items())]
        await ctx.reply(
            f"📊 *Plugin stats*\nCommands: {len(names)}\n" + "\n".join(lines)
        )
        return
    await ctx.reply(
        "🧪 *testplugin*\n"
        "• `.testplugin list`\n"
        "• `.testplugin has play`\n"
        "• `.testplugin tag download`\n"
        "• `.testplugin stats`"
    )


PLUGIN = (
    plugin("testplugin", "tesplugin", "plugintest")
    .in_("owner")
    .desc("Owner plugin smoke test helpers")
    .prefix_only()
    .owner_only()
    .cooldown(10)
    .signal("Owner wants to test plugins", ["testplugin list", "testplugin has menu"])
    .run(run)
)
