"""Gozle yazma klavyesi.

Bir yazi alani (Google / YouTube arama kutusu) secilince menu yerine acilir.
Bakip bekleyerek tus secilir; harf hemen yazi alanina gonderilir, klavye acik kalir.
Canli test 16: kullanici Google arama kutusunu iki kez secti ama yazamadigi icin takildi.

Tasarim:
  - Turkce Q duzeni, 5 sira, tuslar ~2.5 x 3 cm (bakis hatasi ~1.5-2 cm).
  - Ustte yazilan metin onizlemesi (sadece ekranda; diske yazilmaz).
  - Alt sira: Sil, Bosluk, Ara (Enter), Kapat.
BlockMenu ile ayni arayuz: items (rect, kind, label), hit(), render().
"""
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .menu import MenuItem, FONT, FONT_BOLD, ACCENT_BGR

ROWS = [
    list("1234567890"),
    list("qwertyuıopğü"),
    list("asdfghjklşi"),
    list("zxcvbnmöç.,"),
]
BOTTOM = [("backspace", "Sil", 2), ("space", "Boşluk", 5), ("enter", "Ara", 2), ("close", "Kapat", 2)]
KEY_KINDS = {"char", "backspace", "space", "enter", "close"}

BG = (22, 22, 22)
KEY = (52, 52, 52)
KEY_SPECIAL = (86, 46, 58)   # BGR, menu dugmeleriyle ayni mor
KEY_CLOSE = (60, 60, 60)
TEXT = (238, 238, 238)


def _font(size, bold=False):
    try:
        return ImageFont.truetype(FONT_BOLD if bold else FONT, size)
    except OSError:
        return ImageFont.load_default()


class GazeKeyboard:
    def __init__(self, sw, sh, text=""):
        self.sw, self.sh = sw, sh
        self.gaze_xy = (sw // 2, sh // 2)
        self.zoomed = False
        self.text = text
        m = int(sw * 0.012)
        gap = int(sw * 0.006)
        self.preview = (m, m, sw - m, m + int(sh * 0.11))
        top = self.preview[3] + gap
        n_rows = len(ROWS) + 1
        rh = (sh - m - top - gap * (n_rows - 1)) // n_rows
        self.items = []
        for r, row in enumerate(ROWS):
            n = max(len(rw) for rw in ROWS)  # tum siralarda ayni tus genisligi
            kw = (sw - 2 * m - gap * (n - 1)) // n
            row_w = len(row) * kw + (len(row) - 1) * gap
            x = (sw - row_w) // 2
            y = top + r * (rh + gap)
            for ch in row:
                self.items.append(MenuItem((x, y, x + kw, y + rh), "char", None, ch))
                x += kw + gap
        units = sum(u for _, _, u in BOTTOM)
        uw = (sw - 2 * m - gap * (len(BOTTOM) - 1)) / units
        x, y = m, top + len(ROWS) * (rh + gap)
        for kind, label, u in BOTTOM:
            w = int(uw * u + gap * (u - 1))
            self.items.append(MenuItem((x, y, x + w, y + rh), kind, None, label))
            x += w + gap
        self._draw_base()

    def set_text(self, text):
        self.text = text
        self._draw_base()

    def _draw_base(self):
        img = Image.new("RGB", (self.sw, self.sh), BG[::-1])
        d = ImageDraw.Draw(img)
        f_key = _font(int(self.sh * 0.06), True)
        f_sp = _font(int(self.sh * 0.04), True)
        f_txt = _font(int(self.sh * 0.055))
        px0, py0, px1, py1 = self.preview
        d.rounded_rectangle(self.preview, radius=14, fill=(250, 250, 250))
        shown = self.text[-60:] + "|"
        d.text((px0 + 24, (py0 + py1) / 2), shown, font=f_txt, fill=(20, 20, 20), anchor="lm")
        for it in self.items:
            col = KEY if it.kind == "char" else KEY_CLOSE if it.kind == "close" else KEY_SPECIAL
            d.rounded_rectangle(it.rect, radius=16, fill=col[::-1])
            x0, y0, x1, y1 = it.rect
            label = it.label.upper() if it.kind == "char" and it.label.isalpha() else it.label
            if it.label == "i":
                label = "İ"  # Turkce buyuk noktali i
            d.text(((x0 + x1) / 2, (y0 + y1) / 2), label, font=f_key if it.kind == "char" else f_sp,
                   fill=TEXT, anchor="mm")
        self.base = cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)

    def hit(self, x, y, tolerance=40.0):
        best, best_d = None, tolerance
        for i, it in enumerate(self.items):
            x0, y0, x1, y1 = it.rect
            dd = np.hypot(max(x0 - x, 0, x - x1), max(y0 - y, 0, y - y1))
            if dd == 0:
                return i
            if dd < best_d:
                best, best_d = i, dd
        return best

    def render(self, highlight=None, progress=0.0, close_progress=0.0):
        img = self.base.copy()
        if highlight is not None:
            x0, y0, x1, y1 = self.items[highlight].rect
            cv2.rectangle(img, (x0 - 5, y0 - 5), (x1 + 5, y1 + 5), ACCENT_BGR, 8)
            if progress > 0:
                # Ilerleme: tusun altinda dolan cubuk (halka harfi kapatmasin)
                w = int((x1 - x0) * min(progress, 1.0))
                cv2.rectangle(img, (x0, y1 - 14), (x0 + w, y1), ACCENT_BGR, -1)
        return img
