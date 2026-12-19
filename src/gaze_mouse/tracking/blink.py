"""Live blink, double-blink and long eye-closure detection.

Eye openness (EAR) is tracked with two thresholds (hysteresis)::

    EAR < close_ratio * open_level  -> eyes closed
    EAR > open_ratio  * open_level  -> eyes open again

so noise around a single threshold cannot count one blink several times.

Gestures (chosen by comparing with natural blinks in recorded data):

* ``"double"`` - two *deep* blinks at most ``max_gap`` s apart
  (natural blinks are almost always > 0.7 s apart; deliberate double blinks 0.04-0.45 s);
* ``"long"`` - eyes kept closed for ``long_min`` .. ``long_max`` s
  (natural blinks lasted < 0.4 s). This opens the menu.

The open-eye level adapts slowly to lighting and distance changes.
"""

from __future__ import annotations

from typing import Literal

Event = Literal["blink", "double", "long"] | None


class BlinkDetector:
    def __init__(
        self,
        open_level: float,
        close_ratio: float = 0.6,
        open_ratio: float = 0.8,
        freeze_ratio: float = 0.7,
        min_dur: float = 0.04,
        max_dur: float = 0.5,
        max_gap: float = 0.5,
        max_depth: float = 0.4,
        long_min: float = 0.6,
        long_max: float = 1.5,
        adapt: float = 0.001,
    ):
        self.open_level = open_level
        self.close_ratio, self.open_ratio, self.freeze_ratio = close_ratio, open_ratio, freeze_ratio
        self.min_dur, self.max_dur, self.max_gap, self.max_depth = min_dur, max_dur, max_gap, max_depth
        self.long_min, self.long_max, self.adapt = long_min, long_max, adapt
        self.closed = False
        self.start = 0.0
        self.min_ear = 1.0
        self.last_blink_end: float | None = None

    def eyes_closing(self, ear: float) -> bool:
        """Have the eyes started to close? Fires before the closed threshold, to freeze the cursor."""
        return ear < self.freeze_ratio * self.open_level

    def update(self, t: float, ear: float) -> Event:
        """Feed one measurement. Returns ``None``, ``"blink"``, ``"double"`` or ``"long"``."""
        if not self.closed and ear > self.open_ratio * self.open_level:
            self.open_level += self.adapt * (ear - self.open_level)
        if not self.closed:
            if ear < self.close_ratio * self.open_level:
                self.closed, self.start, self.min_ear = True, t, ear
            return None
        self.min_ear = min(self.min_ear, ear)
        if ear <= self.open_ratio * self.open_level:
            return None
        # eyes opened again
        self.closed = False
        dur = t - self.start
        deep = self.min_ear <= self.max_depth * self.open_level
        if self.long_min <= dur <= self.long_max and deep:
            self.last_blink_end = None
            return "long"
        if not (self.min_dur <= dur <= self.max_dur) or not deep:
            self.last_blink_end = None
            return None
        if self.last_blink_end is not None and self.start - self.last_blink_end <= self.max_gap:
            self.last_blink_end = None
            return "double"
        self.last_blink_end = t
        return "blink"
