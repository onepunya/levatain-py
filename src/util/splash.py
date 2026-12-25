import os
import sys
import time

from src.util.logger import RESET, _width

FONT = {
    "L": ("█  ", "█  ", "█  ", "▀▀▀"),
    "E": ("█▀▀", "█▄▄", "█  ", "▀▀▀"),
    "V": ("█ █", "█ █", "▀▄▀", " ▀ "),
    "A": ("▄▀▄", "█▄█", "█ █", "▀ ▀"),
    "T": ("▀█▀", " █ ", " █ ", " ▀ "),
    "I": ("▀█▀", " █ ", " █ ", "▀▀▀"),
    "N": ("█▄ █", "█▀▄█", "█ ▀█", "▀  ▀"),
}
COLORS = (51, 45, 39, 63, 99, 135, 171, 207)


def _paint(row: str, shift: int = 0) -> str:
    out = [f"\033[38;5;{COLORS[(i // 4 + shift) % len(COLORS)]}m{c}" for i, c in enumerate(row)]
    return "".join(out) + RESET


def show() -> None:
    if os.environ.get("SPLASH", "true").lower() in ("0", "false", "off", "no"):
        return
    rows = [" ".join(FONT[c][i] for c in "LEVATAIN") for i in range(4)]
    pad = " " * max(0, (_width() - len(rows[0])) // 2)
    if len(rows[0]) > _width():
        rows = ["L E V A T A I N"]
    live = sys.stdout.isatty()
    try:
        print()
        for row in rows:
            print(pad + _paint(row), flush=True)
            if live:
                time.sleep(0.12)
        if live:
            for shift in range(1, len(COLORS) + 1):
                sys.stdout.write(f"\033[{len(rows)}F")
                for row in rows:
                    print(pad + _paint(row, shift), flush=True)
                time.sleep(0.08)
            size = min(24, _width() - 8)
            for step in range(size + 1):
                bar = "━" * step + "─" * (size - step)
                sys.stdout.write(f"\r{pad}{_paint(bar)} {step * 100 // size:>3}%")
                sys.stdout.flush()
                time.sleep(0.03)
            print()
        print()
    except (OSError, UnicodeError):
        pass
