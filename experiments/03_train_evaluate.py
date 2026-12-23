"""
Experiment 03 - Gaze model comparison and accuracy in centimetres
=================================================================
Trains three model families on one calibration recording and measures the error on the
test dots the models NEVER saw, in cm. Also evaluates double-blink detection on the
labelled blink phase.

Result on the first recording (README): linear ridge, trained on grid + pursuit, 1.47 cm
median error. Polynomial and kernel models overfit the small data set.

Note: this experiment does not save a model. The live model is trained on all recordings
with ``gaze-mouse train``.

Usage:  python experiments/03_train_evaluate.py [path/to/calib_xxx.npz]
Output: console table, docs/images/exp03_test_predictions.png
"""

import sys
from pathlib import Path

import cv2
import numpy as np
from sklearn.kernel_ridge import KernelRidge
from sklearn.linear_model import RidgeCV
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import PolynomialFeatures, StandardScaler

from gaze_mouse import paths
from gaze_mouse.tracking import features

ROOT = Path(__file__).resolve().parents[1]
PURSUIT_LAG_FRAMES = 3  # the eye follows a moving dot ~0.1 s behind
SMOOTH_FRAMES = 10  # like live use: mean of the last ~0.33 s


def models():
    alphas = np.logspace(-4, 2, 13)
    return {
        "Ridge (linear)": make_pipeline(StandardScaler(), RidgeCV(alphas=alphas)),
        "Ridge (2nd-degree polynomial)": make_pipeline(
            StandardScaler(), PolynomialFeatures(2), RidgeCV(alphas=alphas)
        ),
        "Kernel ridge (RBF)": make_pipeline(
            StandardScaler(), KernelRidge(kernel="rbf", alpha=0.05, gamma=0.03)
        ),
    }


def smooth_per_point(pred, groups, n):
    out = pred.copy()
    for g in np.unique(groups):
        idx = np.where(groups == g)[0]
        for j, i in enumerate(idx):
            out[i] = pred[idx[max(0, j - n + 1) : j + 1]].mean(axis=0)
    return out


def detect_blinks(t, ear, open_level):
    """Hysteresis blink detection: (start, end) times."""
    blinks, closed, start = [], False, 0.0
    for ti, e in zip(t, ear, strict=True):
        if not closed and e < 0.6 * open_level:
            closed, start = True, ti
        elif closed and e > 0.8 * open_level:
            closed = False
            if 0.04 <= ti - start <= 0.5:
                blinks.append((start, ti))
    return blinks


def double_blinks(blinks, max_gap=0.7):
    out, i = [], 0
    while i < len(blinks) - 1:
        if blinks[i + 1][0] - blinks[i][1] <= max_gap:
            out.append(blinks[i][0])
            i += 2
        else:
            i += 1
    return out


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else paths.calibration_files()[0]
    print("Data:", path)
    d = np.load(path)
    w, h = int(d["frame_w"]), int(d["frame_h"])
    X = np.stack([features.extract(lm, w, h) for lm in d["lm"]])
    phase, settled = d["phase"], d["settled"]
    Y = np.stack([d["tx"], d["ty"]], axis=1)
    sw, sh = d["screen_px"]
    mm_w, mm_h = d["screen_mm"]
    cm_per_px = (mm_w / 10) / sw if mm_w else 1 / 37.8
    ear = (X[:, features.EAR_INDEX[0]] + X[:, features.EAR_INDEX[1]]) / 2
    open_level = np.median(ear[(phase == "grid") & settled])
    eyes_open = ear > 0.75 * open_level

    Yp = Y.copy()  # shift the pursuit targets by the eye's lag
    pur = np.where(phase == "pursuit")[0]
    Yp[pur[PURSUIT_LAG_FRAMES:]] = Y[pur[:-PURSUIT_LAG_FRAMES]]
    grid = (phase == "grid") & settled & eyes_open
    pursuit = np.zeros(len(phase), bool)
    pursuit[pur[PURSUIT_LAG_FRAMES:]] = True
    pursuit &= eyes_open
    test = (phase == "test") & settled & eyes_open
    print(f"Frames: total {len(X)}, grid {grid.sum()}, pursuit {pursuit.sum()}, test {test.sum()}")
    print(f"Screen: {sw}x{sh} px, {mm_w / 10:.1f}x{mm_h / 10:.1f} cm  (1 cm = {1 / cm_per_px:.0f} px)\n")

    to_px = np.array([sw, sh])
    rows, best = [], None
    for train_name, mask in [("grid", grid), ("grid+pursuit", grid | pursuit)]:
        for mname, model in models().items():
            model.fit(X[mask], Yp[mask])
            pred = model.predict(X[test])
            sm = smooth_per_point(pred, d["point_id"][test], SMOOTH_FRAMES)
            err_frame = np.linalg.norm((pred - Y[test]) * to_px, axis=1) * cm_per_px
            err_smooth = np.linalg.norm((sm - Y[test]) * to_px, axis=1) * cm_per_px
            ex = np.abs(sm[:, 0] - Y[test][:, 0]) * sw * cm_per_px
            ey = np.abs(sm[:, 1] - Y[test][:, 1]) * sh * cm_per_px
            rows.append(
                (
                    train_name,
                    mname,
                    np.median(err_frame),
                    np.median(err_smooth),
                    np.percentile(err_smooth, 90),
                    np.median(ex),
                    np.median(ey),
                )
            )
            if best is None or np.median(err_smooth) < best[0]:
                best = (np.median(err_smooth), train_name, mname, sm)

    header = f"{'training':14s} {'model':30s} {'frame':>6s} {'smooth':>7s} {'90%':>6s} {'x':>6s} {'y':>6s}"
    print(f"{header}  (cm, median)")
    for r in rows:
        print(f"{r[0]:14s} {r[1]:30s} {r[2]:6.2f} {r[3]:7.2f} {r[4]:6.2f} {r[5]:6.2f} {r[6]:6.2f}")
    err, tname, mname, sm = best
    print(f"\nBEST: {mname} / {tname}  ->  median error {err:.2f} cm")

    # Figure: test dots and predictions
    scale = 0.5
    img = np.full((int(sh * scale), int(sw * scale), 3), 30, np.uint8)
    pids = d["point_id"][test]
    for g in np.unique(pids):
        idx = pids == g
        tgt = (Y[test][idx][0] * to_px * scale).astype(int)
        pts = (sm[idx] * to_px * scale).astype(int)
        for p in pts:
            cv2.circle(img, tuple(p), 2, (255, 160, 60), -1)
        mean = pts.mean(axis=0).astype(int)
        cv2.line(img, tuple(tgt), tuple(mean), (0, 0, 255), 1)
        cv2.circle(img, tuple(tgt), 7, (0, 255, 0), 2)
    r_cm = int(err / cm_per_px * scale)
    cv2.circle(img, (40, img.shape[0] - 40), r_cm, (200, 200, 200), 1)
    cv2.putText(
        img, f"{err:.1f} cm", (48 + r_cm, img.shape[0] - 34), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (200,) * 3, 1
    )
    cv2.putText(
        img,
        f"green: target   blue: prediction   ({mname}, median error {err:.1f} cm)",
        (10, 22),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.5,
        (220, 220, 220),
        1,
    )
    out_img = ROOT / "docs" / "images" / "exp03_test_predictions.png"
    out_img.parent.mkdir(exist_ok=True)
    cv2.imwrite(str(out_img), img)
    print("Figure:", out_img)

    # Double-blink evaluation
    bmask = np.isin(phase, ["blink_rest", "blink_cue"])
    t = d["t"][bmask]
    dbl = double_blinks(detect_blinks(t, ear[bmask], open_level))
    ph = phase[bmask]
    cues = []
    for i in range(1, len(ph)):
        if ph[i] == "blink_cue" and ph[i - 1] != "blink_cue":
            cues.append([t[i], t[i]])
        if ph[i] == "blink_cue":
            cues[-1][1] = t[i]
    hits = sum(any(a - 0.3 <= s <= b + 0.5 for s in dbl) for a, b in cues)
    false_alarms = sum(not any(a - 0.3 <= s <= b + 0.5 for a, b in cues) for s in dbl)
    print(f"\nDOUBLE BLINK: caught {hits}/{len(cues)} cues, {false_alarms} false alarm(s)")


if __name__ == "__main__":
    main()
