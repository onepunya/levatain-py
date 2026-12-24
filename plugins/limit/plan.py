from src.config import config_ref
from src.core.plugin import plugin
from src.limits.limit import build_limit_card, get_limit_info, plans


def _rupiah(value) -> str:
    text = f"{int(value):,}".replace(",", ".")
    return text


async def run(sock, ctx):
    settings = config_ref()
    info = get_limit_info(ctx.user) if ctx.user else None
    owner_num = "".join(ch for ch in settings.owner_number if ch.isdigit())
    wa_link = f"https://wa.me/{owner_num}" if owner_num else "owner"
    package_lines = []
    for key, plan in plans().items():
        head = f"• *{plan['label']}*" + (
            f" · {int(plan['days'])} days" if plan.get("days") else ""
        )
        if key == "registered":
            head += " (.register user age province)"
        price = f"*Rp {_rupiah(plan['price'])}*" if plan.get("price") else "free"
        package_lines.append(
            "\n".join(
                [
                    head,
                    f"  Limit *{plan['max']}%* · resets every {settings.limit_reset_hours:g} hours",
                    f"  Price: {price}",
                ]
            )
        )
    lines = [
        f"💎 *{settings.bot_persona} Limit Packages*",
        "",
        *package_lines,
        "",
        "📌 *How to buy*",
        "1. Transfer the package price",
        "2. Screenshot the payment proof",
        f"3. Chat owner: {wa_link}",
        "4. Send proof + your WA number + package name",
        "5. Owner will activate your plan",
        "",
        (
            build_limit_card(info, ctx.user.get("name") or ctx.pushname or "User")
            if info
            else ""
        ),
        "",
        f"_Limit resets automatically every {settings.limit_reset_hours:g} hours, even if the bot restarts._",
    ]
    await ctx.reply("\n".join(line for line in lines if line is not None))


PLUGIN = (
    plugin("plan", "harga")
    .in_("limit")
    .desc("View limit packages & how to buy")
    .prefix_only()
    .signal(
        "User asks about limit plans prices or how to buy premium", [".plan", ".harga"]
    )
    .run(run)
)
