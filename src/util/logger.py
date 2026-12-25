import os
import re
import shutil
import sys
import unicodedata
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


def _width() -> int:
    try:
        forced = int(os.environ.get("LOG_WIDTH") or 0)
    except ValueError:
        forced = 0
    columns = forced or shutil.get_terminal_size((44, 24)).columns
    return max(28, min(columns, 80))


def _cells(char: str) -> int:
    if unicodedata.combining(char) or char in "\u200d\ufe0f":
        return 0
    return 2 if unicodedata.east_asian_width(char) in "WF" else 1


def _wrap(text: str, width: int) -> list[str]:
    lines, line, used = [], "", 0
    for word in re.split(r"(\s+)", text):
        size = sum(map(_cells, word))
        if used + size > width and line.strip():
            lines.append(line.rstrip())
            line, used = "", 0
            if word.isspace():
                continue
        for char in word:
            if used + _cells(char) > width:
                lines.append(line)
                line, used = "", 0
            line, used = line + char, used + _cells(char)
    return [*lines, line.rstrip()] if line.strip() or not lines else lines


def _card(title: str, color: str, *rows: str) -> None:
    width = _width()
    stamp = _now()[11:]
    head = f"╭─ {title} "
    fill = "─" * max(1, width - sum(map(_cells, head)) - len(stamp) - 3)
    out = [f"{color}{head}{fill} {stamp} ─{RESET}"]
    for row in rows:
        out += [f"{color}│{RESET} {line}" for line in _wrap(row, width - 2)]
    out.append(f"{color}╰{'─' * (width - 1)}{RESET}")
    print("\n".join(out), flush=True)


def _out(level: str, message) -> None:
    text = _clean(message)
    _card(level, COLORS.get(level, ""), text)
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

    warning = warn

    def exception(self, message) -> None:
        kind, exc = sys.exc_info()[:2]
        _out("ERROR", f"{message}: {kind.__name__}: {exc}" if kind else message)

    def debug(self, message) -> None:
        if config_ref().debug:
            _out("DEBUG", message)

    def pairing(self, code: str, label: str = "PAIRING CODE") -> None:
        safe_code = _clean(code)
        safe_label = _clean(label)[:32] or "PAIRING CODE"
        _card(safe_label, COLORS["SUCCESS"], safe_code)

    def cmd(self, sender, command) -> None:
        short = _short_id(sender)
        label = _clean(command)[:120]
        _card("EXEC", COLORS["CMD"], label, f"by {short}")
        _write("CMD", f"{label} by {short}")
        recent_commands.appendleft({"cmd": label, "sender": short, "time": _now()})
        recent_logs.appendleft({"level": "CMD", "msg": f"{label} — {short}", "time": _now()})

    def chat(self, sender, text, is_group: bool = False, group_name: str = "") -> None:
        short = _short_id(sender)
        raw = re.sub(r"\s+", " ", str(text or "")).strip()
        snippet = _clean(raw)[:80] if config_ref().log_chat_content else f"[message hidden · {len(raw)} chars]"
        where = f" @ {_clean(group_name or 'group')[:40]}" if is_group else ""
        _card("CHAT", COLORS["CHAT"], f"{short}{where}", snippet)
        _write("CHAT", f"{short}{where}: {snippet}")
        recent_logs.appendleft({"level": "CHAT", "msg": f"{short}{where}: {snippet}", "time": _now()})


logger = _Logger()


def disk_usage_text() -> str:
    try:
        usage = shutil.disk_usage("/")
        return f"{usage.free // (1024 ** 3)}GB free"
    except Exception:
        return "unknown"
