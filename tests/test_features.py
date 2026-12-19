import numpy as np
import pytest

from gaze_mouse.tracking import features
from synthetic import face_landmarks


def test_feature_vector_has_one_value_per_name(rng):
    f = features.extract(face_landmarks(0.5, 0.5, rng), 1280, 720)
    assert f.shape == (len(features.FEATURE_NAMES),)
    assert np.all(np.isfinite(f))


def test_iris_position_follows_horizontal_gaze(rng):
    hx = features.FEATURE_NAMES.index("r_hx")
    left = features.extract(face_landmarks(0.1, 0.5, rng, noise=0), 1280, 720)[hx]
    right = features.extract(face_landmarks(0.9, 0.5, rng, noise=0), 1280, 720)[hx]
    assert right - left == pytest.approx(0.3 * 0.8, abs=0.01)


def test_iris_position_follows_vertical_gaze(rng):
    vy = features.FEATURE_NAMES.index("l_vy")
    up = features.extract(face_landmarks(0.5, 0.1, rng, noise=0), 1280, 720)[vy]
    down = features.extract(face_landmarks(0.5, 0.9, rng, noise=0), 1280, 720)[vy]
    assert down > up


def test_eye_openness_drops_when_blinking(rng):
    open_ = features.eye_openness(features.extract(face_landmarks(0.5, 0.5, rng), 1280, 720))
    closed = features.eye_openness(features.extract(face_landmarks(0.5, 0.5, rng, blink=True), 1280, 720))
    assert open_ > 0.2
    assert closed < 0.4 * open_


def test_features_do_not_depend_on_image_resolution(rng):
    lm = face_landmarks(0.3, 0.7, rng, noise=0)
    a = features.extract(lm, 1280, 720)
    b = features.extract(lm, 640, 360)
    eye_part = slice(0, 10)  # eye features are ratios, independent of pixel size
    np.testing.assert_allclose(a[eye_part], b[eye_part], rtol=1e-6)
