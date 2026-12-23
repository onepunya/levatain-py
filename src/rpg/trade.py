import re

from src.wa.jid import jid_to_string


def resolve_target_id(ctx):
    if ctx.quoted and ctx.quoted.get("sender"):
        return jid_to_string(ctx.quoted["sender"])
    if ctx.mentioned_jid:
        return jid_to_string(ctx.mentioned_jid[0])
    parts = (ctx.body or "").strip().split()[1:]
    for part in parts:
        if part.startswith("@"):
            continue
        digits = re.sub(r"\D", "", part)
        if 8 <= len(digits) <= 15:
            return f"{digits}@s.whatsapp.net"
    return None


def find_user_in_db(db: dict, target_id: str):
    users = (db or {}).get("users") or {}
    if not target_id or not users:
        return None
    if target_id in users:
        return {"id": target_id, "user": users[target_id]}
    num = re.sub(r"\D", "", target_id)
    for user_id, user in users.items():
        if not user:
            continue
        if re.sub(r"\D", "", user_id) == num:
            return {"id": user_id, "user": user}
        if user.get("jid") and re.sub(r"\D", "", str(user["jid"])) == num:
            return {"id": user_id, "user": user}
        if user.get("lid") and re.sub(r"\D", "", str(user["lid"])) == num:
            return {"id": user_id, "user": user}
    return None
