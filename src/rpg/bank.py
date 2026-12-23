BANK_MIN = 10
BANK_MAX = 100000


def ensure_bank(char: dict) -> None:
    if not isinstance(char.get("bank"), (int, float)) or char.get("bank", 0) < 0:
        char["bank"] = 0
    if not isinstance(char.get("aether"), (int, float)) or char.get("aether", 0) < 0:
        char["aether"] = 0


def deposit(char: dict, amount) -> dict:
    ensure_bank(char)
    amount = int(float(amount or 0))
    if amount < BANK_MIN:
        return {"ok": False, "reason": "MIN", "min": BANK_MIN}
    if int(char.get("aether") or 0) < amount:
        return {"ok": False, "reason": "NO_MONEY", "have": int(char.get("aether") or 0)}
    if int(char.get("bank") or 0) + amount > BANK_MAX:
        return {"ok": False, "reason": "BANK_FULL", "max": BANK_MAX, "bank": int(char.get("bank") or 0)}
    char["aether"] = int(char.get("aether") or 0) - amount
    char["bank"] = int(char.get("bank") or 0) + amount
    return {"ok": True, "amount": amount, "wallet": char["aether"], "bank": char["bank"]}


def withdraw(char: dict, amount) -> dict:
    ensure_bank(char)
    amount = int(float(amount or 0))
    if amount < BANK_MIN:
        return {"ok": False, "reason": "MIN", "min": BANK_MIN}
    if int(char.get("bank") or 0) < amount:
        return {"ok": False, "reason": "NO_BANK", "have": int(char.get("bank") or 0)}
    char["bank"] = int(char.get("bank") or 0) - amount
    char["aether"] = int(char.get("aether") or 0) + amount
    return {"ok": True, "amount": amount, "wallet": char["aether"], "bank": char["bank"]}


def deposit_all(char: dict) -> dict:
    ensure_bank(char)
    amount = int(char.get("aether") or 0)
    if amount < BANK_MIN:
        return {"ok": False, "reason": "MIN", "min": BANK_MIN}
    return deposit(char, amount)


def withdraw_all(char: dict) -> dict:
    ensure_bank(char)
    amount = int(char.get("bank") or 0)
    if amount < BANK_MIN:
        return {"ok": False, "reason": "MIN", "min": BANK_MIN}
    return withdraw(char, amount)
