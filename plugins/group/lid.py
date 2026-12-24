from src.core.plugin import plugin
from src.wa.jid import jid_number, to_jid


async def run(sock, ctx):
    users = ctx.gdb.get("users", {})
    rows = []
    for index, member in enumerate(ctx.participants, 1):
        lid = jid_number(member.LID) or (
            jid_number(member.JID) if member.JID.Server == "lid" else ""
        )
        phone = jid_number(member.PhoneNumber) or (
            jid_number(member.JID) if member.JID.Server != "lid" else ""
        )
        record = users.get(f"{lid}@lid") or users.get(f"{phone}@s.whatsapp.net") or {}
        name = (
            record.get("pushname")
            or record.get("name")
            or member.DisplayName
            or "(belum diketahui)"
        )
        rows.append(
            f"{index}. {name}\n   Nomor: {'+' + phone if phone else '-'}\n   LID: {lid or '-'}"
        )
    if not rows:
        await ctx.reply("❌ Daftar anggota tidak bisa diambil.")
        return
    # Dikirim ke chat pribadi supaya nomor anggota tidak tersebar di grup.
    target = next(
        (i for i in ctx.sender_ids if i.endswith("@s.whatsapp.net")), ctx.primary_id
    )
    await sock.send_message(to_jid(target), "\n".join(rows))
    await ctx.reply("📩 Daftar anggota dikirim ke chat pribadi.")


PLUGIN = (
    plugin("lid", "listlid")
    .in_("group")
    .desc("List group members: name, number, LID (sent privately)")
    .prefix_only()
    .admin_only()
    .group_only()
    .signal(
        "Admin asks for the member list with LID and numbers",
        ["lid", "daftar lid anggota"],
    )
    .run(run)
)
