"""Dwell selection: look at an item and wait until the ring is full.

The user found selecting by blinking tiring ("constantly closing my eyes is exhausting"),
so items are selected by looking at them for a while. Reading and pointing are done with
the same eyes, so the selector must not fire while the user is just reading:

* nothing can be selected during a short *grace* period after the menu opens;
* a glance away shorter than ``break_s`` does not reset the timer (gaze noise);
* a *blocked* item (the key just typed, or whatever was under the gaze when the keyboard
  opened) cannot be selected until the gaze has moved to another item - otherwise one long
  look would type the same letter again and again.

The class is pure state: time is passed in, so it is tested frame by frame.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

import numpy as np


@dataclass
class DwellState:
    highlight: int | None
    progress: float  # 0..1 (may exceed 1 on the frame it fires)
    selected: int | None  # index selected on this frame, if any


@dataclass
class DwellSelector:
    break_s: float = 0.3
    idx: int | None = None
    start: float = 0.0
    seen: float = 0.0
    ready: float = 0.0  # selection is possible after this time
    blocked: int | None = None
    samples: list[np.ndarray] = field(default_factory=list)  # gaze while dwelling (for learning)

    def reset(self, now: float, grace: float, blocked: int | None = None) -> None:
        self.idx, self.start, self.seen = None, now, now
        self.ready = now + grace
        self.blocked = blocked
        self.samples = []

    def pause(self, dt: float, now: float) -> None:
        """Eyes are closing (a blink): freeze the timers so a blink does not break a selection."""
        self.start += dt
        self.seen = now

    def update(
        self, hit: int | None, now: float, gaze: np.ndarray, need: Callable[[int], float]
    ) -> DwellState:
        """``hit``: item under the gaze. ``need(i)``: seconds to look at item ``i`` to select it."""
        if self.blocked is not None:
            if hit == self.blocked:
                hit = None
            elif hit is not None:
                self.blocked = None
        if hit is not None and hit == self.idx:
            self.seen = now
            self.samples.append(np.asarray(gaze, float))
        elif hit is not None:
            if self.idx is None or now - self.seen > self.break_s:
                self.idx, self.start, self.seen = hit, now, now
                self.samples = []
        elif self.idx is not None and now - self.seen > self.break_s:
            self.idx = None

        progress = 0.0
        if self.idx is not None and now > self.ready:
            progress = (now - max(self.start, self.ready)) / need(self.idx)
        selected = self.idx if progress >= 1 else None
        return DwellState(self.idx, progress, selected)
