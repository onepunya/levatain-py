from src.core.plugin import plugin
from src.util.utils import get_args
from src.wa.messages import msg


async def run(sock, ctx):
    number = "".join(ch for ch in get_args(ctx.body) if ch.isdigit())
    if not number:
        await ctx.reply(msg("need.number"))
        return
    target = f"{number}@s.whatsapp.net"
    try:
        await sock.add_member(ctx.from_jid, target)
        await ctx.reply(f"✅ Invited @{number}", {"mentions": [target]})
    except Exception as exc:
        if getattr(exc, "code", None) == 403:
            code = await sock.invite_code(ctx.from_jid)
            await ctx.reply(msg("group.add_privacy", {"code": code}))
        else:
            await ctx.reply(msg("fail.add", {"msg": exc}))


PLUGIN = (
    plugin("add")
    .in_("group")
    .desc("Add a member to the group via WhatsApp number")
    .prefix_only()
    .admin_only()
    .group_only()
    .bot_admin()
    .signal(
        "User asks to add a member to the group using a phone number",
        ["add 6281234567890"],
    )
    .run(run)
)
