"""Convert any audio to the WAV format the call device plays."""

import asyncio
import shutil
import subprocess
import tempfile
import uuid
from pathlib import Path

from src.calls.device.bridge import BridgeError


async def to_call_wav(data: bytes, folder: Path, pad: bool = False) -> Path:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise BridgeError("ffmpeg is required")
    out = folder / f"{uuid.uuid4().hex}.wav"

    def convert():
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "in.bin"
            source.write_bytes(data)
            filters = ["-af", "apad=pad_dur=0.5"] if pad else []
            subprocess.run(
                [ffmpeg, "-y", "-i", str(source), "-vn", "-t", "60", *filters,
                 "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(out)],
                check=True,
                capture_output=True,
                timeout=60,
            )

    await asyncio.to_thread(convert)
    return out
