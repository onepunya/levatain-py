from src.ai.client import (
    AINotConfigured, ai_available, chat, lang_code, lang_name, personality, translate,
)

llm_api = {"chat": chat, "translate": translate, "aiAvailable": ai_available}
