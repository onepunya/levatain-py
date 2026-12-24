import platform
import time

from plugins.main.sys import _memory_mb
from src.core.loader import plugins
from src.core.plugin import plugin
from src.groups.features import FEATURE_MAP, active_features
from src.util.utils import format_uptime
from src.wa.card import send_card


def mask_number(value) -> str:
    digits = "".join(ch for ch in str(value or "") if ch.isdigit())
    return (
        "•" * min(8, len(digits) - 4) + digits[-4:] if len(digits) > 4 else "(hidden)"
    )


async def run(sock, ctx):
    settings, bot = ctx.settings, ctx.bot
    users, groups = ctx.gdb.get("users", {}), ctx.gdb.get("groups", {})
    if ctx.is_group:
        events = ", ".join(active_features(groups.get(ctx.chat)))
    else:
        totals = (
            (f["label"], sum(1 for g in groups.values() if g and g.get(f["key"])))
            for f in FEATURE_MAP.values()
        )
        events = ", ".join(
            f"{label} ({total} groups)" for label, total in totals if total
        )
    memory, percent = _memory_mb()
    rows = [
        [
            "Status",
            (
                "🟢 Connected"
                if getattr(bot, "attempt_connected", False)
                else "🔴 Disconnected"
            ),
        ],
        [
            "Uptime",
            format_uptime(time.time() - getattr(bot, "started_at", time.time())),
        ],
        ["Plugin", str(len(plugins))],
        [
            "Owner",
            (
                mask_number(settings.owner_number)
                if settings.owner_number
                else "(not set)"
            ),
        ],
        ["Total User", str(len(users))],
        ["Total Groups", str(len(groups))],
        ["Total Command", str(sum((u.get("hit") or 0) for u in users.values()))],
        ["RAM", f"{memory} MB ({percent}%)"],
        ["Python", platform.python_version()],
        ["Platform", f"{platform.system()} {platform.release()}"],
        ["Active Events", events or "None"],
    ]
    await send_card(
        sock,
        ctx.chat,
        rows,
        title=f"🤖 {settings.bot_name}",
        subtitle="Bot Info",
        footer=settings.bot_name,
        raw=ctx.raw,
    )


PLUGIN = (
    plugin("infobot")
    .in_("main")
    .desc("View bot info")
    .prefix_only()
    .signal("User asks to info bot", ["infobot", "info bot"])
    .run(run)
)
