from dataclasses import dataclass, field
from typing import Any, Callable


@dataclass
class PluginInterface:
    cmd: tuple[str, ...]
    tag: str = "general"
    desc: str = ""
    alias_only: bool = True
    is_owner: bool = False
    is_admin: bool = False
    is_group: bool = False
    bot_admin: bool = False
    cooldown: float | None = None
    ai: dict | None = None

    @property
    def cmd_list(self) -> tuple[str, ...]:
        return self.cmd

    def to_dict(self) -> dict:
        return {
            "cmd": list(self.cmd),
            "tag": self.tag,
            "desc": self.desc,
            "aliasOnly": self.alias_only,
            "isOwner": self.is_owner,
            "isAdmin": self.is_admin,
            "isGroup": self.is_group,
            "botAdmin": self.bot_admin,
            "cooldown": self.cooldown,
            "ai": self.ai,
        }


@dataclass
class Plugin:
    meta: dict
    run: Callable[..., Any]
    path: str = ""
    module_name: str = ""
    legacy: bool = False


class PluginBuilder:
    def __init__(self, *cmds: str):
        cleaned = tuple(dict.fromkeys(str(cmd).lower().strip() for cmd in cmds if str(cmd).strip()))
        self.state = PluginInterface(cmd=cleaned)

    def in_(self, tag: str) -> "PluginBuilder":
        self.state.tag = str(tag or "general")
        return self

    in_tag = in_

    def desc(self, text: str) -> "PluginBuilder":
        self.state.desc = str(text or "")
        return self

    def prefix_only(self) -> "PluginBuilder":
        self.state.alias_only = True
        return self

    def alias_only(self, value: bool = True) -> "PluginBuilder":
        self.state.alias_only = bool(value)
        return self

    def show_all_aliases(self) -> "PluginBuilder":
        self.state.alias_only = False
        return self

    def owner_only(self) -> "PluginBuilder":
        self.state.is_owner = True
        return self

    def admin_only(self) -> "PluginBuilder":
        self.state.is_admin = True
        return self

    def group_only(self) -> "PluginBuilder":
        self.state.is_group = True
        return self

    def bot_admin(self) -> "PluginBuilder":
        self.state.bot_admin = True
        return self

    def cooldown(self, seconds: float) -> "PluginBuilder":
        try:
            self.state.cooldown = float(seconds)
        except (TypeError, ValueError):
            self.state.cooldown = None
        return self

    def signal(self, trigger: str, examples: list | None = None) -> "PluginBuilder":
        examples = examples or []
        if not isinstance(examples, list):
            examples = [examples] if examples else []
        self.state.ai = {"trigger": str(trigger or ""), "examples": examples}
        return self

    def run(self, fn: Callable[..., Any]) -> Plugin:
        if not callable(fn):
            raise TypeError("plugin().run() requires a function")
        if not self.state.cmd:
            raise TypeError("plugin() requires at least 1 command")
        iface = self.state.to_dict()
        return Plugin(meta={"interface": iface}, run=fn)


def plugin(*cmds: str) -> PluginBuilder:
    return PluginBuilder(*cmds)
