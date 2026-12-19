import pytest

from gaze_mouse.tracking.blink import BlinkDetector

OPEN = 0.30
CLOSED = 0.05
FPS = 30


def feed(det, pattern, t0=0.0):
    """pattern: list of (ear, seconds). Returns the events with their times."""
    t, events = t0, []
    for ear, seconds in pattern:
        for _ in range(round(seconds * FPS)):
            t += 1 / FPS
            e = det.update(t, ear)
            if e:
                events.append(e)
    return events, t


def test_open_eyes_give_no_events():
    det = BlinkDetector(OPEN)
    assert feed(det, [(OPEN, 3.0)])[0] == []


def test_single_natural_blink():
    det = BlinkDetector(OPEN)
    assert feed(det, [(OPEN, 1), (CLOSED, 0.15), (OPEN, 1)])[0] == ["blink"]


def test_double_blink():
    det = BlinkDetector(OPEN)
    events, _ = feed(det, [(OPEN, 1), (CLOSED, 0.15), (OPEN, 0.2), (CLOSED, 0.15), (OPEN, 1)])
    assert events == ["blink", "double"]


def test_two_blinks_far_apart_are_not_a_double_blink():
    det = BlinkDetector(OPEN)
    events, _ = feed(det, [(OPEN, 1), (CLOSED, 0.15), (OPEN, 1.5), (CLOSED, 0.15), (OPEN, 1)])
    assert events == ["blink", "blink"]


@pytest.mark.parametrize("seconds", [0.7, 1.0, 1.4])
def test_long_closure_opens_the_menu(seconds):
    det = BlinkDetector(OPEN)
    assert feed(det, [(OPEN, 1), (CLOSED, seconds), (OPEN, 0.5)])[0] == ["long"]


def test_very_long_closure_is_ignored():
    """Resting the eyes for several seconds must not trigger anything."""
    det = BlinkDetector(OPEN)
    assert feed(det, [(OPEN, 1), (CLOSED, 3.0), (OPEN, 0.5)])[0] == []


def test_shallow_squint_is_not_a_blink():
    det = BlinkDetector(OPEN)
    squint = OPEN * 0.5  # below the close threshold but not deep
    assert feed(det, [(OPEN, 1), (squint, 0.2), (OPEN, 1)])[0] == []


def test_eyes_closing_fires_before_closed():
    det = BlinkDetector(OPEN)
    assert det.eyes_closing(OPEN * 0.65)
    assert not det.eyes_closing(OPEN * 0.9)


def test_open_level_adapts_slowly():
    det = BlinkDetector(OPEN)
    feed(det, [(OPEN * 1.1, 10)])
    assert OPEN < det.open_level < OPEN * 1.1
