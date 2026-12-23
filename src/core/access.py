RULES = (
    ("isOwner", "isOwner", "sys.owner_only"),
    ("isAdmin", "isAdmin", "sys.admin_only"),
    ("isGroup", "isGroup", "sys.group_only"),
)


def deny_reason(interface: dict, flags: dict) -> str | None:
    for interface_key, flag_key, msg_key in RULES:
        if interface.get(interface_key) and not flags.get(flag_key):
            return msg_key
    return None
