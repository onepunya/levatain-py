_state = {"bot": None, "sock": None, "connected": False, "tunnel_url": None}


def set_runtime(bot=None, sock=None) -> None:
    if bot is not None:
        _state["bot"] = bot
    if sock is not None:
        _state["sock"] = sock


def set_connected(value: bool) -> None:
    _state["connected"] = bool(value)


def set_tunnel_url(url: str | None) -> None:
    _state["tunnel_url"] = url


def get_state() -> dict:
    return _state
