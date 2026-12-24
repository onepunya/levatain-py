from datetime import datetime

from src.core.plugin import plugin
from src.groups.features import active_features
from src.wa.card import send_card
from src.wa.messages import msg


async def run(sock, ctx):
    meta = ctx.group_metadata
    if meta is None:
        await ctx.reply(msg("fail.group"))
        return
    created = (
        datetime.fromtimestamp(meta.GroupCreated).strftime("%m/%d/%Y")
        if meta.GroupCreated
        else "-"
    )
    timer = meta.GroupEphemeral.DisappearingTimer
    rows = [
        ["ID", ctx.chat],
        ["Created", created],
        ["Member", str(len(ctx.participants))],
        ["Admin", str(len(ctx.admins))],
        [
            "Send Messages",
            "🔒 Only Admin" if meta.GroupAnnounce.IsAnnounce else "🔓 All Members",
        ],
        [
            "Edit Info",
            "🔒 Only Admin" if meta.GroupLocked.isLocked else "🔓 All Members",
        ],
        ["View Once Duration", f"{round(timer / 3600)} hours" if timer else "Disabled"],
    ]
    if meta.GroupParent.IsParent:
        rows.append(["Community", "✅ Yes"])
    rows.append(["Active Events", ", ".join(active_features(ctx.grp)) or "None"])
    await send_card(
        sock,
        ctx.chat,
        rows,
        title=f"📋 {getattr(meta.GroupName, 'Name', '') or 'Group'}",
        subtitle=(getattr(meta.GroupTopic, "Topic", "") or "Group Info")[:140],
        raw=ctx.raw,
    )


PLUGIN = (
    plugin("infogroup", "ginfo")
    .in_("group")
    .desc("View group info")
    .prefix_only()
    .group_only()
    .signal("User asks to info group", ["infogroup", "ginfo", "info group"])
    .run(run)
)
