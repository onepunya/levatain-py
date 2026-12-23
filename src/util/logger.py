import re
import shutil
from collections import deque
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from src.config import config_ref

RING_LIMIT = 30
recent_commands: deque = deque(maxlen=RING_LIMIT)
recent_logs: deque = deque(maxlen=RING_LIMIT)
LOG_BACKUPS = 3
MAX_LOG_BYTES = 2 * 1024 * 1024

COLORS = {
    "INFO": "\033[94m",
    "SUCCESS": "\033[92m",
    "WARN": "\033[93m",
    "ERROR": "\033[91m",
    "DEBUG": "\033[90m",
    "CMD": "\033[95m",
    "CHAT": "\033[96m",
}
RESET = "\033[0m"
CLEAN_RE = re.compile(r"\u001b\[[0-?]*[ -/]*[@-~]")


def _now() -> str:
    try:
        zone = ZoneInfo(config_ref().timezone)
    except Exception:
        zone = ZoneInfo("UTC")
    return datetime.now(zone).strftime("%Y/%m/%d %H:%M:%S")


def _clean(value) -> str:
    text = "" if value is None else str(value)
    text = CLEAN_RE.sub("", text)
    return re.sub(r"[\r\t\n]+", " ", text).strip()


def _log_file() -> Path:
    return config_ref().logs_dir / "bot.log"


def _rotate(next_bytes: int) -> None:
    path = _log_file()
    if not path.exists() or path.stat().st_size + next_bytes <= MAX_LOG_BYTES:
        return
    oldest = path.with_name(path.name + f".{LOG_BACKUPS}")
    oldest.unlink(missing_ok=True)
    for index in range(LOG_BACKUPS - 1, 0, -1):
        src = path.with_name(path.name + f".{index}")
        dst = path.with_name(path.name + f".{index + 1}")
        if src.exists():
            src.replace(dst)
    path.replace(path.with_name(path.name + ".1"))


def _write(level: str, message: str) -> None:
    line = f"[{_now()}] [{level}] {_clean(message)}\n"
    try:
        path = _log_file()
        path.parent.mkdir(parents=True, exist_ok=True)
        _rotate(len(line.encode()))
        with path.open("a", encoding="utf-8") as handle:
            handle.write(line)
    except Exception:
        pass


def _out(level: str, message) -> None:
    text = _clean(message)
    color = COLORS.get(level, "")
    print(f"\033[96m[{_now()}]\033[0m {color}{level:<7}\033[0m => {text}", flush=True)
    _write(level, text)
    recent_logs.appendleft({"level": level, "msg": text, "time": _now()})


def _short_id(value) -> str:
    local = str(value or "?").split("@")[0][:32]
    if len(local) > 4:
        return re.sub(r"\d(?=\d{4})", "•", local)
    return local[:15]


class _Logger:
    def info(self, message) -> None:
        _out("INFO", message)

    def success(self, message) -> None:
        _out("SUCCESS", message)

    def warn(self, message) -> None:
        _out("WARN", message)

    def error(self, message) -> None:
        _out("ERROR", message)

    def debug(self, message) -> None:
        if config_ref().debug:
            _out("DEBUG", message)

    def pairing(self, code: str, label: str = "PAIRING CODE") -> None:
        safe_code = _clean(code)
        safe_label = _clean(label)[:32] or "PAIRING CODE"
        text = (
            f"\n[{_now()}] ╭─ {safe_label} ─╮\n"
            f"             ┃  {safe_code}  ┃\n"
            f"             ╰────────────────╯\n"
        )
        print(text, flush=True)

    def cmd(self, sender, command) -> None:
        short = _short_id(sender)
        label = _clean(command)[:120]
        print(f"\033[96m[{_now()}]\033[0m \033[95mEXEC   \033[0m => \033[95m{label}\033[0m by \033[93m{short}\033[0m", flush=True)
        _write("CMD", f"{label} by {short}")
        recent_commands.appendleft({"cmd": label, "sender": short, "time": _now()})
        recent_logs.appendleft({"level": "CMD", "msg": f"{label} — {short}", "time": _now()})

    def chat(self, sender, text, is_group: bool = False, group_name: str = "") -> None:
        short = _short_id(sender)
        raw = re.sub(r"\s+", " ", str(text or "")).strip()
        snippet = _clean(raw)[:80] if config_ref().log_chat_content else f"[message hidden · {len(raw)} chars]"
        where = f" @ {_clean(group_name or 'group')[:40]}" if is_group else ""
        print(f"\033[96m[{_now()}]\033[0m \033[94mCHAT   \033[0m => \033[93m{short}\033[0m{where}: {snippet}", flush=True)
        _write("CHAT", f"{short}{where}: {snippet}")
        recent_logs.appendleft({"level": "CHAT", "msg": f"{short}{where}: {snippet}", "time": _now()})


logger = _Logger()


def disk_usage_text() -> str:
    try:
        usage = shutil.disk_usage("/")
        return f"{usage.free // (1024 ** 3)}GB free"
    except Exception:
        return "unknown"
