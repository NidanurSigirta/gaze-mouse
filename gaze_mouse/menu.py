"""Gozle kullanilan blok menusu.

Kullanici gozunu uzun kapatinca tam ekran acilir ve SAYFANIN KENDISINI gosterir:
  - Sayfa hafif karartilir; tiklanabilir her blok (her video tek blok) parlak ve
    cercevelidir. Bakilan blok mavi cerceveyle isaretlenir, halka dolunca acilir.
    Gorulen sey ne ise acilan da odur: tahmin edilecek bir eslestirme yok.
  - Buyuk blok yoksa (kucuk dugme / linkler) bakilan bolge BUYUTULUR; kucuk
    ogeler de boylece buyuk bloklara donusur.
  - Sag sutun: hep ayni yerde 4 buyuk dugme: Yukari, Asagi, Geri, Kapat.

Tasarim gecmisi (kullanici geri bildirimleri):
  - 6 kutu + tur etiketleri: "karisik, bilmeyen anlamaz" (15.12.2026)
  - Kirpilmis resimli 4 kutu: "resimsiz sacma yazilar", "bir cercevede 2 shorts vardi,
    hangisini acacak?", "ekran disina bakarak kapatmak sacma" (15.12.2026)
  -> "her seyi blok blok alip secsin": bu surum.

Ekran goruntusu sadece bellekte tutulur, diske yazilmaz.
"""
from dataclasses import dataclass

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

FONT = "C:/Windows/Fonts/segoeui.ttf"
FONT_BOLD = "C:/Windows/Fonts/segoeuib.ttf"

BG = (22, 22, 22)
ACTION = (86, 46, 58)          # BGR
ACTION_CLOSE = (60, 60, 60)
TEXT = (238, 238, 238)
MUTED = (170, 170, 170)
ACCENT_BGR = (246, 130, 59)
DIM = 0.35                     # blok disindaki sayfanin parlakligi

ACTIONS = [("scroll_up", "Yukarı"), ("scroll_down", "Aşağı"), ("back", "Geri"), ("close", "Kapat")]


@dataclass
class MenuItem:
    rect: tuple            # menu ekranindaki kutu (x0, y0, x1, y1)
    kind: str              # "target", "scroll_up", "scroll_down", "back", "close"
    target: object = None  # kind == "target" ise targets.Target (ekran koordinatlari)
    label: str = ""


def _font(size, bold=False):
    try:
        return ImageFont.truetype(FONT_BOLD if bold else FONT, size)
    except OSError:
        return ImageFont.load_default()


def _icon(img, kind, cx, cy, s):
    """Ikonlari cizgiyle ciz (yazi tipinden bagimsiz, her zaman net)."""
    col, t = TEXT[::-1], max(6, s // 7)
    if kind == "scroll_up":
        cv2.arrowedLine(img, (cx, cy + s // 2), (cx, cy - s // 2), col, t, tipLength=0.45)
    elif kind == "scroll_down":
        cv2.arrowedLine(img, (cx, cy - s // 2), (cx, cy + s // 2), col, t, tipLength=0.45)
    elif kind == "back":
        cv2.ellipse(img, (cx, cy), (s // 2, s // 2), 0, -90, 120, col, t)
        cv2.arrowedLine(img, (cx + 4, cy - s // 2), (cx - s // 2, cy - s // 2), col, t, tipLength=0.6)
    else:  # kapat: X
        d = s // 2 - 4
        cv2.line(img, (cx - d, cy - d), (cx + d, cy + d), col, t)
        cv2.line(img, (cx - d, cy + d), (cx + d, cy - d), col, t)


def view_rect(sw, sh):
    """Menude sayfanin cizildigi alan (sagda dugme sutunu)."""
    margin = int(sw * 0.012)
    right_w = int(sw * 0.13)
    return margin, margin, sw - right_w - 2 * margin, sh - margin


class BlockMenu:
    def __init__(self, sw, sh, gaze_xy, blocks, screenshot_bgr, zoom_region=None):
        """blocks: secilebilir targets.Target listesi (ekran koordinatlari).
        zoom_region: None = tum sayfa; (x0, y0, x1, y1) = bu bolge buyutulerek gosterilir."""
        self.sw, self.sh = sw, sh
        self.gaze_xy = gaze_xy
        self.zoomed = zoom_region is not None
        margin = int(sw * 0.012)
        right_w = int(sw * 0.13)
        self.view = view_rect(sw, sh)  # sayfa alani
        vx0, vy0, vx1, vy1 = self.view
        src = zoom_region or (0, 0, sw, sh)
        if zoom_region:
            # Bolgeyi menu alaninin oranina genislet (bos serit kalmasin), ekranin icinde tut
            sx0, sy0, sx1, sy1 = src
            va = (vx1 - vx0) / (vy1 - vy0)
            w, h = sx1 - sx0, sy1 - sy0
            if w / h < va:
                w = min(h * va, sw)
            else:
                h = min(w / va, sh)
            cx, cy = (sx0 + sx1) / 2, (sy0 + sy1) / 2
            nx0 = int(np.clip(cx - w / 2, 0, sw - w))
            ny0 = int(np.clip(cy - h / 2, 0, sh - h))
            src = (nx0, ny0, int(nx0 + w), int(ny0 + h))
        sx0, sy0, sx1, sy1 = src
        s = min((vx1 - vx0) / (sx1 - sx0), (vy1 - vy0) / (sy1 - sy0))
        ox = vx0 + ((vx1 - vx0) - (sx1 - sx0) * s) / 2
        oy = vy0 + ((vy1 - vy0) - (sy1 - sy0) * s) / 2
        self._map = lambda x, y: (ox + (x - sx0) * s, oy + (y - sy0) * s)
        page_rect = (int(ox), int(oy), int(ox + (sx1 - sx0) * s), int(oy + (sy1 - sy0) * s))

        self.items = []
        for t in blocks:
            x0, y0 = self._map(t.left, t.top)
            x1, y1 = self._map(t.right, t.bottom)
            x0, y0 = max(x0, page_rect[0]), max(y0, page_rect[1])
            x1, y1 = min(x1, page_rect[2]), min(y1, page_rect[3])
            if x1 - x0 >= 20 and y1 - y0 >= 14:
                self.items.append(MenuItem((int(x0), int(y0), int(x1), int(y1)), "target", t, t.name))
        ax0 = sw - right_w - margin
        gap = margin
        ah = (sh - 2 * margin - gap * (len(ACTIONS) - 1)) // len(ACTIONS)
        for i, (kind, label) in enumerate(ACTIONS):
            y0 = margin + i * (ah + gap)
            self.items.append(MenuItem((ax0, y0, ax0 + right_w, y0 + ah), kind, None, label))

        self.base = self._draw_base(screenshot_bgr, src, page_rect)

    def _draw_base(self, shot, src, page_rect):
        out = np.full((self.sh, self.sw, 3), BG, np.uint8)
        sx0, sy0, sx1, sy1 = src
        px0, py0, px1, py1 = page_rect
        page = cv2.resize(shot[sy0:sy1, sx0:sx1], (px1 - px0, py1 - py0),
                          interpolation=cv2.INTER_CUBIC if self.zoomed else cv2.INTER_AREA)
        out[py0:py1, px0:px1] = (page * DIM).astype(np.uint8)
        for it in self.items:
            if it.kind != "target":
                continue
            x0, y0, x1, y1 = it.rect
            out[y0:y1, x0:x1] = page[y0 - py0:y1 - py0, x0 - px0:x1 - px0]  # blok parlak
            cv2.rectangle(out, (x0 - 2, y0 - 2), (x1 + 2, y1 + 2), (200, 200, 200), 2)
        if self.zoomed:
            cv2.rectangle(out, (px0, py0), (px1 - 1, py1 - 1), (120, 120, 120), 2)

        img = Image.fromarray(cv2.cvtColor(out, cv2.COLOR_BGR2RGB))
        d = ImageDraw.Draw(img)
        f_act = _font(int(self.sh * 0.03), True)
        for it in self.items:
            if it.kind == "target":
                continue
            d.rounded_rectangle(it.rect, radius=18,
                                fill=(ACTION_CLOSE if it.kind == "close" else ACTION)[::-1])
            x0, y0, x1, y1 = it.rect
            tw = d.textlength(it.label, font=f_act)
            d.text(((x0 + x1 - tw) / 2, y1 - int(self.sh * 0.065)), it.label, font=f_act, fill=TEXT)
        out = cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)
        for it in self.items:
            if it.kind != "target":
                x0, y0, x1, y1 = it.rect
                s = int(min(x1 - x0, y1 - y0) * 0.4)
                _icon(out, it.kind, (x0 + x1) // 2, (y0 + y1) // 2 - int(self.sh * 0.025), s)
        return out

    def hit(self, x, y, tolerance=70.0):
        # 70 px (~1.3 cm): kucuk dugmelerde bakis kutunun yanina dusse de en yakin secilir
        """Bakis noktasinin icinde oldugu blok/dugme; yoksa `tolerance` px icindeki en yakini.
        Ic ice bloklarda kucuk olan (daha belirli) secilir."""
        inside = [i for i, it in enumerate(self.items)
                  if it.rect[0] <= x <= it.rect[2] and it.rect[1] <= y <= it.rect[3]]
        if inside:
            return min(inside, key=lambda i: (self.items[i].rect[2] - self.items[i].rect[0]) *
                                             (self.items[i].rect[3] - self.items[i].rect[1]))
        best, best_d = None, tolerance
        for i, it in enumerate(self.items):
            x0, y0, x1, y1 = it.rect
            dd = np.hypot(max(x0 - x, 0, x - x1), max(y0 - y, 0, y - y1))
            if dd < best_d:
                best, best_d = i, dd
        return best

    def render(self, highlight=None, progress=0.0, close_progress=0.0):
        img = self.base.copy()
        if highlight is not None:
            x0, y0, x1, y1 = self.items[highlight].rect
            cv2.rectangle(img, (x0 - 6, y0 - 6), (x1 + 6, y1 + 6), ACCENT_BGR, 8)
            if progress > 0:
                r = int(self.sh * 0.03)
                c = (min(x1, self.sw) - r - 18, y0 + r + 18)
                cv2.circle(img, c, r + 6, (20, 20, 20), -1)
                cv2.circle(img, c, r, (90, 90, 90), 8)
                cv2.ellipse(img, c, (r, r), -90, 0, 360 * min(progress, 1.0), ACCENT_BGR, 8)
        return img
