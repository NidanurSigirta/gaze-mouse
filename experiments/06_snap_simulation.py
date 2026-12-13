"""
Deney 06 - Hedefe yapisma simulasyonu
====================================
Soru: Gercek bir sayfa duzeninde (deney 05'te kaydedilen YouTube), olcutugumuz bakis
hatasiyla kullanici niyet ettigi hedefe ne siklikla tiklayabilir?

Yontem (Monte Carlo):
  1) Rastgele bir hedef sec (kullanicinin "niyet ettigi" hedef), merkezine bakildigini varsay.
  2) Bakis tahminine olculmus hata kadar rastgele sapma ekle.
  3) Yontemleri karsilastir:
       dogrudan  : tik tahmin edilen noktaya; o noktadaki hedef dogru mu?
       yapisma   : tahmin edilen noktaya en yakin hedefe (dikdortgen mesafesi, en fazla 3 cm)
  Hata modelleri (cm, eksen basina normal dagilim, medyan mutlak hata = 0.674 * sigma):
       canli oturum  : yatay 0.61, dikey 1.24 medyan  (oturum kalibrasyonu, deney: canli test 3)
       deney 03      : yatay 0.83, dikey 1.09 medyan
       2 kat iyi     : canli oturumun yarisi (daha iyi bakis tahmini ne kazandirir?)

Kullanim: python experiments/06_snap_simulation.py [data/targets_xxx.npz]
"""
import glob
import os
import sys

import numpy as np

ROOT = os.path.join(os.path.dirname(__file__), "..")
N = 20000
SNAP_MAX_CM = 3.0


def rect_dist(px, py, R):
    """Noktalardan (n,) dikdortgenlere (m,4) uzaklik -> (n, m); icindeyse 0."""
    dx = np.maximum(np.maximum(R[None, :, 0] - px[:, None], 0), px[:, None] - R[None, :, 2])
    dy = np.maximum(np.maximum(R[None, :, 1] - py[:, None], 0), py[:, None] - R[None, :, 3])
    return np.hypot(dx, dy)


def smallest_containing(px, py, R):
    inside = (px[:, None] >= R[None, :, 0]) & (px[:, None] < R[None, :, 2]) & \
             (py[:, None] >= R[None, :, 1]) & (py[:, None] < R[None, :, 3])
    area = (R[:, 2] - R[:, 0]) * (R[:, 3] - R[:, 1])
    a = np.where(inside, area[None, :], np.inf)
    idx = a.argmin(1)
    idx[~inside.any(1)] = -1
    return idx


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else sorted(glob.glob(os.path.join(ROOT, "data", "targets_*.npz")))[-1]
    d = np.load(path)
    R = d["rects"].astype(float)
    ppc = float(d["px_per_cm"])
    # Chrome sekme seridi gibi ekranin en ustundeki 1 cm'lik bant da dahil, tum hedefler
    print(f"Duzen: {len(R)} hedef  ({os.path.basename(path)})")
    rng = np.random.default_rng(0)
    intent = rng.integers(0, len(R), N)
    cx = (R[intent, 0] + R[intent, 2]) / 2
    cy = (R[intent, 1] + R[intent, 3]) / 2

    sw, sh = d["screen_px"]
    models = {"canli oturum": (0.61, 1.24), "deney 03": (0.83, 1.09), "2 kat iyi bakis": (0.305, 0.62)}
    print(f"\n{'hata modeli':18s} {'dogrudan':>9s} {'yapisma':>9s} {'buyut x3':>9s} {'8 aday':>9s}   (dogru hedefe tik orani)")
    for name, (mx, my) in models.items():
        sx, sy = mx / 0.674 * ppc, my / 0.674 * ppc
        gx = cx + rng.normal(0, sx, N)
        gy = cy + rng.normal(0, sy, N)
        direct = smallest_containing(gx, gy, R) == intent
        D = rect_dist(gx, gy, R)
        snap_ok = (D.argmin(1) == intent) & (D.min(1) <= SNAP_MAX_CM * ppc)

        # Buyut + yapis: 1. bakis etrafindaki bolge ekrana 3 kat buyutulur, 2. bakista yapisma
        z = 3.0
        rw, rh = sw / z, sh / z
        ox, oy = np.clip(gx - rw / 2, 0, sw - rw), np.clip(gy - rh / 2, 0, sh - rh)
        in_region = (cx >= ox) & (cx < ox + rw) & (cy >= oy) & (cy < oy + rh)
        g2x, g2y = cx + rng.normal(0, sx / z, N), cy + rng.normal(0, sy / z, N)
        vis = (R[None, :, 2] > ox[:, None]) & (R[None, :, 0] < (ox + rw)[:, None]) & \
              (R[None, :, 3] > oy[:, None]) & (R[None, :, 1] < (oy + rh)[:, None])
        zoom_ok = in_region & (np.where(vis, rect_dist(g2x, g2y, R), np.inf).argmin(1) == intent)

        # Aday menusu: 1. bakisa en yakin 8 hedef, ekranda 4x2 buyuk dugme olarak acilir;
        # 2. bakista dugme secilir (dugme ~8.6 x 9.6 cm, hata ayni dagilimla)
        k = 8
        in_cands = (np.argsort(D, 1)[:, :k] == intent[:, None]).any(1)
        cell_w, cell_h = sw / 4, sh / 2
        pick_ok = (np.abs(rng.normal(0, sx, N)) < cell_w / 2) & (np.abs(rng.normal(0, sy, N)) < cell_h / 2)
        cand_ok = in_cands & pick_ok
        print(f"{name:18s} {direct.mean() * 100:8.0f}% {snap_ok.mean() * 100:8.0f}% "
              f"{zoom_ok.mean() * 100:8.0f}% {cand_ok.mean() * 100:8.0f}%")

    # Yapismada hata nerede? Komsu yogunluguna gore (canli oturum modeli)
    sx, sy = 0.61 / 0.674 * ppc, 1.24 / 0.674 * ppc
    gx, gy = cx + rng.normal(0, sx, N), cy + rng.normal(0, sy, N)
    ok = rect_dist(gx, gy, R).argmin(1) == intent
    C = np.c_[(R[:, 0] + R[:, 2]) / 2, (R[:, 1] + R[:, 3]) / 2]
    nn = np.sqrt(((C[:, None] - C[None]) ** 2).sum(-1)); np.fill_diagonal(nn, np.inf)
    nn_cm = nn.min(1)[intent] / ppc
    print("\nYapisma basarisi, hedefin en yakin komsusuna uzakligina gore (canli oturum modeli):")
    for lo, hi in [(0, 0.8), (0.8, 1.5), (1.5, 3), (3, 99)]:
        m = (nn_cm >= lo) & (nn_cm < hi)
        if m.any():
            print(f"  komsu {lo:>3}-{hi:<3} cm  : %{ok[m].mean() * 100:3.0f}  ({m.mean() * 100:.0f}% of hedefler)")


if __name__ == "__main__":
    main()
