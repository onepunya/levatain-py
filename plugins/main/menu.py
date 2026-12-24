from src.core.plugin import plugin
from src.menu.menuCatalog import (
    TAG_META,
    back_hint,
    build_all_menu_text,
    build_category_text,
    build_home_caption,
    build_list_sections,
    collect_grouped,
    labelize,
    resolve_menu_arg,
)
from src.util.utils import get_args
from src.wa.messages import msg
from src.wa.rich import (
    detect_device,
    device_label,
    send_category_menu,
    send_thumb_from_url,
)


async def run(sock, ctx):
    device = ctx.device or detect_device(ctx.raw)
    arg = "all" if ctx.command == "allmenu" else get_args(ctx.body)
    target = resolve_menu_arg(arg, ctx.is_owner)
    settings = ctx.settings
    if target["type"] == "all":
        await send_thumb_from_url(
            sock,
            ctx.chat,
            build_all_menu_text(ctx.pushname, ctx.is_owner),
            ctx.raw,
            settings.thumb,
        )
        return
    if target["type"] == "tag":
        grouped = collect_grouped(ctx.is_owner)["grouped"]
        items = grouped.get(target["tag"])
        if not items:
            await ctx.reply(msg("menu.missing_cat", {"tag": target["tag"]}))
            return
        meta = TAG_META.get(target["tag"]) or {
            "emoji": "📋",
            "label": labelize(target["tag"]),
        }
        caption = (
            f"✦ *{settings.bot_name}* — {meta['emoji']} {meta['label']}\n\n"
            f"{build_category_text(target['tag'], items)}\n\n{back_hint()}"
        )
        await send_thumb_from_url(sock, ctx.chat, caption, ctx.raw, settings.thumb)
        return
    caption = build_home_caption(ctx.pushname, device, ctx.is_owner)
    await send_category_menu(
        sock,
        ctx.chat,
        caption,
        build_list_sections(ctx.is_owner),
        ctx.raw,
        settings.thumb,
        device=device,
        footer=f"{settings.bot_name} · {device_label(device)}",
    )


PLUGIN = (
    plugin("menu", "allmenu")
    .in_("main")
    .desc("Category menu (Android list / iPhone text) and allmenu")
    .show_all_aliases()
    .signal(
        "User asks for command list, menu, help, or allmenu",
        ["menu", "allmenu", "command apa aja", "help"],
    )
    .run(run)
)
