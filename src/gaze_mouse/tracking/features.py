"""Gaze features from MediaPipe Face Mesh landmarks (478 points, ``refine_landmarks=True``).

The features fall into two groups:

* **eye** - where the iris sits relative to the eye corners and lids, and how open the eye is;
* **head** - where the head is in the image, how far it is, and its approximate rotation.

Eye features say *where the eye is pointing*, head features say *where the face is turned*;
the gaze model combines both to predict the point on the screen.
"""

from __future__ import annotations

import numpy as np

R_EYE = {
    "outer": 33,
    "inner": 133,
    "top": 159,
    "bottom": 145,
    "iris": 468,
    "ear": (33, 160, 158, 133, 153, 144),
}
L_EYE = {
    "outer": 263,
    "inner": 362,
    "top": 386,
    "bottom": 374,
    "iris": 473,
    "ear": (362, 385, 387, 263, 373, 380),
}
NOSE_TIP = 1
N_LANDMARKS = 478

FEATURE_NAMES = [
    "r_hx", "r_vy", "r_top", "r_bot", "r_ear",
    "l_hx", "l_vy", "l_top", "l_bot", "l_ear",
    "head_x", "head_y", "head_scale", "yaw", "pitch", "roll",
]  # fmt: skip
EAR_INDEX = (FEATURE_NAMES.index("r_ear"), FEATURE_NAMES.index("l_ear"))


def _eye(p: np.ndarray, eye: dict) -> list[float]:
    a, b = p[eye["outer"]], p[eye["inner"]]
    left, right = (a, b) if a[0] < b[0] else (b, a)
    width = np.linalg.norm(right - left) + 1e-6
    mid = (left + right) / 2
    iris = p[eye["iris"]]
    e = [p[i] for i in eye["ear"]]
    ear = (np.linalg.norm(e[1] - e[5]) + np.linalg.norm(e[2] - e[4])) / (
        2 * np.linalg.norm(e[0] - e[3]) + 1e-6
    )
    return [
        (iris[0] - left[0]) / width,  # horizontal: 0 = left corner .. 1 = right corner
        (iris[1] - mid[1]) / width,  # vertical, relative to the line between the corners
        (iris[1] - p[eye["top"]][1]) / width,  # distance to the upper lid
        (p[eye["bottom"]][1] - iris[1]) / width,  # distance to the lower lid
        ear,  # eye aspect ratio (openness)
    ]


def eye_openness(features: np.ndarray) -> float:
    """Mean eye aspect ratio of both eyes, read from a feature vector."""
    return float((features[EAR_INDEX[0]] + features[EAR_INDEX[1]]) / 2)


def extract(landmarks: np.ndarray, w: int, h: int) -> np.ndarray:
    """``landmarks``: (478, 3) normalised MediaPipe points -> feature vector (``len(FEATURE_NAMES)``)."""
    p = landmarks[:, :2] * (w, h)
    r_out, l_out = p[R_EYE["outer"]], p[L_EYE["outer"]]
    iod = np.linalg.norm(l_out - r_out) + 1e-6  # distance between the outer eye corners
    eyes_mid = (r_out + l_out) / 2
    nose = p[NOSE_TIP]
    head = [
        eyes_mid[0] / w,
        eyes_mid[1] / h,  # head position in the image
        iod / w,  # distance to the camera (bigger = closer)
        (nose[0] - eyes_mid[0]) / iod,  # left-right turn (yaw) approximation
        (nose[1] - eyes_mid[1]) / iod,  # up-down tilt (pitch) approximation
        np.arctan2(l_out[1] - r_out[1], l_out[0] - r_out[0]),  # sideways tilt (roll)
    ]
    return np.array(_eye(p, R_EYE) + _eye(p, L_EYE) + head, dtype=np.float64)
