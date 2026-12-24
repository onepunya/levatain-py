from src.api.media import imagine
from src.core.plugin import plugin
from src.wa.messages import msg


async def run(sock, ctx):
    prompt = ctx.raw_args.strip()
    if not prompt:
        await ctx.reply(msg("need.imagine"))
        return
    await ctx.typing()
    await ctx.reply(msg("wait.generating", {"prompt": prompt}))
    try:
        buffer = await imagine(prompt)
        await ctx.reply({"image": buffer, "caption": f"🎨 *{prompt}*"})
    except Exception as exc:
        await ctx.reply(msg("fail.generic", {"msg": exc}))


PLUGIN = (
    plugin("imagine", "genimg")
    .in_("ai")
    .desc("Generate an image from a text description")
    .prefix_only()
    .signal(
        "User asks to generate an image from text or wants an illustration",
        ["imagine cat astronaut", "buatkan gambar naga biru"],
    )
    .run(run)
)
