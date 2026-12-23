import re
import time
from urllib.parse import urlparse

from src.groups.warn import add_warn
from src.util.utils import format_duration_words, get_args
from src.wa.jid import jid_number, jid_to_string
from src.wa.sock import context_info, mentioned_jids

INVITE_LINK = re.compile(r"chat\.whatsapp\.com/(?:invite/)?[0-9A-Za-z]{20,24}", re.I)
URL_PATTERN = re.compile(
    r"(?:https?://|www\.)[^\s<>\"']+|(?:^|\s)(?:t\.me|wa\.me|chat\.whatsapp\.com)/[^\s<>\"']+",
    re.I,
)
AFK_COMMAND = re.compile(r"^\S?afk(\s|$)", re.I)
SPAM_WINDOW_MS = 5000
SPAM_MAX_MESSAGES = 5
TAGALL_MIN_MENTIONS = 5
MAX_SPAM_BUCKETS = 2000
DEFAULT_BADWORDS = (
    "anjing", "anjir", "ajg", "asu", "babi", "bajingan", "bangke", "bangsat", "bego", "brengsek",
    "goblok", "jembut", "kampret", "keparat", "kontol", "memek", "ngewe", "ngentot", "pepek", "puki",
    "tai", "tolol", "asshole", "bastard", "bitch", "cunt", "faggot", "fuck", "fucking", "nigga",
    "niggas", "retard", "shit", "slut", "whore",
)
AUTODL_RULES = (
    ("instagram", re.compile(r"https?://(?:www\.)?(?:instagram\.com|instagr\.am)/[^\s]+", re.I)),
    ("tiktok", re.compile(r"https?://(?:[\w-]+\.)?tiktok\.com/[^\s]+", re.I)),
    ("threads", re.compile(r"https?://(?:www\.)?(?:threads\.net|threads\.com)/[^\s]+", re.I)),
    ("twitter", re.compile(r"https?://(?:www\.|mobile\.)?(?:twitter\.com|x\.com)/[^\s]+", re.I)),
    ("facebook", re.compile(r"https?://(?:www\.|m\.|web\.)?(?:facebook\.com|fb\.watch|fb\.com)/[^\s]+", re.I)),
    ("ytmp4", re.compile(r"https?://(?:www\.|m\.)?(?:youtube\.com/(?:watch\?v=|shorts/)[^\s]+|youtu\.be/[^\s]+)", re.I)),
    ("snackvideo", re.compile(r"https?://(?:www\.)?(?:snackvideo\.com|sck\.io)/[^\s]+", re.I)),
    ("pinterest", re.compile(r"https?://(?:www\.)?pinterest\.[a-z.]+/[^\s]+|https?://pin\.it/[^\s]+", re.I)),
)
spam_buckets: dict[str, list[float]] = {}
_handled_revokes: dict[str, float] = {}


def ignore_revoke(chat, message_id: str) -> None:
    if message_id:
        _handled_revokes[f"{chat}:{message_id}"] = time.time() * 1000


def claim_revoke(chat, message_id: str) -> bool:
    key = f"{chat}:{message_id}"
    now = time.time() * 1000
    stamp = _handled_revokes.get(key)
    if stamp is not None and now - stamp < 3 * 60 * 1000:
        return False
    _handled_revokes[key] = now
    if len(_handled_revokes) > 5000:
        for item, when in list(_handled_revokes.items()):
            if now - when > 3 * 60 * 1000:
                _handled_revokes.pop(item, None)
        while len(_handled_revokes) > 5000:
            _handled_revokes.pop(next(iter(_handled_revokes)))
    return True


def tag(jid) -> str:
    return f"@{jid_number(jid)}"


def extract_urls(body: str = "") -> list[str]:
    urls = URL_PATTERN.findall(body or "")
    return [url.strip().rstrip("),.;!?") for url in urls if url.strip()]


def is_whitelisted(url: str, whitelist: list | None = None) -> bool:
    try:
        parsed = urlparse(url if re.match(r"^https?://", url, re.I) else f"https://{url}")
        host = (parsed.hostname or "").lower()
        for entry in whitelist or []:
            domain = re.sub(r"^https?://", "", str(entry).lower())
            domain = re.sub(r"^www\.", "", domain)
            domain = domain.split("/")[0]
            if domain and (host == domain or host.endswith("." + domain)):
                return True
    except Exception:
        return False
    return False


async def delete_if_admin(sock, from_jid, event, is_bot_admin: bool) -> bool:
    if not is_bot_admin:
        return False
    try:
        ignore_revoke(jid_to_string(from_jid), event.Info.ID)
        await sock.send_message(
            from_jid,
            {"delete": (from_jid, event.Info.MessageSource.Sender, event.Info.ID)},
        )
        return True
    except Exception:
        return False


def normalize_words(text: str = "") -> list[str]:
    return [word for word in re.sub(r"[^a-z0-9\s]", " ", str(text).lower()).split() if word]


def detect_auto_download(body: str = "") -> dict | None:
    for command, pattern in AUTODL_RULES:
        match = pattern.search(body or "")
        if match:
            return {"command": command, "url": match.group(0).rstrip("),.;!?")}
    return None


def is_blacklisted(jid, group: dict) -> bool:
    number = re.sub(r"\D", "", jid_number(jid))
    if not number:
        return False
    return any(re.sub(r"\D", "", str(entry)) == number for entry in (group.get("blacklist") or []))


def find_bad_word(body: str, extra: list | None = None) -> str | None:
    tokens = set(normalize_words(body))
    if not tokens:
        return None
    joined = " ".join(sorted(tokens))
    for word in (*DEFAULT_BADWORDS, *(extra or [])):
        parts = normalize_words(word)
        if not parts:
            continue
        if len(parts) == 1:
            if parts[0] in tokens:
                return parts[0]
        elif " ".join(parts) in joined:
            return " ".join(parts)
    return None


async def enforce_antilink(sock, ctx, group: dict, is_bot_admin: bool) -> bool:
    urls = extract_urls(ctx.body)
    if not urls:
        return False
    blocked = [url for url in urls if not is_whitelisted(url, group.get("antilinkWhitelist") or [])]
    if not blocked:
        return False
    invite = any(INVITE_LINK.search(url) for url in blocked)
    mode = group.get("antilinkMode") or "kick"
    reason = "Group invite link" if invite else "Link"
    await delete_if_admin(sock, ctx.chat, ctx.raw, is_bot_admin)
    if mode == "delete":
        await sock.send_message(
            ctx.chat,
            {"text": f"🚫 Link from {tag(ctx.primary_id)} removed.", "mentions": [ctx.primary_id]},
        )
        return True
    if mode == "warn" or not is_bot_admin:
        await add_warn(sock, ctx.chat, group, ctx.primary_id, reason=reason, is_bot_admin=is_bot_admin)
        return True
    await sock.send_message(
        ctx.chat,
        {
            "text": f"🚫 {'Group link' if invite else 'Link'} detected. {tag(ctx.primary_id)} removed.",
            "mentions": [ctx.primary_id],
        },
    )
    try:
        await sock.kick(ctx.chat, ctx.primary_id)
    except Exception:
        pass
    return True


async def enforce_spam(sock, ctx, group: dict, is_bot_admin: bool) -> bool:
    key = f"{ctx.chat}:{ctx.primary_id}"
    now = time.time() * 1000
    times = [stamp for stamp in spam_buckets.get(key, []) if now - stamp < SPAM_WINDOW_MS]
    times.append(now)
    spam_buckets.pop(key, None)
    spam_buckets[key] = times
    if len(spam_buckets) > MAX_SPAM_BUCKETS:
        for bucket, stamps in list(spam_buckets.items()):
            if not any(now - stamp < SPAM_WINDOW_MS for stamp in stamps):
                spam_buckets.pop(bucket, None)
            if len(spam_buckets) <= MAX_SPAM_BUCKETS:
                break
    if len(times) < SPAM_MAX_MESSAGES:
        return False
    spam_buckets.pop(key, None)
    await delete_if_admin(sock, ctx.chat, ctx.raw, is_bot_admin)
    await add_warn(sock, ctx.chat, group, ctx.primary_id, reason="Spam / flood", is_bot_admin=is_bot_admin)
    return True


async def enforce_tagall(sock, ctx, group: dict, is_bot_admin: bool) -> bool:
    mentioned = mentioned_jids(ctx.raw)
    unique = {jid_number(jid) for jid in mentioned if jid_number(jid)}
    mass_tag = len(unique) >= TAGALL_MIN_MENTIONS
    status_mention = bool(getattr(ctx.raw.Message, "groupStatusMentionMessage", None))
    if hasattr(ctx.raw.Message, "groupStatusMentionMessage"):
        status_mention = status_mention and ctx.raw.Message.groupStatusMentionMessage.ListFields() != []
    if not mass_tag and not status_mention:
        return False
    await delete_if_admin(sock, ctx.chat, ctx.raw, is_bot_admin)
    await add_warn(
        sock,
        ctx.chat,
        group,
        ctx.primary_id,
        reason="Status mention" if status_mention else "Mass tagging",
        is_bot_admin=is_bot_admin,
    )
    return True


async def enforce_toxic(sock, ctx, group: dict, is_bot_admin: bool) -> bool:
    word = find_bad_word(ctx.body, group.get("badwords") or [])
    if not word:
        return False
    await delete_if_admin(sock, ctx.chat, ctx.raw, is_bot_admin)
    await add_warn(
        sock,
        ctx.chat,
        group,
        ctx.primary_id,
        reason=f"Toxic language: {word}",
        is_bot_admin=is_bot_admin,
    )
    return True


async def enforce_forward(sock, ctx, is_bot_admin: bool) -> bool:
    info = context_info(ctx.raw)
    if not is_bot_admin or info is None:
        return False
    forwarded = bool(getattr(info, "forwardingScore", 0) or getattr(info, "isForwarded", False))
    if not forwarded:
        return False
    if not await delete_if_admin(sock, ctx.chat, ctx.raw, is_bot_admin):
        return False
    await sock.send_message(
        ctx.chat,
        {"text": f"📵 Forwarded message from {tag(ctx.primary_id)} removed.", "mentions": [ctx.primary_id]},
    )
    return True


async def enforce_media(sock, ctx, is_media: bool, is_bot_admin: bool) -> bool:
    if not is_bot_admin or not is_media:
        return False
    if not await delete_if_admin(sock, ctx.chat, ctx.raw, is_bot_admin):
        return False
    await sock.send_message(
        ctx.chat,
        {"text": f"🖼️ Media from {tag(ctx.primary_id)} removed (media is restricted to admins).", "mentions": [ctx.primary_id]},
    )
    return True


async def process_afk(sock, ctx, group: dict) -> None:
    afk = group.setdefault("afk", {})
    key = str(ctx.primary_id)
    if key in afk and not AFK_COMMAND.search(ctx.body.strip()):
        since = afk[key].get("since", 0)
        afk.pop(key, None)
        await sock.send_message(
            ctx.chat,
            {
                "text": f"👋 {tag(key)} is back! (AFK for {format_duration_words(time.time() * 1000 - since)})",
                "mentions": [key],
            },
        )
    targets: set[str] = set()
    candidates = [*mentioned_jids(ctx.raw)]
    if ctx.quoted and ctx.quoted.get("sender"):
        candidates.append(ctx.quoted["sender"])
    for jid in candidates:
        number = jid_number(jid)
        for afk_key in afk:
            if jid_number(afk_key) == number:
                targets.add(afk_key)
    for target in targets:
        entry = afk.get(target) or {}
        reason = f": {entry.get('reason')}" if entry.get("reason") else ""
        await sock.send_message(
            ctx.chat,
            {
                "text": f"💤 {tag(target)} is AFK{reason} ({format_duration_words(time.time() * 1000 - entry.get('since', 0))} ago)",
                "mentions": [target],
            },
        )
