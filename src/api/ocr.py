"""Local digit OCR for the Speechma CAPTCHA.

tesserocr ships Tesseract inside its wheel, so a server needs no system
program. pytesseract (system `tesseract`) is the fallback, e.g. on Termux.
"""

import asyncio
import importlib.util
import os
import shutil
from pathlib import Path

import httpx

TESSDATA_URL = "https://github.com/tesseract-ocr/tessdata_fast/raw/main/eng.traineddata"
TESSDATA_DIR = Path(__file__).resolve().parents[2] / ".levatain" / "tessdata"
DIGITS = "0123456789"
_download_lock = asyncio.Lock()


def has_bundled() -> bool:
    return importlib.util.find_spec("tesserocr") is not None


def has_local_ocr() -> bool:
    return has_bundled() or shutil.which("tesseract") is not None


async def _tessdata() -> Path:
    """Download the English language data once."""
    target = TESSDATA_DIR / "eng.traineddata"
    async with _download_lock:
        if not target.is_file():
            TESSDATA_DIR.mkdir(parents=True, exist_ok=True)
            async with httpx.AsyncClient(timeout=120, follow_redirects=True) as client:
                response = await client.get(TESSDATA_URL)
            response.raise_for_status()
            if len(response.content) < 1_000_000:
                raise RuntimeError("eng.traineddata download is incomplete")
            part = target.with_suffix(".part")
            part.write_bytes(response.content)
            os.replace(part, target)
    return TESSDATA_DIR


def _read_bundled(image, tessdata: Path) -> str:
    import tesserocr

    with tesserocr.PyTessBaseAPI(path=str(tessdata), lang="eng", psm=tesserocr.PSM.SINGLE_LINE) as api:
        api.SetVariable("tessedit_char_whitelist", DIGITS)
        api.SetVariable("user_defined_dpi", "300")
        api.SetImage(image)
        return api.GetUTF8Text()


def _read_system(image) -> str:
    import pytesseract

    return pytesseract.image_to_string(
        image, config=f"--psm 7 -c tessedit_char_whitelist={DIGITS} -c user_defined_dpi=300"
    )


async def read_digits(image) -> str:
    if has_bundled():
        try:
            tessdata = await _tessdata()
            return await asyncio.to_thread(_read_bundled, image, tessdata)
        except Exception:
            if not shutil.which("tesseract"):
                raise
    return await asyncio.to_thread(_read_system, image)
