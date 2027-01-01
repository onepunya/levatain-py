<p align="center">
  <img src="https://raw.githubusercontent.com/onepunya/onepunya/refs/heads/main/IMG-20261218-WA6542.jpg" width="260" alt="Levatain">
</p>

<h1 align="center">LEVATAIN-PY</h1>

<p align="center">
  A Python WhatsApp bot built on Stareys, with plugins, an AI agent, downloaders, stickers, and a limit system.
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white" alt="Python">
  <img src="https://img.shields.io/badge/Stareys-%E2%89%A50.1.2-25D366?logo=whatsapp&logoColor=white" alt="Stareys">
  <img src="https://img.shields.io/badge/Plugin-110-success" alt="Plugin">
  <img src="https://img.shields.io/badge/Command-280%2B-informational" alt="Command">
</p>

---

## Table of Contents

- [Features](#features)
- [Requirements](#requirements)
- [Installation](#installation)
- [Configuration](#configuration)
- [Running](#running)
- [Voice Call AI](#voice-call-ai-experimental)
- [Folder Structure](#folder-structure)
- [Adding a Plugin](#adding-a-plugin)
- [Notes](#notes)

---

## Features

- **AI**: chat with Gemini, multi-step agent, image editing, imagine, song maker, translation, memory.
- **Downloader**: YouTube, TikTok, Instagram, Facebook, Twitter/X, Threads, Pinterest, SnackVideo, wallpapers, and more.
- **Tools**: stickers (including sticker audio), EmojiMix, view-once reader, to image, watermark, vocal remover, BMKG earthquake info, TikTok profiles.
- **Group**: member management, tag all, warn, blacklist, badword, AFK, leave messages, captcha, and more.
- **RPG**: 64 game commands in English and Indonesian.
- **Limits and plans**: daily limits, registration, and Basic/Pro/Max plans.
- **Owner**: bot control commands, including maintenance mode for the whole bot, a command, or a category (`.mt`).
- **Voice call AI**: two-way phone conversation with Gemini Live (experimental).
- **Dashboard**: web panel on port 2000, optionally through Cloudflare Tunnel.
- **Reactions and typing**: every command gets a reaction, and the AI agent shows a typing status.

## Requirements

- Python 3.11 or newer
- [Stareys](https://github.com/onepunya/stareys) 0.1.2 or newer (installed by `uv sync`)
- `ffmpeg` (stickers, audio, media conversion)
- Captcha OCR: Linux servers get Tesseract with the `tesserocr` package; on Termux run `pkg install tesseract`
- A WhatsApp number for pairing

## Installation

```bash
git clone https://github.com/onepunya/levatain-py.git
cd levatain-py

pip install uv
uv sync

uv run index.py                # normal
uv run dev.py                  # dev: auto-restart on file changes
# hosting panel: use start.py as the startup file
```

## Configuration

Copy the example file, then fill it in:

```bash
cp .env.example .env
```

| Variable | Description |
| --- | --- |
| `PAIRING_NUMBER` | Bot WhatsApp number, 8–15 digits. Required. |
| `OWNER_NUMBER` | Owner number, 8–15 digits. Required. |
| `OWNER_LID` | Owner LID, optional. |
| `BOT_NAME` | Bot name shown in the menu. |
| `BOT_TRIGGERS` | Names that call the bot, comma separated. |
| `GEMINI_COOKIE` | Gemini cookie for AI features. |
| `GEMINI_API_KEY` | Alternative to the Gemini cookie. |
| `GEMINI_MODEL` | Gemini model, default `gemini-2.5-flash`. |
| `LANGSEARCH_API_KEY` | API key for web search (LangSearch). Optional; without it, scraped search engines are used. |
| `DASHBOARD_PORT` | Dashboard port, default `2000`. |
| `DASHBOARD_PASSWORD` | Dashboard password. Required to open the panel. |
| `LIMIT_RESET_HOURS` | Limit reset interval, default `3` hours. |

The full list is in [`.env.example`](.env.example).

## Running

```bash
python index.py
```

A pairing code appears in the terminal. Enter it in WhatsApp:

**Linked devices → Link a device → Link with phone number**

The session is stored in `session/`, so you do not need to pair again.

Check that all plugins load:

```bash
python scripts/check_plugins.py
```

## Folder Structure

```
.
├── index.py              # Bot entry point
├── assets/               # Images and assets
├── plugins/              # Plugins by category
│   ├── ai/
│   ├── audiochanger/
│   ├── download/
│   ├── fun/
│   ├── general/
│   ├── group/
│   ├── limit/
│   ├── main/
│   ├── owner/
│   ├── rpg/
│   └── tools/
├── scripts/              # Helper scripts
├── src/
│   ├── ai/               # Gemini and agent
│   ├── api/              # External service clients
│   ├── calls/            # Voice call AI and the Go call device
│   ├── core/             # Context, handler, loader, plugin
│   ├── dashboard/        # Web panel and tunnel
│   ├── groups/           # Group features
│   ├── limits/           # Daily limits
│   ├── media/            # Media size limit
│   ├── menu/             # Menu and command catalog
│   ├── rpg/              # RPG game logic
│   ├── runtime/          # Connection, listeners, scheduler
│   ├── storage/          # Database
│   ├── wa/               # WhatsApp helpers (sock, messages, cache)
│   └── util/             # General utilities
└── tests/                # Internal tests
```

## Adding a Plugin

Create a file in a category folder, for example `plugins/main/hello.py`:

```python
from src.core.plugin import plugin


async def run(sock, ctx):
    await ctx.reply("Hello from a new plugin!")


PLUGIN = (
    plugin("hello")           # command name, aliases allowed
    .in_("main")              # category
    .desc("Reply to a greeting")
    .prefix_only()            # requires the prefix
    .cooldown(3)              # seconds
    .signal("User greets the bot", ["hello", "hi"])
    .run(run)
)
```

Then send `.hello` in chat. Plugins load automatically when the bot starts.

Inside `run`, `ctx` gives you:

- `ctx.reply(...)`, `ctx.react(...)`, `ctx.typing()`
- `await ctx.download("image", "video", "audio")` for media in the message or quoted message
- `ctx.quoted`, `ctx.raw_args`, `ctx.is_owner`, `ctx.is_admin`, `ctx.db`

## Notes

- Maximum media size is 15 MB.
- AI features need `GEMINI_COOKIE` or `GEMINI_API_KEY`. Without one, the AI does not work.
- The dashboard and tunnel only run when `DASHBOARD_PASSWORD` is set.
- Limit and user data are stored in `database/`.
- Logs are written to `logs/`.

## Voice Call AI (experimental)

Talk to the bot on a WhatsApp voice call. With a Gemini API key the audio streams both ways: Gemini decides when to answer, and you can interrupt it.

**Needs:** `ffmpeg`, `CALL_GEMINI_API_KEY` (or `GEMINI_API_KEY`), and Linux x86_64 or arm64. The call device (Go) is built automatically on first use and again when `main.go` or `build.sh` changes. This takes a few minutes and needs internet.

1. Pair the call device: `.call pair 628xx` (bot number), then enter the code under **Linked devices**.
2. Call the owner: `.call`
3. Auto answer: `.call answer on|owner|off`
4. Stop: `.call off`, or all commands: `.call help`

To hang up by voice, say for example "udah dulu", "matiin", "tutup teleponnya", or "bye".

| Variable | Description |
| --- | --- |
| `CALL_LIVE_MODEL` | Live model, default `gemini-live-1`. `.env.example` uses `gemini-4-live`. |
| `CALL_LIVE_VOICE` | Gemini voice, default `Kore`. |
| `CALL_LIVE_SILENCE_MS` | Silence before Gemini answers. Empty = server default. |
| `CALL_INFO` | Extra instructions, such as the language or answer length. |
| `CALL_GREETING` | Opening sentence. |
| `CALL_TTS` | Fallback voice: `edge` (default), `speechma`, or `naga`. |
| `CALL_VAD_RMS` | Fallback speech threshold, default `0.015`. |
| `CALLBRIDGE_BIN` | Path to a prebuilt call device. |

If the Live session fails, the call falls back to turn-by-turn answers with TTS.

Notes:

- The call device is a separate linked device with its own session in `session/callbridge.db`. It cannot call its own number.
- Earphones help: echo can interrupt the AI.
- Free tier limits depend on the model, and Google may use free tier audio to improve its products. Tell callers if others use your bot.
- Logs: `logs/callbridge.log` and `logs/callbridge-build.log`.
