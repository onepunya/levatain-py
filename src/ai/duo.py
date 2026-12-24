"""Dua agent ngobrol untuk memahami input dan maksud user sebelum agent utama bekerja."""
import asyncio
import os
import re

from src.ai.client import chat
from src.ai.tools import clip, redact
from src.util.logger import logger

BASE = (
    "Kamu memerankan dua agent di bot WhatsApp yang sedang ngobrol. Jangan pakai nama orang. Tugasnya HANYA menjelaskan input user "
    "dan maksudnya. Jangan menjawab permintaannya, jangan menulis kode, jangan menjalankan apa pun. "
    "Teks polos tanpa JSON atau judul, tiap agent MAKSIMAL 2 kalimat pendek (sekitar 30 kata). "
    "Gayanya agak kocak, selipkan satu celetukan ringan, tapi maksud user tetap jelas. "
    "Kalau user sedang sedih, marah, atau membahas hal serius, jangan bercanda. "
)
FORMAT = (
    "Balas TEPAT dua baris:\n"
    "A: agent pertama bilang ke rekannya inti maunya user.\n"
    "B: agent kedua menyahuti dengan jenaka, menambah atau meluruskan satu hal, lalu menyimpulkan maksud user. "
)
ICONS = ("🔵", "🟢")
CADANGAN = {
    "id": ("Intinya user lagi butuh bantuan soal pesannya barusan.", "Sepakat, itu maksudnya. Gas!"),
    "en": ("The user needs help with that last message.", "Agreed, that's the ask. Let's go!"),
}

TAMPIL_DETIK = 2.5
BATAS_DETIK = 30


def enabled() -> bool:
    return os.environ.get("AGENT_DUO", "true").lower() not in ("0", "false", "off", "no")


def parse(reply: str) -> list[str]:
    """Ambil ucapan A dan B; baris lanjutan ikut pembicara sebelumnya."""
    parts = re.split(r"(?im)^[\s>*_-]*(?:agent\s*)?[AB][*_\s]*[:.)][*_]*", str(reply or ""))
    if len(parts) == 1:  # label tidak dipakai: anggap tiap paragraf satu giliran
        parts = ["", *str(reply or "").split("\n")]
    lines = [" ".join(p.split()) for p in parts[1:]]
    return [p for p in lines if p][:2]


async def discuss(text: str, history: list, lang: str, talk: list, show) -> str:
    """Satu panggilan LLM untuk dua giliran; isi `talk`, tampilkan bergantian, kembalikan ringkasan."""
    language = "Gunakan Bahasa Indonesia santai." if lang == "id" else "Write in casual English."
    context = "\n".join(f"{h['role']}: {str(h['content'])[:300]}" for h in history[-4:])
    content = f"Obrolan sebelumnya:\n{context or '-'}\n\nInput user:\n{text[:4000]}"
    said: list[str] = []

    async def ask() -> None:
        for attempt in range(2):
            try:
                reply = await chat([{"role": "user", "content": content}], f"{BASE}{FORMAT}{language}")
                lines = parse(reply)
                if len(lines) > len(said):
                    said[:] = lines
                if len(said) == 2:
                    return
                logger.warn(f"[duo] jawaban cuma {len(lines)} giliran (percobaan {attempt + 1})")
            except Exception as exc:
                logger.warn(f"[duo] percobaan {attempt + 1}: {type(exc).__name__}: {exc}")
                await asyncio.sleep(1)

    try:
        await asyncio.wait_for(ask(), BATAS_DETIK)
    except asyncio.TimeoutError:
        logger.warn("[duo] kehabisan waktu")
    cadangan = CADANGAN.get(lang, CADANGAN["en"])
    said.extend(cadangan[len(said):])  # duo selalu tampil berdua walau LLM gagal
    for icon, line in zip(ICONS, said):
        talk.append((icon, redact(clip(line, 300))))
        await show()
        await asyncio.sleep(TAMPIL_DETIK)  # tahan di layar biar sempat dibaca
    return "\n\n".join(f"{n}: {t}" for n, t in talk)
