"""Full-screen screens drawn with OpenCV: calibration dots, messages and the status panel.

None of these screens shows the camera image.
"""

from __future__ import annotations

import time
from collections.abc import Callable

import cv2
import numpy as np

CALIBRATION_WINDOW = "Gaze Mouse - calibration"
MESSAGE_WINDOW = "Gaze Mouse - message"
DOT = (0, 200, 255)


def _fullscreen(name: str) -> None:
    cv2.namedWindow(name, cv2.WINDOW_NORMAL)
    cv2.setWindowProperty(name, cv2.WND_PROP_FULLSCREEN, cv2.WINDOW_FULLSCREEN)


def centered_text(img: np.ndarray, msg: str, y: int, scale: float = 1.1, color=(255, 255, 255)) -> None:
    size = cv2.getTextSize(msg, cv2.FONT_HERSHEY_SIMPLEX, scale, 2)[0]
    cv2.putText(img, msg, ((img.shape[1] - size[0]) // 2, y), cv2.FONT_HERSHEY_SIMPLEX, scale, color, 2)


def draw_dot(img: np.ndarray, x: float, y: float, k: float) -> None:
    """Calibration dot at normalised (x, y); it shrinks as ``k`` goes from 0 to 1."""
    sh, sw = img.shape[:2]
    cx, cy = int(x * sw), int(y * sh)
    r = int(36 - 22 * min(k * 2.5, 1))
    cv2.circle(img, (cx, cy), r, DOT, -1)
    cv2.circle(img, (cx, cy), 4, (0, 0, 0), -1)


def show_message(sw: int, sh: int, text: str, seconds: float = 2.0) -> None:
    img = np.zeros((sh, sw, 3), np.uint8)
    centered_text(img, text, sh // 2, 1.4)
    _fullscreen(MESSAGE_WINDOW)
    cv2.imshow(MESSAGE_WINDOW, img)
    cv2.waitKey(int(seconds * 1000))
    cv2.destroyWindow(MESSAGE_WINDOW)


def run_calibration(
    read_features: Callable[[], np.ndarray | None],
    predict: Callable[[np.ndarray], np.ndarray],
    points: list[tuple[float, float]],
    sw: int,
    sh: int,
    intro: str,
    point_s: float = 1.5,
    settle_s: float = 0.6,
    blink_ear: float = 0.18,
    intro_s: float = 2.0,
) -> tuple[np.ndarray, np.ndarray]:
    """Show the dots one by one. Returns ``(P, T)``: median base prediction per dot, and the dot."""
    from ..tracking.features import eye_openness

    _fullscreen(CALIBRATION_WINDOW)

    def frame(dot=None, k=1.0, msg=None):
        img = np.zeros((sh, sw, 3), np.uint8)
        if dot is not None:
            draw_dot(img, dot[0], dot[1], k)
        if msg:
            centered_text(img, msg, sh // 2 - 90)
        cv2.imshow(CALIBRATION_WINDOW, img)
        cv2.waitKey(1)

    t0 = time.time()
    while time.time() - t0 < intro_s:  # "get ready"
        read_features()
        frame(msg=intro)

    P, T = [], []
    for target in points:
        preds = []
        t0 = time.time()
        while (elapsed := time.time() - t0) < point_s:
            f = read_features()
            frame(target, elapsed / point_s)
            if f is None or elapsed < settle_s or eye_openness(f) < blink_ear:
                continue  # no face, eyes still moving to the dot, or a blink
            preds.append(predict(f))
        if len(preds) >= 5:
            P.append(np.median(preds, axis=0))
            T.append(target)
    cv2.destroyWindow(CALIBRATION_WINDOW)
    return np.array(P), np.array(T)


def status_panel(status: str, fps: float, help_text: str, flash: str = "", color=(0, 255, 0)) -> np.ndarray:
    panel = np.zeros((90, 340, 3), np.uint8)
    cv2.putText(panel, status, (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.8, color, 2)
    cv2.putText(
        panel, f"FPS {fps:.0f}   {help_text}", (10, 60), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (200, 200, 200), 1
    )
    if flash:
        cv2.putText(panel, flash[:28], (10, 82), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 140, 255), 1)
    return panel
