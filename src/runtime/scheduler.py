import asyncio

from src.storage.db import load_db, save_db
from src.util.logger import logger
from src.util.utils import fetch_json

AUTOGEMPA_URL = "https://data.bmkg.go.id/DataMKG/TEWS/autogempa.json"
WATCH_INTERVAL = 3 * 60
_tasks: list[asyncio.Task] = []


def format_gempa(g: dict, prefix: str = "📍 *Info Gempa Terkini (BMKG)*") -> str:
    lines = [
        prefix,
        "",
        f"🕒 {g.get('Tanggal', '')}, {g.get('Jam', '')}",
        f"📌 {g.get('Wilayah', '')}",
        f"💥 Magnitudo: {g.get('Magnitude', '')}",
        f"📏 Kedalaman: {g.get('Kedalaman', '')}",
        f"🌐 Koordinat: {g.get('Coordinates', '')}",
    ]
    if g.get("Dirasakan"):
        lines.append(f"🫨 Dirasakan: {g['Dirasakan']}")
    if g.get("Potensi"):
        lines.append(f"⚠️ Potensi: {g['Potensi']}")
    return "\n".join(lines)


def shakemap_url(g: dict) -> str | None:
    name = g.get("Shakemap")
    return f"https://data.bmkg.go.id/DataMKG/TEWS/{name}" if name else None


BMKG_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/137.0.0.0 Mobile Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "id-ID,id;q=0.9,en-US;q=0.8,en;q=0.7",
    "Referer": "https://www.bmkg.go.id/",
    "Origin": "https://www.bmkg.go.id",
}


async def fetch_gempa() -> dict:
    """Ambil gempa terbaru. www.bmkg.go.id/data sering 403, jadi pakai endpoint TEWS."""
    last_error = None
    for url in (AUTOGEMPA_URL, "https://data.bmkg.go.id/DataMKG/TEWS/gempaterkini.json"):
        try:
            data = await fetch_json(url, {"timeout": 20000, "headers": BMKG_HEADERS})
        except Exception as exc:
            last_error = exc
            continue
        if isinstance(data, dict) and isinstance(data.get("Infogempa"), dict):
            g = data["Infogempa"].get("gempa")
            if isinstance(g, list) and g:
                g = g[0]
            if g:
                return g
            last_error = RuntimeError("Data BMKG empty/format changed")
        else:
            last_error = RuntimeError("Data BMKG empty/format changed")
    raise last_error or RuntimeError("Data BMKG empty/format changed")


async def _notify_subscriber(sock, jid: str, caption: str, url: str | None) -> None:
    if url:
        try:
            from src.media.mediaLimit import send_remote_media

            await send_remote_media(sock, jid, url, "image", caption)
            return
        except Exception:
            pass
    try:
        await sock.send_message(jid, caption)
    except Exception:
        pass


async def _gempa_loop(sock) -> None:
    while True:
        try:
            g = await fetch_gempa()
            ident = g.get("DateTime") or f"{g.get('Tanggal')}-{g.get('Jam')}"
            db = await load_db()
            data = db.setdefault("settings", {})
            subs = data.setdefault("gempaSubscribers", [])
            if "lastGempaId" not in data:
                data["lastGempaId"] = ident
                await save_db()
            elif data.get("lastGempaId") != ident:
                data["lastGempaId"] = ident
                await save_db()
                if subs:
                    caption = format_gempa(g, "🚨 *PERINGATAN GEMPA BARU (BMKG)*")
                    url = shakemap_url(g)
                    for jid in list(subs):
                        await _notify_subscriber(sock, jid, caption, url)
        except Exception as exc:
            logger.debug(f"[gempa] watcher: {exc}")
        await asyncio.sleep(WATCH_INTERVAL)


def start_scheduler(sock) -> None:
    global _tasks
    if _tasks:
        return
    try:
        loop = asyncio.get_running_loop()
        _tasks.append(loop.create_task(_gempa_loop(sock)))
    except RuntimeError:
        pass
