"""Colours and fonts shared by the menu and the keyboard. Colours are BGR (OpenCV order)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from PIL import ImageFont

BACKGROUND = (22, 22, 22)
ACTION = (86, 46, 58)  # purple action buttons
ACTION_CLOSE = (60, 60, 60)
KEY = (52, 52, 52)
SUGGESTION = (92, 96, 28)  # teal word-suggestion keys
TEXT = (238, 238, 238)
ACCENT = (246, 130, 59)  # blue highlight and progress
BLOCK_FRAME = (200, 200, 200)
PAGE_DIM = 0.35  # brightness of the page outside the blocks

_FONT_DIRS = [Path("C:/Windows/Fonts"), Path("/usr/share/fonts/truetype/dejavu")]
_FONTS = {False: ["segoeui.ttf", "DejaVuSans.ttf"], True: ["segoeuib.ttf", "DejaVuSans-Bold.ttf"]}


def rgb(bgr: tuple[int, int, int]) -> tuple[int, int, int]:
    return bgr[2], bgr[1], bgr[0]


@lru_cache(maxsize=32)
def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    """Segoe UI on Windows (supports Turkish letters); a fallback elsewhere."""
    for d in _FONT_DIRS:
        for name in _FONTS[bold]:
            path = d / name
            if path.exists():
                return ImageFont.truetype(str(path), size)
    try:
        return ImageFont.load_default(size)
    except TypeError:  # Pillow < 10.1
        return ImageFont.load_default()
