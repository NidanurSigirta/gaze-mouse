"""Smoothing filters for the gaze point.

``FixationStabilizer`` is the one used live; ``OneEuro2D`` is kept because experiment 04
compares the two.
"""

from __future__ import annotations

import math


class OneEuro:
    """One Euro filter (Casiez et al., CHI 2012): strong smoothing when slow, little lag when fast."""

    def __init__(self, min_cutoff: float = 0.4, beta: float = 0.005, d_cutoff: float = 1.0):
        self.min_cutoff, self.beta, self.d_cutoff = min_cutoff, beta, d_cutoff
        self.x: float | None = None
        self.dx = 0.0
        self.t = 0.0

    @staticmethod
    def _alpha(cutoff: float, dt: float) -> float:
        r = 2 * math.pi * cutoff * dt
        return r / (r + 1)

    def __call__(self, x: float, t: float) -> float:
        if self.x is None:
            self.x, self.dx, self.t = x, 0.0, t
            return x
        dt = max(t - self.t, 1e-3)
        dx = (x - self.x) / dt
        self.dx += self._alpha(self.d_cutoff, dt) * (dx - self.dx)
        cutoff = self.min_cutoff + self.beta * abs(self.dx)
        self.x += self._alpha(cutoff, dt) * (x - self.x)
        self.t = t
        return self.x

    def reset(self) -> None:
        self.x = None


class OneEuro2D:
    def __init__(self, **kw):
        self.fx, self.fy = OneEuro(**kw), OneEuro(**kw)

    def __call__(self, x: float, y: float, t: float) -> tuple[float, float]:
        return self.fx(x, t), self.fy(y, t)

    def reset(self) -> None:
        self.fx.reset()
        self.fy.reset()


class FixationStabilizer:
    """Fixation lock: keeps the cursor still while the eye rests on one point.

    The raw gaze estimate jitters by a few cm even when the eye is still. This filter

    * takes the median of the last ``window`` estimates (removes single-frame spikes);
    * locks the cursor while that median stays within ``radius`` px, drifting towards it
      only very slowly (``drift``);
    * treats ``break_frames`` consecutive frames outside the radius as a real gaze jump
      (saccade) and moves the anchor to the new point;
    * if ``glide`` > 0, slides the output towards the anchor by that fraction every frame
      instead of jumping (less tiring to watch).

    Defaults were picked on recorded data in experiment 04 (jitter 3x lower,
    accuracy 1.53 -> 1.05 cm).
    """

    def __init__(
        self,
        radius: float = 90.0,
        window: int = 6,
        break_frames: int = 3,
        drift: float = 0.01,
        glide: float = 0.0,
    ):
        self.radius, self.window, self.break_frames, self.drift = radius, window, break_frames, drift
        self.glide = glide
        self.buf: list[tuple[float, float]] = []
        self.anchor: list[float] | None = None
        self.out: list[float] | None = None
        self.outside = 0

    def __call__(self, x: float, y: float, t: float | None = None) -> tuple[float, float]:
        a = self._update_anchor(x, y)
        if not self.glide or self.out is None:
            self.out = list(a)
        else:
            self.out[0] += self.glide * (a[0] - self.out[0])
            self.out[1] += self.glide * (a[1] - self.out[1])
        return self.out[0], self.out[1]

    def _update_anchor(self, x: float, y: float) -> tuple[float, float]:
        self.buf.append((x, y))
        if len(self.buf) > self.window:
            self.buf.pop(0)
        xs = sorted(p[0] for p in self.buf)
        ys = sorted(p[1] for p in self.buf)
        mx, my = xs[len(xs) // 2], ys[len(ys) // 2]
        if self.anchor is None:
            self.anchor = [mx, my]
            return mx, my
        if math.hypot(mx - self.anchor[0], my - self.anchor[1]) <= self.radius:
            self.outside = 0
            self.anchor[0] += self.drift * (mx - self.anchor[0])
            self.anchor[1] += self.drift * (my - self.anchor[1])
        else:
            self.outside += 1
            if self.outside >= self.break_frames:
                recent = self.buf[-self.break_frames :]
                self.anchor = [
                    sum(p[0] for p in recent) / len(recent),
                    sum(p[1] for p in recent) / len(recent),
                ]
                self.outside = 0
        return self.anchor[0], self.anchor[1]

    def reset(self) -> None:
        self.buf, self.anchor, self.out, self.outside = [], None, None, 0
