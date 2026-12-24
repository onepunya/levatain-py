import re
from datetime import datetime, timezone

from src.core.plugin import plugin
from src.limits.limit import apply_plan, build_limit_card, get_limit_info, plans
from src.storage.db import ensure_user
from src.wa.jid import jid_to_string


def _digits(value: str = "") -> str:
    return re.sub(r"\D", "", str(value or ""))


def _find_user_keys(db: dict, target_id: str) -> list[str]:
    target_num = _digits(target_id)
    keys: list[str] = []
    if target_id in db.get("users", {}):
        keys.append(target_id)
    for key, user in (db.get("users") or {}).items():
        if key in keys:
            continue
        if _digits(key) == target_num and len(target_num) >= 8:
            keys.append(key)
            continue
        if user and _digits(user.get("jid", "")) == target_num and target_num:
            keys.append(key)
            continue
        if user and _digits(user.get("lid", "")) == target_num and target_num:
            keys.append(key)
    return keys


def _format_ts(ms: float) -> str:
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).strftime(
        "%m/%d/%Y, %I:%M:%S %p"
    )


async def run(sock, ctx):
    parts = ctx.raw_args.split()
    all_plans = plans()
    plan_key = next((part.lower() for part in parts if part.lower() in all_plans), "")
    if not plan_key:
        await ctx.reply(
            f"❌ Invalid plan.\nOptions: {', '.join(all_plans.keys())}\nExample: *.setplan @user basic*"
        )
        return
    target_id = None
    if ctx.mentioned_jid:
        target_id = jid_to_string(ctx.mentioned_jid[0])
    elif ctx.quoted and ctx.quoted.get("sender"):
        target_id = jid_to_string(ctx.quoted["sender"])
    else:
        num_part = next(
            (
                part
                for part in parts
                if part.lower() not in all_plans and re.search(r"\d{8,}", part)
            ),
            None,
        )
        if num_part:
            digits = _digits(num_part)
            if digits:
                target_id = digits if "@" in num_part else f"{digits}@s.whatsapp.net"
    if not target_id:
        await ctx.reply(
            "❌ Tag a user / reply / provide a number.\nExample: *.setplan @user pro*"
        )
        return
    keys = _find_user_keys(ctx.db, target_id)
    if not keys:
        ensure_user(ctx.db, target_id)
        keys = [target_id]
    for key in keys:
        apply_plan(ctx.db["users"][key], plan_key)
    await ctx.save_db()
    primary = ctx.db["users"][keys[0]]
    info = get_limit_info(primary)
    tag = target_id.split("@")[0]
    expires = _format_ts(info["planExpiry"]) if info["planLeft"] > 0 else "permanent"
    lines = [
        f"✅ Plan *{all_plans[plan_key]['label']}* activated for @{tag}",
        f"Keys updated: {len(keys)}",
        f"Max limit: *{info['max']}*",
        f"Expires: {expires}",
        "",
        build_limit_card(info, primary.get("username") or primary.get("name") or tag),
    ]
    await ctx.reply("\n".join(lines), {"mentions": [target_id]})


PLUGIN = (
    plugin("setplan")
    .in_("owner")
    .desc("Set user plan (basic/pro/max/registered/free)")
    .owner_only()
    .prefix_only()
    .signal(
        "Owner sets user limit plan", [".setplan @user basic", ".setplan 628xxx pro"]
    )
    .run(run)
)
