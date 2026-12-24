from src.core.plugin import plugin
from src.util.utils import apply_audio_filter
from src.wa.messages import msg

EFFECTS = (
    (("8d",), "8D Audio — sound panning left and right", "8d", "apulsator=hz=0.09"),
    (
        ("bassboost", "bass"),
        "Bass Boost — boosted low frequencies",
        "bass boost",
        "bass=g=20:f=110:w=0.6",
    ),
    (
        ("chipmunk",),
        "Chipmunk — high-pitched voice like a chipmunk",
        "chipmunk",
        "asetrate=44100*1.6,aresample=44100",
    ),
    (
        ("deepvoice", "deep"),
        "Deep Voice — makes voice deep and heavy",
        "deep voice",
        "asetrate=44100*0.7,aresample=44100",
    ),
    (("echo",), "Echo — repeating echo effect", "echo", "aecho=0.6:0.6:500:0.4"),
    (
        ("nightcore",),
        "Nightcore — faster audio with higher pitch",
        "nightcore",
        "asetrate=44100*1.3,aresample=44100",
    ),
    (
        ("reverb",),
        "Reverb — large room reverb effect",
        "reverb",
        "aecho=0.8:0.9:1000:0.3",
    ),
    (("reverse",), "Reverse — play audio backwards", "reverse", "areverse"),
    (
        ("robot",),
        "Robot Voice — makes voice sound like a robot",
        "robot voice",
        "afftfilt=real='hypot(re,im)*cos(0.05*n)':imag='hypot(re,im)*sin(0.05*n)':win_size=512:overlap=0.75",
    ),
    (
        ("slowedreverb", "slowed"),
        "Slowed + Reverb — TikTok trend, slower and reverbed",
        "slowed reverb",
        "asetrate=44100*0.8,aresample=44100,aecho=0.8:0.88:60:0.4",
    ),
    (
        ("slowmo", "slow"),
        "Slow Motion — slower audio without changing pitch",
        "slow motion",
        "atempo=0.75",
    ),
    (
        ("speedup", "fast"),
        "Speed Up — faster audio without changing pitch",
        "speed up",
        "atempo=1.5",
    ),
    (
        ("vaporwave",),
        "Vaporwave — lambat, aesthetic, dikit reverb",
        "vaporwave",
        "asetrate=44100*0.8,aresample=44100,atempo=0.9,bass=g=6",
    ),
)


def _make_effect(cmds, desc, trigger, filter_chain):
    name = cmds[0]

    async def run(sock, ctx):
        result = await ctx.download("audio", "video")
        if not result:
            await ctx.reply(msg("need.audio_video"))
            return
        await ctx.typing()
        try:
            audio = await apply_audio_filter(result["buffer"], filter_chain)
            await ctx.reply(
                {"audio": audio, "mimetype": "audio/mpeg", "filename": f"{name}.mp3"}
            )
        except Exception as exc:
            await ctx.reply(msg("fail.audio", {"msg": exc}))

    return (
        plugin(*cmds)
        .in_("audiochanger")
        .desc(desc)
        .prefix_only()
        .signal(trigger, [f"{trigger} audio ini"])
        .run(run)
    )


PLUGINS = [_make_effect(*effect) for effect in EFFECTS]
