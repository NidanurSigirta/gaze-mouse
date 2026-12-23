"""Per-session correction of the gaze model.

The base model is trained once on long calibration recordings. But every time the
user sits down their head is in a slightly different place, which both *shifts* and
*scales* the predictions (for example, looking down is predicted too high). A plain
offset can only fix the shift.

At the start of each session the user looks at 9 dots for ~15 s. The base model's
predictions are mapped onto the dots with an affine transform (scale + shift + shear).
The transform is regularised towards the identity (ridge), so 9 points cannot overfit.
Leave-one-out gives an honest error estimate for that session.
"""

from __future__ import annotations

import numpy as np

# Pull towards the identity. 0.02 let the scale grow to 1.5x, which also magnified the gaze
# noise. On 33 recorded calibrations 0.3 had a lower leave-one-out error in 24 (mean 2.39 ->
# 2.23 cm) and a smaller largest gain (mean 1.22 -> 1.13).
LAMBDA = 0.3


class SessionCorrection:
    """Maps a base prediction ``p`` (normalised x, y) to ``A @ p + b``."""

    def __init__(self, lam: float = LAMBDA):
        self.lam = lam
        self.A = np.eye(2)
        self.b = np.zeros(2)

    def fit(self, P: np.ndarray, T: np.ndarray) -> SessionCorrection:
        """``P``, ``T``: (n, 2) median base prediction per dot, and the dot position."""
        n = len(P)
        X = np.hstack([P, np.ones((n, 1))])
        reg = np.diag([self.lam, self.lam, 0.0])  # do not penalise the shift
        prior = np.vstack([np.eye(2), np.zeros((1, 2))])  # pull towards the identity
        W = np.linalg.solve(X.T @ X + reg, X.T @ T + reg @ prior)
        self.A, self.b = W[:2].T, W[2]
        return self

    def __call__(self, p: np.ndarray) -> np.ndarray:
        return self.A @ p + self.b

    def nudge(self, step: np.ndarray) -> None:
        """Shift the correction by ``step`` (normalised), used by online offset learning."""
        self.b = self.b + step

    @staticmethod
    def loo_errors(P: np.ndarray, T: np.ndarray, lam: float = LAMBDA) -> np.ndarray:
        """Error at each dot when the correction is fitted without that dot (normalised)."""
        errs = []
        for i in range(len(P)):
            m = np.arange(len(P)) != i
            c = SessionCorrection(lam).fit(P[m], T[m])
            errs.append(c(P[i]) - T[i])
        return np.array(errs)

    @staticmethod
    def robust_keep(
        P: np.ndarray,
        T: np.ndarray,
        lam: float = LAMBDA,
        ratio: float = 2.5,
        min_err: float = 0.06,
        max_drop: int = 2,
    ) -> np.ndarray:
        """Mask of dots to keep, dropping badly measured ones (a blink, a glance elsewhere).

        The worst dot is dropped while its leave-one-out error is more than ``ratio`` times
        the median and more than ``min_err`` of the screen; at most ``max_drop`` dots.
        """
        keep = np.ones(len(P), bool)
        for _ in range(max_drop):
            idx = np.where(keep)[0]
            if len(idx) <= 6:
                break
            e = np.linalg.norm(SessionCorrection.loo_errors(P[idx], T[idx], lam), axis=1)
            worst = int(np.argmax(e))
            if e[worst] > ratio * np.median(e) and e[worst] > min_err:
                keep[idx[worst]] = False
            else:
                break
        return keep


def calibration_points(margin: float = 0.08, seed: int | None = None) -> list[tuple[float, float]]:
    """The 9 calibration dots (3 x 3 grid) in random order, normalised to the screen."""
    xs = ys = [margin, 0.5, 1 - margin]
    pts = [(x, y) for y in ys for x in xs]
    rng = np.random.default_rng(seed)
    order = rng.permutation(len(pts))
    return [pts[i] for i in order]


def evaluate(P: np.ndarray, T: np.ndarray, screen_cm: np.ndarray) -> dict[str, float]:
    """Calibration quality in cm: error before correction and leave-one-out error after it."""
    before = np.linalg.norm((P - T) * screen_cm, axis=1)
    loo_xy = np.abs(SessionCorrection.loo_errors(P, T) * screen_cm)
    loo = np.linalg.norm(loo_xy, axis=1)
    return {
        "raw_median_cm": float(np.median(before)),
        "raw_max_cm": float(before.max()),
        "median_cm": float(np.median(loo)),
        "max_cm": float(loo.max()),
        "x_median_cm": float(np.median(loo_xy[:, 0])),
        "y_median_cm": float(np.median(loo_xy[:, 1])),
    }
