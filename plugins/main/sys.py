import platform
import resource
import time

from src.core.loader import plugins
from src.core.plugin import plugin
from src.groups.features import FEATURE_MAP, active_features
from src.util.utils import format_uptime
from src.wa.card import send_card


def _memory_mb() -> tuple[int, int]:
    try:
        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        used = peak / 1024 if platform.system() != "Darwin" else peak / (1024 * 1024)
        total = 0
        with open("/proc/meminfo", encoding="utf-8") as handle:
            for line in handle:
                if line.startswith("MemTotal:"):
                    total = int(line.split()[1]) / 1024
                    break
        pct = int(round((used / total) * 100)) if total else 0
        return int(used), pct
    except Exception:
        return 0, 0


async def run(sock, ctx):
    settings = ctx.settings
    bot = ctx.bot
    connected = bool(bot and getattr(bot, "attempt_connected", False))
    groups = ctx.gdb.get("groups", {})
    if ctx.is_group:
        events = ", ".join(active_features(groups.get(ctx.chat))) or "None"
    else:
        parts = []
        for feature in FEATURE_MAP.values():
            total = sum(
                1 for group in groups.values() if group and group.get(feature["key"])
            )
            if total:
                parts.append(f"{feature['label']} ({total} groups)")
        events = ", ".join(parts) or "None"
    memory, mem_pct = _memory_mb()
    uptime = format_uptime(time.time() - getattr(bot, "started_at", time.time()))
    rows = [
        ["Status", "🟢 Connected" if connected else "🔴 Disconnected"],
        ["Uptime", uptime],
        ["Plugin", str(len(plugins))],
        ["Owner", settings.owner_number or "-"],
        ["Total User", str(len(ctx.gdb.get("users", {})))],
        ["Total Groups", str(len(groups))],
        ["Total Command", str(len(plugins))],
        ["RAM", f"{memory} MB ({mem_pct}%)"],
        ["Python", platform.python_version()],
        ["Platform", platform.system()],
        ["Active Events", events],
    ]
    await send_card(
        sock,
        ctx.chat,
        rows,
        title=f"🤖 {settings.bot_name}",
        subtitle="Bot Info" if ctx.command in ("infobot", "info") else "System Info",
        footer=settings.bot_name,
        raw=ctx.raw,
    )


PLUGIN = (
    plugin("system", "sys")
    .in_("main")
    .desc("View system info")
    .prefix_only()
    .signal(
        "User asks for bot system status: uptime, RAM, server, totals",
        ["system", "sys", "bot status"],
    )
    .run(run)
)
