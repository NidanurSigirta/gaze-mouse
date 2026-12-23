"""The zoom decision: big things stay as they are, small things get magnified."""

import pytest

from gaze_mouse.config import MenuConfig
from gaze_mouse.targets import layout
from gaze_mouse.targets.target import CARD, Target
from gaze_mouse.ui.menu import view_aspect

CFG = MenuConfig()
ASPECT = view_aspect(1920, 1080)


def card(x, y, w=400, h=330):
    return Target(x, y, x + w, y + h, CARD, "video", click=(x + w / 2, y + 110))


def test_looking_at_a_video_card_shows_the_whole_screen(screen):
    cards = [card(120, 160), card(536, 160), card(952, 160)]
    small = [Target(20, 20, 60, 60, "button", "menu")]
    plan = layout.plan_page(cards, small, 700, 300, screen, ASPECT, CFG)
    assert plan.zoom is None
    assert plan.blocks == cards  # small buttons are not blocks in the full view


def test_buttons_on_a_short_and_an_image_viewer_x_stay_selectable(screen):
    """Live test 37: the comment button of a Short and the X closing Google's image viewer
    were never offered - they lie on (or just above) big cards."""
    short = Target(130, 130, 840, 890, CARD, "short")
    side = [
        Target(760, 340 + 117 * i, 830, 410 + 117 * i, "button", n)
        for i, n in enumerate(["like", "comment", "save"])
    ]
    nxt = card(1000, 300)
    plan = layout.plan_page([short, nxt], side, 790, 500, screen, ASPECT, CFG)
    assert plan.zoom is None and short in plan.blocks and all(b in plan.blocks for b in side)
    viewer = [card(150, 235, 150, 115), card(310, 235, 150, 115), Target(500, 235, 1260, 810, CARD, "image")]
    close = Target(1225, 150, 1275, 190, "button", "Close")  # below the browser's own bar
    far = Target(20, 950, 60, 990, "button", "far away")
    plan = layout.plan_page(viewer, [close, far], 1240, 175, screen, ASPECT, CFG)
    assert close in plan.blocks and far not in plan.blocks


def test_small_link_next_to_a_video_does_not_magnify(screen):
    """Live test 19: the gaze landed on a channel link under a video; magnifying hid the video."""
    video = card(120, 160)
    channel = Target(130, 500, 330, 530, "link", "channel")  # just below the card
    plan = layout.plan_page([video, card(536, 160)], [channel], 230, 515, screen, ASPECT, CFG)
    assert plan.zoom is None
    assert video in plan.blocks


def test_lone_big_card_does_not_hide_the_small_tabs(screen):
    """Live test 24, a channel page: one wide featured video under the "Videos" / "Shorts"
    tabs. The gaze fell on the video, the menu showed only it, and the tabs were unreachable."""
    featured = Target(95, 490, 1335, 712, "card")
    tabs = [Target(110 + 130 * i, 395, 220 + 130 * i, 435, "tab", n) for i, n in enumerate("ABCD")]
    plan = layout.plan_page([featured], tabs, 400, 560, screen, ASPECT, CFG)
    assert plan.zoom is not None
    assert all(t in plan.blocks for t in tabs)
    assert featured in plan.blocks


def test_shop_grid_of_product_links_does_not_magnify(screen):
    """Live test 25: product pictures are square, so no video cards are found; the products
    are big links (with a small heart button on each)."""
    products = [
        Target(300 + 330 * c, 250 + 400 * r, 600 + 330 * c, 610 + 400 * r, "link", "p")
        for r in range(2)
        for c in range(4)
    ]
    hearts = [Target(p.right - 50, p.top + 10, p.right - 10, p.top + 50, "button", "fav") for p in products]
    plan = layout.plan_page([], products + hearts, 615, 630, screen, ASPECT, CFG)  # between products
    assert plan.zoom is None
    assert all(p in plan.blocks for p in products)


def test_file_explorer_folders_next_to_big_file_cards(screen):
    """Live test 28: three big "Recommended" file cards made File Explorer a card page, so
    the folders on the left (Downloads) were never offered."""
    files = [Target(480 + 520 * i, 410, 960 + 520 * i, 820, "list_item", "file") for i in range(3)]
    folders = [Target(80, 300 + 70 * i, 300, 350 + 70 * i, "tree_item", "folder") for i in range(8)]
    downloads = folders[6]
    plan = layout.plan_page([], files + folders, downloads.cx, downloads.cy, screen, ASPECT, CFG)
    assert plan.zoom is not None
    assert downloads in plan.blocks
    on_a_file = layout.plan_page([], files + folders, 1240, 600, screen, ASPECT, CFG)
    assert on_a_file.zoom is None and files[1] in on_a_file.blocks  # the cards still work


def test_file_name_fields_are_not_search_boxes(screen):
    """Live test 30: File Explorer exposes each file name as an edit field inside its row;
    selecting it opened the keyboard instead of the file."""
    rows = [Target(500, 600 + 40 * i, 1500, 636 + 40 * i, "list_item", "file") for i in range(5)]
    names = [Target(560, r.top + 4, 900, r.bottom - 4, "edit", "name") for r in rows]
    search = Target(1300, 100, 1700, 140, "edit", "Search")  # a real search box stays
    plan = layout.plan_page([], rows + names + [search], 700, 698, screen, ASPECT, CFG)
    assert not any(b.kind == "edit" and b is not search for b in plan.blocks)
    assert rows[2] in plan.blocks
    assert search in layout.drop_cell_fields(rows + names + [search])


def test_gap_between_card_rows_does_not_magnify(screen):
    """Live test 20: "I told you not to magnify the YouTube home page"."""
    grid = [card(120 + 416 * c, 160 + 440 * r) for r in range(2) for c in range(3)]
    small = [Target(700, 515, 760, 545, "link", "chip")]  # something small between the rows
    plan = layout.plan_page(grid, small, 730, 530, screen, ASPECT, CFG)
    assert plan.zoom is None


def test_search_box_stays_selectable_on_the_card_page(screen):
    """Live test 20: without zoom the search box was not a block, so no keyboard."""
    grid = [card(120 + 416 * c, 260 + 440 * r) for r in range(2) for c in range(3)]
    search = Target(600, 20, 1300, 60, "combobox", "Search")
    icon = Target(20, 20, 60, 60, "button", "menu")
    plan = layout.plan_page(grid, [search, icon], 700, 400, screen, ASPECT, CFG)
    assert plan.zoom is None
    assert search in plan.blocks
    assert icon not in plan.blocks


def test_sidebar_column_is_not_a_grid(screen):
    """The watch page: the player's controls left of the sidebar must still magnify."""
    sidebar = [Target(1364, 100 + 110 * i, 1880, 200 + 110 * i, "card") for i in range(5)]
    controls = [Target(150 + 50 * i, 700, 190 + 50 * i, 740, "button", f"c{i}") for i in range(5)]
    plan = layout.plan_page(sidebar, controls, 250, 720, screen, ASPECT, CFG)
    assert plan.zoom is not None


def test_far_away_video_does_not_stop_the_zoom(screen):
    video = card(120, 160)
    controls = [Target(1500 + 50 * i, 900, 1540 + 50 * i, 940, "button", f"c{i}") for i in range(3)]
    plan = layout.plan_page([video], controls, 1550, 920, screen, ASPECT, CFG)
    assert plan.zoom is not None


def test_looking_at_small_controls_magnifies_the_area(screen):
    """Live test 15: the player's settings and subtitles buttons could not be pressed."""
    controls = [Target(1500 + 50 * i, 900, 1540 + 50 * i, 940, "button", f"c{i}") for i in range(5)]
    far = Target(100, 100, 140, 140, "button", "far away")
    plan = layout.plan_page([], [*controls, far], 1600, 920, screen, ASPECT, CFG)
    assert plan.zoom is not None
    zx0, zy0, zx1, zy1 = plan.zoom
    assert zx0 <= 1600 <= zx1 and zy0 <= 920 <= zy1
    assert (zx1 - zx0) == pytest.approx(1920 / CFG.focus_zoom, abs=1)
    blocks = {id(b) for b in plan.blocks}
    assert {id(c) for c in controls} <= blocks
    assert id(far) not in blocks
    assert zy1 <= screen.work_bottom  # the magnified area never includes the taskbar


def test_zoom_region_keeps_the_menu_aspect_and_stays_on_screen(screen):
    for x, y in [(0, 0), (1919, 1019), (960, 500)]:
        zx0, zy0, zx1, zy1 = layout.zoom_region(screen, x, y, ASPECT, CFG, screen.work_bottom)
        assert 0 <= zx0 < zx1 <= 1920
        assert 0 <= zy0 < zy1 <= screen.work_bottom
        assert (zx1 - zx0) / (zy1 - zy0) == pytest.approx(ASPECT, rel=0.02)


def test_looked_at_prefers_the_smallest_element_under_the_gaze(screen):
    big = Target(0, 0, 800, 600, "list_item", "list")
    small = Target(100, 100, 160, 140, "button", "x")
    assert layout.looked_at([big, small], 120, 120, screen, CFG) is small
    assert layout.looked_at([big, small], 700, 500, screen, CFG) is big
    assert layout.looked_at([small], 1500, 900, screen, CFG) is None


def test_taskbar_detection(screen):
    assert layout.on_taskbar(screen, 1050, CFG)
    assert layout.on_taskbar(screen, 1010, CFG)  # within 0.3 cm above it
    assert not layout.on_taskbar(screen, 900, CFG)
    no_taskbar = layout.Screen(1920, 1080, 55.8, 1080)
    assert not layout.on_taskbar(no_taskbar, 1079, CFG)


def test_taskbar_menu_never_offers_the_system_tray(screen):
    """Network, sound and clock live right of ~80 % of the width; a wrong click there
    changes system settings."""
    apps = [Target(700 + 60 * i, 1024, 750 + 60 * i, 1076, "button", f"app{i}") for i in range(8)]
    tray = [Target(1660 + 50 * i, 1024, 1700 + 50 * i, 1076, "button", f"tray{i}") for i in range(4)]
    window_button = Target(100, 200, 200, 240, "button", "in a window")
    plan = layout.plan_taskbar([*apps, *tray, window_button], 900, 1050, screen, ASPECT, CFG)
    assert plan.taskbar
    assert plan.blocks == apps
    assert plan.zoom is not None
