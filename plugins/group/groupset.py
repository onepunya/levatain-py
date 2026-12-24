from src.core.plugin import plugin
from src.util.utils import get_args
from src.wa.messages import msg


async def run(sock, ctx):
    command = ctx.command
    if command == "setgname":
        text = get_args(ctx.body)
        if not text:
            await ctx.reply(msg("need.gname"))
            return
        await sock.set_subject(ctx.from_jid, text)
        await ctx.reply(msg("done.group_name", {"name": text}))
        return
    if command == "setgdesc":
        text = get_args(ctx.body)
        if not text:
            await ctx.reply(msg("need.gdesc"))
            return
        await sock.set_description(ctx.from_jid, text)
        await ctx.reply(msg("done.group_desc"))
        return
    if command == "linkgroup":
        await ctx.reply(f"🔗 {await sock.invite_link(ctx.from_jid)}")
        return
    if command == "revoklink":
        code = await sock.invite_code(ctx.from_jid, revoke=True)
        await ctx.reply(msg("done.link_reset", {"code": code}))


PLUGIN = (
    plugin("setgname", "setgdesc", "linkgroup", "revoklink")
    .in_("group")
    .desc("Change group name/description, get or revoke invite link")
    .show_all_aliases()
    .admin_only()
    .group_only()
    .bot_admin()
    .signal(
        "User asks to change group name, description, get invite link, or reset the group link",
        ["setgname Nama Baru", "setgdesc Deskripsi baru", "linkgroup", "revoklink"],
    )
    .run(run)
)
