"""One Euro filtresi (Casiez ve ark., CHI 2012).

Yavas hareketlerde (bakisi bir noktada tutarken) titremeyi guclu sekilde bastirir,
hizli hareketlerde (goz bir yerden digerine sicrarken) gecikmeyi azaltir.
"""
import math


class OneEuro:
    def __init__(self, min_cutoff=0.4, beta=0.005, d_cutoff=1.0):
        self.min_cutoff, self.beta, self.d_cutoff = min_cutoff, beta, d_cutoff
        self.x = self.dx = self.t = None

    @staticmethod
    def _alpha(cutoff, dt):
        r = 2 * math.pi * cutoff * dt
        return r / (r + 1)

    def __call__(self, x, t):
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

    def reset(self):
        self.x = None


class FixationStabilizer:
    """Fiksasyon kilidi: goz bir noktaya odaklanmisken imleci sabit tutar.

    Ham bakis tahmini, goz sabitken bile birkac cm titrer. Bu filtre:
      - Son `window` tahminin medyanini alir (tek karelik sicramalari yok eder).
      - Medyan, imlecin `radius` piksel yakinindaysa imleci kilitler; sadece cok yavas
        (`drift`) oranda medyana dogru kaydirir.
      - Medyan `break_frames` kare ust uste `radius` disinda kalirsa bunu gercek bir
        bakis sicramasi (sakkad) sayar ve imleci yeni noktaya tasir.
      - `glide` > 0 ise imlec yeni noktaya sicramak yerine her karede aradaki mesafenin
        bu orani kadar yaklasarak kayar (goz icin daha az yorucu).

    Varsayilanlar deney 04'te kayitli veride secildi (titreme 3 kat azaldi, isabet 1.53 -> 1.05 cm).
    """

    def __init__(self, radius=90.0, window=6, break_frames=3, drift=0.01, glide=0.0):
        self.radius, self.window, self.break_frames, self.drift = radius, window, break_frames, drift
        self.glide = glide
        self.buf = []
        self.anchor = None
        self.out = None
        self.outside = 0

    def __call__(self, x, y, t=None):
        a = self._anchor(x, y)
        if not self.glide or self.out is None:
            self.out = list(a)
        else:
            self.out[0] += self.glide * (a[0] - self.out[0])
            self.out[1] += self.glide * (a[1] - self.out[1])
        return tuple(self.out)

    def _anchor(self, x, y):
        """Kilitli bakis noktasi (glide oncesi)."""
        self.buf.append((x, y))
        if len(self.buf) > self.window:
            self.buf.pop(0)
        xs = sorted(p[0] for p in self.buf)
        ys = sorted(p[1] for p in self.buf)
        mx, my = xs[len(xs) // 2], ys[len(ys) // 2]
        if self.anchor is None:
            self.anchor = [mx, my]
            return tuple(self.anchor)
        d = math.hypot(mx - self.anchor[0], my - self.anchor[1])
        if d <= self.radius:
            self.outside = 0
            self.anchor[0] += self.drift * (mx - self.anchor[0])
            self.anchor[1] += self.drift * (my - self.anchor[1])
        else:
            self.outside += 1
            if self.outside >= self.break_frames:
                recent = self.buf[-self.break_frames:]
                self.anchor = [sum(p[0] for p in recent) / len(recent), sum(p[1] for p in recent) / len(recent)]
                self.outside = 0
        return tuple(self.anchor)

    def reset(self):
        self.buf, self.anchor, self.out, self.outside = [], None, None, 0


class OneEuro2D:
    def __init__(self, **kw):
        self.fx, self.fy = OneEuro(**kw), OneEuro(**kw)

    def __call__(self, x, y, t):
        return self.fx(x, t), self.fy(y, t)

    def reset(self):
        self.fx.reset(); self.fy.reset()
