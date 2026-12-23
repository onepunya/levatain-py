import httpx
from bs4 import BeautifulSoup

from src.core.plugin import plugin
from src.wa.messages import msg

HEADERS = {
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8",
    "Accept-Language": "id-ID,id;q=0.9,en-US;q=0.8,en;q=0.7",
    "Connection": "keep-alive",
    "Referer": "https://user.tikmatrix.com/",
    "User-Agent": "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/137.0.0.0 Mobile Safari/537.36",
    "sec-ch-ua": '"Chromium";v="137", "Not/A)Brand";v="24"',
    "sec-ch-ua-mobile": "?1",
    "sec-ch-ua-platform": '"Android"',
    "Upgrade-Insecure-Requests": "1",
}


def parse(page):
    soup = BeautifulSoup(page, "html.parser")

    def text(selector):
        node = soup.select_one(selector)
        return node.get_text(strip=True) if node else ""

    stats = [node.get_text(strip=True) for node in soup.select(".stat-card .stat-number")]
    created = "N/A"
    for item in soup.select(".detail-item"):
        label = item.select_one(".detail-label")
        value = item.select_one(".detail-value")
        if label and value and "Account Created" in label.get_text():
            created = value.get_text(strip=True)
    avatar = soup.select_one(".user-avatar")
    return {
        "name": text(".user-name"),
        "username": text(".user-handle").replace("@", ""),
        "bio": text(".user-bio p"),
        "avatar": avatar.get("src") if avatar else None,
        "stats": (stats + ["0"] * 5)[:5],
        "user_id": text(".userid-text"),
        "created": created,
    }


async def run(sock, ctx):
    username = ctx.raw_args.replace("@", "").strip()
    if not username:
        await ctx.reply(msg("need.username"))
        return
    await ctx.typing()
    try:
        async with httpx.AsyncClient(timeout=60, follow_redirects=True, headers=HEADERS) as client:
            response = await client.get("https://user.tikmatrix.com/", params={"username": username})
        if response.status_code >= 400:
            raise RuntimeError(f"HTTP {response.status_code}")
        data = parse(response.text)
        if not data["username"]:
            await ctx.reply(msg("fail.profile", {"user": username}))
            return
        followers, following, hearts, videos, friends = data["stats"]
        caption = (
            f"👤 *{data['name'] or data['username']}*\n🔗 @{data['username']}\n📝 {data['bio'] or '-'}\n\n"
            f"👥 Followers: {followers}\n➡️ Following: {following}\n❤️ Hearts: {hearts}\n"
            f"🎬 Videos: {videos}\n🧑‍🤝‍🧑 Friends: {friends}\n\n"
            f"🆔 User ID: {data['user_id'] or '-'}\n📅 Created: {data['created']}"
        )
        if data["avatar"]:
            await ctx.reply({"image": data["avatar"], "caption": caption})
        else:
            await ctx.reply(caption)
    except Exception as exc:
        await ctx.reply(msg("fail.generic", {"msg": exc}))


PLUGIN = plugin("tiktokprofile", "ttprofile", "ttstalk").in_("tools").desc("Check a TikTok profile").prefix_only().signal(
    "User asks to check or stalk a TikTok profile", ["ttprofile jokowi"]
).run(run)
