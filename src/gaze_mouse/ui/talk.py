"""The talk board: say everyday needs out loud, and call for help.

People who cannot use their hands often cannot speak either (ALS, locked-in syndrome). The
board shows big phrase tiles ("I'm thirsty", "I'm in pain", ...); looking at one and waiting
makes the computer say it with the Windows voice. "Type and speak" opens the eye keyboard,
whose text is then spoken instead of typed into a page.

**Help** starts an alarm: a loud repeating tone, the help phrase spoken, and a red screen
that stays until someone stops it - it never closes by itself.

Same interface as :class:`~gaze_mouse.ui.menu.BlockMenu` (``items``, ``hit``, ``render``).
"""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw

from .. import i18n
from . import theme
from .menu import MenuItem, hit_test, view_rect

MAX_PHRASES = 12
HELP_RED = (40, 40, 200)  # BGR
SIDE = ("help", "write", "close")


def load_phrases(lang: str, custom_file: Path | None = None) -> list[str]:
    """The built-in phrases, or the lines of ``custom_file`` (``phrases.txt`` in the profile
    folder) if it exists - so a family can put in the person's own words."""
    if custom_file is not None and custom_file.is_file():
        lines = [ln.strip() for ln in custom_file.read_text(encoding="utf-8").splitlines()]
        custom = [ln for ln in lines if ln and not ln.startswith("#")]
        if custom:
            return custom[:MAX_PHRASES]
    return list(i18n.PHRASES.get(lang, i18n.PHRASES["en"]))[:MAX_PHRASES]


class TalkBoard:
    def __init__(self, sw: int, sh: int, phrases: list[str], lang: str = "tr", hit_tolerance: float = 40.0):
        self.sw, self.sh = sw, sh
        self.lang = lang
        self.gaze_xy = (sw / 2, sh / 2)
        self.zoomed = False
        self.hit_tolerance = hit_tolerance
        self.phrases = phrases[:MAX_PHRASES]
        self.alarm = False
        self._board_items = self._layout_board()
        self._alarm_items = self._layout_alarm()
        self.items = self._board_items
        self._bases = {False: self._draw_board(), True: self._draw_alarm()}

    def set_alarm(self, on: bool) -> None:
        self.alarm = on
        self.items = self._alarm_items if on else self._board_items

    # ------------------------------------------------------------ layout
    def _layout_board(self) -> list[MenuItem]:
        vx0, vy0, vx1, vy1 = view_rect(self.sw, self.sh)
        gap = int(self.sw * 0.012)
        n = max(len(self.phrases), 1)
        cols = 4 if n > 6 else 3 if n > 4 else 2
        rows = int(np.ceil(n / cols))
        tw = ((vx1 - vx0) - gap * (cols - 1)) // cols
        th = ((vy1 - vy0) - gap * (rows - 1)) // rows
        items = []
        for i, phrase in enumerate(self.phrases):
            r, c = divmod(i, cols)
            x0, y0 = vx0 + c * (tw + gap), vy0 + r * (th + gap)
            items.append(MenuItem((x0, y0, x0 + tw, y0 + th), "say", None, phrase))
        # Right column like the menu's action column; Help is twice as tall
        margin = int(self.sw * 0.012)
        right_w = int(self.sw * 0.13)
        ax0 = self.sw - right_w - margin
        unit = (self.sh - 2 * margin - margin * (len(SIDE) - 1)) / (len(SIDE) + 1)
        y = margin
        for kind in SIDE:
            h = int(unit * (2 if kind == "help" else 1))
            items.append(
                MenuItem((ax0, int(y), ax0 + right_w, int(y) + h), kind, None, i18n.text(kind, self.lang))
            )
            y += h + margin
        return items

    def _layout_alarm(self) -> list[MenuItem]:
        w, h = int(self.sw * 0.4), int(self.sh * 0.3)
        x0, y0 = (self.sw - w) // 2, int(self.sh * 0.6)
        return [MenuItem((x0, y0, x0 + w, y0 + h), "stop", None, i18n.text("stop", self.lang))]

    # ------------------------------------------------------------ drawing
    def _draw_board(self) -> np.ndarray:
        img = Image.new("RGB", (self.sw, self.sh), theme.rgb(theme.BACKGROUND))
        d = ImageDraw.Draw(img)
        f_phrase = theme.font(int(self.sh * 0.042), True)
        f_side = theme.font(int(self.sh * 0.034), True)
        fills = {"say": theme.KEY, "help": HELP_RED, "write": theme.ACTION, "close": theme.ACTION_CLOSE}
        for it in self._board_items:
            d.rounded_rectangle(it.rect, radius=18, fill=theme.rgb(fills[it.kind]))
            x0, y0, x1, y1 = it.rect
            font = f_phrase if it.kind in ("say", "help") else f_side
            d.multiline_text(
                ((x0 + x1) / 2, (y0 + y1) / 2),
                _wrap(it.label, font, x1 - x0 - 30, d),
                font=font,
                fill=theme.rgb(theme.TEXT),
                anchor="mm",
                align="center",
            )
        return cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)

    def _draw_alarm(self) -> np.ndarray:
        img = Image.new("RGB", (self.sw, self.sh), theme.rgb(HELP_RED))
        d = ImageDraw.Draw(img)
        d.text(
            (self.sw / 2, self.sh * 0.3),
            i18n.text("alarm_title", self.lang),
            font=theme.font(int(self.sh * 0.12), True),
            fill=(255, 255, 255),
            anchor="mm",
        )
        (it,) = self._alarm_items
        d.rounded_rectangle(it.rect, radius=24, fill=(30, 30, 30))
        x0, y0, x1, y1 = it.rect
        d.text(
            ((x0 + x1) / 2, (y0 + y1) / 2),
            it.label,
            font=theme.font(int(self.sh * 0.07), True),
            fill=(255, 255, 255),
            anchor="mm",
        )
        return cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)

    def hit(self, x: float, y: float) -> int | None:
        return hit_test(self.items, x, y, self.hit_tolerance)

    def render(self, highlight: int | None = None, progress: float = 0.0) -> np.ndarray:
        img = self._bases[self.alarm].copy()
        if highlight is not None and highlight < len(self.items):
            x0, y0, x1, y1 = self.items[highlight].rect
            cv2.rectangle(img, (x0 - 5, y0 - 5), (x1 + 5, y1 + 5), theme.ACCENT, 8)
            if progress > 0:
                w = int((x1 - x0) * min(progress, 1.0))
                cv2.rectangle(img, (x0, y1 - 14), (x0 + w, y1), theme.ACCENT, -1)
        return img


def _wrap(text: str, font, max_w: int, d: ImageDraw.ImageDraw) -> str:
    """Break a phrase into lines that fit the tile."""
    lines, cur = [], ""
    for word in text.split():
        trial = f"{cur} {word}".strip()
        if d.textlength(trial, font=font) <= max_w or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    lines.append(cur)
    return "\n".join(lines)
