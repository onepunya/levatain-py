import base64
import httpx

from src.ai import gemini_session
from src.config import config_ref

LANG_NAMES = {
    "id": "Indonesian",
    "en": "English",
    "ja": "Japanese",
    "jp": "Japanese",
    "ko": "Korean",
    "ar": "Arabic",
    "zh": "Chinese",
    "cn": "Chinese",
    "es": "Spanish",
    "fr": "French",
    "de": "German",
    "pt": "Portuguese",
    "ru": "Russian",
    "hi": "Hindi",
    "th": "Thai",
    "vi": "Vietnamese",
    "tr": "Turkish",
    "nl": "Dutch",
    "it": "Italian",
    "ms": "Malay",
    "jv": "Javanese",
    "su": "Sundanese",
    "tl": "Filipino",
    "fil": "Filipino",
}

LANG_CODES = {
    "indonesian": "id",
    "english": "en",
    "japanese": "ja",
    "korean": "ko",
    "arabic": "ar",
    "chinese": "zh",
    "spanish": "es",
    "french": "fr",
    "german": "de",
    "portuguese": "pt",
    "russian": "ru",
    "hindi": "hi",
    "thai": "th",
    "vietnamese": "vi",
    "turkish": "tr",
    "dutch": "nl",
    "italian": "it",
    "malay": "ms",
    "javanese": "jv",
    "sundanese": "su",
    "filipino": "tl",
}


class AINotConfigured(RuntimeError):
    pass


def lang_name(code: str):
    return LANG_NAMES.get(str(code or "").lower().strip(" ."))


def lang_code(name: str):
    key = str(name or "").lower().strip()
    if key in LANG_NAMES:
        base = LANG_NAMES[key]
        return LANG_CODES.get(base.lower(), "en")
    return LANG_CODES.get(key, "en")


def personality(extra: str = "") -> str:
    settings = config_ref()
    base = (
        f"Kamu adalah {settings.bot_name} (persona: {settings.bot_persona}), asisten WhatsApp yang ramah, santai, dan membantu. "
        "Jawab dengan bahasa yang sama dengan pengguna. Jawab langsung dalam teks biasa, singkat, tanpa format JSON. "
        "Jangan mengarang fakta penting; jika tidak tahu, bilang tidak tahu."
    )
    if extra:
        base = base + "\n" + extra
    return base


async def _gemini_chat(messages: list[dict], system: str, images: list | None = None) -> str:
    settings = config_ref()
    if not settings.gemini_api_key:
        raise RuntimeError("GEMINI_API_KEY kosong")
    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/{settings.gemini_model}:generateContent"
        f"?key={settings.gemini_api_key}"
    )
    contents = [
        {"role": "model" if item["role"] == "assistant" else "user", "parts": [{"text": item["content"]}]}
        for item in messages
    ]
    for image in images or []:
        target = next(c for c in reversed(contents) if c["role"] == "user")
        target["parts"].append(
            {"inlineData": {"mimeType": image["mime"], "data": base64.b64encode(image["data"]).decode()}}
        )
    body = {
        "system_instruction": {"parts": [{"text": system}]},
        "contents": contents,
        "generationConfig": {"temperature": 0.8, "maxOutputTokens": 2048},
    }
    async with httpx.AsyncClient(timeout=90) as client:
        response = await client.post(url, json=body)
    if response.status_code >= 400:
        raise RuntimeError(f"Gemini HTTP {response.status_code}: {response.text[:200]}")
    data = response.json()
    parts = (((data.get("candidates") or [{}])[0].get("content") or {}).get("parts")) or []
    text = "".join(str(p.get("text") or "") for p in parts).strip()
    if not text:
        raise RuntimeError("Gemini mengembalikan jawaban kosong")
    return text


async def _cookie_chat(messages: list[dict], system: str, images: list | None = None) -> str:
    prompt = f"[SYSTEM INSTRUCTIONS]:\n{system}\n\n" if system else ""
    prompt += "".join(f"[{str(m.get('role') or 'user').upper()}]: {m.get('content') or ''}\n" for m in messages)
    cookie = config_ref().gemini_cookie
    files = []
    if images:
        from src.api.gemini_upload import upload_gemini_image

        for image in images:
            path = await upload_gemini_image(image["data"], image["name"], cookie)
            files.append([[path], image["name"]])
    return await gemini_session.generate(cookie, prompt + "\n[ASSISTANT]:", files)


def ai_available() -> bool:
    settings = config_ref()
    return bool(settings.gemini_cookie or settings.gemini_api_key)


async def chat(messages: list[dict], system: str | None = None, images: list | None = None) -> str:
    settings = config_ref()
    system = system or personality()
    errors: list[str] = []
    chain = []
    if settings.gemini_cookie:
        chain.append(("gemini-cookie", _cookie_chat))
    if settings.gemini_api_key:
        chain.append(("gemini-api", _gemini_chat))
    for name, call in chain:
        try:
            return await call(messages, system, images)
        except Exception as exc:
            errors.append(f"{name}: {exc}")
    if errors:
        raise RuntimeError(" | ".join(errors))
    raise AINotConfigured("AI belum dikonfigurasi. Isi GEMINI_COOKIE di .env.")


async def _mymemory_translate(text: str, target_code: str) -> str:
    settings = config_ref()
    from urllib.parse import quote

    email = f"&de={settings.translate_email}" if settings.translate_email else ""
    # Auto-detect source as id|en pair toward target
    pair = f"auto|{target_code}"
    url = f"https://api.mymemory.translated.net/get?q={quote(text[:450])}&langpair={pair}{email}"
    async with httpx.AsyncClient(timeout=30) as client:
        response = await client.get(url)
    data = response.json()
    out = (data.get("responseData") or {}).get("translatedText")
    if not out:
        raise RuntimeError("Translate gagal")
    return out


async def translate(text: str, target: str) -> str:
    code = lang_code(target) if len(target) > 3 else (target or "en").lower()
    if code in ("jp",):
        code = "ja"
    if code in ("cn",):
        code = "zh"
    return await _mymemory_translate(text, code)
