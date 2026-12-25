import asyncio
import logging

from src.config import config_ref, set_config, load_settings
from src.runtime.connection import Bot
from src.util import splash


async def main() -> None:
    settings = load_settings()
    set_config(settings)
    splash.show()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    if not 8 <= len(settings.pairing_number) <= 15:
        raise SystemExit("[config] PAIRING_NUMBER is required (8–15 digits) for pairing code.")
    if not settings.gemini_cookie and not settings.gemini_api_key:
        print("[config] Warning: GEMINI_COOKIE and GEMINI_API_KEY are both empty, the AI chat feature will not work.")
    bot = Bot(settings)
    await bot.run()


if __name__ == "__main__":
    asyncio.run(main())
