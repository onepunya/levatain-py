import os
import uuid
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def _load_dotenv(path: Path) -> None:
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        value = value.strip()
        if value[:1] in ('"', "'") and value.rfind(value[0]) > 0:
            value = value[1:value.rfind(value[0])]
        else:
            value = value.split("#", 1)[0].strip()
        os.environ.setdefault(key.strip(), value)


def _text(name: str, fallback: str = "") -> str:
    return (os.environ.get(name) or "").strip() or fallback


def _num(name: str, fallback: float) -> float:
    try:
        value = float(_text(name, str(fallback)))
        return value if value >= 0 else fallback
    except ValueError:
        return fallback


def _flag(name: str, fallback: bool = True) -> bool:
    return _text(name, "true" if fallback else "false").lower() != "false"


def _int(name: str, fallback: int) -> int:
    return int(_num(name, fallback))


def _extras(name: str, extra: str) -> str:
    return os.environ.get(name + extra) or (os.environ.get(f"{name}_1", "") if extra == "" else "")


def _deepseek_accounts() -> tuple[dict, ...]:
    accounts: list[dict] = []
    seen: set[str] = set()
    for suffix in ("", "_1", "_2", "_3", "_4", "_5"):
        token = (
            os.environ.get("DEEPSEEK_TOKEN" + suffix)
            or (os.environ.get("DEEPSEEK_TOKEN_1", "") if suffix == "" else "")
            or (os.environ.get("DEEPSEEK_TOKEN", "") if suffix == "_1" else "")
        ).strip()
        if not token or token in seen:
            continue
        seen.add(token)
        accounts.append(
            {
                "name": f"deepseek-web-{len(accounts) + 1}",
                "token": token,
                "cookie": (os.environ.get("DEEPSEEK_COOKIE" + suffix) or "").strip(),
                "device_id": (os.environ.get("DEEPSEEK_DEVICE_ID" + suffix) or "").strip() or str(uuid.uuid4()),
                "shumei_id": (os.environ.get("DEEPSEEK_SHUMEI_ID" + suffix) or "").strip(),
                "hif_dliq": (os.environ.get("DEEPSEEK_HIF_DLIQ" + suffix) or "").strip(),
                "hif_leim": (os.environ.get("DEEPSEEK_HIF_LEIM" + suffix) or "").strip(),
            }
        )
    return tuple(accounts)


@dataclass(frozen=True)
class Settings:
    base_dir: Path
    bot_name: str
    bot_persona: str
    bot_triggers: tuple[str, ...]
    sticker_pack: str
    sticker_author: str
    repo_url: str
    community_url: str
    link: str
    thumb: str
    pairing_number: str
    pairing_mode: str
    pairing_push: bool
    pairing_code_label: str
    pairing_code_separator: str
    pairing_code_group_size: int
    pairing_code_delay_ms: int
    owner_number: str
    owner_lid: str
    owner_numbers: tuple[str, ...]
    bot_mode: str
    session_path: Path
    qr_path: Path
    db_path: Path
    database_path: Path
    media_dir: Path
    plugins_dir: Path
    logs_dir: Path
    timezone: str
    debug: bool
    log_chat_content: bool
    ai_progress: bool
    gemini_cookie: str
    gemini_api_key: str
    gemini_model: str
    gemini_push_id: str
    deepseek_accounts: tuple[dict, ...]
    deepseek_api_key: str
    deepseek_api_base: str
    deepseek_api_model: str
    deepseek_thinking: bool
    deepseek_search: bool
    deepseek_delete_session: bool
    deepseek_timeout_ms: int
    agent_max_steps: int
    agent_timeout_ms: int
    agent_max_steps_user: int
    agent_timeout_ms_user: int
    agent_user_steps_per_hour: int
    agent_max_parallel: int
    naga_api_key: str
    two_captcha_key: str
    speechma_voice: str
    voice_chat: bool
    giphy_api_key: str
    magic_hour_keys: tuple[str, ...]
    translate_email: str
    firecrawl_key: str
    firecrawl_url: str
    chromium_path: str
    browser_remote_url: str
    browser_remote_key: str
    browser_owner_only: bool
    site_max: int
    site_ttl_min: int
    dashboard_port: int
    dashboard_port_source: str
    dashboard_user: str
    dashboard_password: str
    dashboard_public: bool
    tunnel_enabled: bool
    tunnel_download: bool
    github_token: str
    github_repo: str
    github_db_path: str
    github_sync_token: str
    github_sync_repo: str
    github_sync_branch: str
    praise_target: str
    limit_reset_hours: float
    limit_cost_multiplier: float
    plans: dict = field(default_factory=dict)
    media_max_mb: int = 15

    @property
    def owner(self) -> str:
        return self.owner_number

    @property
    def intents(self) -> tuple[str, ...]:
        return self.bot_triggers


def _resolve_dashboard_port() -> tuple[int, str]:
    for source in ("DASHBOARD_PORT", "SERVER_PORT", "PORT"):
        raw = (os.environ.get(source) or "").strip()
        if not raw:
            continue
        try:
            value = int(raw)
        except ValueError:
            continue
        if 0 < value <= 65535:
            return value, source
    return 3000, "default"


def _plan(key: str, label: str, limit: int, days: int = 0, price: int = 0) -> dict:
    return {
        "max": _num(f"PLAN_{key}_LIMIT", limit),
        "days": _num(f"PLAN_{key}_DAYS", days) if days else 0,
        "price": _num(f"PLAN_{key}_PRICE", price) if price else 0,
        "label": label,
    }


def load_settings(base_dir: Path = BASE_DIR) -> Settings:
    _load_dotenv(base_dir / ".env")
    pairing_number = "".join(ch for ch in _text("PAIRING_NUMBER") if ch.isdigit())
    owner_number = "".join(ch for ch in _text("OWNER_NUMBER") if ch.isdigit())
    owner_lid_raw = "".join(ch for ch in _text("OWNER_LID") if ch.isdigit())
    owners = (owner_number,) if owner_number else ()
    port, source = _resolve_dashboard_port()
    plans = {
        "free": _plan("FREE", "Free", 100),
        "registered": _plan("REGISTERED", "Registered", 200),
        "basic": _plan("BASIC", "Basic", 300, 7, 5000),
        "pro": _plan("PRO", "Pro", 500, 16, 10000),
        "max": _plan("MAX", "Max", 1000, 30, 20000),
    }
    password = _text("DASHBOARD_PASSWORD")
    voice_chat = _text("AI_VOICE_CHAT", "true").lower() not in ("false", "0", "off", "no")
    return Settings(
        base_dir=base_dir,
        bot_name=_text("BOT_NAME", "Levatain-MD"),
        bot_persona=_text("BOT_PERSONA", "Levatain"),
        bot_triggers=tuple(w.strip() for w in _text("BOT_TRIGGERS", "lev,levatain,leva").split(",") if w.strip()),
        sticker_pack=_text("STICKER_PACK", _text("BOT_NAME", "Levatain-MD")),
        sticker_author=_text("STICKER_AUTHOR", _text("BOT_PERSONA", "Levatain")),
        repo_url=_text("BOT_REPO_URL", "https://github.com/onepunya/levatain-md.git"),
        community_url=_text("BOT_COMMUNITY_URL", "https://bit.ly/4xcwdXq"),
        link=_text("BOT_LINK", "https://levatain-wabot.edgeone.app/"),
        thumb=_text(
            "BOT_THUMB",
            "https://raw.githubusercontent.com/onepunya/animes/refs/heads/main/watermark-removed-47041.png",
        ),
        pairing_number=pairing_number,
        pairing_mode="code",
        pairing_push=False,
        pairing_code_label=_text("PAIRING_CODE_LABEL", "PAIRING CODE"),
        pairing_code_separator=os.environ.get("PAIRING_CODE_SEPARATOR", "-"),
        pairing_code_group_size=max(1, min(8, _int("PAIRING_CODE_GROUP_SIZE", 4) or 4)),
        pairing_code_delay_ms=max(500, min(15000, _int("PAIRING_CODE_DELAY_MS", 3000) or 3000)),
        owner_number=owner_number,
        owner_lid=f"{owner_lid_raw}@lid" if owner_lid_raw else "",
        owner_numbers=owners,
        bot_mode="public",
        session_path=base_dir / "session/session.db",
        qr_path=base_dir / "session/qr.png",
        db_path=base_dir / "database/levatain.db",
        database_path=base_dir / "database/db.json",
        media_dir=base_dir / "media",
        plugins_dir=base_dir / "plugins",
        logs_dir=base_dir / "logs",
        timezone=_text("BOT_TIMEZONE", "Asia/Jakarta"),
        debug=_text("DEBUG", "false") == "true",
        log_chat_content=_flag("LOG_CHAT_CONTENT", False),
        ai_progress=_flag("AI_PROGRESS", True),
        gemini_cookie=_text("GEMINI_COOKIE"),
        gemini_api_key=_text("GEMINI_API_KEY"),
        gemini_model=_text("GEMINI_MODEL", "gemini-2.5-flash"),
        gemini_push_id=_text("GEMINI_PUSH_ID", "feeds/mcudyrk2a4khkz"),
        deepseek_accounts=_deepseek_accounts(),
        deepseek_api_key=_text("DEEPSEEK_API_KEY"),
        deepseek_api_base=_text("DEEPSEEK_API_BASE", "https://api.deepseek.com"),
        deepseek_api_model=_text("DEEPSEEK_API_MODEL", "deepseek-chat"),
        deepseek_thinking=_text("DEEPSEEK_THINKING", "false") == "true",
        deepseek_search=_text("DEEPSEEK_SEARCH", "false") == "true",
        deepseek_delete_session=_text("DEEPSEEK_DELETE_SESSION", "true") != "false",
        deepseek_timeout_ms=max(15000, _int("DEEPSEEK_TIMEOUT_MS", 90000)),
        agent_max_steps=max(1, _int("AGENT_MAX_STEPS", 8) or 8),
        agent_timeout_ms=max(10000, _int("AGENT_TIMEOUT_MS", 300000) or 300000),
        agent_max_steps_user=max(1, _int("AGENT_MAX_STEPS_USER", 4) or 4),
        agent_timeout_ms_user=max(10000, _int("AGENT_TIMEOUT_MS_USER", 90000) or 90000),
        agent_user_steps_per_hour=_int("AGENT_USER_STEPS_PER_HOUR", 40),
        agent_max_parallel=min(6, max(1, _int("AGENT_MAX_PARALLEL", 4) or 4)),
        naga_api_key=_text("NAGA_API_KEY"),
        two_captcha_key=_text("TWOCAPTCHA_KEY"),
        speechma_voice=_text("SPEECHMA_VOICE", "ai-id-id-meditation-f"),
        voice_chat=voice_chat,
        giphy_api_key=_text("GIPHY_API_KEY"),
        magic_hour_keys=tuple(
            key for key in (_text("MAGICHOUR_KEY_1"), _text("MAGICHOUR_KEY_2"), _text("MAGICHOUR_KEY_3")) if key
        ),
        translate_email=_text("TRANSLATE_EMAIL"),
        firecrawl_key=_text("FIRECRAWL_API_KEY"),
        firecrawl_url=_text("FIRECRAWL_API_URL", "https://api.firecrawl.dev/v2"),
        chromium_path=_text("CHROMIUM_PATH"),
        browser_remote_url=_text("BROWSER_REMOTE_URL"),
        browser_remote_key=_text("BROWSER_REMOTE_KEY"),
        browser_owner_only=_flag("BROWSER_OWNER_ONLY", True),
        site_max=max(1, _int("SITE_MAX", 3)),
        site_ttl_min=max(1, _int("SITE_TTL_MIN", 60)),
        dashboard_port=port,
        dashboard_port_source=source,
        dashboard_user=_text("DASHBOARD_USER", "admin"),
        dashboard_password=password,
        dashboard_public=_flag("DASHBOARD_PUBLIC", False),
        tunnel_enabled=_flag("CLOUDFLARE_TUNNEL", False) and _flag("TUNNEL_ENABLED", True) and bool(password),
        tunnel_download=_flag("CLOUDFLARE_TUNNEL_DOWNLOAD", True),
        github_token=_text("GITHUB_TOKEN"),
        github_repo=_text("GITHUB_REPO"),
        github_db_path=_text("GITHUB_DB_PATH", "database/db.json"),
        github_sync_token=_text("GITHUB_SYNC_TOKEN") or _text("GITHUB_TOKEN"),
        github_sync_repo=_text("GITHUB_SYNC_REPO"),
        github_sync_branch=_text("GITHUB_SYNC_BRANCH", "main"),
        praise_target="".join(ch for ch in _text("PRAISE_TARGET") if ch.isdigit()),
        limit_reset_hours=_num("LIMIT_RESET_HOURS", 3) or 3,
        limit_cost_multiplier=max(0.1, _num("LIMIT_COST_MULTIPLIER", 10)),
        plans=plans,
        media_max_mb=15,
    )


@lru_cache(maxsize=1)
def get_config() -> Settings:
    return load_settings()


def set_config(settings: Settings) -> None:
    get_config.cache_clear()
    load_settings.cache_clear() if hasattr(load_settings, "cache_clear") else None
    globals()["_active"] = settings


_active: Settings | None = None


def config_ref() -> Settings:
    if _active is not None:
        return _active
    return get_config()
