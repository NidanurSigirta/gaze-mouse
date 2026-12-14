"""Gozle kullanilan eylem menusu.

Kullanici gozunu uzun kapatinca tam ekran acilir:
  - Sol, buyuk alan  : "Baktigin yer" - bakis noktasina en yakin tiklanabilir ogeler,
                       ekrandaki gercek goruntuleri ve adlariyla buyuk kutular halinde.
  - Sag sutun        : "Sayfa eylemleri" - hep ayni yerde duran sabit eylemler
                       (yukari/asagi kaydir, geri, kapat). Goz zamanla yerlerini ogrenir.
Neden: deney 06'da sikisik bir sayfada (YouTube) dogrudan bakarak tiklama %8, en yakin
hedefe yapisma %23 basariliydi; secenekleri buyuk kutulara acmak simulasyonda %83 verdi.

Kutular bir kez cizilir (Pillow, Turkce karakterler icin Segoe UI); her karede sadece
vurgu cizilir. Ekran goruntusu sadece bellekte tutulur, diske yazilmaz.
"""
from dataclasses import dataclass, field

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

FONT = "C:/Windows/Fonts/segoeui.ttf"
FONT_BOLD = "C:/Windows/Fonts/segoeuib.ttf"

BG = (24, 24, 24)
TILE = (45, 45, 45)
ACTION = (62, 48, 92)
TEXT = (235, 235, 235)
MUTED = (160, 160, 160)
HIGHLIGHT = (59, 130, 246)

KIND_LABELS = {"link": "Link", "dugme": "Düğme", "sekme": "Sekme", "menu": "Menü", "liste": "Liste öğesi",
               "onay kutusu": "Onay kutusu", "secenek": "Seçenek", "acilir liste": "Açılır liste",
               "yazi alani": "Yazı alanı", "agac": "Öğe"}


@dataclass
class MenuItem:
    rect: tuple                 # menu ekranindaki kutu (x0, y0, x1, y1)
    kind: str                   # "target", "here", "scroll_up", "scroll_down", "back", "close"
    target: object = None       # kind == "target" ise targets.Target
    label: str = ""
    extra: dict = field(default_factory=dict)


ACTIONS = [("scroll_up", "↑  Yukarı kaydır"), ("scroll_down", "↓  Aşağı kaydır"),
           ("back", "←  Geri"), ("close", "×  Kapat")]


def _font(size, bold=False):
    try:
        return ImageFont.truetype(FONT_BOLD if bold else FONT, size)
    except OSError:
        return ImageFont.load_default()


def _wrap(draw, text, font, max_w, max_lines=2):
    words, lines, cur = text.split(), [], ""
    for w in words:
        trial = (cur + " " + w).strip()
        if draw.textlength(trial, font=font) <= max_w:
            cur = trial
        else:
            if cur:
                lines.append(cur)
            cur = w
            if len(lines) == max_lines:
                break
    if cur and len(lines) < max_lines:
        lines.append(cur)
    if len(lines) == max_lines and " ".join(lines) != " ".join(words):
        while lines[-1] and draw.textlength(lines[-1] + "…", font=font) > max_w:
            lines[-1] = lines[-1][:-1]
        lines[-1] += "…"
    return lines


class ActionMenu:
    def __init__(self, sw, sh, gaze_xy, candidates, screenshot_bgr):
        """candidates: bakis noktasina en yakin targets.Target listesi (en yakin once)."""
        self.sw, self.sh = sw, sh
        self.gaze_xy = gaze_xy
        self.items = []
        margin, gap, top = int(sw * 0.02), int(sw * 0.012), int(sh * 0.11)
        right_w = int(sw * 0.22)
        left_x1 = sw - margin - right_w - gap

        # Sol alan: 3 x 2 aday kutusu; 6'dan az hedef varsa "Tam buraya tikla" eklenir
        cells = [("target", t) for t in candidates[:6]]
        if len(cells) < 6:
            cells.append(("here", None))
        cols, rows = 3, 2
        cw = (left_x1 - margin - gap * (cols - 1)) // cols
        ch = (sh - top - margin - gap * (rows - 1)) // rows
        for i, (kind, t) in enumerate(cells):
            r, c = divmod(i, cols)
            x0, y0 = margin + c * (cw + gap), top + r * (ch + gap)
            label = (t.name.strip() or KIND_LABELS.get(t.kind, "Öğe")) if t else "Tam buraya tıkla"
            self.items.append(MenuItem((x0, y0, x0 + cw, y0 + ch), kind, t, label))

        # Sag sutun: sabit sayfa eylemleri
        ax0 = sw - margin - right_w
        ah = (sh - top - margin - gap * (len(ACTIONS) - 1)) // len(ACTIONS)
        for i, (kind, label) in enumerate(ACTIONS):
            y0 = top + i * (ah + gap)
            self.items.append(MenuItem((ax0, y0, ax0 + right_w, y0 + ah), kind, None, label))

        self.base = self._draw_base(screenshot_bgr, margin, top)

    def _draw_base(self, shot, margin, top):
        img = Image.new("RGB", (self.sw, self.sh), BG)
        d = ImageDraw.Draw(img)
        d.text((margin, int(top * 0.28)), "Seçmek istediğine bak ve gözünü kapat", font=_font(int(self.sh * 0.035), True), fill=TEXT)
        f_label, f_kind = _font(int(self.sh * 0.026)), _font(int(self.sh * 0.02))
        for it in self.items:
            x0, y0, x1, y1 = it.rect
            is_action = it.kind not in ("target", "here")
            d.rounded_rectangle(it.rect, radius=14, fill=ACTION if is_action else TILE)
            if is_action:
                f = _font(int(self.sh * 0.04), True)
                tw = d.textlength(it.label, font=f)
                d.text(((x0 + x1 - tw) / 2, (y0 + y1) / 2 - self.sh * 0.025), it.label, font=f, fill=TEXT)
                continue
            # Ust kisim: ogenin ekrandaki goruntusu (cevresiyle birlikte) buyutulmus
            pad = 12
            label_h = int((y1 - y0) * 0.3)
            px0, py0, px1, py1 = x0 + pad, y0 + pad, x1 - pad, y1 - label_h
            if it.kind == "target":
                crop = self._crop(shot, it.target)
            else:
                gx, gy = self.gaze_xy
                crop = self._crop_box(shot, gx - 120, gy - 70, gx + 120, gy + 70)
            if crop is not None:
                ph, pw = py1 - py0, px1 - px0
                s = min(pw / crop.shape[1], ph / crop.shape[0])
                cw_, ch_ = max(1, int(crop.shape[1] * s)), max(1, int(crop.shape[0] * s))
                pic = Image.fromarray(cv2.cvtColor(cv2.resize(crop, (cw_, ch_), interpolation=cv2.INTER_CUBIC),
                                                   cv2.COLOR_BGR2RGB))
                img.paste(pic, (px0 + (pw - cw_) // 2, py0 + (ph - ch_) // 2))
            # Alt kisim: ad ve tur
            ty = y1 - label_h + 6
            for line in _wrap(d, it.label, f_label, x1 - x0 - 2 * pad):
                d.text((x0 + pad, ty), line, font=f_label, fill=TEXT)
                ty += int(self.sh * 0.03)
            kind_txt = KIND_LABELS.get(it.target.kind, "") if it.target else "Bakış noktası"
            d.text((x0 + pad, y1 - int(self.sh * 0.032)), kind_txt, font=f_kind, fill=MUTED)
        return cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)

    @staticmethod
    def _crop_box(shot, x0, y0, x1, y1):
        h, w = shot.shape[:2]
        x0, y0, x1, y1 = int(max(0, x0)), int(max(0, y0)), int(min(w, x1)), int(min(h, y1))
        if x1 - x0 < 4 or y1 - y0 < 4:
            return None
        return shot[y0:y1, x0:x1]

    def _crop(self, shot, t):
        # Ogenin kendisi + biraz cevresi (cok kucuk ogeler en az 160x90 px baglamla)
        cx, cy = t.cx, t.cy
        w, h = max(t.w * 1.3, 160), max(t.h * 1.3, 90)
        return self._crop_box(shot, cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)

    def hit(self, x, y):
        """(x, y) bakis noktasinin icinde oldugu kutu; yoksa en yakin kutu (60 px'e kadar)."""
        best, best_d = None, 60.0
        for i, it in enumerate(self.items):
            x0, y0, x1, y1 = it.rect
            dx = max(x0 - x, 0, x - x1)
            dy = max(y0 - y, 0, y - y1)
            d = (dx * dx + dy * dy) ** 0.5
            if d == 0:
                return i
            if d < best_d:
                best, best_d = i, d
        return best

    def render(self, highlight=None, gaze=None):
        img = self.base.copy()
        if highlight is not None:
            x0, y0, x1, y1 = self.items[highlight].rect
            cv2.rectangle(img, (x0 - 4, y0 - 4), (x1 + 4, y1 + 4), HIGHLIGHT[::-1], 8)
        if gaze is not None:
            cv2.circle(img, (int(gaze[0]), int(gaze[1])), 10, (200, 200, 200), 2)
        return img
