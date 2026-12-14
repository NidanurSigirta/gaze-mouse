"""
Deney 07 - Coklu oturum verisiyle egitim
========================================
Sorun: tek oturumla egitilen model, baska bir gun / baska oturusta 27 cm'ye kadar
kaydi (canli test 4, 13.12.2026). Cozum denemesi: farkli oturus ve kafa konumlarinda
toplanan TUM kalibrasyon oturumlariyla egitmek.

Olcum (gercekci): "bir oturumu disarida birak" - model o oturumu hic gormeden
egitilir, o oturumun test noktalarinda hata olculur. Iki deger raporlanir:
  ham        : modelin dogrudan hatasi (yeni gun, duzeltmesiz)
  9 nokta    : canli programdaki gibi o oturumun 9 izgara noktasiyla oturum
               duzeltmesi yapildiktan sonraki hata

Kullanim:  python experiments/07_train_multi_session.py
Cikti:     data/gaze_model.joblib (tum oturumlarla egitilmis model)
"""
import glob
import os
import sys

import joblib
import numpy as np
from sklearn.linear_model import RidgeCV
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, ROOT)
from gaze_mouse import features  # noqa: E402
from gaze_mouse.calibration import SessionCorrection  # noqa: E402

PURSUIT_LAG_FRAMES = 3
SMOOTH_FRAMES = 10
ALPHAS = np.logspace(-4, 2, 13)
FT_WEIGHTS = (1, 5, 20, 50)


def load_session(path):
    d = np.load(path)
    w, h = int(d["frame_w"]), int(d["frame_h"])
    X = np.stack([features.extract(lm, w, h) for lm in d["lm"]])
    phase, settled = d["phase"], d["settled"]
    Y = np.stack([d["tx"], d["ty"]], axis=1)
    ear = (X[:, features.FEATURE_NAMES.index("r_ear")] + X[:, features.FEATURE_NAMES.index("l_ear")]) / 2
    open_level = np.median(ear[(phase == "grid") & settled])
    eyes_open = ear > 0.75 * open_level
    Yp = Y.copy()
    pur = np.where(phase == "pursuit")[0]
    Yp[pur[PURSUIT_LAG_FRAMES:]] = Y[pur[:-PURSUIT_LAG_FRAMES]]
    pursuit = np.zeros(len(phase), bool)
    pursuit[pur[PURSUIT_LAG_FRAMES:]] = True
    sw, sh = d["screen_px"]
    mm_w = d["screen_mm"][0]
    return dict(name=os.path.basename(path), X=X, Y=Y, Yp=Yp, pid=d["point_id"],
                train=(((phase == "grid") & settled) | pursuit) & eyes_open,
                grid=(phase == "grid") & settled & eyes_open,
                test=(phase == "test") & settled & eyes_open,
                open_level=open_level, to_cm=np.array([sw, sh]) / (sw / (mm_w / 10)))


def point_means(pred, Y, pid):
    ids = np.unique(pid)
    return (np.array([pred[pid == i].mean(axis=0) for i in ids]),
            np.array([Y[pid == i][0] for i in ids]))


def smooth_err(pred, s, mask):
    """Canli kullanim gibi ~0.33 sn ortalamali tahminin kare basi hatasi (cm)."""
    pid = s["pid"][mask]
    sm = pred.copy()
    for g in np.unique(pid):
        idx = np.where(pid == g)[0]
        for j, i in enumerate(idx):
            sm[i] = pred[idx[max(0, j - SMOOTH_FRAMES + 1):j + 1]].mean(axis=0)
    return np.linalg.norm((sm - s["Y"][mask]) * s["to_cm"], axis=1)


def new_model():
    return make_pipeline(StandardScaler(), RidgeCV(alphas=ALPHAS))


def main():
    paths = sorted(glob.glob(os.path.join(ROOT, "data", "calib_*.npz")))
    sessions = [load_session(p) for p in paths]
    print(f"{len(sessions)} oturum:")
    for s in sessions:
        print(f"  {s['name']}: egitim {s['train'].sum()} kare, test {s['test'].sum()} kare")
    if len(sessions) < 2:
        raise SystemExit("En az 2 oturum gerekli.")

    print(f"\n{'disarida birakilan':28s} {'ayni oturum':>11s} {'ham':>7s} {'9 nokta':>8s}   (cm, medyan)")
    rows = []
    for k, s in enumerate(sessions):
        # Referans: ayni oturumla egitim (gercekte elde edilemez, ust sinir)
        own = new_model().fit(s["X"][s["train"]], s["Yp"][s["train"]])
        e_own = np.median(smooth_err(own.predict(s["X"][s["test"]]), s, s["test"]))
        # Gercekci: o oturumu hic gormeden
        others = [o for i, o in enumerate(sessions) if i != k]
        m = new_model().fit(np.vstack([o["X"][o["train"]] for o in others]),
                            np.vstack([o["Yp"][o["train"]] for o in others]))
        pred_test = m.predict(s["X"][s["test"]])
        e_raw = np.median(smooth_err(pred_test, s, s["test"]))
        # 9 noktali oturum duzeltmesi: izgaradan 3x3'e en yakin 9 nokta
        P, T = point_means(m.predict(s["X"][s["grid"]]), s["Y"][s["grid"]], s["pid"][s["grid"]])
        want = np.array([(x, y) for y in (0.08, 0.5, 0.92) for x in (0.08, 0.5, 0.92)])
        pick = [int(np.argmin(np.linalg.norm(T - w, axis=1))) for w in want]
        corr = SessionCorrection().fit(P[pick], T[pick])
        e_corr = np.median(smooth_err(np.array([corr(p) for p in pred_test]), s, s["test"]))
        # Ince ayar: ayni 9 noktanin karelerini yuksek agirlikla egitime ekle
        ids = np.unique(s["pid"][s["grid"]])[pick]
        cal = s["grid"] & np.isin(s["pid"], ids)
        Xa = np.vstack([o["X"][o["train"]] for o in others] + [s["X"][cal]])
        Ya = np.vstack([o["Yp"][o["train"]] for o in others] + [s["Y"][cal]])
        e_ft = []
        for wgt in FT_WEIGHTS:
            sw_ = np.r_[np.ones(len(Xa) - cal.sum()), np.full(cal.sum(), wgt)]
            ft = new_model().fit(Xa, Ya, ridgecv__sample_weight=sw_)
            e_ft.append(np.median(smooth_err(ft.predict(s["X"][s["test"]]), s, s["test"])))
        rows.append((e_own, e_raw, e_corr, *e_ft))
        print(f"{s['name']:28s} {e_own:11.2f} {e_raw:7.2f} {e_corr:8.2f} " + " ".join(f"{e:7.2f}" for e in e_ft))
    r = np.array(rows)
    print(f"{'ORTALAMA':28s} {r[:, 0].mean():11.2f} {r[:, 1].mean():7.2f} {r[:, 2].mean():8.2f} "
          + " ".join(f"{e:7.2f}" for e in r[:, 3:].mean(axis=0)))
    print("ince ayar agirliklari:", FT_WEIGHTS)

    final = new_model().fit(np.vstack([s["X"][s["train"]] for s in sessions]),
                            np.vstack([s["Yp"][s["train"]] for s in sessions]))
    out = os.path.join(ROOT, "data", "gaze_model.joblib")
    joblib.dump({"model": final, "feature_names": features.FEATURE_NAMES,
                 "open_level": float(np.median([s["open_level"] for s in sessions])),
                 "sessions": [s["name"] for s in sessions]}, out)
    print(f"\nModel ({len(sessions)} oturum) kaydedildi: {os.path.abspath(out)}")


if __name__ == "__main__":
    main()
