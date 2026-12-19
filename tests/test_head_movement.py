"""Live test 18: a 2 cm change of sitting position moved the cursor by 12 cm.

The synthetic face behaves like a real one: when the head moves, the eye turns the other way
to keep looking at the same point, and during calibration the head nods a little towards
each dot. These tests show why the head phase of the calibration is needed.
"""

import numpy as np
import pytest

from gaze_mouse.collect import HEAD_DOTS, HEAD_TEST_DOTS, build_phases
from gaze_mouse.config import PostureConfig
from gaze_mouse.tracking import model as gaze_model
from gaze_mouse.tracking.features import FEATURE_NAMES
from gaze_mouse.tracking.posture import PostureMonitor, head_change
from synthetic import calibration_recording, face_landmarks


def recordings(tmp_path, rng, head_phase, n=2):
    out = []
    for i in range(n):
        p = tmp_path / f"calib_{head_phase}_{i}.npz"
        calibration_recording(p, rng, nod=0.06, head_phase=head_phase)
        out.append(gaze_model.load_recording(p))
    return out


def test_head_phase_makes_the_gaze_robust_to_head_movement(tmp_path, rng):
    with_head = recordings(tmp_path, rng, head_phase=True)
    without = recordings(tmp_path, rng, head_phase=False)
    m_with = gaze_model.train(with_head)
    m_without = gaze_model.train(without)
    r = with_head[0]  # evaluate both models on the same moving-head dots
    err_with = gaze_model.median_error_cm(m_with, r, r.head_test)
    err_without = gaze_model.median_error_cm(m_without, r, r.head_test)
    still = gaze_model.median_error_cm(m_with, r, r.test)
    print(f"moving head: {err_without:.2f} cm without the head phase, {err_with:.2f} cm with it")
    assert err_with < 0.5 * err_without
    assert err_with < 3 * still  # moving the head costs little accuracy


def test_old_recordings_have_no_head_phase(tmp_path, rng):
    (old,) = recordings(tmp_path, rng, head_phase=False, n=1)
    assert not old.has_head_phase
    q = gaze_model.evaluate(gaze_model.train([old]), old)
    assert q["head_cm"] is None and q["still_cm"] is not None


def test_head_test_dots_are_never_trained_on(tmp_path, rng):
    (r,) = recordings(tmp_path, rng, head_phase=True, n=1)
    assert r.has_head_phase
    assert not (r.train & r.head_test).any()


def test_calibration_recording_has_the_head_phase():
    phases = build_phases()
    names = [p[0] for p in phases]
    assert names.count("head") == len(HEAD_DOTS) - HEAD_TEST_DOTS
    assert names.count("head_test") == HEAD_TEST_DOTS
    assert names.index("head") > names.index("pursuit")  # after the still-head training data
    total = sum(p[2] for p in phases)
    assert total < 150  # the whole recording stays around 2 minutes


# ------------------------------------------------------------------ posture monitor
def feats(rng, head=(0.0, 0.0)):
    from gaze_mouse.tracking.features import extract

    return extract(face_landmarks(0.5, 0.5, rng, noise=0, head=head), 1280, 720)


def test_head_change_in_cm(rng):
    ref = feats(rng)
    # synthetic face: eye corners 0.2 of the image apart = 9 cm -> image width 45 cm
    shift, dist = head_change(ref, feats(rng, head=(0.02, 0.0)))
    assert shift == pytest.approx(0.9, abs=0.05)
    assert dist == pytest.approx(0.0, abs=0.01)
    shift, _ = head_change(ref, feats(rng, head=(0.0, 0.08)))
    assert shift == pytest.approx(0.08 * 45 * 720 / 1280, abs=0.05)


def run(monitor, rng, head, seconds, t0):
    f = feats(rng, head)
    t, changed = t0, False
    for _ in range(int(seconds * 30)):
        t += 1 / 30
        changed = monitor.update(t, f)
    return changed, t


def test_a_lasting_change_of_position_is_noticed(rng):
    m = PostureMonitor(feats(rng), PostureConfig(max_shift_cm=2.0, hold_s=3.0))
    changed, t = run(m, rng, (0.0, 0.0), 5, 0)
    assert not changed
    changed, t = run(m, rng, (0.0, 0.1), 2.5, t)  # 2.5 cm lower, not long enough yet
    assert not changed
    changed, t = run(m, rng, (0.0, 0.1), 1.0, t)
    assert changed


def test_a_short_stretch_is_ignored(rng):
    m = PostureMonitor(feats(rng))
    changed, t = run(m, rng, (0.08, 0.1), 1.5, 0)
    changed, t = run(m, rng, (0.0, 0.0), 2.0, t)
    changed, t = run(m, rng, (0.08, 0.1), 1.5, t)
    assert not changed


def test_sitting_back_clears_the_warning(rng):
    m = PostureMonitor(feats(rng))
    changed, t = run(m, rng, (0.0, 0.1), 4, 0)
    assert changed
    changed, t = run(m, rng, (0.0, 0.0), 1.5, t)
    assert not changed


def test_leaning_closer_is_noticed(rng):
    ref = feats(rng)
    closer = ref.copy()
    closer[FEATURE_NAMES.index("head_scale")] *= 1.15
    m = PostureMonitor(ref)
    t = 0.0
    for _ in range(4 * 30):
        t += 1 / 30
        changed = m.update(t, closer)
    assert changed


def test_reset_takes_the_new_position(rng):
    m = PostureMonitor(feats(rng))
    run(m, rng, (0.0, 0.1), 4, 0)
    m.reset(feats(rng, (0.0, 0.1)))
    changed, _ = run(m, rng, (0.0, 0.1), 4, 10)
    assert not changed
    assert np.isfinite(m.reference).all()
