"""Dwell selection, frame by frame at 30 fps."""

import numpy as np

from gaze_mouse.interaction.dwell import DwellSelector

FPS = 30
GAZE = np.zeros(2)


def run(sel, hits, t0=0.0, need=2.0):
    """Feed one hit per frame; return (time of selection, selected index) or (None, None)."""
    t = t0
    for h in hits:
        t += 1 / FPS
        s = sel.update(h, t, GAZE, lambda i: need)
        if s.selected is not None:
            return round(t - t0, 2), s.selected
    return None, None


def frames(item, seconds):
    return [item] * round(seconds * FPS)


def test_selects_after_the_dwell_time():
    sel = DwellSelector()
    sel.reset(0.0, grace=0.0)
    t, idx = run(sel, frames(3, 3))
    assert idx == 3
    assert abs(t - 2.0) < 0.05


def test_nothing_is_selected_during_the_reading_grace():
    sel = DwellSelector()
    sel.reset(0.0, grace=1.5)
    t, idx = run(sel, frames(0, 4))
    assert idx == 0
    assert abs(t - 3.5) < 0.05  # 1.5 s grace + 2 s dwell


def test_browsing_between_items_selects_nothing():
    sel = DwellSelector()
    sel.reset(0.0, grace=0.0)
    hits = (frames(0, 1.2) + frames(1, 1.2) + frames(2, 1.2)) * 3
    assert run(sel, hits) == (None, None)


def test_a_short_glance_away_does_not_reset_the_timer():
    sel = DwellSelector(break_s=0.3)
    sel.reset(0.0, grace=0.0)
    hits = frames(0, 1.0) + frames(None, 0.2) + frames(0, 1.5)
    t, idx = run(sel, hits)
    assert idx == 0
    assert t < 2.3


def test_a_long_look_away_resets_the_timer():
    sel = DwellSelector(break_s=0.3)
    sel.reset(0.0, grace=0.0)
    hits = frames(0, 1.5) + frames(None, 0.5) + frames(0, 1.0)
    assert run(sel, hits) == (None, None)


def test_blocked_item_needs_the_eyes_to_move_away_first():
    """After a key is typed, staring at it must not type it again and again."""
    sel = DwellSelector()
    sel.reset(0.0, grace=0.0, blocked=5)
    assert run(sel, frames(5, 4)) == (None, None)
    _t, idx = run(sel, frames(6, 0.2) + frames(5, 3), t0=4.0)
    assert idx == 5


def test_pause_freezes_the_timer_during_a_blink():
    sel = DwellSelector()
    sel.reset(0.0, grace=0.0)
    run(sel, frames(0, 1.5))
    t = 1.5
    for _ in range(9):  # 0.3 s blink
        t += 1 / FPS
        sel.pause(1 / FPS, t)
    state = sel.update(0, t + 1 / FPS, GAZE, lambda i: 2.0)
    assert 0.7 < state.progress < 0.8  # the blink time was not counted


def test_samples_are_collected_while_dwelling():
    sel = DwellSelector()
    sel.reset(0.0, grace=0.0)
    run(sel, frames(1, 1.0))
    assert len(sel.samples) >= 25


def test_items_can_need_different_times():
    sel = DwellSelector()
    sel.reset(0.0, grace=0.0)
    t = 0.0
    for _ in range(round(1.5 * FPS)):
        t += 1 / FPS
        s = sel.update(2, t, GAZE, lambda i: 1.3 if i == 2 else 2.0)
        if s.selected is not None:
            break
    assert abs(t - 1.3) < 0.05
