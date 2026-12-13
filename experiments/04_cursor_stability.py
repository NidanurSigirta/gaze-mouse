"""
Deney 04 - Imlec kararliligi: yumusatma filtrelerinin karsilastirmasi
====================================================================
Ilk canli denemede kullanici geri bildirimi: "imlec asiri titriyor, tiklayamiyorum".
Bu deney, kayitli test bolumunu (modelin egitimde gormedigi 12 nokta) farkli
filtrelerden gecirip olcer:
  titreme      : goz sabitken imlecin kare basina ortalama hareketi (mm)
  sabit        : imlecin hic kipirdamadigi karelerin orani
  isabet       : goz sabitken imlecin hedefe medyan uzakligi (cm)
  tepki        : yeni hedefe bakinca imlecin 3 cm yakinina gelme suresi (ms, medyan)

Kullanim: python experiments/04_cursor_stability.py [data/calib_xxx.npz]
"""
import glob
import os
import sys

import cv2
import joblib
import numpy as np

ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, ROOT)
from gaze_mouse import features  # noqa: E402
from gaze_mouse.filters import FixationStabilizer, OneEuro2D  # noqa: E402


class Raw:
    def __call__(self, x, y, t):
        return x, y


def filters():
    return {
        "ham (filtresiz)": lambda: Raw(),
        "One Euro (ilk canli surum)": lambda: OneEuro2D(min_cutoff=0.4, beta=0.005),
        "One Euro (guclu)": lambda: OneEuro2D(min_cutoff=0.1, beta=0.002),
        "Fiksasyon kilidi r=1.2 cm": lambda: FixationStabilizer(radius=70),
        "Fiksasyon kilidi r=1.6 cm": lambda: FixationStabilizer(radius=90),
        "Fiksasyon kilidi r=2.0 cm": lambda: FixationStabilizer(radius=110),
    }


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else sorted(glob.glob(os.path.join(ROOT, "data", "calib_*.npz")))[-1]
    d = np.load(path)
    w, h = int(d["frame_w"]), int(d["frame_h"])
    bundle = joblib.load(os.path.join(ROOT, "data", "gaze_model.joblib"))
    sw, sh = d["screen_px"]
    px_per_cm = sw / (d["screen_mm"][0] / 10)

    sel = np.where(d["phase"] == "test")[0]
    X = np.stack([features.extract(d["lm"][i], w, h) for i in sel])
    ear = (X[:, features.FEATURE_NAMES.index("r_ear")] + X[:, features.FEATURE_NAMES.index("l_ear")]) / 2
    pred = bundle["model"].predict(X) * (sw, sh)
    tgt = np.stack([d["tx"][sel], d["ty"][sel]], 1) * (sw, sh)
    t, settled, pid = d["t"][sel], d["settled"][sel], d["point_id"][sel]
    open_eye = ear > 0.7 * bundle["open_level"]   # canli programdaki gibi: kirparken imlec durur

    print(f"Test bolumu: {len(sel)} kare, {len(np.unique(pid))} nokta  (1 cm = {px_per_cm:.0f} px)\n")
    print(f"{'filtre':30s} {'titreme':>9s} {'sabit':>7s} {'isabet':>8s} {'tepki':>8s}")
    print(f"{'':30s} {'(mm/kare)':>9s} {'(%)':>7s} {'(cm)':>8s} {'(ms)':>8s}")
    traces = {}
    for name, make in filters().items():
        f = make()
        cur = np.zeros_like(pred)
        last = None
        for i in range(len(pred)):
            if open_eye[i] or last is None:
                last = f(pred[i, 0], pred[i, 1], t[i])
            cur[i] = last
        step = np.r_[0, np.linalg.norm(np.diff(cur, axis=0), axis=1)]
        same_point = np.r_[False, pid[1:] == pid[:-1]]
        m = settled & same_point
        jitter_mm = step[m].mean() / px_per_cm * 10
        still = (step[m] < 1).mean() * 100
        err_cm = np.median(np.linalg.norm(cur[settled] - tgt[settled], axis=1)) / px_per_cm
        reacts = []
        for g in np.unique(pid):
            idx = np.where(pid == g)[0]
            near = np.where(np.linalg.norm(cur[idx] - tgt[idx], axis=1) < 3 * px_per_cm)[0]
            reacts.append((t[idx[near[0]]] - t[idx[0]]) * 1000 if len(near) else np.nan)
        print(f"{name:30s} {jitter_mm:9.2f} {still:7.0f} {err_cm:8.2f} {np.nanmedian(reacts):8.0f}")
        traces[name] = cur

    # Gorsel: bir noktadaki imlec izleri (ham / ilk surum / fiksasyon kilidi)
    g = np.unique(pid)[5]
    idx = np.where((pid == g) & settled)[0]
    center = tgt[idx[0]]
    S, scale = 400, 3.0  # 400x400 piksel pencere, 3x buyutme
    img = np.full((S, S * 3, 3), 30, np.uint8)
    for k, name in enumerate(["ham (filtresiz)", "One Euro (ilk canli surum)", "Fiksasyon kilidi r=1.6 cm"]):
        off = np.array([S * k + S // 2, S // 2])
        pts = ((traces[name][idx] - center) / scale + off).astype(int)
        for a, b in zip(pts[:-1], pts[1:]):
            cv2.line(img, tuple(a), tuple(b), (255, 160, 60), 1)
        cv2.circle(img, tuple(off), 6, (0, 255, 0), 2)
        r = int(px_per_cm / scale)
        cv2.circle(img, tuple(off), r, (90, 90, 90), 1)
        cv2.putText(img, name, (S * k + 10, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (220, 220, 220), 1)
    cv2.putText(img, "yesil: hedef   gri halka: 1 cm   mavi: imlecin yolu (bir noktaya ~1 sn bakis)",
                (10, S - 12), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (200, 200, 200), 1)
    out = os.path.join(ROOT, "docs", "exp04_cursor_traces.png")
    cv2.imwrite(out, img)
    print("\nGorsel:", os.path.abspath(out))


if __name__ == "__main__":
    main()
