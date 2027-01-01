"""AI memeriksa jawabannya sendiri: penolakan palsu, JSON rusak, dan error diulang otomatis."""
import re

# Penolakan bawaan Gemini web, tidak layak diteruskan ke pengguna
CANNED = re.compile(
    r"(dirancang|diprogram) (hanya )?untuk (memproses|menghasilkan|membuat).{0,40}teks|"
    r"tidak diprogram untuk|(ai|model) berbasis teks.{0,60}tidak|"
    r"(hanya (sebuah )?model bahasa|sebagai model bahasa.{0,60}tidak)|"
    r"(i'?m|i am) (just |only )?(a )?(text-based|language model).{0,60}(can'?t|cannot|not able)|"
    r"bukan tool aktif",
    re.I,
)
NO_ACCESS = re.compile(
    r"\b(tidak|ng?gak|gak|tak|belum)\s+(punya|memiliki|ada)\s+akses.{0,60}(tool|eksekusi|server|sistem|file|sandbox)|"
    r"\b(don'?t|do not) have access to.{0,40}(tool|server|system|file|sandbox)",
    re.I,
)
# Sisa tampilan web Gemini yang terbawa di teks
WEB_JUNK = re.compile(
    r"<\w*Elicitation\b[^>]*?/?>(?:\s*</\w*Elicitation>)?|\[cite_start\]|\[cite:[\d,\s]+\]|"
    r"https?://googleusercontent\.com/\w+_content/\S*"
)
GIVE_UP = "⚠️ AI sedang tidak mau menjalankan permintaan ini. Coba kirim ulang, atau ketik reset lalu ulangi."


def clean(text) -> str:
    return WEB_JUNK.sub("", str(text or "")).strip()


def answer_text(result: dict) -> str:
    return "\n".join([*(result.get("messages") or []), result.get("message") or ""])


def expand_choice(text: str, history: list) -> str:
    """Balasan angka ("1") diubah menjadi isi pilihan dari pesan bot terakhir."""
    number = str(text or "").strip().rstrip(".")
    if not re.fullmatch(r"[1-9]", number):
        return text
    last = next((str(h.get("content")) for h in reversed(history) if h.get("role") == "assistant"), "")
    found = re.search(rf"(?m)^\s*{number}[.)]\s+(.+)$", last)
    if not found or "balas angka" not in last.lower():
        return text
    return f"Kerjakan pilihan {number} sekarang: {found[1].strip()}"
