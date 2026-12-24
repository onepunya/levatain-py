from html import escape

from src.util.logger import logger
from src.wa.jid import to_jid
from src.wa.rich import detect_device
from src.wa.webui import build_webui

BASE_STYLE = """
    * { box-sizing: border-box; }
    body {
        background-color: #0d1117;
        color: #c9d1d9;
        font-family: 'Courier New', Courier, monospace;
        padding: 16px;
        margin: 0;
    }
    .container {
        border: 1px solid #30363d;
        border-radius: 8px;
        padding: 14px;
        background-color: #161b22;
    }
    h3 {
        margin-top: 0;
        border-bottom: 1px dashed #58a6ff;
        padding-bottom: 8px;
        font-size: 16px;
        color: #58a6ff;
        word-break: break-word;
    }
    .sub { color: #8b949e; font-size: 12px; margin-top: -8px; margin-bottom: 12px; word-break: break-word; }
    .row { display: flex; justify-content: space-between; gap: 12px; padding: 5px 0; border-bottom: 1px solid #21262d; font-size: 13px; }
    .row:last-child { border-bottom: none; }
    .k { color: #8b949e; flex-shrink: 0; }
    .v { color: #c9d1d9; text-align: right; word-break: break-word; }
    .ok  { color: #3fb950; font-weight: bold; }
    .bad { color: #f85149; font-weight: bold; }
    .footer { margin-top: 12px; font-size: 11px; color: #6e7681; text-align: center; }
"""


def render_info_card(title: str, subtitle: str, rows: list, footer: str = "") -> str:
    esc = lambda value: escape(str(value), quote=True)
    rows_html = "\n".join(
        f'<div class="row"><span class="k">{esc(r[0])}</span><span class="v">{esc(r[1])}</span></div>'
        for r in rows if r
    )
    sub = f'<div class="sub">{esc(subtitle)}</div>' if subtitle else ""
    foot = f'<div class="footer">{esc(footer)}</div>' if footer else ""
    return (
        f'<!DOCTYPE html>\n<html>\n<head><meta charset="UTF-8"><style>{BASE_STYLE}</style></head>\n'
        f'<body>\n<div class="container">\n<h3>{esc(title)}</h3>\n{sub}\n{rows_html}\n{foot}\n</div>\n</body>\n</html>'
    )


def render_card(title: str, subtitle: str, rows: list, footer: str = "") -> str:
    lines = [f"┏───•❲ {title} ❳"]
    if subtitle:
        lines.append(f"│ {subtitle}")
    lines.append("│")
    for row in rows:
        if not row:
            continue
        label = row[0]
        value = row[1] if len(row) > 1 else ""
        lines.append(f"│ • *{label}:* {value}")
    if footer:
        lines.append("│")
        lines.append(f"│ _© {footer}_")
    lines.append("┗────────────────··")
    return "\n".join(lines)


async def send_card(sock, jid, rows: list, title: str = "", subtitle: str = "", footer: str = "", raw=None):
    """Android: kartu WebUI seperti versi JS. iOS atau gagal kirim: teks."""
    if raw is not None and detect_device(raw) != "ios":
        try:
            html = render_info_card(title, subtitle, rows, footer)
            return await sock.client.send_message(to_jid(jid), build_webui(html, title))
        except Exception as exc:
            logger.warn(f"[card] webui failed: {exc}")
    return await sock.send_message(jid, {"text": render_card(title, subtitle, rows, footer)}, quoted=raw)
