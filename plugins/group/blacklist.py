from src.core.plugin import plugin
from src.util.utils import get_args
from src.wa.messages import msg


async def run(sock, ctx):
    group = ctx.grp
    if not group:
        await ctx.reply(msg("fail.group_data"))
        return
    blacklist = group.setdefault("blacklist", [])
    if ctx.command == "blacklist":
        if not blacklist:
            await ctx.reply("ℹ️ Join blacklist is empty.")
            return
        listing = "\n".join(
            f"{index}. {number}" for index, number in enumerate(blacklist, start=1)
        )
        await ctx.reply(f"🚫 *Join blacklist*\n\n{listing}")
        return
    number = "".join(ch for ch in get_args(ctx.body) if ch.isdigit())
    if not number:
        await ctx.reply("❌ Example: *.addblacklist 6281234567890*")
        return
    if ctx.command == "addblacklist":
        if number in blacklist:
            await ctx.reply(f"⚠️ {number} is already on the blacklist.")
            return
        blacklist.append(number)
        await ctx.save_db()
        await ctx.reply(f"✅ Added to join blacklist: {number}")
        return
    if number not in blacklist:
        await ctx.reply(f"❌ {number} is not on the blacklist.")
        return
    blacklist.remove(number)
    await ctx.save_db()
    await ctx.reply(f"✅ Removed from join blacklist: {number}")


PLUGIN = (
    plugin("blacklist", "addblacklist", "delblacklist")
    .in_("group")
    .desc("Manage numbers blocked from joining this group (auto-kick on join)")
    .show_all_aliases()
    .admin_only()
    .group_only()
    .signal(
        "User asks to view, add, or remove the group join blacklist",
        ["blacklist", "addblacklist 6281234567890", "delblacklist 6281234567890"],
    )
    .run(run)
)
