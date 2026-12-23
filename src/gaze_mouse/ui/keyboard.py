"""The eye keyboard.

Opens instead of the menu after a text field (a search box) is selected. A key is typed
by looking at it and waiting; the letter goes straight to the text field and the keyboard
stays open.

* Q layout, 5 rows, keys ~2.6 x 3.1 cm on a 15.6" screen (larger than the gaze error);
* the typed text is previewed at the top (on screen only, never written to disk);
* bottom row: delete, space, search (Enter), close;
* while a word is being typed, the number row shows up to 3 **word suggestions** instead
  (selecting one types the rest of the word and a space). The keyboard always has the same
  items in the same order - hidden ones are moved off the screen - so the dwell logic, which
  works with item indices, is not disturbed when the row changes;
* near the edge of a key, the neighbour that continues a known word wins (:meth:`word_aware`).

It has the same interface as :class:`~gaze_mouse.ui.menu.BlockMenu`
(``items``, ``hit``, ``render``), so the dwell logic is shared.
"""

from __future__ import annotations

import cv2
import numpy as np
from PIL import Image, ImageDraw

from .. import i18n
from . import theme, words
from .menu import MenuItem, hit_test

LAYOUTS = {
    "tr": ["1234567890", "qwertyuıopğü", "asdfghjklşi", "zxcvbnmöç.,"],
    "en": ["1234567890", "qwertyuiop", "asdfghjkl'", "zxcvbnm.,-"],
}
BOTTOM_ROW = (("backspace", 2), ("space", 5), ("enter", 2), ("close", 2))  # (kind, width units)
TYPING_KINDS = frozenset({"char", "space", "backspace", "word"})
N_SUGGESTIONS = 3
SNAP_FRAC = 0.3  # word-aware key choice reaches this fraction of a key into its neighbours
HIDDEN = (-10000, -10000, -9999, -9999)  # a hidden item: never under the gaze


def key_label(ch: str, lang: str) -> str:
    """Label drawn on a key: upper case, with the Turkish dotted/dotless i rules."""
    if lang == "tr" and ch == "i":
        return "İ"
    if lang == "tr" and ch == "ı":
        return "I"
    return ch.upper()


class GazeKeyboard:
    def __init__(
        self,
        sw: int,
        sh: int,
        text: str = "",
        lang: str = "tr",
        hit_tolerance: float = 40.0,
        enter_label: str | None = None,
    ):
        """``enter_label`` renames the Enter key ("Speak" when the text is said out loud)."""
        self.sw, self.sh = sw, sh
        self.lang = lang if lang in LAYOUTS else "en"
        self.gaze_xy = (sw / 2, sh / 2)
        self.zoomed = False
        self.text = text
        self.hit_tolerance = hit_tolerance
        rows = LAYOUTS[self.lang]
        m = int(sw * 0.012)
        gap = int(sw * 0.006)
        self.preview = (m, m, sw - m, m + int(sh * 0.11))
        top = self.preview[3] + gap
        n_rows = len(rows) + 1
        rh = (sh - m - top - gap * (n_rows - 1)) // n_rows
        n = max(len(r) for r in rows)  # same key width in every row
        kw = (sw - 2 * m - gap * (n - 1)) // n
        self.items: list[MenuItem] = []
        for r, row in enumerate(rows):
            x = (sw - (len(row) * kw + (len(row) - 1) * gap)) // 2
            y = top + r * (rh + gap)
            for ch in row:
                self.items.append(MenuItem((x, y, x + kw, y + rh), "char", None, ch))
                x += kw + gap
        # A key of u units spans u unit widths plus the u - 1 gaps inside it, so the row is
        # exactly units * uw + (units - 1) * gap wide (it used to run 51 px off the screen).
        units = sum(u for _, u in BOTTOM_ROW)
        uw = (sw - 2 * m - gap * (units - 1)) / units
        x, y = m, top + len(rows) * (rh + gap)
        for kind, u in BOTTOM_ROW:
            w = int(uw * u + gap * (u - 1))
            label = enter_label if kind == "enter" and enter_label else i18n.text(kind, self.lang)
            self.items.append(MenuItem((x, y, x + w, y + rh), kind, None, label))
            x += w + gap
        # Suggestion slots share the first (number) row: 3 wide keys across it
        n_num = len(rows[0])
        self._num_rects = [it.rect for it in self.items[:n_num]]
        row_x0, row_x1 = self._num_rects[0][0], self._num_rects[-1][2]
        sw_ = (row_x1 - row_x0 - gap * (N_SUGGESTIONS - 1)) // N_SUGGESTIONS
        self._word_rects = [
            (row_x0 + i * (sw_ + gap), top, row_x0 + i * (sw_ + gap) + sw_, top + rh)
            for i in range(N_SUGGESTIONS)
        ]
        self._word_items = [MenuItem(HIDDEN, "word", None, "") for _ in range(N_SUGGESTIONS)]
        self.items += self._word_items
        self._n_num = n_num
        self.set_text(text)

    def set_text(self, text: str) -> None:
        self.text = text
        found = words.suggest(text, self.lang, N_SUGGESTIONS)
        for i, it in enumerate(self.items[: self._n_num]):
            it.rect = HIDDEN if found else self._num_rects[i]
        for i, it in enumerate(self._word_items):
            it.rect, it.label = (self._word_rects[i], found[i]) if i < len(found) else (HIDDEN, "")
        self._draw_base()

    def completion(self, idx: int) -> str:
        """What selecting suggestion ``idx`` types: the rest of the word and a space."""
        return self.items[idx].label[len(words.current_word(self.text)) :] + " "

    def _draw_base(self) -> None:
        img = Image.new("RGB", (self.sw, self.sh), theme.rgb(theme.BACKGROUND))
        d = ImageDraw.Draw(img)
        f_key = theme.font(int(self.sh * 0.06), True)
        f_special = theme.font(int(self.sh * 0.04), True)
        f_text = theme.font(int(self.sh * 0.055))
        px0, py0, _, py1 = self.preview
        d.rounded_rectangle(self.preview, radius=14, fill=(250, 250, 250))
        d.text(
            (px0 + 24, (py0 + py1) / 2), self.text[-60:] + "|", font=f_text, fill=(20, 20, 20), anchor="lm"
        )
        for it in self.items:
            if it.rect == HIDDEN:
                continue
            if it.kind == "char":
                fill, label, f = theme.KEY, key_label(it.label, self.lang), f_key
            elif it.kind == "word":
                fill, label, f = theme.SUGGESTION, it.label, f_special
            else:
                fill = theme.ACTION_CLOSE if it.kind == "close" else theme.ACTION
                label, f = it.label, f_special
            d.rounded_rectangle(it.rect, radius=16, fill=theme.rgb(fill))
            x0, y0, x1, y1 = it.rect
            d.text(((x0 + x1) / 2, (y0 + y1) / 2), label, font=f, fill=theme.rgb(theme.TEXT), anchor="mm")
        self.base = cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)

    def hit(self, x: float, y: float) -> int | None:
        return self.word_aware(hit_test(self.items, x, y, self.hit_tolerance), x, y)

    def word_aware(self, idx: int | None, x: float, y: float) -> int | None:
        """Near the edge of a key, prefer the neighbour that continues a known word.

        User feedback: "it types the wrong key, it slides to the one next to it" - 18 % of the
        letters in the first user's sessions were deleted right after typing. When the gaze is
        on a letter that cannot continue the word but within ``SNAP_FRAC`` of a key's size
        from a letter that can, that letter is taken (like phone keyboards). Looking at the
        middle of a key always types that key, and for words not in the list (names) nothing
        changes."""
        if idx is None or self.items[idx].kind != "char":
            return idx
        likely = words.next_letters(self.text, self.lang)
        if not likely or self.items[idx].label in likely:
            return idx
        best, best_d = idx, float("inf")
        for i, it in enumerate(self.items):
            if it.kind != "char" or it.label not in likely:
                continue
            x0, y0, x1, y1 = it.rect
            pad = SNAP_FRAC * min(x1 - x0, y1 - y0)
            if x0 - pad <= x <= x1 + pad and y0 - pad <= y <= y1 + pad:
                d = (x - (x0 + x1) / 2) ** 2 + (y - (y0 + y1) / 2) ** 2
                if d < best_d:
                    best, best_d = i, d
        return best

    def render(self, highlight: int | None = None, progress: float = 0.0) -> np.ndarray:
        img = self.base.copy()
        if highlight is not None:
            x0, y0, x1, y1 = self.items[highlight].rect
            cv2.rectangle(img, (x0 - 5, y0 - 5), (x1 + 5, y1 + 5), theme.ACCENT, 8)
            if progress > 0:  # a bar filling along the bottom of the key (a ring would cover the letter)
                w = int((x1 - x0) * min(progress, 1.0))
                cv2.rectangle(img, (x0, y1 - 14), (x0 + w, y1), theme.ACCENT, -1)
        return img
