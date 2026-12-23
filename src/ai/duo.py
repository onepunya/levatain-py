"""Dua agent ngobrol untuk memahami input dan maksud user sebelum agent utama bekerja."""
import asyncio
import os

from src.ai.client import chat
from src.ai.tools import clip, redact
from src.util.logger import logger

BASE = (
    "Kamu bagian dari tim dua agent di bot WhatsApp. Jangan pakai nama orang untuk dirimu atau rekanmu. Tugasmu HANYA menjelaskan input user "
    "dan maksudnya. Jangan menjawab permintaannya, jangan menulis kode, jangan menjalankan apa pun. "
    "Tulis seperti ngobrol santai ke rekanmu: teks polos, MAKSIMAL 2 kalimat pendek (sekitar 30 kata), tanpa JSON atau judul. "
    "Gayanya agak kocak, selipkan satu celetukan ringan, tapi maksud user tetap jelas. "
    "Kalau user sedang sedih, marah, atau membahas hal serius, jangan bercanda. "
)
AGENTS = (
    ("🔵", "Kamu agent pertama. Bilang ke rekanmu inti maunya user."),
    ("🟢", "Kamu agent kedua. Sahuti rekanmu dengan jenaka, tambahkan atau luruskan "
           "satu hal saja, lalu simpulkan maksud user."),
)

TAMPIL_DETIK = 4


def enabled() -> bool:
    return os.environ.get("AGENT_DUO", "true").lower() not in ("0", "false", "off", "no")


async def discuss(text: str, history: list, lang: str, talk: list, show) -> str:
    """Isi `talk` dengan (nama, ucapan), panggil show() tiap giliran, kembalikan ringkasan."""
    language = "Gunakan Bahasa Indonesia santai." if lang == "id" else "Write in casual English."
    context = "\n".join(f"{h['role']}: {str(h['content'])[:300]}" for h in history[-4:])
    content = f"Obrolan sebelumnya:\n{context or '-'}\n\nInput user:\n{text[:4000]}"
    for name, role in AGENTS:
        said = "".join(f"\n\n{n} rekanmu berkata:\n{t}" for n, t in talk)
        try:
            reply = await asyncio.wait_for(
                chat([{"role": "user", "content": content + said}], f"{BASE}{role} {language}"), 45
            )
        except Exception as exc:
            logger.warn(f"[duo] {name}: {type(exc).__name__}: {exc}")
            break
        talk.append((name, redact(clip(reply.strip(), 300))))
        await show()
        await asyncio.sleep(TAMPIL_DETIK)  # tahan di layar biar sempat dibaca
    return "\n\n".join(f"{n}: {t}" for n, t in talk)
