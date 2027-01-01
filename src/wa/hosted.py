"""Skip hosted devices (device 99) when sending, on the bot side.

Stareys filters them for groups but not for private chats, so one such device
without a Signal session makes the whole send fail with SignalError.
"""

from stareys._engine.wabinary.jid import jid_decode


def is_hosted(jid: str) -> bool:
    decoded = jid_decode(jid)
    if not decoded:
        return False
    return str(decoded.server).startswith("hosted") or int(decoded.device or 0) == 99


def skip_hosted_devices(socket) -> None:
    if getattr(socket, "_skips_hosted", False):
        return
    original = socket.get_usync_devices

    async def get_usync_devices(jids, **kwargs):
        return [jid for jid in await original(jids, **kwargs) if not is_hosted(jid)]

    socket.get_usync_devices = get_usync_devices
    socket._skips_hosted = True
