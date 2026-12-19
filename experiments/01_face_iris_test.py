"""
Experiment 01 - Feasibility of face and iris tracking
=====================================================
Question: with an ordinary webcam, does the iris move enough to tell which part of the
screen the user is looking at?

Flow:
  1) The screen goes dark and a dot appears at 9 places (3 x 3) one after another. Look at it.
  2) At the end, "blink twice" is shown.
Output:
  data/exp01_<time>.csv -> eye features per frame (images are NOT saved)
  console: face detection rate, FPS

ESC = cancel
"""

import csv
import time

import cv2
import numpy as np

from gaze_mouse import paths, win32
from gaze_mouse.tracking.camera import FaceTracker
from gaze_mouse.tracking.features import FEATURE_NAMES, extract
from gaze_mouse.ui.screens import centered_text, draw_dot

TARGET_S = 2.5  # time at each dot
SETTLE_S = 0.8  # skip the first part while the eye moves to the dot
BLINK_S = 5.0


def main():
    sw, sh = win32.screen_size_px()
    out_path = paths.profile_dir(create=True) / time.strftime("exp01_%Y%m%d_%H%M%S.csv")
    tracker = FaceTracker()
    win = "experiment 01"
    cv2.namedWindow(win, cv2.WINDOW_NORMAL)
    cv2.setWindowProperty(win, cv2.WND_PROP_FULLSCREEN, cv2.WINDOW_FULLSCREEN)

    m = 0.08
    dots = [(x, y) for y in (m, 0.5, 1 - m) for x in (m, 0.5, 1 - m)]
    phases = (
        [("wait", None, 3.0)]
        + [(f"dot{i}", t, TARGET_S) for i, t in enumerate(dots)]
        + [("blink", None, BLINK_S)]
    )

    rows, frames, found = [], 0, 0
    t_start = p_start = time.time()
    pi = 0
    while pi < len(phases):
        name, target, dur = phases[pi]
        now = time.time()
        if now - p_start >= dur:
            pi, p_start = pi + 1, now
            continue
        lm = tracker.landmarks()
        frames += 1
        canvas = np.zeros((sh, sw, 3), np.uint8)
        if lm is not None:
            found += 1
            f = extract(lm, *tracker.frame_size)
            rows.append(
                {
                    "t": round(now - t_start, 3),
                    "phase": name,
                    "tx": target[0] if target else "",
                    "ty": target[1] if target else "",
                    "settled": int(target is not None and now - p_start >= SETTLE_S),
                    **dict(zip(FEATURE_NAMES, f.round(5), strict=True)),
                }
            )
        if name == "wait":
            centered_text(
                canvas, "Look at the camera and sit comfortably. A dot will appear: look at it.", sh // 2
            )
        elif name == "blink":
            centered_text(canvas, "Now blink twice", sh // 2)
        else:
            draw_dot(canvas, target[0], target[1], (now - p_start) / dur)
        cv2.imshow(win, canvas)
        if cv2.waitKey(1) & 0xFF == 27:
            print("Cancelled")
            break

    elapsed = time.time() - t_start
    tracker.close()
    cv2.destroyAllWindows()
    if rows:
        with open(out_path, "w", newline="") as fh:
            wr = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
            wr.writeheader()
            wr.writerows(rows)
        print("Saved:", out_path)
    print(f"Frames: {frames}  FPS: {frames / elapsed:.1f}  face found: {100 * found / max(frames, 1):.0f}%")


if __name__ == "__main__":
    main()
