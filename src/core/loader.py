import importlib.util
import sys
from pathlib import Path

from src.core.plugin import Plugin
from src.util.logger import logger

plugins: dict[str, Plugin] = {}
LEGACY_PERMISSIONS = {"owner": "isOwner", "admin": "isAdmin", "group": "isGroup"}


def resolve_meta(candidate):
    if candidate is None:
        return None
    if isinstance(candidate, Plugin):
        return candidate
    if isinstance(candidate, (list, tuple)):
        return [resolved for item in candidate if (resolved := resolve_meta(item)) is not None]
    if isinstance(candidate, dict):
        interface = candidate.get("interface")
        if isinstance(interface, dict) and interface.get("run") or candidate.get("run"):
            return candidate
    if hasattr(candidate, "meta") and isinstance(candidate.meta, dict):
        interface = candidate.meta.get("interface")
        if isinstance(interface, dict) and (interface.get("run") or candidate.run):
            if isinstance(candidate, Plugin):
                return candidate
            return Plugin(meta=candidate.meta, run=candidate.run)
    return None


def collect_plugins(module) -> list[Plugin]:
    candidates = []
    for attr in ("PLUGIN", "PLUGINS", "meta", "META"):
        value = getattr(module, attr, None)
        if value is not None:
            resolved = resolve_meta(value)
            if resolved:
                candidates.append(resolved)
    out: list[Plugin] = []
    for item in candidates:
        if isinstance(item, list):
            out.extend(item)
        elif isinstance(item, Plugin):
            out.append(item)
    return out


def legacy_plugin(meta: dict, run) -> Plugin:
    name = str(meta.get("name", "")).strip().lower()
    aliases = tuple(str(a).strip().lower() for a in meta.get("aliases", ()) if str(a).strip())
    interface = {
        "cmd": list((name, *aliases)),
        "tag": str(meta.get("category", "general")),
        "desc": str(meta.get("description", "")),
        "aliasOnly": True,
        "isOwner": "owner" in (meta.get("permissions") or ()),
        "isAdmin": "admin" in (meta.get("permissions") or ()),
        "isGroup": "group" in (meta.get("permissions") or ()),
        "botAdmin": False,
        "cooldown": meta.get("cooldown"),
        "ai": meta.get("ai") or meta.get("signal"),
    }
    return Plugin(meta={"interface": interface}, run=run, legacy=True)


def all_files(directory: Path) -> list[Path]:
    if not directory.exists():
        return []
    files = []
    for path in sorted(directory.rglob("*.py")):
        if path.name.startswith("_") or "__pycache__" in path.parts:
            continue
        files.append(path)
    return files


def _register(plugin: Plugin) -> None:
    iface = plugin.meta.get("interface") or plugin.meta
    cmds = iface.get("cmd") or iface.get("name") or ()
    if isinstance(cmds, str):
        cmds = (cmds,)
    for name in cmds:
        if name:
            plugins[str(name).lower()] = plugin


def import_plugins(plugin_dir: Path, bust_cache: bool = False) -> dict:
    plugins.clear()
    counters = {"ok": 0, "fail": 0}
    for path in all_files(plugin_dir):
        module_name = "levatain_plugin_" + "_".join(path.relative_to(plugin_dir).with_suffix("").parts)
        try:
            if bust_cache:
                sys.modules.pop(module_name, None)
            spec = importlib.util.spec_from_file_location(module_name, path)
            if spec is None or spec.loader is None:
                raise ImportError("cannot create import spec")
            module = importlib.util.module_from_spec(spec)
            sys.modules[module_name] = module
            spec.loader.exec_module(module)
            items = collect_plugins(module)
            if not items:
                logger.warn(f"[Loader] Skip {path.name} — invalid plugin (missing meta.interface.run)")
                continue
            for item in items:
                item.path = str(path)
                item.module_name = module_name
                _register(item)
                counters["ok"] += 1
        except Exception as exc:
            sys.modules.pop(module_name, None)
            counters["fail"] += 1
            logger.error(f"[Loader] {path.name}: {type(exc).__name__}: {exc}")
    return counters


def load_plugins(plugin_dir: Path) -> dict:
    counters = import_plugins(plugin_dir)
    failed = f", {counters['fail']} failed" if counters["fail"] else ""
    logger.info(f"Plugins: {counters['ok']} loaded{failed} | Commands: {len(plugins)}")
    return counters


def reload_plugins(plugin_dir: Path) -> dict:
    counters = import_plugins(plugin_dir, bust_cache=True)
    logger.success(f"Reload: {counters['ok']} plugins | {len(plugins)} commands")
    return counters
