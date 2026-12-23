# Levatain-PY

Bot WhatsApp AI-first, gratis dan open source, versi Python dari [Levatain-MD](https://github.com/onepunya/levatain-md). Koneksi WhatsApp memakai [neonize](https://github.com/krypton-byte/neonize), AI memakai Gemini. Dibuat oleh **Levatain** & **[onepunya](https://onepunya.my.id)**.

## Fitur

- Perintah berprefix (contoh `.menu`) dan bahasa natural lewat AI agent.
- Gemini lewat sesi akunmu sendiri (`GEMINI_COOKIE`), termasuk membaca gambar.
- Agent dengan tool, pengingat, downloader, stiker, audio, grup, dan RPG.
- Menu tombol di Android (iPhone dan Web mendapat teks).
- Dashboard admin.

## Kebutuhan

- Python 3.10+
- ffmpeg

## Instalasi

Termux:

```bash
pkg install python ffmpeg git
```

Ubuntu/Debian:

```bash
sudo apt install python3 python3-venv ffmpeg git
python3 -m venv .venv && source .venv/bin/activate
```

Lalu:

```bash
git clone https://github.com/onepunya/levatain-py.git
cd levatain-py
pip install -r requirements.txt
cp .env.example .env
python index.py
```

Saat pertama jalan, bot menampilkan pairing code. Di HP buka WhatsApp, pilih **Perangkat tertaut**, lalu **Tautkan dengan nomor telepon**.

## Konfigurasi (.env)

| Variabel | Isi |
|---|---|
| `PAIRING_NUMBER` | Nomor bot, format `628xxx` (wajib) |
| `OWNER_NUMBER` | Nomor owner |
| `GEMINI_COOKIE` | Header `cookie` dari gemini.google.com |
| `GEMINI_API_KEY` | Cadangan, opsional |
| `AISONG_ACCESS_TOKEN`, `AISONG_REFRESH_TOKEN` | Sesi akun AisongMaker milikmu, untuk fitur lagu |
| `DASHBOARD_PASSWORD` | Kata sandi dashboard |

Variabel lain ada di `.env.example`. Jangan pernah membagikan atau meng-commit `.env`.

## Masalah umum

- **AI tidak menjawab:** cek `GEMINI_COOKIE`, ambil ulang kalau kedaluwarsa.
- **Audio atau video gagal:** pastikan `ffmpeg -version` jalan.
- **Sesi logout terus:** hapus folder `session/`, lalu pairing ulang.

## Lisensi

[MIT](LICENSE). Bebas dipakai dan dimodifikasi, asalkan teks lisensi dan kredit Levatain & onepunya tetap disertakan.
