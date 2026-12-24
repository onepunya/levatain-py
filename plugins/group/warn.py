import time

from src.core.plugin import plugin
from src.groups.warn import MAX_WARN, WARN_TTL_MS, add_warn, prune_warns, remove_warn
from src.wa.jid import jid_number, jid_to_string
from src.wa.messages import msg


async def run(sock, ctx):
    group = ctx.grp
    if not group:
        await ctx.reply(msg("fail.group_data"))
        return
    if prune_warns(group):
        await ctx.save_db()
    if ctx.command == "warnlist":
        entries = [
            (jid, count)
            for jid, count in (group.get("warns") or {}).items()
            if count > 0
        ]
        if not entries:
            await ctx.reply(msg("done.no_warns"))
            return
        now = time.time() * 1000
        lines = []
        for jid, count in entries:
            meta = (group.get("warnMeta") or {}).get(jid) or {}
            days = None
            if meta.get("at") and WARN_TTL_MS - (now - meta["at"]) > 0:
                days = int(
                    (WARN_TTL_MS - (now - meta["at"]) + 86_400_000 - 1) // 86_400_000
                )
            extra = " · ".join(
                part
                for part in (
                    meta.get("reason"),
                    f"{days}d left" if days is not None else "",
                )
                if part
            )
            lines.append(
                f"• @{jid_number(jid)} — {count}/{MAX_WARN}"
                + (f" ({extra})" if extra else "")
            )
        await ctx.reply(
            msg("warn.list", {"text": "\n".join(lines)}),
            {"mentions": [jid for jid, _ in entries]},
        )
        return
    target = ctx.target(allow_number=True)
    if not target:
        await ctx.reply(msg("need.tag_warn"))
        return
    target_id = jid_to_string(target["id"])
    if ctx.command == "unwarn":
        left = remove_warn(group, target_id)
        await ctx.save_db()
        await ctx.reply(
            msg("warn.reduced", {"tag": target["tag"], "n": left, "max": MAX_WARN}),
            {"mentions": [target_id]},
        )
        return
    reason = " ".join(
        token for token in ctx.body.split()[1:] if not token.startswith("@")
    ).strip()
    await add_warn(
        sock,
        ctx.from_jid,
        group,
        target_id,
        by=ctx.primary_id,
        reason=reason,
        is_bot_admin=ctx.is_bot_admin,
    )
    await ctx.save_db()


PLUGIN = (
    plugin("warn", "unwarn", "warnlist")
    .in_("group")
    .desc("Group member warn system (auto-kick at 3 warns, warns expire after 7 days)")
    .show_all_aliases()
    .admin_only()
    .group_only()
    .signal(
        "User asks to warn, give a warning, or check group warn list",
        ["warn @user spam", "unwarn @user", "warnlist"],
    )
    .run(run)
)
