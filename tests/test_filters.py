import itertools
import math

import numpy as np

from gaze_mouse.tracking.filters import FixationStabilizer, OneEuro2D


def test_stabilizer_holds_still_under_jitter(rng):
    f = FixationStabilizer(radius=100, window=8, break_frames=8)
    out = [f(500 + rng.normal(0, 30), 400 + rng.normal(0, 30)) for _ in range(90)]
    steps = [math.dist(a, b) for a, b in itertools.pairwise(out)]
    assert max(steps) < 3  # px per frame while fixating
    assert math.dist(out[-1], (500, 400)) < 40


def test_stabilizer_follows_a_real_gaze_jump():
    f = FixationStabilizer(radius=100, window=8, break_frames=8)
    for _ in range(30):
        f(500, 400)
    frames_until_jump = next(n for n in range(30) if math.dist(f(1200, 700), (1200, 700)) < 1)
    assert 7 <= frames_until_jump <= 15  # waits ~break_frames: a glance does not move it


def test_short_glance_does_not_move_the_cursor():
    f = FixationStabilizer(radius=100, window=8, break_frames=8)
    for _ in range(30):
        f(500, 400)
    for _ in range(5):  # 5 frames ~ 0.17 s look elsewhere
        f(1200, 700)
    out = None
    for _ in range(10):
        out = f(500, 400)
    assert math.dist(out, (500, 400)) < 1


def test_glide_moves_smoothly():
    f = FixationStabilizer(radius=50, window=1, break_frames=1, glide=0.2)
    f(0, 0)
    xs = [f(1000, 0)[0] for _ in range(20)]
    assert all(b > a for a, b in itertools.pairwise(xs))  # monotonic, no jump
    assert xs[0] < 300
    assert xs[-1] > 950


def test_reset_forgets_the_anchor():
    f = FixationStabilizer()
    f(100, 100)
    f.reset()
    assert f(900, 900) == (900, 900)


def test_one_euro_reduces_noise(rng):
    f = OneEuro2D(min_cutoff=0.4, beta=0.005)
    raw = 500 + rng.normal(0, 30, 300)
    out = np.array([f(x, 0, i / 30)[0] for i, x in enumerate(raw)])
    assert out[50:].std() < raw[50:].std() / 2


def _reaction_time(fps: float) -> float:
    """Seconds until the cursor has covered 90 % of a 1000 px gaze jump."""
    f = FixationStabilizer(radius=100, window=8, break_frames=8, glide=0.12)
    t = 0.0
    while t < 1:
        f(0, 0, t)
        t += 1 / fps
    start = t
    while f(1000, 0, t)[0] < 900:
        t += 1 / fps
    return t - start


def test_the_cursor_is_as_fast_with_a_slow_camera():
    """Live test 36: at 16 fps the cursor took twice as long, because frames were counted."""
    normal, slow = _reaction_time(31), _reaction_time(16)
    assert 0.8 < normal < 1.1
    assert abs(slow - normal) < 0.15


def test_menu_stabiliser_counts_frames():
    """In the menu a slow camera means a longer median, not a noisier one (live test 39)."""
    f = FixationStabilizer(radius=70, window=6, break_frames=3, time_based=False)
    for i in range(6):
        f(500 + (40 if i % 2 else -40), 500, i / 16)  # 16 fps: the timestamps are ignored
    assert len(f.buf) == 6
