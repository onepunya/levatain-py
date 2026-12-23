import re

from src.wa.jid import digits, jid_number, jid_tag, parse_jid, participant_ids
from src.wa.sock import unwrap_message


def _strip_device(value, suffix: str) -> str:
    if not value:
        return ""
    text = value if isinstance(value, str) else str(value)
    return text.split("@")[0].split(":")[0] + suffix


def resolve_identity(sock, event) -> dict:
    source = event.Info.MessageSource
    sender = source.Sender
    raw_participant = getattr(source, "Participant", None) or getattr(source, "ParticipantAlt", None)
    candidates = [str(source.Sender or ""), str(source.SenderAlt or "")]
    if raw_participant:
        candidates.insert(0, str(raw_participant))
    lid = ""
    jid = ""
    for candidate in candidates:
        if candidate.endswith("@lid") and not lid:
            lid = _strip_device(candidate, "@lid")
        if candidate.endswith("@s.whatsapp.net") and not jid:
            jid = _strip_device(candidate, "@s.whatsapp.net")
    if not jid and sender.User:
        jid = sender.User + "@s.whatsapp.net"
    if not lid and source.SenderAlt and str(source.SenderAlt).endswith("@lid"):
        lid = _strip_device(str(source.SenderAlt), "@lid")
    primary = lid or jid
    bot_number = sock.bot_number()
    return {
        "lid": lid,
        "jid": jid,
        "primary_id": primary,
        "alt_id": jid if lid else lid,
        "sender_ids": [value for value in (lid, jid, sender.User) if value],
        "bot_number": f"{bot_number}@s.whatsapp.net" if bot_number else "",
        "bot_nums": sock.bot_numbers(),
    }


def mentions_bot(mentioned, bot_nums) -> bool:
    wanted = {digits(number) for number in bot_nums if digits(number)}
    return any(digits(jid_number(value)) in wanted for value in (mentioned or []))


def build_quoted(event, bot_nums) -> dict | None:
    from src.wa.sock import context_info

    ctx = context_info(event)
    if ctx is None or not ctx.quotedMessage.ListFields():
        return None
    quoted = ctx.quotedMessage
    sender = str(ctx.participant or "") or str(event.Info.MessageSource.Chat or "")
    bot_set = {digits(number) for number in bot_nums if digits(number)}
    text = ""
    if quoted.conversation:
        text = quoted.conversation
    elif quoted.extendedTextMessage.ListFields():
        text = quoted.extendedTextMessage.text
    elif quoted.imageMessage.ListFields():
        text = quoted.imageMessage.caption
    elif quoted.videoMessage.ListFields():
        text = quoted.videoMessage.caption
    return {
        "type": quoted.ListFields()[0][0].name if quoted.ListFields() else "",
        "sender": sender,
        "text": text,
        "fromMe": digits(jid_number(sender)) in bot_set,
        "stanzaId": ctx.stanzaID,
        "raw": {"message": quoted, "contextInfo": ctx},
    }


def merge_alternate_user(db: dict, primary_id: str, alt_id: str) -> None:
    if not alt_id:
        return
    alt = db.get("users", {}).get(alt_id)
    if not alt:
        return
    main = db.setdefault("users", {}).setdefault(primary_id, {})
    if main:
        main["hit"] = (main.get("hit", 0) or 0) + (alt.get("hit", 0) or 0)
        main["banned"] = bool(main.get("banned") or alt.get("banned"))
        main["bannedReason"] = main.get("bannedReason") or alt.get("bannedReason") or ""
        main["warns"] = max(main.get("warns", 0) or 0, alt.get("warns", 0) or 0)
    else:
        db["users"][primary_id] = alt
    db["users"].pop(alt_id, None)


def _matches(participant, ids) -> bool:
    wanted = {digits(jid_number(value)) for value in ids if digits(jid_number(value))}
    return bool(participant_ids(participant) & wanted)


def resolve_permissions(
    settings,
    sender_ids,
    bot_number,
    admin_entries,
    is_group: bool,
) -> dict:
    sender_nums = {digits(jid_number(value)) for value in sender_ids if digits(jid_number(value))}

    def known(value) -> bool:
        number = digits(jid_number(value))
        return bool(number) and number in sender_nums

    is_owner = known(settings.owner_number) or known(bot_number)
    if settings.owner_lid and known(settings.owner_lid):
        is_owner = True
    return {
        "is_owner": is_owner,
        "is_admin": is_group and any(_matches(p, sender_ids) for p in admin_entries),
        "is_bot_admin": is_group and any(_matches(p, [bot_number]) for p in admin_entries),
    }


def resolve_target(ctx, allow_number: bool = False) -> dict | None:
    quoted = ctx.quoted
    value = None
    if quoted:
        value = quoted.get("sender")
        if quoted.get("fromMe"):
            value = ctx.mentioned_jid[0] if ctx.mentioned_jid else None
    if not value and ctx.mentioned_jid:
        value = ctx.mentioned_jid[0]
    target = parse_jid(value) if value else None
    if target is None and allow_number:
        for part in ctx.raw_args.split():
            if part.startswith("@"):
                continue
            digits_only = re.sub(r"\D", "", part)
            if 8 <= len(digits_only) <= 15:
                target = parse_jid(digits_only)
                break
    if target is None or not target.User:
        return None
    return {"id": target, "tag": jid_tag(target), "participant": None}
