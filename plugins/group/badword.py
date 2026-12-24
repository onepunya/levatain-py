from src.core.plugin import plugin
from src.util.utils import get_args
from src.wa.messages import msg


async def run(sock, ctx):
    group = ctx.grp
    if not group:
        await ctx.reply(msg("fail.group_data"))
        return
    words_list = group.setdefault("badwords", [])
    if ctx.command == "badwordlist":
        if not words_list:
            await ctx.reply(
                "ℹ️ No custom toxic words yet. Built-in words are always active."
            )
            return
        listing = "\n".join(
            f"{index}. {word}" for index, word in enumerate(words_list, start=1)
        )
        await ctx.reply(f"🤬 *Custom toxic words*\n\n{listing}")
        return
    words = [
        word.strip().lower() for word in get_args(ctx.body).split(",") if word.strip()
    ]
    if not words:
        await ctx.reply("❌ Example: *.addbadword kata1, kata2*")
        return
    if ctx.command == "addbadword":
        added = []
        for word in words:
            if word not in words_list:
                words_list.append(word)
                added.append(word)
        if not added:
            await ctx.reply("⚠️ Those words are already on the list.")
            return
        await ctx.save_db()
        await ctx.reply(f"✅ Added: {', '.join(added)}")
        return
    removed = []
    for word in words:
        if word in words_list:
            words_list.remove(word)
            removed.append(word)
    if not removed:
        await ctx.reply("❌ No matching custom word found.")
        return
    await ctx.save_db()
    await ctx.reply(f"✅ Removed: {', '.join(removed)}")


PLUGIN = (
    plugin("badwordlist", "addbadword", "delbadword")
    .in_("group")
    .desc(
        "Manage custom toxic words for this group (built-in words are always checked)"
    )
    .show_all_aliases()
    .admin_only()
    .group_only()
    .signal(
        "User asks to view, add, or remove custom toxic words for the group",
        ["badwordlist", "addbadword kata1, kata2", "delbadword kata1"],
    )
    .run(run)
)
