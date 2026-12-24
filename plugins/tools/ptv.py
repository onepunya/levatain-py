import asyncio
import tempfile
from pathlib import Path

from neonize.proto.waE2E.WAWebProtobufsE2E_pb2 import Message

from src.core.plugin import plugin
from src.wa.jid import to_jid
from src.wa.messages import msg

SIZE = 480
MAX_SECONDS = 60


async def convert(data):
    with tempfile.TemporaryDirectory() as folder:
        source = Path(folder) / "in"
        target = Path(folder) / "out.mp4"
        source.write_bytes(data)
        process = await asyncio.create_subprocess_exec(
            "ffmpeg",
            "-y",
            "-i",
            str(source),
            "-t",
            str(MAX_SECONDS),
            "-vf",
            f"crop='min(iw,ih)':'min(iw,ih)',scale={SIZE}:{SIZE}",
            "-c:v",
            "libx264",
            "-c:a",
            "aac",
            "-b:a",
            "64k",
            "-pix_fmt",
            "yuv420p",
            "-preset",
            "veryfast",
            "-crf",
            "28",
            "-r",
            "30",
            "-movflags",
            "+faststart",
            str(target),
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.PIPE,
        )
        try:
            _, error = await asyncio.wait_for(process.communicate(), 180)
        except asyncio.TimeoutError:
            process.kill()
            raise RuntimeError("ffmpeg timeout") from None
        if process.returncode:
            raise RuntimeError(error.decode(errors="ignore")[-200:])
        return target.read_bytes()


async def run(sock, ctx):
    try:
        media = await ctx.download("video")
        if not media:
            await ctx.reply(msg("need.video"))
            return
        await ctx.typing()
        video = await convert(media["buffer"])
        built = await sock.client.build_video_message(video)
        await sock.client.send_message(
            to_jid(ctx.chat), Message(ptvMessage=built.videoMessage)
        )
    except Exception as exc:
        await ctx.reply(msg("fail.generic", {"msg": exc}))


PLUGIN = (
    plugin("ptv", "toptv", "videotoptv")
    .in_("tools")
    .desc("Convert a video into a round video note")
    .prefix_only()
    .signal(
        "User asks to convert a video into a round video note", ["ptv", "video to ptv"]
    )
    .run(run)
)
