"""
Experiment 06 - Snap-to-target simulation
=========================================
Question: on a real page layout (the YouTube layout recorded in experiment 05), with the
gaze error we measured, how often would the user click the target they intended?

Method (Monte Carlo):
  1) Pick a random target (the user's intention) and assume they look at its centre.
  2) Add random gaze error of the measured size.
  3) Compare methods:
       direct     : click at the predicted point; is the target there the intended one?
       snap       : click the target nearest to the predicted point (at most 3 cm away)
       zoom x3    : magnify the area around the first gaze 3x, then snap with a second gaze
       8 choices  : show the 8 targets nearest to the first gaze as big buttons
  Error models (cm, normal per axis, median absolute error = 0.674 * sigma):
       live session  : x 0.61, y 1.24 median
       experiment 03 : x 0.83, y 1.09 median
       2x better     : half of the live session (what would better gaze estimation buy?)

The result (direct ~20 %, zoom/choices far higher) led to the menu design.

Usage: python experiments/06_snap_simulation.py [path/to/targets_xxx.npz]
"""

import sys

import numpy as np

from gaze_mouse import paths

N = 20000
SNAP_MAX_CM = 3.0


def rect_dist(px, py, R):
    """Distance from points (n,) to rectangles (m, 4) -> (n, m); 0 inside."""
    dx = np.maximum(np.maximum(R[None, :, 0] - px[:, None], 0), px[:, None] - R[None, :, 2])
    dy = np.maximum(np.maximum(R[None, :, 1] - py[:, None], 0), py[:, None] - R[None, :, 3])
    return np.hypot(dx, dy)


def smallest_containing(px, py, R):
    inside = (
        (px[:, None] >= R[None, :, 0])
        & (px[:, None] < R[None, :, 2])
        & (py[:, None] >= R[None, :, 1])
        & (py[:, None] < R[None, :, 3])
    )
    area = (R[:, 2] - R[:, 0]) * (R[:, 3] - R[:, 1])
    idx = np.where(inside, area[None, :], np.inf).argmin(1)
    idx[~inside.any(1)] = -1
    return idx


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else sorted(paths.profile_dir().glob("targets_*.npz"))[-1]
    d = np.load(path)
    R = d["rects"].astype(float)
    ppc = float(d["px_per_cm"])
    print(f"Layout: {len(R)} targets")
    rng = np.random.default_rng(0)
    intent = rng.integers(0, len(R), N)
    cx = (R[intent, 0] + R[intent, 2]) / 2
    cy = (R[intent, 1] + R[intent, 3]) / 2

    sw, sh = d["screen_px"]
    error_models = {
        "live session": (0.61, 1.24),
        "experiment 03": (0.83, 1.09),
        "2x better gaze": (0.305, 0.62),
    }
    header = f"{'error model':16s} {'direct':>8s} {'snap':>8s} {'zoom x3':>8s} {'8 choices':>10s}"
    print(f"\n{header}   (correct target hit)")
    for name, (mx, my) in error_models.items():
        sx, sy = mx / 0.674 * ppc, my / 0.674 * ppc
        gx = cx + rng.normal(0, sx, N)
        gy = cy + rng.normal(0, sy, N)
        direct = smallest_containing(gx, gy, R) == intent
        D = rect_dist(gx, gy, R)
        snap_ok = (D.argmin(1) == intent) & (D.min(1) <= SNAP_MAX_CM * ppc)

        z = 3.0
        rw, rh = sw / z, sh / z
        ox, oy = np.clip(gx - rw / 2, 0, sw - rw), np.clip(gy - rh / 2, 0, sh - rh)
        in_region = (cx >= ox) & (cx < ox + rw) & (cy >= oy) & (cy < oy + rh)
        g2x, g2y = cx + rng.normal(0, sx / z, N), cy + rng.normal(0, sy / z, N)
        vis = (
            (R[None, :, 2] > ox[:, None])
            & (R[None, :, 0] < (ox + rw)[:, None])
            & (R[None, :, 3] > oy[:, None])
            & (R[None, :, 1] < (oy + rh)[:, None])
        )
        zoom_ok = in_region & (np.where(vis, rect_dist(g2x, g2y, R), np.inf).argmin(1) == intent)

        k = 8  # 4 x 2 big buttons, ~8.6 x 9.6 cm each
        in_choices = (np.argsort(D, 1)[:, :k] == intent[:, None]).any(1)
        cell_w, cell_h = sw / 4, sh / 2
        pick_ok = (np.abs(rng.normal(0, sx, N)) < cell_w / 2) & (np.abs(rng.normal(0, sy, N)) < cell_h / 2)
        print(
            f"{name:16s} {direct.mean() * 100:7.0f}% {snap_ok.mean() * 100:7.0f}% "
            f"{zoom_ok.mean() * 100:7.0f}% {(in_choices & pick_ok).mean() * 100:9.0f}%"
        )

    # Where does snapping fail? By distance to the nearest neighbour (live-session model)
    sx, sy = 0.61 / 0.674 * ppc, 1.24 / 0.674 * ppc
    gx, gy = cx + rng.normal(0, sx, N), cy + rng.normal(0, sy, N)
    ok = rect_dist(gx, gy, R).argmin(1) == intent
    C = np.c_[(R[:, 0] + R[:, 2]) / 2, (R[:, 1] + R[:, 3]) / 2]
    nn = np.sqrt(((C[:, None] - C[None]) ** 2).sum(-1))
    np.fill_diagonal(nn, np.inf)
    nn_cm = nn.min(1)[intent] / ppc
    print("\nSnap success by distance of the target's nearest neighbour (live-session model):")
    for lo, hi in [(0, 0.8), (0.8, 1.5), (1.5, 3), (3, 99)]:
        m = (nn_cm >= lo) & (nn_cm < hi)
        if m.any():
            share = m.mean() * 100
            print(f"  neighbour {lo:>3}-{hi:<3} cm: {ok[m].mean() * 100:3.0f}%  ({share:.0f}% of targets)")


if __name__ == "__main__":
    main()
