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

    All settings are given in frames of a 30 fps camera but applied as *time*. Webcams drop to
    ~16 fps in some sessions; when frames were counted, the cursor then reacted half as fast
    (user feedback: "the mouse did not move nicely at all").

    ``time_based=False`` keeps counting frames, as before: in the menu and on the keyboard a
    steady point matters more than a fast one, and with a slow camera the median then simply
    covers a longer time (seen in use: typing got worse with the time-based median).
    """

    FPS = 30.0  # the frame rate the settings were tuned at
    MAX_DT = 0.1  # a longer pause (closed eyes, an open menu) counts as this much time

    def __init__(
        self,
        radius: float = 90.0,
        window: int = 6,
        break_frames: int = 3,
        drift: float = 0.01,
        glide: float = 0.0,
        time_based: bool = True,
    ):
        self.radius, self.window, self.break_frames, self.drift = radius, window, break_frames, drift
        self.glide, self.time_based = glide, time_based
        self.reset()

    def __call__(self, x: float, y: float, t: float | None = None) -> tuple[float, float]:
        """``t``: time of the frame in seconds (``None``: exactly one 30 fps frame later)."""
        if t is None or not self.time_based:
            t = 0.0 if self.t is None else self.t + 1 / self.FPS
        dt = 1 / self.FPS if self.t is None else min(max(t - self.t, 1e-3), self.MAX_DT)
        self.t = t
        a = self._update_anchor(x, y, t, dt)
        if not self.glide or self.out is None:
            self.out = list(a)
        else:
            g = self._per_frame(self.glide, dt)
            self.out[0] += g * (a[0] - self.out[0])
            self.out[1] += g * (a[1] - self.out[1])
        return self.out[0], self.out[1]

    def _per_frame(self, fraction: float, dt: float) -> float:
        """The same speed per second as moving by ``fraction`` in each 30 fps frame."""
        return 1 - (1 - fraction) ** (dt * self.FPS)

    def _update_anchor(self, x: float, y: float, t: float, dt: float) -> tuple[float, float]:
        self.buf.append((x, y, t))
        # Half a frame of slack, so a camera at 29-31 fps gives exactly ``window`` frames
        oldest = t - (self.window - 0.5) / self.FPS
        self.buf = [p for p in self.buf if p[2] >= oldest]
        xs = sorted(p[0] for p in self.buf)
        ys = sorted(p[1] for p in self.buf)
        mx, my = xs[len(xs) // 2], ys[len(ys) // 2]
        if self.anchor is None:
            self.anchor = [mx, my]
            return mx, my
        if math.hypot(mx - self.anchor[0], my - self.anchor[1]) <= self.radius:
            self.outside, self.outside_s = 0, 0.0
            d = self._per_frame(self.drift, dt)
            self.anchor[0] += d * (mx - self.anchor[0])
            self.anchor[1] += d * (my - self.anchor[1])
        else:
            self.outside_s += dt if self.outside else 0.0
            self.outside += 1
            if self.outside_s >= (self.break_frames - 1.5) / self.FPS:
                recent = self.buf[-self.outside :]
                self.anchor = [
                    sum(p[0] for p in recent) / len(recent),
                    sum(p[1] for p in recent) / len(recent),
                ]
                self.outside, self.outside_s = 0, 0.0
        return self.anchor[0], self.anchor[1]

    def reset(self) -> None:
        self.buf: list[tuple[float, float, float]] = []
        self.anchor: list[float] | None = None
        self.out: list[float] | None = None
        self.t: float | None = None
        self.outside, self.outside_s = 0, 0.0
