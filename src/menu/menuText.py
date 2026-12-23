import json
import random
from pathlib import Path

from src.util.logger import logger

STORE = Path.home() / ".levatain" / "menu-text.json"
slots: dict[str, dict] = {}
pool: dict[str, list[str]] = {}
last_pick: dict[str, str] = {}

try:
    saved = json.loads(STORE.read_text(encoding="utf-8"))
    pool = saved.get("pool") or {}
except Exception:
    pool = {}


def register_slots(definitions: dict) -> None:
    for key, definition in definitions.items():
        merged = {"count": 6, "max": 80}
        merged.update(definition or {})
        slots[key] = merged


def persist() -> None:
    try:
        STORE.parent.mkdir(parents=True, exist_ok=True)
        STORE.write_text(json.dumps({"pool": pool}, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception as exc:
        logger.warn(f"[menuText] failed to save cache: {exc}")


def pick_text(key: str, fallback: str = "") -> str:
    items = pool.get(key) or []
    if not items:
        return fallback
    choice = random.choice(items)
    if len(items) > 1 and choice == last_pick.get(key):
        choice = items[(items.index(choice) + 1) % len(items)]
    last_pick[key] = choice
    return choice


async def refresh_menu_text(force: bool = False) -> dict:
    return {"ok": False, "slots": 0, "error": "AI menu text not ported yet"}


def ensure_menu_text() -> None:
    return None


def menu_text_status() -> dict:
    filled = sum(1 for key in slots if pool.get(key))
    return {"filled": filled, "total": len(slots), "sample": (pool.get("greet_pagi") or [None])[0]}
