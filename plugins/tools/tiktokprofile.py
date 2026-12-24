"""TikTok profile — baca data publik dari halaman profil tiktok.com."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone

import httpx

from src.core.plugin import plugin
from src.wa.messages import msg

HEADERS = {
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/137.0.0.0 Safari/537.36",
    "sec-ch-ua": '"Chromium";v="137", "Not/A)Brand";v="24"',
    "sec-ch-ua-mobile": "?0",
    "sec-ch-ua-platform": '"Windows"',
}

SCRIPT_RE = re.compile(
    r'<script id="__UNIVERSAL_DATA_FOR_REHYDRATION__"[^>]*>(.*?)</script>', re.S
)


def _user_detail(html: str) -> dict | None:
    match = SCRIPT_RE.search(html or "")
    if not match:
        return None
    try:
        data = json.loads(match.group(1))
    except ValueError:
        return None
    scopes = data.get("__DEFAULT_SCOPE__") or {}
    return scopes.get("webapp.user-detail")


def _num(value) -> int:
    try:
        return int(str(value).replace(",", "").strip() or 0)
    except ValueError:
        return 0


def parse(html: str) -> dict | None:
    detail = _user_detail(html)
    if not detail:
        return None
    info = detail.get("userInfo") or {}
    user = info.get("user") or {}
    stats = info.get("stats") or {}
    if not user.get("uniqueId"):
        return None
    created = user.get("createTime")
    try:
        created_text = datetime.fromtimestamp(int(created), tz=timezone.utc).strftime(
            "%d %b %Y"
        )
    except (TypeError, ValueError, OSError):
        created_text = "N/A"
    return {
        "name": user.get("nickname") or "",
        "username": user.get("uniqueId") or "",
        "bio": (user.get("signature") or "").strip(),
        "avatar": user.get("avatarLarger")
        or user.get("avatarMedium")
        or user.get("avatarThumb"),
        "followers": _num(stats.get("followerCount")),
        "following": _num(stats.get("followingCount")),
        "hearts": _num(stats.get("heartCount") or stats.get("heart")),
        "videos": _num(stats.get("videoCount")),
        "friends": _num(stats.get("friendCount")),
        "user_id": str(user.get("id") or ""),
        "created": created_text,
        "verified": bool(user.get("verified")),
    }


def _short(number: int) -> str:
    if number >= 1_000_000:
        return f"{number / 1_000_000:.1f}M".replace(".0M", "M")
    if number >= 1_000:
        return f"{number / 1_000:.1f}K".replace(".0K", "K")
    return str(number)


async def run(sock, ctx):
    username = ctx.raw_args.replace("@", "").strip()
    if not username:
        await ctx.reply(msg("need.username"))
        return
    await ctx.typing()
    try:
        async with httpx.AsyncClient(
            timeout=60, follow_redirects=True, headers=HEADERS
        ) as client:
            response = await client.get(f"https://www.tiktok.com/@{username}")
        if response.status_code >= 400:
            raise RuntimeError(f"HTTP {response.status_code}")
        data = parse(response.text)
        if not data:
            await ctx.reply(msg("fail.profile", {"user": username}))
            return
        name = data["name"] or data["username"]
        badge = " ✅" if data["verified"] else ""
        caption = (
            f"👤 *{name}*{badge}\n🔗 @{data['username']}\n📝 {data['bio'] or '-'}\n\n"
            f"👥 Followers: {_short(data['followers'])} ({data['followers']:,})\n"
            f"➡️ Following: {_short(data['following'])} ({data['following']:,})\n"
            f"❤️ Likes: {_short(data['hearts'])} ({data['hearts']:,})\n"
            f"🎬 Videos: {_short(data['videos'])} ({data['videos']:,})\n"
            f"🧑‍🤝‍🧑 Friends: {_short(data['friends'])} ({data['friends']:,})\n\n"
            f"🆔 User ID: {data['user_id'] or '-'}\n📅 Created: {data['created']}"
        )
        if data["avatar"]:
            await ctx.reply({"image": data["avatar"], "caption": caption})
        else:
            await ctx.reply(caption)
    except Exception as exc:
        await ctx.reply(msg("fail.generic", {"msg": exc}))


PLUGIN = (
    plugin("tiktokprofile", "ttprofile", "ttstalk")
    .in_("tools")
    .desc("Check a TikTok profile")
    .prefix_only()
    .signal("User asks to check or stalk a TikTok profile", ["ttprofile jokowi"])
    .run(run)
)
