"""Finding video cards (thumbnail + title) in a screenshot.

Why: the accessibility tree that ``targets.uia`` reads does not contain YouTube
thumbnails at all, and after navigation it still reports hidden elements of the old
page. Menus built only from it showed "pointless text without pictures" (live test 8).
Here cards are found the way the user sees them, from the pixels:

1. The page background is the most frequent colour; pixels that differ from it are content.
2. A thumbnail is a large, almost completely filled rectangle (text blocks are sparse).
3. A card is a thumbnail plus the text block below it (grid) or right of it (list).

The click point is the centre of the thumbnail, which opens the video.
"""

from __future__ import annotations

from itertools import pairwise

import cv2
import numpy as np

from .target import CARD, Target

CONTENT_THR = 14  # min channel difference from the background to count as content
HARD_THR = 45  # second pass: ignores faint background tints (ambient light, hover)
GOOD_FILL = 0.85  # a thumbnail this filled is certain
WINDOW_CONTROLS = frozenset(
    {
        "küçült", "geri yükle", "kapat", "ekranı kapla", "simge durumuna küçült",
        "minimize", "maximize", "restore", "close",
    }
)  # fmt: skip


def page_background(shot: np.ndarray) -> np.ndarray:
    """Most frequent colour (coarsely quantised) = page background, BGR."""
    q = (shot[::8, ::8] // 8).reshape(-1, 3).astype(np.int32)
    code = (q[:, 0] << 10) | (q[:, 1] << 5) | q[:, 2]
    c = int(np.bincount(code, minlength=1 << 15).argmax())
    return np.array([(c >> 10) & 31, (c >> 5) & 31, c & 31], np.int16) * 8 + 4


def bg_diff(shot: np.ndarray, bg: np.ndarray | None = None) -> np.ndarray:
    """Largest channel difference of each pixel from the page background (0-255)."""
    if bg is None:
        bg = page_background(shot)
    ref = np.empty_like(shot)
    ref[:] = np.asarray(bg, np.uint8)  # background is in 4..252, fits uint8
    return cv2.absdiff(shot, ref).max(axis=2)


def content_mask(
    shot: np.ndarray, bg: np.ndarray | None = None, thr: int = CONTENT_THR, diff: np.ndarray | None = None
) -> np.ndarray:
    if diff is None:
        diff = bg_diff(shot, bg)
    return (diff > thr).astype(np.uint8)


def _text_extent(
    mask: np.ndarray, x0: int, x1: int, y_from: int, step: int, limit: int, quiet_needed: int = 14
):
    """How far a text block continues from ``y_from`` in direction ``step`` (up to an empty gap)."""
    h = mask.shape[0]
    y, end, quiet, seen = y_from, None, 0, False
    for _ in range(limit):
        if not 0 <= y < h:
            break
        if mask[y, x0:x1].mean() > 0.01:
            end, quiet, seen = y, 0, True
        else:
            quiet += 1
            if (seen and quiet >= quiet_needed) or (not seen and quiet > 30):
                break
        y += step
    return end


def _find_thumbnails(mask: np.ndarray, sw: int, sh: int, min_w: int, min_h: int) -> list[list[float]]:
    """Thumbnail candidates ``[x, y, w, h, fill]``; a negative fill marks a doubtful one."""
    # Dark thumbnails have many pixels close to the background: close small gaps to fill the
    # outline. 9 px vertically does not join a thumbnail to its title (~12 px gap); the
    # horizontal kernel is narrow because channel shelves have ~8 px gaps between cards.
    closed = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((9, 5), np.uint8))
    contours, _ = cv2.findContours(closed, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    out = []
    for cnt in contours:
        x, y, w, h = cv2.boundingRect(cnt)
        pieces = _split_shorts(mask, x, y, w, h)
        if pieces:
            out += [[px, y, pw, h, 1.0] for px, pw in pieces if pw >= 0.5 * min_w]
            continue
        if w < min_w or h < min_h or w > sw * 0.6 or h > sh * 0.6:
            continue
        aspect = w / h
        fill = cv2.contourArea(cnt) / (w * h)
        # Videos are 16:9 (aspect ~1.5-2.0); Shorts are 9:16 or 2:3. For dark pictures the
        # outline does not close completely, so 50 % fill is enough when the aspect fits.
        if (1.5 <= aspect <= 2.0 or 0.5 <= aspect <= 0.75) and fill >= 0.5:
            out.append([x, y, w, h, fill])
        elif 1.2 <= aspect <= 2.1 and fill >= GOOD_FILL:
            out.append([x, y, w, h, fill])  # framed ad boxes: slightly different aspect, but solid
        elif 1.2 <= aspect <= 2.1 and fill >= 0.5:
            out.append([x, y, w, h, -fill])  # doubtful: only kept if it snaps to a grid column
    return out


def _split_shorts(mask: np.ndarray, x: int, y: int, w: int, h: int) -> list[tuple[int, int]]:
    """Live test 21: Shorts on the watch-page shelf are only ~4 px apart, which the closing
    step bridges, so three pictures became one block. Split a box at its empty columns (in
    the mask before closing) when every piece has the 9:16 to 2:3 shape of a Short and
    they are about the same width. A 16:9 picture with dark bars does not split: the bars
    are narrow and not Short-shaped. Returns ``(x, width)`` pieces, or ``[]``."""
    if h < 100 or w < 1.1 * h:
        return []
    cols = mask[y : y + h, x : x + w].mean(axis=0) < 0.03
    pieces, start = [], None
    for i, empty in enumerate([*cols, True]):
        if not empty and start is None:
            start = i
        elif empty and start is not None:
            pieces.append((x + start, i - start))
            start = None
    pieces = [p for p in pieces if p[1] >= 4]  # specks
    if len(pieces) < 2:
        return []
    widths = [p[1] for p in pieces]
    if all(0.5 <= pw / h <= 0.8 for pw in widths) and max(widths) <= 1.25 * min(widths):
        return pieces
    return []


def _snap_to_grid(thumbs: list[list[float]], tol: int = 12, reach: int = 80) -> list[list[float]]:
    """Align thumbnails to grid columns.

    In a grid, thumbnails in one column have the same width. Column left edges and the
    typical size come from the certain thumbnails; thumbnails cut short by a dark edge or
    merged with a neighbour are snapped to that alignment. Doubtful candidates that do not
    snap to any column are dropped.
    """
    good = [t for t in thumbs if t[4] >= GOOD_FILL]
    if len(good) < 2:
        return [t for t in thumbs if t[4] > 0]
    w_med = float(np.median([t[2] for t in good]))
    h_med = float(np.median([t[3] for t in good]))
    cols: list[float] = []
    for t in sorted(good, key=lambda t: t[0]):
        if not cols or t[0] - cols[-1] > tol:
            cols.append(t[0])
    # Infer columns without a certain thumbnail from the regular spacing
    filled: list[float] = []
    for a, b in pairwise(cols):
        filled.append(a)
        k = round((b - a) / (w_med + 16))
        if k >= 2 and abs((b - a) / k - (w_med + 16)) < 0.1 * w_med:
            filled += [int(a + (b - a) * i / k) for i in range(1, k)]
    cols = filled + cols[-1:]
    out = []
    for x, y, w, h, fill in thumbs:
        snapped = False
        if fill < 0.9 or abs(w - w_med) > 0.04 * w_med:
            near = [c for c in cols if abs(c - x) <= reach]
            ok_size = abs(h - h_med) <= 0.35 * h_med and (fill > 0 or w >= 0.6 * w_med)
            if near and ok_size:
                c = min(near, key=lambda c: abs(c - x))
                x, w, snapped = c, int(w_med), True
                if h < h_med and h_med - h <= 0.1 * h_med:  # cut bottom edge; never shorten
                    h = int(h_med)
        if fill < 0 and not snapped:
            continue
        out.append([x, y, w, h, abs(fill)])
    # Do not count one thumbnail twice (drop the smaller one if inside another)
    uniq: list[list[float]] = []
    for t in sorted(out, key=lambda t: -t[2] * t[3]):
        cx, cy = t[0] + t[2] / 2, t[1] + t[3] / 2
        if not any(u[0] <= cx <= u[0] + u[2] and u[1] <= cy <= u[1] + u[3] for u in uniq):
            uniq.append(t)
    return uniq


def detect_cards(
    shot: np.ndarray,
    min_w: int = 140,
    min_h: int = 75,
    top_ignore: int = 100,
    max_y: int | None = None,
    mask: np.ndarray | None = None,
    diff: np.ndarray | None = None,
) -> list[Target]:
    """Video cards in a screenshot, as ``Target(kind="card")``.

    ``top_ignore``: height of the browser tab/address bar. ``max_y``: top of the taskbar.
    Only fully visible cards are returned (the user asked: "only the videos that are complete").
    """
    sh, sw = shot.shape[:2]
    if diff is None:
        diff = bg_diff(shot)
    if mask is None:
        mask = content_mask(shot, diff=diff)
    bottom = max_y or sh

    def prep(mk: np.ndarray) -> np.ndarray:
        mk = mk.copy()
        mk[:top_ignore] = 0
        if max_y:
            mk[max_y:] = 0  # keep the taskbar from joining the bottom row of cards
        return mk

    m = prep(mask)
    thumbs = [[*t, False] for t in _find_thumbnails(m, sw, sh, min_w, min_h)]
    # Second pass with a hard threshold: faint background tints (YouTube's ambient light
    # around the player, the grey hover background of a card) join thumbnails to each other
    # or to the player. This pass only adds thumbnails the first pass missed.
    m_hi = prep(content_mask(shot, thr=HARD_THR, diff=diff))
    for t in _find_thumbnails(m_hi, sw, sh, min_w, min_h):
        cx, cy = t[0] + t[2] / 2, t[1] + t[3] / 2
        if not any(u[0] <= cx <= u[0] + u[2] and u[1] <= cy <= u[1] + u[3] for u in thumbs):
            thumbs.append([*t, True])
    hard = [(t[0] + t[2] / 2, t[1] + t[3] / 2) for t in thumbs if t[5]]
    snapped = _snap_to_grid([t[:5] for t in thumbs])
    # Thumbnails touching the top or bottom edge are only partly visible
    snapped = [t for t in snapped if t[1] > top_ignore + 2 and t[1] + t[3] < bottom - 3]

    def text_like(region: np.ndarray) -> bool:  # text is sparse; a neighbouring picture is solid
        return bool(region.size) and 0.02 <= region.mean() <= 0.6

    cards = []
    for x, y, w, h, _ in snapped:
        x, y, w, h = int(x), int(y), int(w), int(h)
        # Around a hard-pass thumbnail the background is tinted: look for text in the hard mask
        mk = m_hi if any(x <= cx <= x + w and y <= cy <= y + h for cx, cy in hard) else m
        right = mk[y : y + h // 2, x + w + 6 : min(x + w + 200, sw)]
        left, top, rgt, bot = x, y, x + w, y + h
        # Text on the right means a list (watch-page sidebar). In a grid the right neighbour
        # is another thumbnail, which must not be mistaken for text even when dark.
        thumb_right = any(x + w < t[0] <= x + w + 40 and t[1] < y + h and t[1] + t[3] > y for t in snapped)
        if not (text_like(right) and not thumb_right):
            e = _text_extent(mk, x, x + w, y + h + 4, 1, 110)  # title (2 lines) + channel line
            if e is not None:
                if e >= bottom - 8 and bottom - (y + h) < 50:
                    continue  # title cut off at the bottom of the screen: half a card
                bot = e + 4
        else:
            cols = mk[y : y + h, x + w + 4 : min(x + w + 600, sw)].mean(axis=0) > 0.01
            last, gap = None, 0
            for i, filled in enumerate(cols):  # after a 15 px gap comes something else (scrollbar)
                if filled:
                    last, gap = i, 0
                elif last is not None:
                    gap += 1
                    if gap > 15:
                        break
            if last is not None:
                rgt = x + w + 4 + last + 4
        cards.append(
            Target(left, top, rgt, int(min(bot, max_y or sh)), CARD, "", click=(x + w / 2, y + h / 2))
        )
    return cards


def visible(t: Target, mask: np.ndarray, min_fill: float = 0.003, min_px: int = 40) -> bool:
    """Is the element really on screen? Hidden elements cover plain background.

    The fill threshold is low on purpose: a Google suggestion row is wide but its text is
    short (~1 % filled).
    """
    x0, y0 = max(t.left, 0), max(t.top, 0)
    x1, y1 = min(t.right, mask.shape[1]), min(t.bottom, mask.shape[0])
    if x1 - x0 < 2 or y1 - y0 < 2:
        return False
    n = int(mask[y0:y1, x0:x1].sum())
    # Live test 25: the X closing a pop-up got no frame. A thin 12 px X has fewer than 40
    # visible pixels, so small elements need only 15 % of their area.
    area = (x1 - x0) * (y1 - y0)
    return n >= min(min_px, 0.15 * area) and n >= min_fill * area


def is_window_control(t: Target) -> bool:
    """Minimise / maximise / CLOSE in a title bar: selecting one by mistake closes the browser."""
    return t.top < 60 and t.name.strip().lower() in WINDOW_CONTROLS


ROW_KINDS = frozenset({"list_item", "tree_item"})
ROW_CHILD_SHARE = 0.4  # a row stays a block while its children cover less than this of it


def page_elements(
    elements: list[Target], sw: int, bottom: int, min_side: int = 10, max_area: float = 0.35
) -> list[Target]:
    """The menu blocks of a page: the visible clickable *leaves*.

    * Elements covering a large part of the screen (page or player containers) are not blocks.
    * Containers holding another element are dropped and their children kept - except a list
      row whose children are small (a chat in WhatsApp with its menu arrow: live test 41,
      "I could not select a chat"); the smaller block wins where they overlap.
    * An unnamed box lying over named elements (an empty frame) is dropped.
    * Near-identical boxes count once.
    """
    els = [
        t
        for t in elements
        if t.w >= min_side
        and t.h >= min_side
        and t.top < bottom
        and t.area <= max_area * sw * bottom
        and not is_window_control(t)
    ]

    def inside_frac(o: Target, t: Target) -> float:  # how much of o lies inside t
        iw = min(o.right, t.right) - max(o.left, t.left)
        ih = min(o.bottom, t.bottom) - max(o.top, t.top)
        return max(iw, 0) * max(ih, 0) / max(o.area, 1)

    leaves = []
    for t in els:
        kids = [o for o in els if o is not t and o.area < 0.8 * t.area and inside_frac(o, t) >= 0.85]
        has_child = bool(kids) and not (
            t.kind in ROW_KINDS and sum(o.area for o in kids) < ROW_CHILD_SHARE * t.area
        )
        covered = sum(inside_frac(t, o) for o in els if o is not t and o.name and o.area < 2 * t.area)
        if not has_child and not (not t.name.strip() and covered >= 0.5):
            leaves.append(t)
    out: list[Target] = []
    for t in sorted(leaves, key=lambda t: t.area):
        if not any(abs(t.cx - o.cx) < 8 and abs(t.cy - o.cy) < 8 for o in out):
            out.append(t)
    return out


CARD_CONTROLS = frozenset({"button"})


def build_units(
    uia_targets: list[Target], shot: np.ndarray, max_y: int | None = None
) -> tuple[list[Target], list[Target]]:
    """Cards found in the screenshot, plus the visible UIA elements that are not part of a card.

    A card takes the longest link name inside it (shown on screen only).
    """
    diff = bg_diff(shot)
    mask = content_mask(shot, diff=diff)
    cards = detect_cards(shot, max_y=max_y, mask=mask, diff=diff)
    for c in cards:
        names = [
            t.name
            for t in uia_targets
            if c.contains(t.cx, t.cy) and t.kind == "link" and t.name and t.h <= 80 and visible(t, mask)
        ]
        if names:
            c.name = max(names, key=len)
    # Buttons drawn over a card stay elements of their own: live test 37 could not reach the
    # comment button of a Short, nor the X of Google's image viewer, which lie on the picture.
    rest = [
        t
        for t in uia_targets
        if visible(t, mask)
        and (t.kind in CARD_CONTROLS or not any(c.contains(t.cx, t.cy, pad=4) for c in cards))
    ]
    return cards, rest
