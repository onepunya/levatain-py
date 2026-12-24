from src.core.access import deny_reason
from src.core.loader import plugins
from src.core.pipeline import execute_command

BLOCKED = {"ai", "tanya", "reset_memory"}


async def dispatch_plugin(sock, base, command: str, args: str, tainted: bool = False) -> None:
    from src.core.context import Context

    plugin = plugins.get(command)
    if plugin is None or command in BLOCKED:
        raise ValueError(f"Command not available: {command}")
    interface = plugin.meta.get("interface") or plugin.meta
    flags = {"isOwner": base.is_owner, "isAdmin": base.is_admin, "isGroup": base.is_group}
    denied = deny_reason(interface, flags)
    if denied:
        raise PermissionError(f"Not allowed ({denied}).")
    if tainted and (interface.get("isOwner") or interface.get("isAdmin")):
        raise PermissionError("Web content has been read, so privileged commands are blocked. Ask the user to send it again.")
    prefix = base.prefix or "."
    data = dict(base.__dict__)
    data.update(sock=sock, command=command, raw_args=args, body=f"{prefix}{command} {args}".strip())
    await execute_command(sock, plugin, command, Context(**data))
