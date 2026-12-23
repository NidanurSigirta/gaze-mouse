"""Recording calibration data for a profile (~2 minutes).

The user looks at dots on the screen while the face landmarks are recorded.
**Camera images are not recorded**, only the MediaPipe landmark coordinates.

Phases:

* ``grid`` - 5 x 4 = 20 dots one after another (training data)
* ``pursuit`` - follow a dot that moves slowly around the screen (more training data)
* ``head`` / ``head_test`` - keep looking at a dot while moving the head slowly up and down,
  left and right, closer and farther. Without this phase the model only sees the small nods
  people make *towards* the dot, learns "head lower = looking lower", and a 2 cm change of
  sitting position moved the cursor by 12 cm (live test 18). ``head_test`` dots are not trained on.
* ``test`` - 12 new random dots (never used for training: honest evaluation)
* ``blink`` - "DOUBLE BLINK" cues (to evaluate blink detection)

Output: ``calib_<time>.npz`` in the profile folder. SPACE starts, ESC cancels.
"""

from __future__ import annotations

import math
import time
from pathlib import Path

import cv2
import numpy as np

from . import i18n, paths, win32
from .tracking.camera import FaceTracker, save_camera
from .ui.screens import centered_text, draw_dot

POINT_S, SETTLE_S = 1.6, 0.6
PURSUIT_S = 24.0
HEAD_S, HEAD_SETTLE_S = 9.0, 0.8  # per dot: three movements of 3 s each
HEAD_DOTS = [(0.5, 0.5), (0.2, 0.25), (0.8, 0.75), (0.8, 0.25), (0.2, 0.75)]
HEAD_TEST_DOTS = 2  # the last dots measure the error under head movement (not trained on)
HEAD_MOVES = ("collect_head_updown", "collect_head_leftright", "collect_head_closer")
MARGIN = 0.06
WINDOW = "Gaze Mouse - calibration recording"


def build_phases(seed: int = 7) -> list[tuple[str, tuple[float, float] | None, float]]:
    rng = np.random.default_rng(seed)
    xs = np.linspace(MARGIN, 1 - MARGIN, 5)
    ys = np.linspace(MARGIN, 1 - MARGIN, 4)
    grid = [(float(x), float(y)) for y in ys for x in xs]
    rng.shuffle(grid)
    test = [tuple(float(v) for v in rng.uniform(MARGIN, 1 - MARGIN, 2)) for _ in range(12)]
    phases = [("grid", p, POINT_S) for p in grid]
    phases.append(("pursuit", None, PURSUIT_S))
    n_train = len(HEAD_DOTS) - HEAD_TEST_DOTS
    phases += [("head" if i < n_train else "head_test", p, HEAD_S) for i, p in enumerate(HEAD_DOTS)]
    phases += [("test", p, POINT_S) for p in test]
    for _ in range(3):
        phases += [("blink_rest", (0.5, 0.5), 3.0), ("blink_cue", (0.5, 0.5), 3.0)]
    phases.append(("blink_rest", (0.5, 0.5), 2.0))
    return phases


def pursuit_position(t: float) -> tuple[float, float]:
    x = 0.5 + (0.5 - MARGIN) * math.sin(2 * math.pi * t / 12.0)
    y = 0.5 + (0.5 - MARGIN) * math.sin(2 * math.pi * t / 8.0 + math.pi / 2)
    return x, y


NO_FACE_SWITCH_S = 4.0  # no face this long on the start screen: try the next camera


def title_text(lang: str, round_: tuple[int, int] | None) -> str:
    """ "CALIBRATION 2/2 (last)": live test 33, the second round looked like the first one
    starting again, so it was cancelled."""
    title = i18n.text("collect_title", lang)
    if round_ is None or round_[1] < 2:
        return title
    i, n = round_
    last = " " + i18n.text("collect_last", lang) if i == n else ""
    return f"{title}  -  {i}/{n}{last}"


def _wait_for_start(tracker: FaceTracker, sw: int, sh: int, lang: str, round_=None) -> bool:
    t = lambda k: i18n.text(k, lang)  # noqa: E731
    no_face_since = time.time()
    while True:
        face = tracker.landmarks() is not None
        now = time.time()
        if face:
            no_face_since = now
        img = np.zeros((sh, sw, 3), np.uint8)
        centered_text(img, title_text(lang, round_), sh // 2 - 160, 1.4, (0, 200, 255))
        if round_ is not None and round_[0] > 1:
            centered_text(img, t("collect_again"), sh // 2 - 100, 0.9, (0, 255, 255))
        centered_text(img, t("collect_sit"), sh // 2 - 50)
        centered_text(img, t("collect_dots"), sh // 2)
        centered_text(img, t("collect_blink"), sh // 2 + 50)
        centered_text(img, t("collect_ready"), sh // 2 + 130, 1.2, (0, 255, 0))
        centered_text(
            img,
            t("collect_face_yes" if face else "collect_face_no"),
            sh - 80,
            0.8,
            (0, 255, 0) if face else (0, 0, 255),
        )
        cam = i18n.text("collect_camera", lang).format(tracker.camera.index + 1)
        centered_text(img, cam, sh - 35, 0.6, (150, 150, 150))
        cv2.imshow(WINDOW, img)
        key = cv2.waitKey(1) & 0xFF
        if key == 27:
            return False
        if key == 32:
            save_camera(tracker.camera.index)
            return True
        if key in (ord("c"), ord("C")) or now - no_face_since > NO_FACE_SWITCH_S:
            tracker.next_camera()
            no_face_since = time.time()


def record(
    profile: str = paths.DEFAULT_PROFILE, lang: str = "tr", round_: tuple[int, int] | None = None
) -> Path | None:
    sw, sh = win32.screen_size_px()
    out = paths.profile_dir(profile, create=True) / time.strftime("calib_%Y%m%d_%H%M%S.npz")
    tracker = FaceTracker()
    cv2.namedWindow(WINDOW, cv2.WINDOW_NORMAL)
    cv2.setWindowProperty(WINDOW, cv2.WND_PROP_FULLSCREEN, cv2.WINDOW_FULLSCREEN)
    try:
        if not _wait_for_start(tracker, sw, sh, lang, round_):
            print("Cancelled")
            return None
        rec: dict[str, list] = {k: [] for k in ("lm", "t", "phase", "tx", "ty", "settled", "point_id")}
        phases = build_phases()
        labels = {
            "grid": "collect_phase_grid",
            "pursuit": "collect_phase_pursuit",
            "head": "collect_phase_head",
            "head_test": "collect_phase_head",
            "test": "collect_phase_test",
            "blink_rest": "collect_phase_blink",
            "blink_cue": "collect_phase_blink",
        }
        frames = missing = 0
        t0 = p_start = time.time()
        pi = 0
        while pi < len(phases):
            name, target, dur = phases[pi]
            now = time.time()
            k = (now - p_start) / dur
            if k >= 1:
                pi, p_start = pi + 1, now
                continue
            if name == "pursuit":
                target = pursuit_position(now - p_start)
            lm = tracker.landmarks()
            frames += 1
            if lm is not None:
                rec["lm"].append(lm)
                rec["t"].append(now - t0)
                rec["phase"].append(name)
                rec["tx"].append(target[0])
                rec["ty"].append(target[1])
                settle = HEAD_SETTLE_S if name.startswith("head") else SETTLE_S
                rec["settled"].append(name == "pursuit" or (now - p_start) >= settle)
                rec["point_id"].append(pi)
            else:
                missing += 1
            img = np.zeros((sh, sw, 3), np.uint8)
            draw_dot(img, target[0], target[1], 1.0 if name == "pursuit" else k)
            if name == "blink_cue":
                centered_text(img, i18n.text("collect_double_blink", lang), sh // 2 - 80, 1.6, (0, 255, 255))
            elif name.startswith("head"):
                move = HEAD_MOVES[min(int(k * len(HEAD_MOVES)), len(HEAD_MOVES) - 1)]
                y_text = int(target[1] * sh) + (110 if target[1] < 0.5 else -110)
                centered_text(img, i18n.text("collect_head_keep", lang), y_text - 25, 0.9, (200, 200, 200))
                centered_text(img, i18n.text(move, lang), y_text + 25, 1.2, (0, 255, 255))
            cv2.putText(
                img,
                i18n.text(labels[name], lang),
                (20, sh - 20),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.6,
                (120, 120, 120),
                1,
            )
            cv2.imshow(WINDOW, img)
            if cv2.waitKey(1) & 0xFF == 27:
                print("Cancelled, nothing saved")
                return None
        elapsed = time.time() - t0
        fw, fh = tracker.frame_size
    finally:
        tracker.close()
        cv2.destroyAllWindows()
    if not rec["lm"]:
        print("No face was found; nothing saved")
        return None
    np.savez_compressed(
        out,
        lm=np.stack(rec["lm"]),
        t=np.array(rec["t"]),
        phase=np.array(rec["phase"]),
        tx=np.array(rec["tx"]),
        ty=np.array(rec["ty"]),
        settled=np.array(rec["settled"]),
        point_id=np.array(rec["point_id"]),
        frame_w=fw,
        frame_h=fh,
        screen_px=np.array([sw, sh]),
        screen_mm=np.array(win32.screen_size_mm()),
    )
    print(f"Saved: {out}")
    print(f"Frames: {frames}  FPS: {frames / elapsed:.1f}  frames without a face: {missing}")
    return out
