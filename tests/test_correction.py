import numpy as np
import pytest

from gaze_mouse.tracking.correction import SessionCorrection, calibration_points, evaluate


def nine_dots():
    return np.array(calibration_points(seed=1))


def test_identity_when_predictions_are_perfect():
    T = nine_dots()
    c = SessionCorrection().fit(T, T)
    np.testing.assert_allclose(c.A, np.eye(2), atol=1e-9)
    np.testing.assert_allclose(c.b, 0, atol=1e-9)


def test_recovers_shift_and_scale():
    """A new sitting position shifts AND scales the predictions; the affine fit undoes both."""
    T = nine_dots()
    A_true = np.array([[0.8, 0.05], [0.0, 1.2]])
    b_true = np.array([0.1, -0.05])
    P = (np.linalg.inv(A_true) @ (T - b_true).T).T  # predictions that map back onto T
    c = SessionCorrection(lam=1e-6).fit(P, T)
    np.testing.assert_allclose([c(p) for p in P], T, atol=1e-3)


def test_regularisation_keeps_few_points_close_to_identity():
    T = nine_dots()[:3]
    c = SessionCorrection(lam=0.02).fit(T + 0.01, T)
    assert np.abs(c.A - np.eye(2)).max() < 0.1


def test_robust_keep_drops_a_bad_dot(rng):
    T = nine_dots()
    P = T + rng.normal(0, 0.005, T.shape)
    P[4] += (0.25, 0.2)  # the user blinked or looked away at one dot
    keep = SessionCorrection.robust_keep(P, T)
    assert not keep[4]
    assert keep.sum() == 8


def test_robust_keep_keeps_good_data(rng):
    T = nine_dots()
    P = T + rng.normal(0, 0.005, T.shape)
    assert SessionCorrection.robust_keep(P, T).all()


def test_nudge_shifts_the_output():
    c = SessionCorrection()
    c.nudge(np.array([0.01, -0.02]))
    np.testing.assert_allclose(c(np.array([0.5, 0.5])), [0.51, 0.48])


def test_calibration_points_cover_the_screen():
    pts = np.array(calibration_points(margin=0.08, seed=3))
    assert len(pts) == 9
    assert pts.min() == pytest.approx(0.08)
    assert pts.max() == pytest.approx(0.92)
    assert len({tuple(p) for p in pts}) == 9


def test_evaluate_reports_errors_in_cm(rng):
    T = nine_dots()
    P = T + rng.normal(0, 0.01, T.shape)
    q = evaluate(P, T, np.array([34.4, 19.4]))
    assert 0 < q["median_cm"] < 2
    assert q["max_cm"] >= q["median_cm"]
