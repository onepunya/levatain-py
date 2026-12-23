<p align="center">
  <img src="https://raw.githubusercontent.com/onepunya/levatain-py/main/assets/avatar.jpg" width="260" alt="Levatain">
</p>

<h1 align="center">LEVATAIN-PY</h1>

<p align="center">
  Bot WhatsApp berbasis Python dengan Neonize. Plugin, AI agent, downloader, sticker, dan sistem limit.
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white" alt="Python">
  <img src="https://img.shields.io/badge/Neonize-0.13.0-25D366?logo=whatsapp&logoColor=white" alt="Neonize">
  <img src="https://img.shields.io/badge/Plugin-115-success" alt="Plugin">
  <img src="https://img.shields.io/badge/Command-286-informational" alt="Command">
</p>

---

## Daftar Isi

- [Fitur](#fitur)
- [Kebutuhan](#kebutuhan)
- [Instalasi](#instalasi)
- [Konfigurasi](#konfigurasi)
- [Menjalankan](#menjalankan)
- [Struktur Folder](#struktur-folder)
- [Menambah Plugin](#menambah-plugin)
- [Catatan](#catatan)

---

## Fitur

- **AI**: chat dengan Gemini, agent multi-step, edit gambar, imagine, song maker, terjemah, memori.
- **Downloader**: YouTube, TikTok, Instagram, Facebook, Twitter/X, Threads, Pinterest, SnackVideo, wallpaper, dan lain-lain.
- **Tools**: sticker (termasuk sticker audio), read view-once, to image, watermark, vocal remover, gempa BMKG, profil TikTok.
- **Grup**: manajemen member, tag all, warn, blacklist, badword, AFK, setleft, captcha, dan lain-lain.
- **RPG**: 64 command game.
- **Limit dan paket**: limit harian, register, serta paket Basic/Pro/Max.
- **Owner**: 32 command untuk kontrol bot.
- **Dashboard**: panel web di port 2000, opsional lewat Cloudflare Tunnel.
- **Reaction dan typing**: setiap command mengirim reaction, dan AI agent menampilkan status mengetik.

## Kebutuhan

- Python 3.10 atau lebih baru
- `ffmpeg` (sticker, audio, konversi media)
- `tesseract` (opsional, OCR captcha)
- Nomor WhatsApp untuk pairing

## Instalasi

```bash
git clone https://github.com/onepunya/levatain-py.git
cd levatain-py

python -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate

pip install -r requirements.txt
```

## Konfigurasi

Salin contoh lalu isi:

```bash
cp .env.example .env
```

| Variabel | Keterangan |
| --- | --- |
| `PAIRING_NUMBER` | Nomor WhatsApp bot, 8–15 digit. Wajib. |
| `OWNER_NUMBER` | Nomor owner, 8–15 digit. Wajib. |
| `OWNER_LID` | LID owner, opsional. |
| `BOT_NAME` | Nama bot di menu. |
| `BOT_TRIGGERS` | Panggilan bot, pisahkan dengan koma. |
| `GEMINI_COOKIE` | Cookie Gemini untuk fitur AI. |
| `GEMINI_API_KEY` | Alternatif cookie Gemini. |
| `GEMINI_MODEL` | Model Gemini, default `gemini-2.5-flash`. |
| `DASHBOARD_PORT` | Port dashboard, default `2000`. |
| `DASHBOARD_PASSWORD` | Password dashboard. Wajib untuk membuka panel. |
| `LIMIT_RESET_HOURS` | Jarak reset limit, default `3` jam. |

Daftar lengkap ada di [`.env.example`](.env.example).

## Menjalankan

```bash
python index.py
```

Kode pairing muncul di terminal. Masukkan kode itu di WhatsApp:

**Perangkat tertaut → Tautkan perangkat → Tautkan dengan nomor telepon**

Sesi tersimpan di folder `session/`, jadi Anda tidak perlu pairing ulang.

Cek semua plugin bisa dimuat:

```bash
python scripts/check_plugins.py
```

## Struktur Folder

```
.
├── index.py              # Entry point bot
├── assets/               # Gambar dan aset
├── plugins/              # Plugin per kategori
│   ├── ai/
│   ├── audiochanger/
│   ├── download/
│   ├── fun/
│   ├── group/
│   ├── limit/
│   ├── main/
│   ├── owner/
│   ├── rpg/
│   └── tools/
├── scripts/              # Skrip bantu
├── src/
│   ├── ai/               # Gemini dan agent
│   ├── api/              # Klien layanan luar
│   ├── core/             # Context, handler, loader, plugin
│   ├── groups/           # Fitur grup
│   ├── menu/             # Menu dan katalog command
│   ├── runtime/          # Koneksi, listener, scheduler
│   ├── storage/          # Database
│   ├── wa/               # Helper WhatsApp (sock, pesan, cache)
│   └── util/             # Utilitas umum
└── tests/                # Uji internal
```

## Menambah Plugin

Buat satu file di folder kategori, misalnya `plugins/main/halo.py`:

```python
from src.core.plugin import plugin


async def run(sock, ctx):
    await ctx.reply("Halo dari plugin baru!")


PLUGIN = (
    plugin("halo")            # nama command, bisa tambah alias
    .in_("main")              # kategori
    .desc("Balas sapaan")
    .prefix_only()            # wajib diawali prefix
    .cooldown(3)              # detik
    .signal("User menyapa bot", ["halo", "hai"])
    .run(run)
)
```

Lalu kirim `.halo` di chat. Plugin dimuat otomatis saat bot start.

Di dalam `run`, `ctx` memberi akses ke:
- `ctx.reply(...)`, `ctx.react(...)`, `ctx.typing()`
- `await ctx.download("image", "video", "audio")` untuk media dari pesan atau quoted
- `ctx.quoted`, `ctx.raw_args`, `ctx.is_owner`, `ctx.is_admin`, `ctx.db`

## Catatan

- Ukuran media maksimal 15 MB.
- Fitur AI butuh `GEMINI_COOKIE` atau `GEMINI_API_KEY`. Tanpa itu, AI tidak jalan.
- Dashboard dan tunnel hanya aktif jika `DASHBOARD_PASSWORD` diisi.
- Data limit dan user disimpan di `database/`.
- Log ditulis ke folder `logs/`.
