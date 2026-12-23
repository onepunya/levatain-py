from src.rpg.schema import CURRENCY


def format_aether(amount) -> str:
    try:
        value = int(float(amount or 0))
    except (TypeError, ValueError):
        value = 0
    return f"{value:,}".replace(",", ".") + CURRENCY["symbol"]


def parse_aether(text) -> int:
    if isinstance(text, (int, float)):
        return int(text)
    digits = "".join(ch for ch in str(text or "") if ch.isdigit())
    return int(digits) if digits else 0
