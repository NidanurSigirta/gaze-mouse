import numpy as np
import pytest

from gaze_mouse.tracking import features
from gaze_mouse.tracking import model as gaze_model
from synthetic import calibration_recording, face_landmarks


@pytest.fixture
def recordings(tmp_path, rng):
    paths = []
    for i in range(2):
        p = tmp_path / f"calib_{i}.npz"
        calibration_recording(p, rng)
        paths.append(p)
    return [gaze_model.load_recording(p) for p in paths]


def test_load_recording_masks(recordings):
    r = recordings[0]
    assert r.X.shape[1] == len(features.FEATURE_NAMES)
    assert r.train.any() and r.test.any()
    assert not (r.train & r.test).any()  # test dots are never trained on
    assert r.open_level > 0.2
    assert r.screen_cm[0] == pytest.approx(34.4, abs=0.1)


def test_trained_model_predicts_unseen_dots(recordings, rng):
    m = gaze_model.train(recordings)
    r = recordings[0]
    err_cm = np.linalg.norm((m.predict(r.X[r.test]) - r.Y[r.test]) * r.screen_cm, axis=1)
    assert np.median(err_cm) < 1.0


def test_save_and_load_round_trip(recordings, tmp_path, rng):
    path = tmp_path / "model" / "gaze_model.joblib"
    gaze_model.save(gaze_model.train(recordings), recordings, path)
    loaded = gaze_model.load(path)
    preds = [loaded.predict(features.extract(face_landmarks(0.25, 0.75, rng), 1280, 720)) for _ in range(10)]
    x, y = np.median(preds, axis=0)
    assert abs(x - 0.25) < 0.05 and abs(y - 0.75) < 0.05
    assert loaded.open_level == pytest.approx(np.median([r.open_level for r in recordings]))


def test_load_rejects_a_model_with_other_features(tmp_path, recordings):
    import joblib

    path = tmp_path / "old.joblib"
    joblib.dump({"model": None, "feature_names": ["a", "b"], "open_level": 0.3}, path)
    with pytest.raises(ValueError, match="different features"):
        gaze_model.load(path)
