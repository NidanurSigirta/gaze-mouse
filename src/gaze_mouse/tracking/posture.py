"""Noticing that the user now sits differently than at the session calibration.

The 9-dot session correction is fitted for the head position at calibration time. Live
test 18: after the head moved ~2 cm the cursor was 12 cm off and the user could not even
reach the Close button. People who cannot use their hands cannot sit back where they were,
so the program has to notice the change itself and offer a new calibration (a button in the
block menu; see ``ui.menu.RECALIBRATE``).

The head position is measured in cm from the face landmarks: the distance between the
outer eye corners (~9 cm on an adult face) gives the scale of the camera image.
"""

from __future__ import annotations

import numpy as np

from ..config import PostureConfig
from .features import FEATURE_NAMES

HX, HY, HS = (FEATURE_NAMES.index(n) for n in ("head_x", "head_y", "head_scale"))
IOD_CM = 9.0  # outer eye corner distance of an adult face
FRAME_ASPECT = 720 / 1280  # height / width of the camera image


def head_change(reference: np.ndarray, feats: np.ndarray) -> tuple[float, float]:
    """``(shift_cm, distance_change)``: how far the head moved parallel to the screen, and the
    relative change of its distance to the camera (+0.1 = 10 % closer)."""
    cm_per_frame = IOD_CM / reference[HS]
    dx = (feats[HX] - reference[HX]) * cm_per_frame
    dy = (feats[HY] - reference[HY]) * cm_per_frame * FRAME_ASPECT
    return float(np.hypot(dx, dy)), float(feats[HS] / reference[HS] - 1)


class PostureMonitor:
    """``update`` returns True once the head has stayed away from the calibration position
    for ``cfg.hold_s``. Short movements (a glance, a stretch) do not count."""

    def __init__(self, reference: np.ndarray, cfg: PostureConfig | None = None):
        self.cfg = cfg or PostureConfig()
        self.reset(reference)

    def reset(self, reference: np.ndarray) -> None:
        self.reference = np.asarray(reference, dtype=float)
        self.away_since: float | None = None
        self.back_since: float | None = None
        self.changed = False

    def is_away(self, feats: np.ndarray) -> bool:
        shift, dist = head_change(self.reference, feats)
        return shift > self.cfg.max_shift_cm or abs(dist) > self.cfg.max_distance_change

    def update(self, now: float, feats: np.ndarray) -> bool:
        if self.is_away(feats):
            self.back_since = None
            if self.away_since is None:
                self.away_since = now
            if now - self.away_since >= self.cfg.hold_s:
                self.changed = True
        else:
            if self.back_since is None:
                self.back_since = now
            if now - self.back_since >= self.cfg.back_s:  # sat back where it was
                self.away_since = None
                self.changed = False
        return self.changed
