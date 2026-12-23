"""The block menu, used with the eyes.

It opens full screen after a long eye closure and shows **the page itself**:

* the page is dimmed; every clickable block (each video is one block) is bright and framed;
  the looked-at block gets a blue frame and a progress ring, and is selected when the ring
  is full. What you see is what opens: there is no mapping to guess;
* if the looked-at element is small, the area around the gaze is shown magnified, so small
  elements become large blocks;
* a column on the right always has the same 5 big buttons: up, down, back, talk (the talk
  board, :mod:`gaze_mouse.ui.talk`), close.

The screenshot is only held in memory, never written to disk.
"""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np
from PIL import Image, ImageDraw

from .. import i18n
from ..targets.target import Target
from . import theme

ACTIONS = ("scroll_up", "scroll_down", "back", "talk", "close")
# Offered on top of the action column only when the user sits differently than at the
# calibration. Seen in use: starting the recalibration by itself when the user closed the
# eyes to open the menu was confusing ("it says the position changed out of nowhere").
RECALIBRATE = "recalibrate"
# User feedback: "I wanted to turn the sound down in the bottom right, it ignored it". The
# system tray stays out of the menu (the user once clicked the network icon by mistake, and
# Windows' volume slider is too small to drag with the eyes); the taskbar menu has its own
# big volume tiles instead.
VOLUME_KINDS = ("volume_up", "volume_down", "volume_mute")


@dataclass
class MenuItem:
    rect: tuple[int, int, int, int]  # box on the menu screen (x0, y0, x1, y1)
    kind: str  # "target", an action from ACTIONS, or a keyboard key kind
    target: Target | None = None  # for kind == "target": the element (screen coordinates)
    label: str = ""

    @property
    def center(self) -> tuple[float, float]:
        x0, y0, x1, y1 = self.rect
        return (x0 + x1) / 2, (y0 + y1) / 2

    @property
    def area(self) -> int:
        x0, y0, x1, y1 = self.rect
        return (x1 - x0) * (y1 - y0)


def view_rect(sw: int, sh: int) -> tuple[int, int, int, int]:
    """Area of the menu where the page is drawn (the action column is on the right)."""
    margin = int(sw * 0.012)
    right_w = int(sw * 0.13)
    return margin, margin, sw - right_w - 2 * margin, sh - margin


def view_aspect(sw: int, sh: int) -> float:
    x0, y0, x1, y1 = view_rect(sw, sh)
    return (x1 - x0) / (y1 - y0)


def hit_test(items: list[MenuItem], x: float, y: float, tolerance: float) -> int | None:
    """Index of the item under (x, y) - the smallest one if nested - else the nearest one
    within ``tolerance`` px, else ``None``."""
    inside = [
        i for i, it in enumerate(items) if it.rect[0] <= x <= it.rect[2] and it.rect[1] <= y <= it.rect[3]
    ]
    if inside:
        return min(inside, key=lambda i: items[i].area)
    best, best_d = None, tolerance
    for i, it in enumerate(items):
        x0, y0, x1, y1 = it.rect
        d = float(np.hypot(max(x0 - x, 0, x - x1), max(y0 - y, 0, y - y1)))
        if d < best_d:
            best, best_d = i, d
    return best


def _draw_icon(img: np.ndarray, kind: str, cx: int, cy: int, s: int) -> None:
    """Icons drawn with lines: independent of fonts, always sharp."""
    col, t = theme.TEXT, max(6, s // 7)
    if kind == "scroll_up":
        cv2.arrowedLine(img, (cx, cy + s // 2), (cx, cy - s // 2), col, t, tipLength=0.45)
    elif kind == "scroll_down":
        cv2.arrowedLine(img, (cx, cy - s // 2), (cx, cy + s // 2), col, t, tipLength=0.45)
    elif kind == "back":
        cv2.ellipse(img, (cx, cy), (s // 2, s // 2), 0, -90, 120, col, t)
        cv2.arrowedLine(img, (cx + 4, cy - s // 2), (cx - s // 2, cy - s // 2), col, t, tipLength=0.6)
    elif kind == "talk":  # a speech bubble
        cv2.ellipse(img, (cx, cy - s // 10), (s // 2, s // 3), 0, 0, 360, col, t)
        tail = np.array([(cx - s // 5, cy + s // 6), (cx - s // 3, cy + s // 2), (cx, cy + s // 5)], np.int32)
        cv2.fillPoly(img, [tail], col)
    elif kind == RECALIBRATE:  # a calibration dot
        cv2.circle(img, (cx, cy), s // 2, col, t)
        cv2.circle(img, (cx, cy), max(4, s // 8), col, -1)
    elif kind in VOLUME_KINDS:  # a speaker, then +, - or X
        h = s // 2
        sx = cx - h
        q = h // 3
        pts = [(sx, cy - q), (sx + h // 2, cy - q), (sx + h, cy - h), (sx + h, cy + h), (sx + h // 2, cy + q)]
        body = np.array([*pts, (sx, cy + q)], np.int32)
        cv2.fillPoly(img, [body], col)
        mx, d = cx + h // 2 + t, h // 2
        if kind != "volume_mute":
            cv2.line(img, (mx, cy), (mx + 2 * d, cy), col, t)
        if kind == "volume_up":
            cv2.line(img, (mx + d, cy - d), (mx + d, cy + d), col, t)
        if kind == "volume_mute":
            cv2.line(img, (mx, cy - d), (mx + 2 * d, cy + d), col, t)
            cv2.line(img, (mx, cy + d), (mx + 2 * d, cy - d), col, t)
    else:  # close: X
        d = s // 2 - 4
        cv2.line(img, (cx - d, cy - d), (cx + d, cy + d), col, t)
        cv2.line(img, (cx - d, cy + d), (cx + d, cy - d), col, t)


def draw_progress(
    img: np.ndarray, rect: tuple[int, int, int, int], progress: float, sw: int, sh: int
) -> None:
    x0, y0, x1, y1 = rect
    cv2.rectangle(img, (x0 - 6, y0 - 6), (x1 + 6, y1 + 6), theme.ACCENT, 8)
    if progress > 0:
        r = int(sh * 0.03)
        c = (min(x1, sw) - r - 18, y0 + r + 18)
        cv2.circle(img, c, r + 6, (20, 20, 20), -1)
        cv2.circle(img, c, r, (90, 90, 90), 8)
        cv2.ellipse(img, c, (r, r), -90, 0, 360 * min(progress, 1.0), theme.ACCENT, 8)


class BlockMenu:
    """Full-screen menu built from a screenshot and the selectable blocks."""

    def __init__(
        self,
        sw: int,
        sh: int,
        gaze_xy: tuple[float, float],
        blocks: list[Target],
        screenshot_bgr: np.ndarray,
        zoom_region: tuple[int, int, int, int] | None = None,
        lang: str = "tr",
        hit_tolerance: float = 70.0,
        offer_recalibration: bool = False,
        tiles: bool = False,
    ):
        """``blocks`` are in screen coordinates. ``zoom_region``: ``None`` shows the whole page,
        (x0, y0, x1, y1) shows that area magnified. ``offer_recalibration`` adds a button that
        starts a new session calibration. ``tiles`` shows every block as a big tile with its
        picture enlarged and its name (used for the taskbar, whose buttons are ~1 cm wide)."""
        self.sw, self.sh = sw, sh
        self.gaze_xy = gaze_xy
        self.zoomed = zoom_region is not None and not tiles
        self.tiles = tiles
        self.hit_tolerance = hit_tolerance
        self.view = view_rect(sw, sh)
        if tiles:
            self._init_tiles(blocks, screenshot_bgr, lang, offer_recalibration)
            return
        src = self._source_rect(zoom_region)
        vx0, vy0, vx1, vy1 = self.view
        sx0, sy0, sx1, sy1 = src
        s = min((vx1 - vx0) / (sx1 - sx0), (vy1 - vy0) / (sy1 - sy0))
        ox = vx0 + ((vx1 - vx0) - (sx1 - sx0) * s) / 2
        oy = vy0 + ((vy1 - vy0) - (sy1 - sy0) * s) / 2
        self.scale = s
        self._origin = (ox, oy, sx0, sy0)
        page_rect = (int(ox), int(oy), int(ox + (sx1 - sx0) * s), int(oy + (sy1 - sy0) * s))

        self.items: list[MenuItem] = []
        for t in blocks:
            x0, y0 = self.to_menu(t.left, t.top)
            x1, y1 = self.to_menu(t.right, t.bottom)
            x0, y0 = max(x0, page_rect[0]), max(y0, page_rect[1])
            x1, y1 = min(x1, page_rect[2]), min(y1, page_rect[3])
            if x1 - x0 >= 20 and y1 - y0 >= 14:
                self.items.append(MenuItem((int(x0), int(y0), int(x1), int(y1)), "target", t, t.name))
        self._add_actions(lang, offer_recalibration)
        self.base = self._draw_base(screenshot_bgr, src, page_rect)

    def _add_actions(self, lang: str, offer_recalibration: bool) -> None:
        sw, sh = self.sw, self.sh
        margin = int(sw * 0.012)
        right_w = int(sw * 0.13)
        ax0 = sw - right_w - margin
        actions = ((RECALIBRATE,) if offer_recalibration else ()) + ACTIONS
        ah = (sh - 2 * margin - margin * (len(actions) - 1)) // len(actions)
        for i, kind in enumerate(actions):
            y0 = margin + i * (ah + margin)
            self.items.append(MenuItem((ax0, y0, ax0 + right_w, y0 + ah), kind, None, i18n.text(kind, lang)))

    # ------------------------------------------------------------ tiles (taskbar)
    def _init_tiles(self, blocks: list[Target], shot: np.ndarray, lang: str, offer_recalibration: bool):
        """User feedback: "I could not switch to Google". Taskbar buttons are ~1 cm wide; even
        magnified 1.6x they are smaller than the gaze error. As tiles they are 4-7 cm."""
        vx0, vy0, vx1, vy1 = self.view
        n = len(blocks) + len(VOLUME_KINDS)
        gap = int(self.sw * 0.012)
        cols = max(1, min(n, int(np.ceil(np.sqrt(n * (vx1 - vx0) / (vy1 - vy0) / 1.4)))))
        rows = int(np.ceil(n / cols))
        tw = ((vx1 - vx0) - gap * (cols - 1)) // cols
        th = ((vy1 - vy0) - gap * (rows - 1)) // rows
        self.items = []
        for i, t in enumerate(blocks):
            r, c = divmod(i, cols)
            x0, y0 = vx0 + c * (tw + gap), vy0 + r * (th + gap)
            self.items.append(MenuItem((x0, y0, x0 + tw, y0 + th), "target", t, t.name))
        for i, kind in enumerate(VOLUME_KINDS, start=len(blocks)):
            r, c = divmod(i, cols)
            x0, y0 = vx0 + c * (tw + gap), vy0 + r * (th + gap)
            self.items.append(MenuItem((x0, y0, x0 + tw, y0 + th), kind, None, i18n.text(kind, lang)))
        self._add_actions(lang, offer_recalibration)
        self.base = self._draw_tiles(shot)

    def _draw_tiles(self, shot: np.ndarray) -> np.ndarray:
        out = np.full((self.sh, self.sw, 3), theme.BACKGROUND, np.uint8)
        tiles = [it for it in self.items if it.kind == "target"]
        label_h = int(self.sh * 0.05)
        for it in tiles:
            x0, y0, x1, y1 = it.rect
            cv2.rectangle(out, (x0, y0), (x1, y1), (45, 45, 45), -1)
            t = it.target
            crop = shot[max(t.top, 0) : t.bottom, max(t.left, 0) : t.right]
            if crop.size:
                aw, ah = (x1 - x0) * 0.8, (y1 - y0 - label_h) * 0.8
                s = min(aw / crop.shape[1], ah / crop.shape[0])
                w, h = max(1, int(crop.shape[1] * s)), max(1, int(crop.shape[0] * s))
                icon = cv2.resize(crop, (w, h), interpolation=cv2.INTER_CUBIC)
                ix = x0 + ((x1 - x0) - w) // 2
                iy = y0 + ((y1 - y0 - label_h) - h) // 2
                out[iy : iy + h, ix : ix + w] = icon
            cv2.rectangle(out, (x0, y0), (x1, y1), theme.BLOCK_FRAME, 2)
        img = Image.fromarray(cv2.cvtColor(out, cv2.COLOR_BGR2RGB))
        d = ImageDraw.Draw(img)
        f = theme.font(int(self.sh * 0.026), True)
        for it in tiles:
            x0, _, x1, y1 = it.rect
            name = it.label.split(" - ")[0][:22]
            d.text(((x0 + x1) / 2, y1 - label_h / 2), name, font=f, fill=theme.rgb(theme.TEXT), anchor="mm")
        out = cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)
        return self._draw_actions(out)

    def _source_rect(self, zoom_region):
        """Area of the screenshot to show. A zoom region is widened to the menu's aspect
        (no empty bands) and kept inside the screen."""
        if zoom_region is None:
            return 0, 0, self.sw, self.sh
        vx0, vy0, vx1, vy1 = self.view
        sx0, sy0, sx1, sy1 = zoom_region
        va = (vx1 - vx0) / (vy1 - vy0)
        w, h = sx1 - sx0, sy1 - sy0
        if w / h < va:
            w = min(h * va, self.sw)
        else:
            h = min(w / va, self.sh)
        cx, cy = (sx0 + sx1) / 2, (sy0 + sy1) / 2
        nx0 = int(np.clip(cx - w / 2, 0, self.sw - w))
        ny0 = int(np.clip(cy - h / 2, 0, self.sh - h))
        return nx0, ny0, int(nx0 + w), int(ny0 + h)

    def to_menu(self, x: float, y: float) -> tuple[float, float]:
        """Screen coordinates -> menu coordinates."""
        ox, oy, sx0, sy0 = self._origin
        return ox + (x - sx0) * self.scale, oy + (y - sy0) * self.scale

    def _draw_base(self, shot: np.ndarray, src, page_rect) -> np.ndarray:
        out = np.full((self.sh, self.sw, 3), theme.BACKGROUND, np.uint8)
        sx0, sy0, sx1, sy1 = src
        px0, py0, px1, py1 = page_rect
        interp = cv2.INTER_CUBIC if self.zoomed else cv2.INTER_AREA
        page = cv2.resize(shot[sy0:sy1, sx0:sx1], (px1 - px0, py1 - py0), interpolation=interp)
        out[py0:py1, px0:px1] = (page * theme.PAGE_DIM).astype(np.uint8)
        for it in self.items:
            if it.kind != "target":
                continue
            x0, y0, x1, y1 = it.rect
            out[y0:y1, x0:x1] = page[y0 - py0 : y1 - py0, x0 - px0 : x1 - px0]  # block at full brightness
            cv2.rectangle(out, (x0 - 2, y0 - 2), (x1 + 2, y1 + 2), theme.BLOCK_FRAME, 2)
        if self.zoomed:
            cv2.rectangle(out, (px0, py0), (px1 - 1, py1 - 1), (120, 120, 120), 2)
        return self._draw_actions(out)

    def _draw_actions(self, out: np.ndarray) -> np.ndarray:
        img = Image.fromarray(cv2.cvtColor(out, cv2.COLOR_BGR2RGB))
        d = ImageDraw.Draw(img)
        f_act = theme.font(int(self.sh * 0.03), True)
        actions = [it for it in self.items if it.kind != "target"]
        for it in actions:
            fill = {"close": theme.ACTION_CLOSE, RECALIBRATE: theme.ACCENT}.get(it.kind, theme.ACTION)
            d.rounded_rectangle(it.rect, radius=18, fill=theme.rgb(fill))
            x0, _, x1, y1 = it.rect
            font = f_act
            if d.textlength(it.label, font=font) > (x1 - x0) - 16:  # a long label fits in smaller
                font = theme.font(
                    int(self.sh * 0.03 * ((x1 - x0) - 16) / d.textlength(it.label, font=font)), True
                )
            d.text(
                ((x0 + x1) / 2, y1 - int(self.sh * 0.05)),
                it.label,
                font=font,
                fill=theme.rgb(theme.TEXT),
                anchor="mm",
            )
        out = cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)
        for it in actions:
            x0, y0, x1, y1 = it.rect
            s = int(min(x1 - x0, y1 - y0) * 0.4)
            _draw_icon(out, it.kind, (x0 + x1) // 2, (y0 + y1) // 2 - int(self.sh * 0.025), s)
        return out

    def hit(self, x: float, y: float) -> int | None:
        return hit_test(self.items, x, y, self.hit_tolerance)

    def render(self, highlight: int | None = None, progress: float = 0.0) -> np.ndarray:
        img = self.base.copy()
        if highlight is not None:
            draw_progress(img, self.items[highlight].rect, progress, self.sw, self.sh)
        return img
