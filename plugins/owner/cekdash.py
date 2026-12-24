from src.api.iplookup import lookup_public_ip
import socket

from src.core.plugin import plugin
from src.dashboard.dashboard import _local_ips
from src.runtime.state import get_state
from src.wa.messages import msg


async def run(sock, ctx):
    settings = ctx.settings
    port = settings.dashboard_port
    port_src = settings.dashboard_port_source
    await ctx.reply(msg("wait.dashboard"))
    state = get_state()
    local = _local_ips()
    info = await lookup_public_ip()
    public_line = "⚠️ Public IP not detected yet (server may be behind NAT/without port forwarding)."
    if info.get("publicIp"):
        public_line = f"http://{info['publicIp']}:{port}"
        place = ", ".join(x for x in (info.get("city"), info.get("country")) if x)
        if place:
            public_line += f"\n   📍 {place}"
        if info.get("isp"):
            public_line += f"\n   🏢 {info['isp']}"
    local_lines = (
        "\n".join(f"   • http://{ip}:{port}" for ip in local)
        if local
        else f"   • http://127.0.0.1:{port}"
    )
    tunnel_url = state.get("tunnel_url")
    if tunnel_url:
        tunnel_block = f"☁️ *Cloudflare Tunnel:*\n   {tunnel_url}"
    else:
        tunnel_block = "☁️ *Cloudflare Tunnel:*\n   ⚠️ not available\n   _Set CLOUDFLARE_TUNNEL=true and install cloudflared_"
    status = "🟢 Connected" if state.get("connected") else "🔴 Disconnected"
    text = (
        f"📊 *{settings.bot_name} Dashboard*\n\n"
        f"Status: {status}\n"
        f"Host: {socket.gethostname()}\n"
        f"Port: {port} _(from {port_src})_\n\n"
        f"{tunnel_block}\n\n"
        f"🌐 *Public IP:*\n   {public_line}\n\n"
        f"🖥️ *Local:*\n{local_lines}\n\n"
        "_Tunnel link works without opening panel port._"
    )
    await ctx.reply(text)


PLUGIN = (
    plugin("dashboard", "cekdash", "dashbot")
    .in_("owner")
    .desc("Check bot dashboard link (public, local, tunnel)")
    .prefix_only()
    .owner_only()
    .signal(
        "User (owner) asks for dashboard link, check dashboard, or panel address",
        ["cekdash", "link dashboard", "dashbot"],
    )
    .run(run)
)
