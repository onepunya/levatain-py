from src.core.plugin import plugin
from src.wa.jid import jid_number, jid_to_string
from src.wa.messages import msg

ACTIONS = {
    "kick": ("kick", "removed."),
    "promote": ("promote", "promoted to admin."),
    "demote": ("demote", "demoted from admin."),
}


def _participant_id(participant) -> str:
    phone = getattr(participant, "PhoneNumber", None)
    if phone is not None and phone.User:
        return jid_to_string(phone)
    return jid_to_string(participant.JID)


async def run(sock, ctx):
    action = ACTIONS.get(ctx.command)
    if not action:
        return
    target = ctx.target(allow_number=True)
    if not target:
        await ctx.reply(msg("need.tag"))
        return
    from src.wa.jid import find_participant

    participant = find_participant(ctx.participants, target["id"])
    if participant is None:
        await ctx.reply(msg("fail.user_not_in_group"))
        return
    target_id = _participant_id(participant)
    await getattr(sock, action[0])(ctx.from_jid, target_id)
    await ctx.reply(
        f"✅ @{jid_number(target_id)} {action[1]}", {"mentions": [target_id]}
    )


PLUGIN = (
    plugin("kick", "promote", "demote")
    .in_("group")
    .desc("Group member management (kick/promote/demote)")
    .show_all_aliases()
    .admin_only()
    .group_only()
    .bot_admin()
    .signal(
        "User asks to kick, promote, or demote a group member",
        ["kick @user", "promote @admin", "remove this user"],
    )
    .run(run)
)
