from src.core.plugin import plugin
from src.wa.jid import jid_number, jid_to_string


def _participant_id(participant) -> str:
    phone = getattr(participant, "PhoneNumber", None)
    if phone is not None and phone.User:
        return jid_to_string(phone)
    return jid_to_string(participant.JID)


async def run(sock, ctx):
    text = " ".join(ctx.body.split(" ")[1:]) or "📢 Attention!"
    mentions = [_participant_id(participant) for participant in ctx.participants]
    if ctx.command == "tagall":
        tags = " ".join(f"@{jid_number(value)}" for value in mentions)
        await ctx.reply(f"{text}\n\n{tags}", {"mentions": mentions})
    else:
        await ctx.reply({"text": text, "mentions": mentions})


PLUGIN = (
    plugin("tagall", "hidetag")
    .in_("group")
    .desc("Tag all group members")
    .show_all_aliases()
    .admin_only()
    .group_only()
    .cooldown(10)
    .signal(
        "User asks to tag all group members or hidetag",
        ["tagall attention", "tag all members"],
    )
    .run(run)
)
