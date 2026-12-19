"""Training and loading the personal gaze model.

The model maps the 16 eye/head features to a normalised screen point. A linear ridge
regression on standardised features was the most robust choice in experiment 03:
polynomial and kernel models overfit the small calibration sets.

Training uses every calibration recording of a profile (``calib_*.npz``). Recordings
from different days and sitting positions make the model robust to head movement
(experiment 07), and so does the ``head`` phase, in which the user moves the head while
keeping the eyes on a dot. Without it the model confuses the small nods towards a dot
with the gaze itself: live test 18 measured a 12 cm cursor jump for a 2 cm head movement.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import joblib
import numpy as np
from sklearn.linear_model import RidgeCV
from sklearn.pipeline import Pipeline, make_pipeline
from sklearn.preprocessing import StandardScaler

from . import features

PURSUIT_LAG_FRAMES = 3  # the eye follows a moving dot ~0.1 s behind
ALPHAS = np.logspace(-4, 2, 13)


@dataclass
class Recording:
    """One calibration recording, turned into features and labels."""

    name: str
    X: np.ndarray  # (n, 16) features
    Y: np.ndarray  # (n, 2) dot position
    Y_train: np.ndarray  # Y with the pursuit lag compensated
    point_id: np.ndarray
    train: np.ndarray  # masks
    grid: np.ndarray
    test: np.ndarray  # still head, dots never trained on
    head_test: np.ndarray  # moving head, dots never trained on (empty in old recordings)
    open_level: float  # typical eye openness with eyes open
    screen_cm: np.ndarray  # screen size in cm (to convert normalised errors)

    @property
    def has_head_phase(self) -> bool:
        return bool(self.head_test.any())


def load_recording(path: str | Path) -> Recording:
    d = np.load(path)
    w, h = int(d["frame_w"]), int(d["frame_h"])
    X = np.stack([features.extract(lm, w, h) for lm in d["lm"]])
    phase, settled = d["phase"], d["settled"]
    Y = np.stack([d["tx"], d["ty"]], axis=1)
    ear = (X[:, features.EAR_INDEX[0]] + X[:, features.EAR_INDEX[1]]) / 2
    open_level = float(np.median(ear[(phase == "grid") & settled]))
    eyes_open = ear > 0.75 * open_level
    Y_train = Y.copy()
    pur = np.where(phase == "pursuit")[0]
    Y_train[pur[PURSUIT_LAG_FRAMES:]] = Y[pur[:-PURSUIT_LAG_FRAMES]]
    pursuit = np.zeros(len(phase), bool)
    pursuit[pur[PURSUIT_LAG_FRAMES:]] = True
    sw, sh = d["screen_px"]
    mm_w = float(d["screen_mm"][0]) or sw / 3.78  # unknown size: assume 96 dpi
    px_per_cm = sw / (mm_w / 10)
    return Recording(
        name=Path(path).name,
        X=X,
        Y=Y,
        Y_train=Y_train,
        point_id=d["point_id"],
        train=((((phase == "grid") | (phase == "head")) & settled) | pursuit) & eyes_open,
        grid=(phase == "grid") & settled & eyes_open,
        test=(phase == "test") & settled & eyes_open,
        head_test=(phase == "head_test") & settled & eyes_open,
        open_level=open_level,
        screen_cm=np.array([sw, sh]) / px_per_cm,
    )


def new_model() -> Pipeline:
    return make_pipeline(StandardScaler(), RidgeCV(alphas=ALPHAS))


def train(recordings: list[Recording]) -> Pipeline:
    return new_model().fit(
        np.vstack([r.X[r.train] for r in recordings]),
        np.vstack([r.Y_train[r.train] for r in recordings]),
    )


def median_error_cm(model: Pipeline, r: Recording, mask: np.ndarray) -> float | None:
    """Median distance between prediction and dot, in cm, over the frames in ``mask``."""
    if not mask.any():
        return None
    err = (model.predict(r.X[mask]) - r.Y[mask]) * r.screen_cm
    return float(np.median(np.linalg.norm(err, axis=1)))


def evaluate(model: Pipeline, r: Recording) -> dict[str, float | None]:
    """Error on the recording's held-out dots: with a still head and with a moving head."""
    return {"still_cm": median_error_cm(model, r, r.test), "head_cm": median_error_cm(model, r, r.head_test)}


def save(model: Pipeline, recordings: list[Recording], path: str | Path) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(
        {
            "model": model,
            "feature_names": features.FEATURE_NAMES,
            "open_level": float(np.median([r.open_level for r in recordings])),
            "sessions": [r.name for r in recordings],
        },
        path,
    )


@dataclass
class GazeModel:
    model: Pipeline
    open_level: float

    def predict(self, feats: np.ndarray) -> np.ndarray:
        """Feature vector -> normalised screen point (x, y) in [0, 1] (may overshoot)."""
        return self.model.predict(feats[None])[0]


def load(path: str | Path) -> GazeModel:
    bundle = joblib.load(path)
    if list(bundle.get("feature_names", features.FEATURE_NAMES)) != features.FEATURE_NAMES:
        raise ValueError("the model was trained with different features; run 'gaze-mouse train' again")
    return GazeModel(bundle["model"], float(bundle["open_level"]))
