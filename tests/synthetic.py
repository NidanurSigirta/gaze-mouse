"""Synthetic test data: web pages with video cards, and face landmarks.

Real screenshots contain personal data and copyrighted thumbnails, so the tests draw their
own pages: dark backgrounds, noisy "thumbnails" and text lines, laid out like YouTube.
"""

from __future__ import annotations

import cv2
import numpy as np

W, H = 1920, 1080
BG = (15, 15, 15)


def blank(bg=BG) -> np.ndarray:
    shot = np.empty((H, W, 3), np.uint8)
    shot[:] = bg
    return shot


def thumbnail(shot, x, y, w, h, rng, dark=False) -> None:
    """A picture: random colour blocks plus noise (dark ones are close to the background)."""
    lo, hi = (20, 60) if dark else (40, 250)
    small = rng.integers(lo, hi, (max(h // 20, 2), max(w // 20, 2), 3)).astype(np.uint8)
    img = cv2.resize(small, (w, h), interpolation=cv2.INTER_NEAREST)
    noise = rng.integers(-15, 15, img.shape)
    shot[y : y + h, x : x + w] = np.clip(img.astype(int) + noise, 0, 255).astype(np.uint8)
    if dark:  # dark picture with a bright subject in the middle
        cv2.circle(shot, (x + w // 2, y + h // 2), h // 4, (200, 200, 200), -1)


def text_lines(shot, x, y, width, n=2, line_h=22, gap=8, color=(230, 230, 230)) -> int:
    """Draw ``n`` lines of text no wider than ``width``; returns the bottom y."""
    for i in range(n):
        yy = y + i * (line_h + gap)
        line = np.zeros((line_h, width, 3), np.uint8)
        line[:] = shot[yy, x]
        cv2.putText(line, "Video title text " * 3, (0, line_h - 5), cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 1)
        shot[yy : yy + line_h, x : x + width] = line[: max(0, min(line_h, H - yy))]
    return y + n * (line_h + gap)


def youtube_grid(
    rng,
    cols=3,
    rows=2,
    x0=120,
    y0=160,
    tw=400,
    th=225,
    gap_x=16,
    row_gap=110,
    dark=(),
    title_lines=2,
):
    """A grid of video cards. Returns the screenshot and the thumbnail rectangles (x, y, w, h)."""
    shot = blank()
    thumbs = []
    for r in range(rows):
        for c in range(cols):
            x = x0 + c * (tw + gap_x)
            y = y0 + r * (th + row_gap)
            thumbnail(shot, x, y, tw, th, rng, dark=(r, c) in dark)
            # Clip the title at the page bottom like a real cut-off row
            if y + th + 12 < H:
                text_lines(shot, x, y + th + 12, tw, n=title_lines)
            thumbs.append((x, y, tw, th))
    shot[1020:] = (40, 40, 40)  # taskbar
    return shot, thumbs


def shorts_row(rng, n=5, x0=120, y0=200, tw=300, th=533, gap=16):
    shot = blank()
    thumbs = []
    for i in range(n):
        x = x0 + i * (tw + gap)
        thumbnail(shot, x, y0, tw, th, rng)
        text_lines(shot, x, y0 + th + 12, tw, n=2)
        thumbs.append((x, y0, tw, th))
    shot[1020:] = (40, 40, 40)
    return shot, thumbs


def sidebar_list(rng, n=4, x0=1364, y0=158, tw=300, th=168, gap=22):
    """Watch-page sidebar: thumbnails with the title on the right; a big player on the left."""
    shot = blank()
    shot[100:820, 60:1320] = rng.integers(40, 200, (720, 1260, 3), dtype=np.uint8)  # the player
    thumbs = []
    for i in range(n):
        y = y0 + i * (th + gap)
        thumbnail(shot, x0, y, tw, th, rng)
        for k in range(3):
            yy = y + 10 + k * 28
            org = (x0 + tw + 12, yy + 18)
            cv2.putText(shot, "Title words", org, cv2.FONT_HERSHEY_SIMPLEX, 0.6, (230, 230, 230), 1)
        thumbs.append((x0, y, tw, th))
    shot[1020:] = (40, 40, 40)
    return shot, thumbs


# ---------------------------------------------------------------- faces
HEAD_GAIN = 1.3  # screen fractions the gaze moves when the head moves by 1 image height


def face_landmarks(
    gx: float,
    gy: float,
    rng,
    blink: bool = False,
    noise: float = 0.0004,
    head: tuple[float, float] = (0.0, 0.0),
) -> np.ndarray:
    """(478, 3) normalised landmarks whose irises point at screen point (gx, gy) in [0, 1].

    ``head`` moves the whole face in the image. Like a real eye, the iris then turns the other
    way to keep looking at (gx, gy): a head lower in the image needs the eye to look less low.
    Only the points used by ``tracking.features`` are placed; the rest stay at 0.
    """
    hx, hy = head
    gx = gx + HEAD_GAIN * hx  # the camera image is not mirrored
    gy = gy - HEAD_GAIN * hy
    lm = np.zeros((478, 3), np.float32)
    open_h = 0.003 if blink else 0.028  # eye openness ~0.27 at 1280 x 720, like a real eye

    def eye(outer, inner, top, bottom, iris, ear, x_out, x_in):
        y = 0.45
        lm[outer, :2] = (x_out, y)
        lm[inner, :2] = (x_in, y)
        left = min(x_out, x_in)
        lm[top, :2] = (left + 0.03, y - open_h / 2 - 0.002)
        lm[bottom, :2] = (left + 0.03, y + open_h / 2 + 0.002)
        lm[ear[1], :2] = (left + 0.02, y - open_h / 2)
        lm[ear[2], :2] = (left + 0.04, y - open_h / 2)
        lm[ear[4], :2] = (left + 0.04, y + open_h / 2)
        lm[ear[5], :2] = (left + 0.02, y + open_h / 2)
        lm[iris, :2] = (left + 0.06 * (0.35 + 0.3 * gx), y + 0.06 * (-0.05 + 0.1 * gy))

    eye(33, 133, 159, 145, 468, (33, 160, 158, 133, 153, 144), 0.40, 0.46)
    eye(263, 362, 386, 374, 473, (362, 385, 387, 263, 373, 380), 0.60, 0.54)
    lm[1, :2] = (0.50, 0.52)
    placed = np.any(lm[:, :2] != 0, axis=1)
    lm[placed, :2] += (hx, hy)
    lm[:, :2] += rng.normal(0, noise, (478, 2)).astype(np.float32)
    return lm


def calibration_recording(path, rng, n_grid=20, n_test=12, frames=12, nod=0.0, head_phase=False) -> None:
    """A calibration file in the format written by ``gaze_mouse.collect``.

    ``nod``: like real people, the head moves a little towards each dot (image heights per
    screen height). ``head_phase``: add the phase where the head moves while the eyes stay
    on a dot.
    """
    rec = {k: [] for k in ("lm", "t", "phase", "tx", "ty", "settled", "point_id")}
    t = 0.0
    grid = [(x, y) for y in np.linspace(0.06, 0.94, 4) for x in np.linspace(0.06, 0.94, 5)][:n_grid]
    test = [tuple(rng.uniform(0.06, 0.94, 2)) for _ in range(n_test)]
    phases = [("grid", p) for p in grid]
    if head_phase:
        dots = [(0.5, 0.5), (0.2, 0.25), (0.8, 0.75), (0.8, 0.25), (0.2, 0.75)]
        phases += [("head" if i < 3 else "head_test", p) for i, p in enumerate(dots)]
    phases += [("test", p) for p in test]
    for pid, (phase, (tx, ty)) in enumerate(phases):
        n = frames * 4 if phase.startswith("head") else frames
        for k in range(n):
            if phase.startswith("head"):  # slow movement up-down and left-right
                a = 2 * np.pi * k / n
                head = (0.03 * np.sin(2 * a), 0.04 * np.sin(a))
            else:
                head = (-nod * (tx - 0.5), nod * (ty - 0.5))
            rec["lm"].append(face_landmarks(tx, ty, rng, head=head))
            rec["t"].append(t)
            rec["phase"].append(phase)
            rec["tx"].append(tx)
            rec["ty"].append(ty)
            rec["settled"].append(k >= 3)
            rec["point_id"].append(pid)
            t += 1 / 30
    np.savez_compressed(
        path,
        lm=np.stack(rec["lm"]),
        t=np.array(rec["t"]),
        phase=np.array(rec["phase"]),
        tx=np.array(rec["tx"]),
        ty=np.array(rec["ty"]),
        settled=np.array(rec["settled"]),
        point_id=np.array(rec["point_id"]),
        frame_w=1280,
        frame_h=720,
        screen_px=np.array([W, H]),
        screen_mm=np.array([344, 194]),
    )
