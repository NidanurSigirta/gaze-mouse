"""All tunable parameters in one place.

Every value here was chosen from a measurement or from feedback in a live test.
The reasoning behind each choice is documented in ``docs/DESIGN.md``; the short
comments below only say what each value controls.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class CursorConfig:
    """How the on-screen cursor follows the gaze (see ``tracking.filters``)."""

    radius_px: float = 100.0  # gaze jitter inside this radius does not move the cursor
    window: int = 8  # frames in the median filter
    break_frames: int = 8  # frames outside the radius before the cursor jumps (~0.27 s)
    drift: float = 0.01  # slow pull towards the gaze while locked
    glide: float = 0.12  # cursor slides to a new point instead of jumping (~0.9 s)
    menu_lookback_s: float = 0.12  # the menu opens where the gaze was just before the eyes closed
    reopen_hold_s: float = 0.25  # cursor stays still this long after the eyes reopen
    action_hold_s: float = 0.8  # cursor stays still this long after an action


@dataclass(frozen=True)
class DwellConfig:
    """Selection by looking at an item and waiting."""

    select_s: float = 2.0  # look this long at a block to select it
    scroll_s: float = 1.5  # scroll buttons are used repeatedly, so they are a bit faster
    key_s: float = 1.3  # keyboard keys: 2 s per letter is too slow for typing
    break_s: float = 0.3  # a glance away shorter than this does not reset the timer
    menu_grace_s: float = 1.5  # time to read the menu before anything can be selected
    keyboard_grace_s: float = 1.0
    key_pause_s: float = 0.35  # short pause after each key
    timeout_s: float = 30.0  # menu closes by itself if nothing is selected
    menu_radius_px: float = 70.0  # stabiliser radius while the menu is open
    menu_window: int = 6
    menu_break_frames: int = 3
    # The item being dwelt on extends by this fraction of its size, so the ring does not restart
    # when the gaze drifts into the neighbouring key (live test 25)
    sticky_frac: float = 0.5
    sticky_max_px: float = 80.0


@dataclass(frozen=True)
class MenuConfig:
    """Block menu layout and the zoom decision."""

    focus_zoom: float = 1.6  # small targets: the area around the gaze is magnified this much
    big_target_cm: float = 2.5  # a looked-at target at least this big (video card) is not magnified
    big_reach_cm: float = 3.0  # a big target this close to the gaze: no zoom (gaze error, test 19)
    grid_min_cards: int = 3  # gaze anywhere inside a grid of this many cards: no zoom (test 20)
    card_page_min_cards: int = 2  # a lone card does not stop the zoom (test 24)
    outside_cards_cm: float = 1.5  # gaze this far outside the cards' area: zoom there (test 28)
    double_click_explorer: bool = True  # File Explorer opens files and folders on a double click
    tile_max_screen_frac: float = 0.15  # a bigger link is a page section, not a product tile
    recheck_before_click: bool = True  # skip the click if the element vanished (test 21)
    volume_steps: int = 5  # media-key presses per "Volume +/-" selection (2 % each)
    look_pad_cm: float = 0.4  # gaze counts as "on" a target within this padding
    look_reach_cm: float = 1.5  # otherwise the nearest target within this distance
    taskbar_reach_cm: float = 0.3  # gaze this close to the taskbar opens the taskbar menu
    taskbar_apps_max_x: float = 0.80  # taskbar buttons right of this fraction are the system tray
    hit_tolerance_px: float = 70.0  # gaze next to a small block still selects the nearest one
    scroll_steps: int = 4
    scroll_step_pause_s: float = 0.08
    mouse_nudge_wait_s: float = 0.15  # video players show their controls after the mouse moves


@dataclass(frozen=True)
class LearningConfig:
    """Self-correcting calibration: learn the systematic offset from each selection."""

    gain: float = 0.25  # fraction of the measured offset applied per selection
    max_step_cm: float = 1.0
    # Only learn from small blocks: on big ones (video cards, the action buttons) the eye looks
    # anywhere. Live test 20 learned from taskbar and action buttons until the cursor sat 6.4 cm
    # too high; 5 cm and no limit on the total were too permissive.
    max_block_cm: float = 3.0
    max_total_cm: float = 2.0  # never move further than this from the session calibration
    min_samples: int = 15


@dataclass(frozen=True)
class CalibrationConfig:
    """Nine-point calibration at the start of each session."""

    point_s: float = 1.5
    settle_s: float = 0.6
    retry_above_cm: float = 3.0  # repeat once if the measured error is worse than this
    max_tries: int = 2
    min_points: int = 6
    blink_ear: float = 0.18  # frames with eye openness below this are skipped
    intro_s: float = 2.0  # "look at the dots" before the first dot
    # A recalibration starts right after the eyes were closed, unexpectedly for the user: in live
    # test 19 the first attempt failed both times (14 and 10 cm), the retry worked (4.1, 3.0 cm).
    recalibration_intro_s: float = 4.0


@dataclass(frozen=True)
class PostureConfig:
    """When the head has moved too far from where it was at the session calibration, the menu
    offers a "recalibrate" button (live test 18). Live test 19: starting the recalibration on the
    next eye closure instead of the menu surprised the user, so it is a choice in the menu now."""

    # Replayed on the last 6 sessions: 2 cm / 3 s flags 5 % of the good session of 16 Dec and
    # the bad start of live test 18; 1.5 cm / 2 s also flagged 15 % of the good session.
    max_shift_cm: float = 2.0  # head movement parallel to the screen (2 cm moved the cursor 12 cm)
    max_distance_change: float = 0.10  # 10 % closer to or farther from the camera
    hold_s: float = 3.0  # only a lasting change counts, not a short stretch
    back_s: float = 1.0  # head back in place this long: the warning goes away


@dataclass(frozen=True)
class Config:
    cursor: CursorConfig = field(default_factory=CursorConfig)
    dwell: DwellConfig = field(default_factory=DwellConfig)
    menu: MenuConfig = field(default_factory=MenuConfig)
    learning: LearningConfig = field(default_factory=LearningConfig)
    calibration: CalibrationConfig = field(default_factory=CalibrationConfig)
    posture: PostureConfig = field(default_factory=PostureConfig)
    language: str = "tr"


DEFAULT = Config()
