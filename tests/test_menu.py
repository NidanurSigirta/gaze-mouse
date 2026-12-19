import numpy as np
import pytest

from gaze_mouse.targets.target import Target
from gaze_mouse.ui.menu import ACTIONS, VOLUME_KINDS, BlockMenu, MenuItem, hit_test, view_rect
from synthetic import blank

SW, SH = 1920, 1080


def make_menu(blocks, zoom=None, lang="tr"):
    return BlockMenu(SW, SH, (960, 540), blocks, blank(), zoom_region=zoom, lang=lang)


def test_action_buttons_are_always_there():
    m = make_menu([])
    assert [it.kind for it in m.items] == list(ACTIONS)
    assert [it.label for it in m.items] == ["Yukarı", "Aşağı", "Geri", "Konuş", "Kapat"]
    assert [it.label for it in make_menu([], lang="en").items] == ["Up", "Down", "Back", "Talk", "Close"]


def test_action_buttons_are_big_enough_for_the_eyes():
    px_per_cm = 55.8
    for it in make_menu([]).items:
        x0, y0, x1, y1 = it.rect
        assert min(x1 - x0, y1 - y0) / px_per_cm > 3.3  # 5 buttons (4 cm before Talk was added)


def test_recalibrate_button_keeps_the_buttons_big():
    m = BlockMenu(SW, SH, (960, 540), [], blank(), offer_recalibration=True)
    assert [it.kind for it in m.items] == ["recalibrate", *ACTIONS]
    assert m.items[0].label == "Ayarla"
    for it in m.items:
        x0, y0, x1, y1 = it.rect
        assert min(x1 - x0, y1 - y0) / 55.8 > 2.6  # still as big as the keyboard keys (2.6 cm)


def test_taskbar_tiles_are_big_and_named():
    """Live test 20: taskbar buttons (~1 cm) were too small even magnified."""
    apps = [
        Target(600 + 56 * i, 1024, 656 + 56 * i, 1076, "button", f"App {i} - 2 windows") for i in range(16)
    ]
    m = BlockMenu(SW, SH, (900, 1050), apps, blank(), zoom_region=(0, 0, 10, 10), tiles=True)
    tiles = [it for it in m.items if it.kind == "target"]
    assert [it.target for it in tiles] == apps  # same order as on the taskbar
    vx0, vy0, vx1, vy1 = view_rect(SW, SH)
    for it in tiles:
        x0, y0, x1, y1 = it.rect
        assert min(x1 - x0, y1 - y0) / 55.8 > 3.5
        assert vx0 <= x0 and x1 <= vx1 and vy0 <= y0 and y1 <= vy1
    assert not m.zoomed
    assert [it.kind for it in m.items[len(tiles) :]] == list(VOLUME_KINDS + ACTIONS)
    volume = [it for it in m.items if it.kind in VOLUME_KINDS]
    assert [it.label for it in volume] == ["Ses +", "Ses -", "Sessiz"]
    assert all(min(it.rect[2] - it.rect[0], it.rect[3] - it.rect[1]) / 55.8 > 3.5 for it in volume)


def test_blocks_are_mapped_into_the_page_area():
    t = Target(100, 100, 500, 400, "card")
    m = make_menu([t])
    item = m.items[0]
    vx0, vy0, vx1, vy1 = view_rect(SW, SH)
    x0, y0, x1, y1 = item.rect
    assert vx0 <= x0 < x1 <= vx1 and vy0 <= y0 < y1 <= vy1
    assert item.target is t
    # whole-screen view scales down; aspect is kept
    assert (x1 - x0) / (y1 - y0) == pytest.approx(400 / 300, rel=0.02)


def test_zoom_magnifies_blocks():
    t = Target(900, 500, 940, 540, "button")
    whole = make_menu([t]).items[0]
    zoomed = make_menu([t], zoom=(600, 300, 1800, 975)).items[0]
    assert zoomed.area > 2 * whole.area


def test_tiny_blocks_are_dropped():
    assert len(make_menu([Target(10, 10, 14, 13, "button")]).items) == len(ACTIONS)


def test_hit_prefers_the_smallest_nested_item_then_the_nearest():
    items = [
        MenuItem((0, 0, 400, 400), "target"),
        MenuItem((100, 100, 150, 150), "target"),
        MenuItem((600, 0, 700, 100), "target"),
    ]
    assert hit_test(items, 120, 120, 70) == 1
    assert hit_test(items, 300, 300, 70) == 0
    assert hit_test(items, 560, 50, 70) == 2  # 40 px left of the third item
    assert hit_test(items, 500, 600, 70) is None


def test_render_highlights_without_changing_the_base():
    m = make_menu([Target(100, 100, 500, 400, "card")])
    before = m.base.copy()
    img = m.render(highlight=0, progress=0.5)
    assert img.shape == (SH, SW, 3)
    assert not np.array_equal(img, m.base)
    np.testing.assert_array_equal(m.base, before)
