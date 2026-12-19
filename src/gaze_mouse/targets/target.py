"""A clickable thing on the screen."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

# Kinds reported by UI Automation (see ``targets.uia``) plus "card" for video cards found
# in the screenshot (see ``targets.vision``).
CARD = "card"
TEXT_INPUT_KINDS = frozenset({"edit", "combobox"})  # selecting one opens the eye keyboard


@dataclass
class Target:
    """Screen rectangle of a clickable element.

    ``name`` is the element's accessible name. It is only drawn on screen, never logged.
    ``click`` is the point to click; ``None`` means the centre (for cards: the thumbnail).
    """

    left: int
    top: int
    right: int
    bottom: int
    kind: str
    name: str = ""
    click: tuple[float, float] | None = None

    @property
    def cx(self) -> float:
        return (self.left + self.right) / 2

    @property
    def cy(self) -> float:
        return (self.top + self.bottom) / 2

    @property
    def w(self) -> int:
        return self.right - self.left

    @property
    def h(self) -> int:
        return self.bottom - self.top

    @property
    def area(self) -> int:
        return self.w * self.h

    @property
    def click_point(self) -> tuple[float, float]:
        return self.click if self.click is not None else (self.cx, self.cy)

    def distance(self, x: float, y: float) -> float:
        """Distance from a point to the rectangle (0 inside)."""
        dx = max(self.left - x, 0, x - self.right)
        dy = max(self.top - y, 0, y - self.bottom)
        return (dx * dx + dy * dy) ** 0.5

    def contains(self, x: float, y: float, pad: float = 0.0) -> bool:
        return self.left - pad <= x <= self.right + pad and self.top - pad <= y <= self.bottom + pad


def nearest(
    targets: Iterable[Target], x: float, y: float, k: int = 6, max_dist: float | None = None
) -> list[Target]:
    """The ``k`` targets nearest to (x, y) by rectangle distance; smaller first on ties.

    Near-identical duplicates (for example a link and the button inside it) are dropped.
    """
    scored = []
    for t in targets:
        d = t.distance(x, y)
        if max_dist is None or d <= max_dist:
            scored.append((d, t.area, t))
    scored.sort(key=lambda s: (s[0], s[1]))
    out: list[Target] = []
    for _, _, t in scored:
        dup = any(
            abs(t.left - o.left) < 6
            and abs(t.top - o.top) < 6
            and abs(t.right - o.right) < 6
            and abs(t.bottom - o.bottom) < 6
            for o in out
        )
        if not dup:
            out.append(t)
        if len(out) == k:
            break
    return out
