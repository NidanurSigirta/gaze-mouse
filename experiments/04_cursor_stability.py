"""
Experiment 04 - Cursor stability: comparing smoothing filters
=============================================================
First live feedback: "the cursor shakes too much, I can't click". This experiment runs the
recorded test phase (12 dots the model never trained on) through different filters:

  jitter   : mean cursor movement per frame while the eye is still (mm)
  still    : share of frames in which the cursor does not move at all
  accuracy : median distance from cursor to target while the eye is still (cm)
  response : time until the cursor is within 3 cm of a new target (ms, median)

Usage: python experiments/04_cursor_stability.py [path/to/calib_xxx.npz]
Output: console table, docs/images/exp04_cursor_traces.png
"""

import sys
from itertools import pairwise
from pathlib import Path

import cv2
import numpy as np

from gaze_mouse import paths
from gaze_mouse.tracking import features
from gaze_mouse.tracking import model as gaze_model
from gaze_mouse.tracking.filters import FixationStabilizer, OneEuro2D

ROOT = Path(__file__).resolve().parents[1]


class Raw:
    def __call__(self, x, y, t):
        return x, y


def filters():
    return {
        "raw (no filter)": Raw,
        "One Euro (first live version)": lambda: OneEuro2D(min_cutoff=0.4, beta=0.005),
        "One Euro (strong)": lambda: OneEuro2D(min_cutoff=0.1, beta=0.002),
        "Fixation lock r=1.2 cm": lambda: FixationStabilizer(radius=70),
        "Fixation lock r=1.6 cm": lambda: FixationStabilizer(radius=90),
        "Fixation lock r=2.0 cm": lambda: FixationStabilizer(radius=110),
    }


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else paths.calibration_files()[-1]
    d = np.load(path)
    w, h = int(d["frame_w"]), int(d["frame_h"])
    model = gaze_model.load(paths.model_path())
    sw, sh = d["screen_px"]
    px_per_cm = sw / (d["screen_mm"][0] / 10)

    sel = np.where(d["phase"] == "test")[0]
    X = np.stack([features.extract(d["lm"][i], w, h) for i in sel])
    ear = (X[:, features.EAR_INDEX[0]] + X[:, features.EAR_INDEX[1]]) / 2
    pred = model.model.predict(X) * (sw, sh)
    tgt = np.stack([d["tx"][sel], d["ty"][sel]], 1) * (sw, sh)
    t, settled, pid = d["t"][sel], d["settled"][sel], d["point_id"][sel]
    open_eye = ear > 0.7 * model.open_level  # like live use: the cursor stops while blinking

    print(f"Test phase: {len(sel)} frames, {len(np.unique(pid))} dots  (1 cm = {px_per_cm:.0f} px)\n")
    print(f"{'filter':32s} {'jitter':>9s} {'still':>7s} {'accuracy':>9s} {'response':>9s}")
    print(f"{'':32s} {'(mm/frm)':>9s} {'(%)':>7s} {'(cm)':>9s} {'(ms)':>9s}")
    traces = {}
    for name, make in filters().items():
        f = make()
        cur = np.zeros_like(pred)
        last = None
        for i in range(len(pred)):
            if open_eye[i] or last is None:
                last = f(pred[i, 0], pred[i, 1], t[i])
            cur[i] = last
        step = np.r_[0, np.linalg.norm(np.diff(cur, axis=0), axis=1)]
        m = settled & np.r_[False, pid[1:] == pid[:-1]]
        jitter_mm = step[m].mean() / px_per_cm * 10
        still = (step[m] < 1).mean() * 100
        err_cm = np.median(np.linalg.norm(cur[settled] - tgt[settled], axis=1)) / px_per_cm
        reacts = []
        for g in np.unique(pid):
            idx = np.where(pid == g)[0]
            near = np.where(np.linalg.norm(cur[idx] - tgt[idx], axis=1) < 3 * px_per_cm)[0]
            reacts.append((t[idx[near[0]]] - t[idx[0]]) * 1000 if len(near) else np.nan)
        print(f"{name:32s} {jitter_mm:9.2f} {still:7.0f} {err_cm:9.2f} {np.nanmedian(reacts):9.0f}")
        traces[name] = cur

    # Figure: cursor traces at one dot (raw / first version / fixation lock)
    g = np.unique(pid)[5]
    idx = np.where((pid == g) & settled)[0]
    center = tgt[idx[0]]
    size, scale = 400, 3.0
    img = np.full((size, size * 3, 3), 30, np.uint8)
    shown = ["raw (no filter)", "One Euro (first live version)", "Fixation lock r=1.6 cm"]
    for k, name in enumerate(shown):
        off = np.array([size * k + size // 2, size // 2])
        pts = ((traces[name][idx] - center) / scale + off).astype(int)
        for a, b in pairwise(pts):
            cv2.line(img, tuple(a), tuple(b), (255, 160, 60), 1)
        cv2.circle(img, tuple(off), 6, (0, 255, 0), 2)
        cv2.circle(img, tuple(off), int(px_per_cm / scale), (90, 90, 90), 1)
        cv2.putText(img, name, (size * k + 10, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (220, 220, 220), 1)
    cv2.putText(
        img,
        "green: target   grey ring: 1 cm   blue: cursor path (~1 s at one dot)",
        (10, size - 12),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.45,
        (200, 200, 200),
        1,
    )
    out = ROOT / "docs" / "images" / "exp04_cursor_traces.png"
    cv2.imwrite(str(out), img)
    print("\nFigure:", out)


if __name__ == "__main__":
    main()
