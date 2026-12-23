"""Card detection on synthetic pages laid out like YouTube."""

import numpy as np
import pytest

from gaze_mouse.targets import vision
from gaze_mouse.targets.target import CARD, Target
from synthetic import blank, shorts_row, sidebar_list, text_lines, thumbnail, youtube_grid


def centres(cards):
    return sorted((round(c.click[0]), round(c.click[1])) for c in cards)


def expected(thumbs):
    return sorted((round(x + w / 2), round(y + h / 2)) for x, y, w, h in thumbs)


def test_background_is_the_most_frequent_colour(rng):
    shot, _ = youtube_grid(rng)
    assert np.all(np.abs(vision.page_background(shot) - 15) <= 8)


def test_home_page_grid_finds_every_card(rng):
    shot, thumbs = youtube_grid(rng, cols=3, rows=2)
    cards = vision.detect_cards(shot, max_y=1020)
    assert len(cards) == 6
    assert all(c.kind == CARD for c in cards)
    assert centres(cards) == expected(thumbs)


def test_card_includes_the_title_below_the_thumbnail(rng):
    shot, thumbs = youtube_grid(rng, cols=1, rows=1)
    (card,) = vision.detect_cards(shot, max_y=1020)
    x, y, w, h = thumbs[0]
    assert card.top == y
    assert card.bottom > y + h + 30  # two title lines
    assert card.left == x and card.right == x + w


@pytest.mark.parametrize(
    "y0, what_is_cut",
    [(430, "title of the second row runs under the taskbar"), (520, "second row of thumbnails")],
)
def test_half_visible_row_is_left_out(rng, y0, what_is_cut):
    """The user: "only the videos that are complete". The second row is cut by the taskbar."""
    shot, thumbs = youtube_grid(rng, cols=3, rows=2, y0=y0, row_gap=110)
    cards = vision.detect_cards(shot, max_y=1020)
    assert centres(cards) == expected(thumbs[:3]), what_is_cut


def test_cards_separated_by_a_narrow_gap_stay_separate(rng):
    """Channel shelves have only ~8 px between cards (live test 11)."""
    shot, _thumbs = youtube_grid(rng, cols=4, rows=1, tw=380, th=214, gap_x=8)
    cards = vision.detect_cards(shot, max_y=1020)
    assert len(cards) == 4


def test_dark_thumbnail_is_found_through_the_grid(rng):
    shot, thumbs = youtube_grid(rng, cols=3, rows=2, dark={(0, 1)})
    cards = vision.detect_cards(shot, max_y=1020)
    assert expected(thumbs[1:2])[0] in centres(cards)


def test_each_short_is_its_own_card(rng):
    """Live test 10: of 5 Shorts only 3 were framed, and two in one frame."""
    shot, thumbs = shorts_row(rng, n=5)
    cards = vision.detect_cards(shot, max_y=1020)
    assert centres(cards) == expected(thumbs)


@pytest.mark.parametrize("gap", [3, 4, 6])
def test_shorts_shelf_in_the_sidebar_is_split(rng, gap):
    """Live test 21: three Shorts ~4 px apart above the watch-page sidebar were one block."""
    shot, _ = sidebar_list(rng, n=2, y0=640)
    thumbs = []
    for i in range(3):
        x = 1364 + i * (166 + gap)
        thumbnail(shot, x, 160, 166, 240, rng)
        text_lines(shot, x, 412, 150, n=2)
        thumbs.append((x, 160, 166, 240))
    cards = vision.detect_cards(shot, max_y=1020)
    for c in expected(thumbs):
        assert c in centres(cards)
    assert all(c.w < 250 for c in cards if c.top < 400)


def test_sidebar_list_takes_the_title_on_the_right(rng):
    shot, _thumbs = sidebar_list(rng, n=4)
    cards = vision.detect_cards(shot, max_y=1020)
    assert len(cards) == 4
    for c in cards:
        assert c.left == 1364
        assert c.right > 1364 + 300 + 60  # title text to the right of the thumbnail
        assert c.h < 200  # not merged with the next row


def test_empty_page_has_no_cards():
    assert vision.detect_cards(blank(), max_y=1020) == []


def test_visible_rejects_hidden_elements(rng):
    shot, thumbs = youtube_grid(rng, cols=1, rows=1)
    mask = vision.content_mask(shot)
    x, y, w, h = thumbs[0]
    assert vision.visible(Target(x, y, x + w, y + h, "link"), mask)
    # An element of the previous page, still reported by the browser, over empty background
    assert not vision.visible(Target(1500, 600, 1800, 700, "link"), mask)


def test_small_popup_close_x_is_a_block():
    """Live test 25: the 12 px X of a pop-up ("first order discount") got no frame."""
    import cv2

    shot = blank()
    shot[300:700, 600:1300] = 250  # white pop-up
    cv2.line(shot, (1262, 322), (1272, 332), (60, 60, 60), 1)
    cv2.line(shot, (1262, 332), (1272, 322), (60, 60, 60), 1)
    x = Target(1261, 321, 1273, 333, "button", "")
    mask = vision.content_mask(shot)
    assert vision.visible(x, mask)
    assert vision.page_elements([x], 1920, 1020) == [x]


def test_window_close_button_is_never_a_block():
    close = Target(1860, 0, 1920, 40, "button", "Kapat")
    assert vision.is_window_control(close)
    assert vision.page_elements([close], 1920, 1020) == []


def test_page_elements_keep_leaves_not_containers():
    container = Target(100, 100, 700, 400, "list_item", "results")
    rows = [Target(110, 110 + 60 * i, 690, 160 + 60 * i, "link", f"row {i}") for i in range(4)]
    leaves = vision.page_elements([container, *rows], 1920, 1020)
    assert container not in leaves
    assert len(leaves) == 4


def test_page_elements_drop_screen_sized_containers():
    page = Target(0, 0, 1900, 1000, "button", "player")
    assert vision.page_elements([page], 1920, 1020) == []


def test_page_elements_drop_an_unnamed_frame_over_named_items():
    frame = Target(100, 100, 700, 220, "list_item", "")
    items = [Target(105, 105, 695, 160, "link", "a"), Target(105, 162, 695, 215, "link", "b")]
    leaves = vision.page_elements([frame, *items], 1920, 1020)
    assert frame not in leaves


def test_build_units_names_cards_and_removes_their_parts(rng):
    shot, thumbs = youtube_grid(rng, cols=1, rows=1)
    x, y, w, h = thumbs[0]
    title = Target(x, y + h + 12, x + w, y + h + 50, "link", "A video title")
    button = Target(1500, 50, 1540, 90, "button", "menu")
    shot[50:90, 1500:1540] = 200  # the button is visible
    cards, rest = vision.build_units([title, button], shot, max_y=1020)
    assert len(cards) == 1
    assert cards[0].name == "A video title"
    assert rest == [button]
    # A button drawn on the picture (a Short's comment button) stays an element of its own
    on_card = Target(x + w - 60, y + 40, x + w - 10, y + 90, "button", "comments")
    shot[y + 40 : y + 90, x + w - 60 : x + w - 10] = 230
    _, rest = vision.build_units([title, on_card], shot, max_y=1020)
    assert rest == [on_card]


@pytest.mark.parametrize("thr", [vision.CONTENT_THR, vision.HARD_THR])
def test_content_mask_thresholds(rng, thr):
    shot = blank()
    shot[100:200, 100:200] = 15 + thr + 5
    shot[300:400, 300:400] = 15 + thr - 5
    mask = vision.content_mask(shot, thr=thr)
    assert mask[150, 150] == 1
    assert mask[350, 350] == 0


def test_a_chat_row_with_a_small_button_stays_selectable():
    """Live test 41: WhatsApp chats could not be selected - each row holds a small menu arrow,
    so the row counted as a container and only the arrow was offered."""
    chat = Target(0, 100, 500, 172, "list_item", "chat")
    arrow = Target(460, 140, 490, 165, "button", "menu")
    rows = vision.page_elements([chat, arrow], 1920, 1040)
    assert chat in rows and arrow in rows
    # A row made of big cells is still split into its cells
    cells = [Target(0, 100, 250, 172, "button", "a"), Target(250, 100, 500, 172, "button", "b")]
    assert chat not in vision.page_elements([chat, *cells], 1920, 1040)
