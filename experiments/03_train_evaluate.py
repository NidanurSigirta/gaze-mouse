"""
Deney 03 - Bakis modeli egitimi ve dogruluk olcumu
=================================================
02 ile toplanan veriden bakis modelini egitir ve modelin HIC GORMEDIGI
test noktalarinda hatayi santimetre olarak olcer. Ayrica cift kirpma
algilamasini etiketli kirpma bolumunde degerlendirir.

Kullanim:  python experiments/03_train_evaluate.py [data/calib_xxx.npz]
Cikti:     konsolda sonuc tablosu
           docs/exp03_test_predictions.png  (tahmin gorseli)
           data/gaze_model.joblib           (en iyi model)
"""
import glob
import os
import sys

import cv2
import joblib
import numpy as np
from sklearn.kernel_ridge import KernelRidge
from sklearn.linear_model import RidgeCV
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import PolynomialFeatures, StandardScaler

ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, ROOT)
from gaze_mouse import features  # noqa: E402

PURSUIT_LAG_FRAMES = 3   # goz, hareketli noktayi ~0.1 sn geriden takip eder
SMOOTH_FRAMES = 10       # canli kullanimdaki gibi son ~0.33 sn ortalamasi


def load(path):
    d = np.load(path)
    w, h = int(d["frame_w"]), int(d["frame_h"])
    X = np.stack([features.extract(lm, w, h) for lm in d["lm"]])
    return d, X


def models():
    alphas = np.logspace(-4, 2, 13)
    return {
        "Ridge (dogrusal)": make_pipeline(StandardScaler(), RidgeCV(alphas=alphas)),
        "Ridge (2. derece polinom)": make_pipeline(StandardScaler(), PolynomialFeatures(2), RidgeCV(alphas=alphas)),
        "Kernel Ridge (RBF)": make_pipeline(StandardScaler(), KernelRidge(kernel="rbf", alpha=0.05, gamma=0.03)),
    }


def smooth_per_point(pred, groups, n):
    out = pred.copy()
    for g in np.unique(groups):
        idx = np.where(groups == g)[0]
        for j, i in enumerate(idx):
            out[i] = pred[idx[max(0, j - n + 1):j + 1]].mean(axis=0)
    return out


def detect_blinks(t, ear, open_level):
    """Histerezisli kirpma algilama: (baslangic, bitis) zamanlari."""
    blinks, closed, start = [], False, 0.0
    for ti, e in zip(t, ear):
        if not closed and e < 0.6 * open_level:
            closed, start = True, ti
        elif closed and e > 0.8 * open_level:
            closed = False
            if 0.04 <= ti - start <= 0.5:
                blinks.append((start, ti))
    return blinks


def double_blinks(blinks, max_gap=0.7):
    out, i = [], 0
    while i < len(blinks) - 1:
        if blinks[i + 1][0] - blinks[i][1] <= max_gap:
            out.append(blinks[i][0]); i += 2
        else:
            i += 1
    return out


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else sorted(glob.glob(os.path.join(ROOT, "data", "calib_*.npz")))[-1]
    print("Veri:", os.path.abspath(path))
    d, X = load(path)
    phase, settled = d["phase"], d["settled"]
    Y = np.stack([d["tx"], d["ty"]], axis=1)
    sw, sh = d["screen_px"]
    mm_w, mm_h = d["screen_mm"]
    cm_per_px = (mm_w / 10) / sw if mm_w else 1 / 37.8
    ear = (X[:, features.FEATURE_NAMES.index("r_ear")] + X[:, features.FEATURE_NAMES.index("l_ear")]) / 2
    open_level = np.median(ear[(phase == "grid") & settled])
    eyes_open = ear > 0.75 * open_level

    # Takip bolumunde hedefi gecikme kadar kaydir
    Yp = Y.copy()
    pur = np.where(phase == "pursuit")[0]
    Yp[pur[PURSUIT_LAG_FRAMES:]] = Y[pur[:-PURSUIT_LAG_FRAMES]]

    grid = (phase == "grid") & settled & eyes_open
    pursuit = np.zeros(len(phase), bool); pursuit[pur[PURSUIT_LAG_FRAMES:]] = True
    pursuit &= eyes_open
    test = (phase == "test") & settled & eyes_open
    print(f"Kare sayisi: toplam {len(X)}, izgara {grid.sum()}, takip {pursuit.sum()}, test {test.sum()}")
    print(f"Ekran: {sw}x{sh} px, {mm_w / 10:.1f}x{mm_h / 10:.1f} cm  (1 cm = {1 / cm_per_px:.0f} px)\n")

    to_px = np.array([sw, sh])
    rows, best = [], None
    for train_name, mask in [("izgara", grid), ("izgara+takip", grid | pursuit)]:
        for mname, model in models().items():
            model.fit(X[mask], Yp[mask])
            pred = model.predict(X[test])
            sm = smooth_per_point(pred, d["point_id"][test], SMOOTH_FRAMES)
            err_frame = np.linalg.norm((pred - Y[test]) * to_px, axis=1) * cm_per_px
            err_smooth = np.linalg.norm((sm - Y[test]) * to_px, axis=1) * cm_per_px
            ex = np.abs(sm[:, 0] - Y[test][:, 0]) * sw * cm_per_px
            ey = np.abs(sm[:, 1] - Y[test][:, 1]) * sh * cm_per_px
            rows.append((train_name, mname, np.median(err_frame), np.median(err_smooth),
                         np.percentile(err_smooth, 90), np.median(ex), np.median(ey)))
            if best is None or np.median(err_smooth) < best[0]:
                best = (np.median(err_smooth), train_name, mname, model, sm)

    print(f"{'egitim':14s} {'model':28s} {'kare':>6s} {'yumusak':>8s} {'%90':>6s} {'yatay':>6s} {'dikey':>6s}   (cm, medyan)")
    for r in rows:
        print(f"{r[0]:14s} {r[1]:28s} {r[2]:6.2f} {r[3]:8.2f} {r[4]:6.2f} {r[5]:6.2f} {r[6]:6.2f}")
    err, tname, mname, model, sm = best
    print(f"\nEN IYI: {mname} / {tname}  ->  medyan hata {err:.2f} cm")

    # Model kaydi
    joblib.dump({"model": model, "feature_names": features.FEATURE_NAMES, "open_level": float(open_level)},
                os.path.join(ROOT, "data", "gaze_model.joblib"))

    # Gorsel: test hedefleri ve tahminler
    scale = 0.5
    img = np.full((int(sh * scale), int(sw * scale), 3), 30, np.uint8)
    pids = d["point_id"][test]
    for g in np.unique(pids):
        idx = pids == g
        tgt = (Y[test][idx][0] * to_px * scale).astype(int)
        pts = (sm[idx] * to_px * scale).astype(int)
        for p in pts:
            cv2.circle(img, tuple(p), 2, (255, 160, 60), -1)
        mean = pts.mean(axis=0).astype(int)
        cv2.line(img, tuple(tgt), tuple(mean), (0, 0, 255), 1)
        cv2.circle(img, tuple(tgt), 7, (0, 255, 0), 2)
    r_cm = int(err / cm_per_px * scale)
    cv2.circle(img, (40, img.shape[0] - 40), r_cm, (200, 200, 200), 1)
    cv2.putText(img, f"{err:.1f} cm", (40 + r_cm + 8, img.shape[0] - 34), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (200, 200, 200), 1)
    cv2.putText(img, f"yesil: hedef   mavi: tahmin   ({mname}, medyan hata {err:.1f} cm)", (10, 22),
                cv2.FONT_HERSHEY_SIMPLEX, 0.5, (220, 220, 220), 1)
    os.makedirs(os.path.join(ROOT, "docs"), exist_ok=True)
    out_img = os.path.join(ROOT, "docs", "exp03_test_predictions.png")
    cv2.imwrite(out_img, img)
    print("Gorsel:", os.path.abspath(out_img))

    # Cift kirpma degerlendirmesi
    bmask = np.isin(phase, ["blink_rest", "blink_cue"])
    t = d["t"][bmask]
    blinks = detect_blinks(t, ear[bmask], open_level)
    dbl = double_blinks(blinks)
    cue_windows = []
    ph, tt = phase[bmask], t
    for i in range(1, len(ph)):
        if ph[i] == "blink_cue" and ph[i - 1] != "blink_cue":
            cue_windows.append([tt[i], tt[i]])
        if ph[i] == "blink_cue":
            cue_windows[-1][1] = tt[i]
    hits = sum(any(a - 0.3 <= s <= b + 0.5 for s in dbl) for a, b in cue_windows)
    false_alarms = sum(not any(a - 0.3 <= s <= b + 0.5 for a, b in cue_windows) for s in dbl)
    print(f"\nKIRPMA: toplam {len(blinks)} kirpma, {len(dbl)} cift kirpma algilandi")
    print(f"  'CIFT KIRP' isaretlerinden yakalanan: {hits}/{len(cue_windows)}   yanlis alarm: {false_alarms}")


if __name__ == "__main__":
    main()
