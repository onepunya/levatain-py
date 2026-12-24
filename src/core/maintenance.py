"""Status maintenance per command dan per kategori, disimpan di database."""


def state(gdb: dict) -> dict:
    data = gdb.setdefault("settings", {}).setdefault("maintenanceList", {})
    data.setdefault("commands", [])
    data.setdefault("tags", [])
    return data


def blocked(gdb: dict | None, interface: dict) -> bool:
    if not gdb:
        return False
    data = state(gdb)
    names = interface.get("cmd") or [""]
    return names[0] in data["commands"] or interface.get("tag") in data["tags"]
