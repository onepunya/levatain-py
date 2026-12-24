from src.core.plugin import plugin
from src.core import praiseGate


async def run(sock, ctx):
    parts = ctx.body.strip().split()
    sub = (parts[1] if len(parts) > 1 else "status").lower()
    arg = parts[2] if len(parts) > 2 else ""
    gate = praiseGate.settings()
    if sub in ("on", "off"):
        gate["enabled"] = sub == "on"
    elif sub == "set" and arg:
        gate["target"] = "".join(ch for ch in arg if ch.isdigit())
    elif sub != "status":
        await ctx.reply("Pakai: .jail on | off | set <nomor> | status")
        return
    await ctx.save_db()
    cfg = praiseGate.settings()
    await ctx.reply(
        f"🔒 Gerbang pujian: *{'AKTIF' if cfg.get('enabled') else 'MATI'}*\nTarget: {cfg.get('target') or '-'}"
    )


PLUGIN = (
    plugin("jail")
    .in_("owner")
    .desc("Atur gerbang pujian: .jail on | off | set <nomor> | status")
    .owner_only()
    .run(run)
)
