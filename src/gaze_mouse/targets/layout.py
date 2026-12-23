"""Choosing what the block menu shows.

Given everything clickable on the screen and where the user was looking, decide

* which elements become blocks, and
* whether the menu shows the whole screen or a magnified area around the gaze.

The rule (from the user, live test 16): *big things stay as they are, small things get
magnified*. On YouTube a click anywhere on a large video card opens it, so the home page
must not be magnified; the player's settings button or a comment's reply link are small
and need magnifying.

This module is pure: no screen, camera or Windows calls, so it is fully unit-tested.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ..config import MenuConfig
from . import vision
from .target import TEXT_INPUT_KINDS, Target, nearest

TILE_KINDS = frozenset({"link", "list_item"})  # a big one is a product / article tile

Rect = tuple[int, int, int, int]


@dataclass(frozen=True)
class Screen:
    width: int
    height: int
    px_per_cm: float
    work_bottom: int  # top edge of the taskbar (= height if there is no taskbar)

    @property
    def has_taskbar(self) -> bool:
        return self.work_bottom < self.height


@dataclass
class MenuPlan:
    blocks: list[Target]
    zoom: Rect | None  # None = whole screen
    cards: int  # number of video cards found in the screenshot
    visible: int  # number of visible UIA elements
    taskbar: bool


def on_taskbar(screen: Screen, y: float, cfg: MenuConfig) -> bool:
    return screen.has_taskbar and y >= screen.work_bottom - cfg.taskbar_reach_cm * screen.px_per_cm


def zoom_region(screen: Screen, x: float, y: float, view_aspect: float, cfg: MenuConfig, y_max: int) -> Rect:
    """Area around the gaze shown magnified ``cfg.focus_zoom`` times, with the menu's aspect."""
    zw = screen.width / cfg.focus_zoom
    zh = zw / view_aspect
    zx0 = int(np.clip(x - zw / 2, 0, screen.width - zw))
    zy0 = int(np.clip(y - zh / 2, 0, max(y_max - zh, 0)))
    return zx0, zy0, int(zx0 + zw), int(min(zy0 + zh, y_max))


def looked_at(pool: list[Target], x: float, y: float, screen: Screen, cfg: MenuConfig) -> Target | None:
    """The element the user was looking at: the smallest one under the gaze (with a little
    padding for the gaze error), otherwise the nearest one within reach."""
    pad = cfg.look_pad_cm * screen.px_per_cm
    under = [t for t in pool if t.contains(x, y, pad)]
    if under:
        return min(under, key=lambda t: t.area)
    near = nearest(pool, x, y, k=1, max_dist=cfg.look_reach_cm * screen.px_per_cm)
    return near[0] if near else None


def _bounds(targets: list[Target]) -> Rect:
    return (
        min(t.left for t in targets),
        min(t.top for t in targets),
        max(t.right for t in targets),
        max(t.bottom for t in targets),
    )


def _inside(rect: Rect, x: float, y: float, pad: float) -> bool:
    return rect[0] - pad <= x <= rect[2] + pad and rect[1] - pad <= y <= rect[3] + pad


def plan_taskbar(
    found: list[Target], x: float, y: float, screen: Screen, view_aspect: float, cfg: MenuConfig
):
    """Taskbar: only the app buttons, magnified. The system tray (network, sound, clock)
    is never offered: a wrong selection there changes system settings."""
    apps = [
        t for t in found if t.top >= screen.work_bottom - 4 and t.cx < cfg.taskbar_apps_max_x * screen.width
    ]
    zoom = zoom_region(screen, x, y, view_aspect, cfg, screen.height)
    return MenuPlan(apps, zoom, cards=0, visible=len(apps), taskbar=True)


ROW_KINDS = frozenset({"list_item", "tree_item"})


def drop_cell_fields(elements: list[Target]) -> list[Target]:
    """Text fields inside a list row are the row's cells, not search boxes.

    Live test 30: File Explorer shows every file name as an edit field inside the file's list
    item. Being the innermost element, the name was offered and selecting it opened the eye
    keyboard instead of the file. Such fields are dropped, so the row itself is the block."""
    rows = [t for t in elements if t.kind in ROW_KINDS]
    return [
        t
        for t in elements
        if t.kind not in TEXT_INPUT_KINDS or not any(r.contains(t.cx, t.cy) and r.area > t.area for r in rows)
    ]


def plan_page(
    cards: list[Target],
    elements: list[Target],
    x: float,
    y: float,
    screen: Screen,
    view_aspect: float,
    cfg: MenuConfig,
) -> MenuPlan:
    """Page: decide the zoom by the size of the looked-at element."""
    elements = drop_cell_fields(elements)
    leaves = vision.page_elements(elements, screen.width, screen.work_bottom)
    big_px = cfg.big_target_cm * screen.px_per_cm

    def is_big(t: Target) -> bool:
        return min(t.w, t.h) >= big_px

    pool = cards + leaves
    target = looked_at(pool, x, y, screen, cfg)
    # The gaze is 3-5 cm off on a bad day, so "the smallest element under the gaze" is often a
    # channel link next to the video the user wanted. Live test 19: all 5 menus magnified next
    # to video cards were closed unused; all 4 whole-screen ones led to a selection. So a big
    # target within the gaze error wins.
    reach = cfg.big_reach_cm * screen.px_per_cm
    big_near = any(is_big(t) and t.distance(x, y) <= reach for t in pool)
    # Live test 20: "I told you not to magnify the YouTube home page" - the gaze fell in the gap
    # between two rows of cards. Anywhere inside a grid of cards is the card page.
    # A single column (the watch page's sidebar) is not a grid: the player controls next to it
    # must still be magnified (live test 15).
    # Live test 25 (a flower shop): "it's a page like YouTube, but it still magnified". Product
    # pictures are square, so the screenshot finds no video cards - but every product is a big
    # link in the accessibility tree. Big elements count as cards for the page decision.
    # A product link usually contains small buttons (favourite, add to cart), so it is not a
    # leaf: big links and list items are taken from all elements, the innermost one of a nest.
    max_area = cfg.tile_max_screen_frac * screen.width * screen.height
    links = [t for t in elements if t.kind in TILE_KINDS and is_big(t) and t.area <= max_area]
    links = [
        t for t in links if not any(o is not t and t.contains(o.cx, o.cy) and o.area < t.area for o in links)
    ]
    links = [t for t in links if not any(c.contains(t.cx, t.cy) for c in cards)]
    tiles = cards + links + [t for t in leaves if is_big(t) and t not in links]
    columns = len({round(c.left / (2 * reach)) for c in tiles})
    in_grid = len(tiles) >= cfg.grid_min_cards and columns >= 2 and _inside(_bounds(tiles), x, y, reach)
    # Live test 24: a lone big card (a channel's featured video, the video player) is not a
    # card page. Showing only it hid the small "Videos" / "Shorts" tabs above it: 5 menus in a
    # row were closed unused. With one card the usual zoom applies (the card stays a block).
    card_page = len(tiles) >= cfg.card_page_min_cards
    # Live test 28 (File Explorer): three big "Recommended" file cards made the whole window a
    # card page, so the folders on the left ("Downloads") were never offered. Gaze clearly
    # outside the area of the cards is not on the card page - unless it is on a big target.
    target_big = target is not None and is_big(target)
    if card_page and not target_big:
        card_page = _inside(_bounds(tiles), x, y, cfg.outside_cards_cm * screen.px_per_cm)
    if card_page and (big_near or in_grid or target_big):
        # Big target (video card, playing preview): whole screen, every big thing is a block.
        # Text fields stay selectable: live test 20 could not reach the search box any more.
        # Live test 37: buttons near the gaze stay selectable too (a Short's like / comment /
        # share column, the X that closes Google's image viewer); where one lies on a card,
        # the smaller block wins (``hit_test``), so the rest of the card still opens the video.
        near_buttons = [
            t for t in leaves if t.kind == "button" and not is_big(t) and t.distance(x, y) <= reach
        ]
        blocks = tiles + [t for t in leaves if t.kind in TEXT_INPUT_KINDS] + near_buttons
        return MenuPlan(blocks, None, len(cards), len(elements), False)
    # Small targets: magnify around the gaze; every element in that area is a block
    zoom = zoom_region(screen, x, y, view_aspect, cfg, screen.work_bottom)
    blocks = [t for t in pool if zoom[0] <= t.cx <= zoom[2] and zoom[1] <= t.cy <= zoom[3]]
    return MenuPlan(blocks, zoom, len(cards), len(elements), False)
