"""End-to-end interaction with a simulated user: no camera, no screen, no Windows.

The simulated gaze has the noise of a real session (~0.8 % of the screen per frame).
"""

import json

import numpy as np
import pytest

from fakes import FakeDesktop, FakeDisplay
from gaze_mouse.interaction.controller import Controller
from gaze_mouse.targets.target import Target
from gaze_mouse.tracking.correction import SessionCorrection
from gaze_mouse.ui.keyboard import GazeKeyboard
from gaze_mouse.ui.talk import TalkBoard
from synthetic import blank, youtube_grid

FPS = 30
SEARCH_BOX = Target(600, 240, 1300, 300, "combobox", "Search")


class User:
    def __init__(self, ctl, seed=1):
        self.ctl, self.t = ctl, 100.0
        self.rng = np.random.default_rng(seed)

    def _frame(self, x, y, event=None, closing=False, paused=False):
        self.t += 1 / FPS
        size = np.array([1919, 1079])
        g = np.array([x, y]) / size + self.rng.normal(0, 0.008, 2)
        self.ctl.step(self.t, g, event, closing, paused)

    def look(self, x, y, seconds, paused=False):
        for _ in range(round(seconds * FPS)):
            self._frame(x, y, paused=paused)

    def look_at_item(self, kind=None, label=None, seconds=4.0):
        """Look at a menu/keyboard item by kind or label until it is selected (or time runs out)."""
        it = next(
            i
            for i in self.ctl.menu.items
            if (kind is None or i.kind == kind) and (label is None or i.label == label)
        )
        end = self.t + seconds
        menu = self.ctl.menu
        while self.t < end and self.ctl.menu is menu and self.ctl.mode == "menu":
            self._frame(*it.center)
            if isinstance(menu, GazeKeyboard) and self._typed_changed(menu):
                break

    def _typed_changed(self, menu):
        changed = menu.text != getattr(self, "_last_text", "")
        self._last_text = menu.text
        return changed

    def close_eyes(self, x, y, seconds=0.7):
        """A long eye closure while looking at (x, y): opens the menu there."""
        self.look(x, y, 1.0)
        for _ in range(round(seconds * FPS)):
            self._frame(x, y, closing=True)
        self._frame(x, y, event="long")


def setup(screen, shot=None, targets=(SEARCH_BOX,)):
    shot = blank() if shot is None else shot
    for t in targets:  # visible on the page
        shot[t.top : t.bottom, t.left : t.right] = np.maximum(shot[t.top : t.bottom, t.left : t.right], 70)
    desktop, display = FakeDesktop(shot, list(targets)), FakeDisplay()
    ctl = Controller(screen, desktop, display, SessionCorrection())
    return ctl, desktop, display, User(ctl)


def test_cursor_follows_the_gaze(screen):
    ctl, desk, _, user = setup(screen)
    user.look(500, 400, 1.0)
    _, x, y = desk.actions("move")[-1]
    assert abs(x - 500) < 60 and abs(y - 400) < 60
    assert ctl.mode == "cursor"


def test_menu_never_opens_by_itself(screen):
    """User feedback: "it should not open independently of me"."""
    ctl, desk, _, user = setup(screen)
    for x, y in [(300, 300), (1500, 800), (960, 540)]:
        user.look(x, y, 3.0)
    assert ctl.mode == "cursor"
    assert desk.captures == []


def test_paused_ignores_the_eyes(screen):
    _ctl, desk, _, user = setup(screen)
    user.look(500, 400, 1.0, paused=True)
    assert desk.actions("move") == []


def test_long_eye_closure_opens_the_menu_where_the_user_looked(screen):
    ctl, desk, display, user = setup(screen)
    user.close_eyes(950, 270)
    assert ctl.mode == "menu"
    ((x, y, taskbar),) = desk.captures
    assert abs(x - 950) < 60 and abs(y - 270) < 60 and not taskbar
    assert display.shown[:2] == ["hide_status", "show"]  # status panel kept out of the screenshot
    assert ctl.menu.zoomed  # a search box is small: magnified


def test_search_with_the_eyes(screen):
    """The goal of the project: select the search box, type, press search."""
    ctl, desk, _, user = setup(screen)
    user.close_eyes(950, 270)
    user.look_at_item(kind="target")
    assert desk.actions("click") == [("click", 950, 270)]
    assert isinstance(ctl.menu, GazeKeyboard)

    for key in ["d", "a", "space", "h", "backspace"]:
        user.look_at_item(label=key) if key not in ("space", "backspace") else user.look_at_item(kind=key)
    assert desk.typed == "da "
    assert ctl.menu.text == "da "

    user.look_at_item(kind="enter")
    assert desk.typed == "da <ENTER>"
    assert ctl.mode == "cursor"
    assert ("focus", 1) in desk.log  # keys were sent to the browser window, not to our window


def test_staring_at_a_key_types_it_only_once(screen):
    ctl, desk, _, user = setup(screen)
    user.close_eyes(950, 270)
    user.look_at_item(kind="target")
    key = next(it for it in ctl.menu.items if it.label == "k")
    user.look(*key.center, 6.0)
    assert desk.typed == "k"


def test_gaze_drifting_into_the_next_key_keeps_the_letter(screen):
    """User feedback: "it keeps sliding until it stops on the letter I want"."""
    ctl, desk, _, user = setup(screen)
    user.close_eyes(950, 270)
    user.look_at_item(kind="target")
    user.look(960, 540, 1.2)  # let the keyboard's grace period pass, not on a letter key
    key = next(it for it in ctl.menu.items if it.label == "k")
    x0, y0, x1, y1 = key.rect
    user.look(*key.center, 0.5)
    user.look(x1 + 0.3 * (x1 - x0), (y0 + y1) / 2, 1.5)  # a third of a key into "l"
    assert desk.typed == "k"


def test_a_deleted_letter_takes_back_what_was_learned_from_it(screen):
    """Seen in use: a wrong key also taught the calibration the wrong way."""
    ctl, desk, _, user = setup(screen)
    user.close_eyes(950, 270)
    user.look_at_item(kind="target")
    user.look(960, 540, 1.2)
    k = next(it for it in ctl.menu.items if it.label == "k")
    x0, y0, x1, y1 = k.rect
    before = ctl.learned.copy()
    user.look(x0 + 0.15 * (x1 - x0), (y0 + y1) / 2, 2.0)  # typed while looking at its edge
    assert desk.typed == "k" and ctl.last_key_step is not None
    assert not np.allclose(ctl.learned, before)
    user._typed_changed(ctl.menu)  # the helper only notices text typed through look_at_item
    user.look(960, 540, 0.6)
    user.look_at_item(kind="backspace")
    assert desk.typed == ""
    # Only what the backspace selection itself taught is left
    bs = next(e for e in reversed(ctl.events) if e.get("kind") == "backspace")["offset_step_cm"]
    bs = np.zeros(2) if bs is None else np.array(bs) * screen.px_per_cm / [screen.width, screen.height]
    assert np.allclose(ctl.learned, before + bs, atol=1e-3)
    assert ctl.last_key_step is None


def test_word_suggestion_completes_the_word(screen):
    """Typing "me" and choosing the suggestion "merhaba" types the rest and a space."""
    ctl, desk, _, user = setup(screen)
    user.close_eyes(950, 270)
    user.look_at_item(kind="target")
    user.look_at_item(label="m")
    user.look(960, 540, 0.6)  # a glance away
    user.look_at_item(label="e")
    user.look(960, 540, 0.6)
    user.look_at_item(label="merhaba")
    assert desk.typed == "merhaba "
    assert ctl.mode == "menu"  # the keyboard stays open for the next word


def open_talk_board(user):
    user.close_eyes(950, 600)
    user.look_at_item(kind="talk")
    assert isinstance(user.ctl.menu, TalkBoard)
    # The board's button under the eyes is blocked until they look away (no accidental pick)
    user.look_at_item(kind="write", seconds=2.0)
    assert isinstance(user.ctl.menu, TalkBoard)
    user.look(700, 300, 0.6)


def test_talk_board_says_a_phrase_once(screen):
    ctl, desk, _, user = setup(screen)
    open_talk_board(user)
    user.look_at_item(label="Susadım")
    assert desk.actions("speak") == [("speak", "Susadım")]  # once, although the eyes stayed there
    assert ctl.mode == "menu" and isinstance(ctl.menu, TalkBoard)  # the board stays open
    assert "Susadım" not in json.dumps(ctl.events, ensure_ascii=False)  # what is said is not logged


def test_background_stays_quiet_until_the_talk_board_is_left(screen):
    """User feedback: "right after the phrase the video sound came back - keep it off until I go
    back to that page"."""
    ctl, desk, _, user = setup(screen)
    open_talk_board(user)
    user.look_at_item(label="Susadım")
    user.look(700, 300, 0.6)
    user.look_at_item(kind="write")  # the talk keyboard is still the talk board
    user.look(960, 300, 0.6)
    user.look_at_item(kind="close")  # back to the board
    assert desk.actions("quiet") == [("quiet", True)]
    user.look(700, 300, 0.6)
    user.look_at_item(kind="close")  # leave the board: the page's sound comes back
    assert desk.actions("quiet") == [("quiet", True), ("quiet", False)]
    assert ctl.mode == "cursor"


def test_help_alarm_rings_until_stopped(screen):
    ctl, desk, _, user = setup(screen)
    open_talk_board(user)
    user.look_at_item(kind="help")
    assert desk.actions("alarm") == [("alarm", True)]
    user.look(960, 300, ctl.cfg.dwell.timeout_s + 5)  # looking elsewhere: no timeout
    assert ctl.mode == "menu" and ctl.menu.alarm
    user.look_at_item(kind="stop")
    assert desk.actions("alarm") == [("alarm", True), ("alarm", False)]
    assert ctl.mode == "menu" and not ctl.menu.alarm


def test_type_and_speak(screen):
    """The talk keyboard says the sentence and sends nothing to the page."""
    ctl, desk, _, user = setup(screen)
    open_talk_board(user)
    user.look_at_item(kind="write")
    assert isinstance(ctl.menu, GazeKeyboard) and ctl.speak_mode
    user.look_at_item(label="s")
    user.look(960, 300, 0.6)
    user.look_at_item(label="u")
    user.look(960, 300, 0.6)
    user.look_at_item(kind="enter")
    assert desk.actions("speak") == [("speak", "su")]
    assert desk.typed == ""  # nothing typed into the page
    assert isinstance(ctl.menu, TalkBoard)


def test_double_letters_need_a_glance_away(screen):
    ctl, desk, _, user = setup(screen)
    user.close_eyes(950, 270)
    user.look_at_item(kind="target")
    user.look_at_item(label="l")
    other = next(it for it in ctl.menu.items if it.label == "p")
    user.look(*other.center, 0.3)
    user.look_at_item(label="l")
    assert desk.typed == "ll"


def test_letter_takes_less_time_than_a_menu_selection(screen):
    ctl, _desk, _, user = setup(screen)
    user.close_eyes(950, 270)
    user.look_at_item(kind="target")
    user.look_at_item(label="a")
    t0 = user.t
    user.look_at_item(label="b")
    assert user.t - t0 < 2.0
    keys = [e for e in ctl.events if e["type"] == "key"]
    assert keys[-1]["kind"] == "char"


def test_keyboard_close_button(screen):
    ctl, desk, _, user = setup(screen)
    user.close_eyes(950, 270)
    user.look_at_item(kind="target")
    user.look_at_item(kind="close")
    assert ctl.mode == "cursor"
    assert desk.typed == ""


@pytest.mark.parametrize("kind, direction", [("scroll_down", "down"), ("scroll_up", "up")])
def test_scroll_once_then_close(screen, kind, direction):
    """Seen in use: scrolling must not repeat by itself; the page must stay readable."""
    ctl, desk, _, user = setup(screen)
    user.close_eyes(950, 270)
    user.look_at_item(kind=kind)
    assert desk.actions("scroll") == [("scroll", direction, 4)]
    assert ctl.mode == "cursor"
    user.look(950, 270, 5)
    assert len(desk.actions("scroll")) == 1


def test_back_focuses_the_page_first(screen):
    """User feedback: "back did nothing" - the key went to our own window."""
    _ctl, desk, _, user = setup(screen)
    user.close_eyes(950, 270)
    user.look_at_item(kind="back")
    i_focus = desk.log.index(("focus", 1))
    i_back = desk.log.index(("back",))
    assert i_focus < i_back


def test_close_button_closes_without_clicking(screen):
    ctl, desk, _, user = setup(screen)
    user.close_eyes(950, 270)
    user.look_at_item(kind="close")
    assert ctl.mode == "cursor"
    assert desk.actions("click") == []


def test_menu_times_out(screen):
    ctl, _desk, _, user = setup(screen)
    user.close_eyes(950, 270)
    user.look(40, 1060, 31)  # looking at nothing selectable
    assert ctl.mode == "cursor"
    assert ctl.events[-1]["how"] == "timeout"


def test_video_card_opens_with_one_selection(screen, rng):
    shot, thumbs = youtube_grid(rng, cols=3, rows=2)
    ctl, desk, _, user = setup(screen, shot, targets=())
    x, y, w, h = thumbs[4]
    cx, cy = x + w / 2, y + h / 2
    user.close_eyes(cx, cy)
    assert not ctl.menu.zoomed  # big targets: whole screen
    cards = [it for it in ctl.menu.items if it.kind == "target"]
    assert len(cards) == 6
    target = next(it for it in cards if it.target.click == (cx, cy))
    user.look(*target.center, 4)
    assert desk.actions("click") == [("click", round(cx), round(cy))]


def test_taskbar_menu(screen):
    app = Target(900, 1024, 950, 1076, "button", "Chrome")
    tray = Target(1700, 1024, 1740, 1076, "button", "Network")
    ctl, desk, _, user = setup(screen, targets=(app, tray))
    user.close_eyes(925, 1050)
    assert desk.captures[0][2] is True
    blocks = [it.target for it in ctl.menu.items if it.kind == "target"]
    assert blocks == [app]


def test_selections_teach_the_calibration_offset(screen):
    """A systematic offset shrinks after a few selections (self-correcting calibration).
    Only small blocks teach: on a big one the eyes rest anywhere, not at the centre."""
    ctl, _desk, _, user = setup(screen, targets=(Target(930, 250, 970, 290, "button", "OK"),))
    b0 = ctl.corr.b.copy()
    user.close_eyes(950, 270)
    item = next(it for it in ctl.menu.items if it.kind == "target")
    cx, cy = item.center
    user.look(cx + 30, cy + 20, 4)  # the user's eyes land a bit right/below the centre
    step = ctl.corr.b - b0
    assert step[0] < 0 and step[1] < 0
    assert np.abs(step * [1920, 1080]).max() <= 55.8  # at most 1 cm per selection


def test_vanished_button_is_not_clicked(screen):
    """Seen in use: the ad ended while the menu was open; clicking where "Skip" had been
    paused the video."""
    skip = Target(930, 250, 1010, 290, "button", "Skip")
    ctl, desk, _, user = setup(screen, targets=(skip,))
    user.close_eyes(970, 270)
    desk.gone.append(skip)
    item = next(it for it in ctl.menu.items if it.kind == "target")
    user.look(*item.center, 4)
    assert desk.actions("click") == []
    assert ctl.mode == "cursor"
    assert ctl.events[-1]["gone"] is True


def test_a_link_that_moved_is_clicked_where_it_is_now(screen):
    """Seen in use: 5 of 9 links were refused as "gone" - the page had only shifted."""
    link = Target(930, 250, 1010, 290, "link", "news")
    ctl, desk, _, user = setup(screen, targets=(link,))
    user.close_eyes(970, 270)
    desk.moved[id(link)] = Target(930, 310, 1010, 350, "link", "news")
    item = next(it for it in ctl.menu.items if it.kind == "target")
    user.look(*item.center, 4)
    assert [a[1:3] for a in desk.actions("click")] == [(970, 330)]
    assert ctl.events[-1]["moved"] is True and "gone" not in ctl.events[-1]


@pytest.mark.parametrize("explorer", [True, False])
def test_files_in_file_explorer_open_with_a_double_click(screen, explorer):
    """User feedback: "the CV did not open" - a click only selects a file in File Explorer."""
    cv = Target(930, 250, 1010, 290, "list_item", "file")  # small: not found as a picture card
    ctl, desk, _, user = setup(screen, targets=(cv,))
    desk.file_explorer = explorer
    user.close_eyes(970, 270)
    item = next(it for it in ctl.menu.items if it.kind == "target")
    user.look(*item.center, 4)
    assert len(desk.actions("double_click" if explorer else "click")) == 1
    assert ctl.events[-1]["double"] is explorer


def test_learned_offset_is_capped(screen):
    """Seen in use: many selections, each pushing 1 cm, moved the cursor 6.4 cm."""
    ctl, _desk, _, user = setup(screen, targets=(Target(930, 250, 970, 290, "button", "OK"),))
    for _ in range(8):
        user.close_eyes(950, 270)
        item = next(it for it in ctl.menu.items if it.kind == "target")
        user.look(item.center[0] + 150, item.center[1] + 150, 4)  # far off, every time
    total_cm = np.abs(ctl.corr.b * [1920, 1080]) / 55.8
    assert total_cm.max() <= 2.0 + 1e-6


def test_volume_tiles_change_the_volume_and_keep_the_menu(screen):
    """User feedback: "I wanted to turn the sound down at the bottom right"."""
    ctl, desk, _, user = setup(screen, targets=(Target(900, 1024, 950, 1076, "button", "Chrome"),))
    user.close_eyes(1800, 1050)  # the system tray side of the taskbar
    down = next(it for it in ctl.menu.items if it.kind == "volume_down")
    user.look(*down.center, 4)
    user.look(*down.center, 4)
    assert desk.actions("volume") == [("volume", "volume_down", 5)] * 2
    assert ctl.mode == "menu"  # still open for another step
    assert desk.actions("click") == []
    mute = next(it for it in ctl.menu.items if it.kind == "volume_mute")
    user.look(*mute.center, 4)
    assert desk.actions("volume")[-1] == ("volume", "volume_mute", 5)


def test_taskbar_does_not_teach_the_offset(screen):
    app = Target(900, 1024, 950, 1076, "button", "Chrome")
    ctl, desk, _, user = setup(screen, targets=(app,))
    user.close_eyes(925, 1050)
    assert ctl.menu.tiles
    item = next(it for it in ctl.menu.items if it.kind == "target")
    user.look(item.center[0] + 30, item.center[1] + 30, 4)
    assert desk.actions("click") == [("click", 925, 1050)]
    np.testing.assert_array_equal(ctl.corr.b, 0)


def test_big_blocks_do_not_teach_the_offset(screen):
    ctl, _desk, _, user = setup(screen)  # the search box is ~20 cm wide in the menu
    user.close_eyes(950, 270)
    item = next(it for it in ctl.menu.items if it.kind == "target")
    user.look(item.center[0] + 200, item.center[1], 4)
    np.testing.assert_array_equal(ctl.corr.b, 0)


def test_recalibration_replaces_the_correction(screen):
    ctl, desk, _, user = setup(screen)
    user.look(500, 400, 1.0)
    new = SessionCorrection()
    new.nudge(np.array([0.1, 0.0]))
    ctl.set_correction(user.t, new, 1.234)
    assert ctl.corr is new
    assert ctl.events[-1] == {"t": user.t, "type": "recalibration", "error_cm": 1.23}
    user.look(500, 400, 2.0)
    _, x, _ = desk.actions("move")[-1]
    assert abs(x - 500) < 60  # the cursor starts fresh at the gaze, no glide from the old spot


def test_menu_offers_recalibration_only_when_asked(screen):
    """Seen in use: the eye closure always opens the menu; recalibrating is a button in it."""
    ctl, desk, _, user = setup(screen)
    user.close_eyes(950, 270)
    assert "recalibrate" not in [it.kind for it in ctl.menu.items]
    user.look_at_item(kind="close")

    ctl.offer_recalibration = True
    user.close_eyes(950, 270)
    assert ctl.mode == "menu"  # the menu, not a calibration
    kinds = [it.kind for it in ctl.menu.items]
    assert kinds[-6:] == ["recalibrate", "scroll_up", "scroll_down", "back", "talk", "close"]
    user.look_at_item(kind="recalibrate")
    assert ctl.recalibration_requested
    assert ctl.mode == "cursor"
    assert desk.actions("click") == []
    ctl.set_correction(user.t, SessionCorrection(), 2.0)
    assert not ctl.recalibration_requested and not ctl.offer_recalibration


def test_no_names_or_typed_text_in_the_log(screen):
    ctl, _desk, _, user = setup(screen)
    user.close_eyes(950, 270)
    user.look_at_item(kind="target")
    for key in "gizli":
        user.look_at_item(label=key)
    user.look_at_item(kind="enter")
    log = json.dumps(ctl.events)
    assert "Search" not in log
    assert "gizli" not in log and '"g"' not in log
    assert {e["type"] for e in ctl.events} == {"menu_open", "select", "keyboard_open", "key"}
