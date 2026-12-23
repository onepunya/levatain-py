import time

from src.config import config_ref

FEATURE_COST = {
    "default": 1.0,
    "chat": 1.5,
    "imagine": 4.0,
    "editimage": 3.5,
    "upscale": 3.0,
    "removebg": 2.5,
    "sticker": 1.2,
    "toimg": 1.2,
    "tourl": 1.0,
    "youtube": 2.0,
    "ytmp3": 2.0,
    "ytmp4": 2.5,
    "ytv": 2.5,
    "ytvideo": 2.5,
    "tiktok": 1.8,
    "instagram": 1.8,
    "facebook": 1.8,
    "twitter": 1.8,
    "pinterest": 2.0,
    "threads": 1.8,
    "snackvideo": 1.8,
    "porndl": 3.0,
    "nightcore": 1.5,
    "bassboost": 1.5,
    "vaporwave": 1.5,
    "slowedreverb": 1.5,
    "reverb": 1.5,
    "echo": 1.5,
    "reverse": 1.5,
    "robot": 1.5,
    "chipmunk": 1.5,
    "deepvoice": 1.5,
    "slowmo": 1.5,
    "speedup": 1.5,
    "8d": 1.5,
    "gempa": 0.5,
    "rvo": 1.0,
    "ttprofile": 1.5,
    "impostor": 2.0,
    "pesawat": 2.0,
    "tembak": 1.5,
    "runner": 1.5,
    "tod": 1.0,
    "pilihacak": 0.8,
    "emoticon": 1.0,
    "cekhodam": 1.5,
    "khodam": 1.5,
    "mykhodam": 1.5,
    "roast": 1.5,
    "roasting": 1.5,
}

BAR_LEN = 14


def plans() -> dict:
    return config_ref().plans


def reset_ms() -> float:
    return config_ref().limit_reset_hours * 60 * 60 * 1000


def _now() -> float:
    return time.time() * 1000


def render_battery(pct: float) -> str:
    filled = max(0, min(BAR_LEN, round((pct / 100) * BAR_LEN)))
    empty = BAR_LEN - filled
    color = "🟢"
    if pct <= 15:
        color = "🔴"
    elif pct <= 40:
        color = "🟡"
    elif pct <= 70:
        color = "🟠"
    return f"{color} [{'█' * filled}{'░' * empty}]"


def format_duration(ms: float) -> str:
    if ms <= 0:
        return "now"
    hours = int(ms // 3600000)
    minutes = int((ms % 3600000) // 60000)
    seconds = int((ms % 60000) // 1000)
    if hours > 0:
        return f"{hours}h {minutes}m"
    if minutes > 0:
        return f"{minutes}m {seconds}s"
    return f"{seconds}s"


def get_plan_max(user: dict) -> float:
    now = _now()
    plan_name = user.get("plan")
    if plan_name and plan_name not in ("free", "registered"):
        if user.get("planExpiry") and user["planExpiry"] > now:
            return (plans().get(plan_name) or {}).get("max", 100)
        user["plan"] = "registered" if user.get("registered") else "free"
        user["planExpiry"] = 0
    if user.get("registered"):
        return plans()["registered"]["max"]
    return plans()["free"]["max"]


def ensure_limit_state(user: dict) -> dict:
    if not isinstance(user.get("limitUsed"), (int, float)):
        user["limitUsed"] = 0
    if not isinstance(user.get("lastLimitReset"), (int, float)):
        user["lastLimitReset"] = 0
    if not user.get("plan"):
        user["plan"] = "registered" if user.get("registered") else "free"
    if not isinstance(user.get("planExpiry"), (int, float)):
        user["planExpiry"] = 0
    if not isinstance(user.get("registered"), bool):
        user["registered"] = False
    now = _now()
    if not user.get("lastLimitReset") or now - user["lastLimitReset"] >= reset_ms():
        user["limitUsed"] = 0
        user["lastLimitReset"] = now
    return user


def get_limit_info(user: dict) -> dict:
    ensure_limit_state(user)
    maximum = get_plan_max(user)
    used = min(user.get("limitUsed", 0), maximum)
    remain = max(0, round(maximum - used, 2))
    pct_remain = round((remain / maximum) * 100, 1) if maximum > 0 else 0
    pct_used = round((used / maximum) * 100, 1) if maximum > 0 else 0
    next_reset = user.get("lastLimitReset", 0) + reset_ms()
    until_reset = max(0, next_reset - _now())
    plan_key = user.get("plan") or "free"
    plan_meta = plans().get(plan_key) or plans()["free"]
    plan_left = (user.get("planExpiry") or 0) - _now() if (user.get("planExpiry") or 0) > _now() else 0
    return {
        "max": maximum,
        "used": round(used, 2),
        "remain": remain,
        "pctRemain": pct_remain,
        "pctUsed": pct_used,
        "nextReset": next_reset,
        "untilReset": until_reset,
        "plan": plan_key,
        "planLabel": plan_meta["label"],
        "planExpiry": user.get("planExpiry") or 0,
        "planLeft": plan_left,
        "registered": bool(user.get("registered")),
    }


def get_feature_cost(command: str = "") -> float:
    key = str(command or "").lower().lstrip(".")
    base = FEATURE_COST.get(key, FEATURE_COST["default"])
    return round(base * config_ref().limit_cost_multiplier, 2)


def can_use(user: dict, cost: float) -> bool:
    ensure_limit_state(user)
    return user.get("limitUsed", 0) + cost <= get_plan_max(user) + 0.001


def consume_limit(user: dict, cost: float) -> dict:
    ensure_limit_state(user)
    user["limitUsed"] = round(user.get("limitUsed", 0) + cost, 2)
    return get_limit_info(user)


async def check_and_consume(user: dict, command: str, is_owner: bool = False) -> dict:
    cost = get_feature_cost(command)
    ensure_limit_state(user)
    if not is_owner and not can_use(user, cost):
        return {"ok": False, "info": get_limit_info(user), "cost": cost}
    info = consume_limit(user, cost)
    return {"ok": True, "info": info, "cost": cost}


def build_limit_card(info: dict, name: str = "User") -> str:
    bar = render_battery(info["pctRemain"])
    if info["planLeft"] > 0:
        plan_line = f"📦 Plan *{info['planLabel']}* · left {format_duration(info['planLeft'])}"
    else:
        plan_line = f"📦 Plan *{info['planLabel']}*"
    reg = "✅ Registered" if info["registered"] else "❌ Not registered"
    lines = [
        f"⚡ *Limit Status* — {name}",
        "",
        bar + f" *{info['pctRemain']}%*",
        f"📊 Used: *{info['used']}* / *{info['max']}*",
        f"♻️ Resets in: *{format_duration(info['untilReset'])}*",
        plan_line,
        f"🪪 {reg}",
        "",
        f"_Limit resets automatically every {config_ref().limit_reset_hours} hours_",
    ]
    return "\n".join(lines)


def apply_plan(user: dict, plan_key: str) -> bool:
    plan = plans().get(plan_key)
    if not plan:
        return False
    user["plan"] = plan_key
    if plan.get("days", 0) > 0:
        user["planExpiry"] = _now() + plan["days"] * 24 * 60 * 60 * 1000
    else:
        user["planExpiry"] = 0
    if plan_key == "registered" or plan.get("days", 0) > 0:
        user["registered"] = True
    if plan_key == "free":
        user["registered"] = False
    user["limitUsed"] = 0
    user["lastLimitReset"] = _now()
    ensure_limit_state(user)
    return True


def register_user(user: dict, username: str = "", age=0, province: str = "") -> bool:
    if user.get("registered"):
        return False
    user["registered"] = True
    user["username"] = str(username or "").strip()
    try:
        user["age"] = int(age or 0)
    except (TypeError, ValueError):
        user["age"] = 0
    user["province"] = str(province or "").strip()
    if user["username"]:
        user["name"] = user["username"]
    if not user.get("plan") or user.get("plan") == "free":
        user["plan"] = "registered"
        user["planExpiry"] = 0
    ensure_limit_state(user)
    return True
