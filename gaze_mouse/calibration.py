"""Oturum basi hizli kalibrasyon.

Temel model bir kez uzun kalibrasyonla egitilir. Ama kullanici her oturdugunda
basinin konumu ve egimi biraz farklidir; bu da tahminleri kaydirir VE olcekler
(ornegin asagi bakis olduğundan yukarida tahmin edilir). Tek noktali kayma
duzeltmesi sadece kaydirmayi duzeltebilir.

Burada 9 noktaya kisa bakisla temel modelin tahminleri hedeflere bir
afin donusumle (olcek + kayma + egiklik) eslenir. Afin donusum birim donusume
dogru duzenlilestirilir (ridge), boylece az veriyle asiri uyum olmaz.
Birini-disarida-birak (leave-one-out) ile o oturumdaki gercek hata olculur.
"""
import time

import cv2
import numpy as np


class SessionCorrection:
    """Temel model tahmini p (normalize x,y) -> duzeltilmis tahmin: A @ p + b."""

    def __init__(self, lam=0.02):
        self.lam = lam
        self.A = np.eye(2)
        self.b = np.zeros(2)

    def fit(self, P, T):
        """P, T: (n, 2) nokta basina temel tahmin medyani ve hedef."""
        n = len(P)
        X = np.hstack([P, np.ones((n, 1))])                  # (n, 3)
        reg = np.diag([self.lam, self.lam, 0.0])             # kaymayi cezalandirma
        prior = np.vstack([np.eye(2), np.zeros((1, 2))])     # birim donusume dogru cek
        W = np.linalg.solve(X.T @ X + reg, X.T @ T + reg @ prior)
        self.A, self.b = W[:2].T, W[2]
        return self

    def __call__(self, p):
        return self.A @ p + self.b

    @staticmethod
    def robust_keep(P, T, lam=0.02, ratio=2.5, min_err=0.06, max_drop=2):
        """Bozuk olculen noktalari (kirpma, baska yere bakma) ayikla.
        Disarida birakilinca hatasi digerlerinin medyaninin `ratio` katini ve ekranin
        `min_err` kadarini asan en kotu nokta atilir; en fazla `max_drop` nokta."""
        keep = np.ones(len(P), bool)
        for _ in range(max_drop):
            idx = np.where(keep)[0]
            if len(idx) <= 6:
                break
            e = np.linalg.norm(SessionCorrection.loo_errors(P[idx], T[idx], lam), axis=1)
            worst = int(np.argmax(e))
            if e[worst] > ratio * np.median(e) and e[worst] > min_err:
                keep[idx[worst]] = False
            else:
                break
        return keep

    @staticmethod
    def loo_errors(P, T, lam=0.02):
        """Her noktayi disarida birakip kalanlarla egitip o noktadaki hata (normalize)."""
        errs = []
        for i in range(len(P)):
            m = np.arange(len(P)) != i
            c = SessionCorrection(lam).fit(P[m], T[m])
            errs.append(c(P[i]) - T[i])
        return np.array(errs)


def calibration_points(margin=0.08, seed=None):
    xs = ys = [margin, 0.5, 1 - margin]
    pts = [(x, y) for y in ys for x in xs]
    rng = np.random.default_rng(seed)
    rng.shuffle(pts)
    return [pts[i] for i in range(len(pts))]


def run(read_features, model, sw, sh, point_sec=1.5, settle_sec=0.6, win="Gaze Mouse - kalibrasyon"):
    """Fullscreen 9 nokta gosterir. Donus: (P, T, ozellikler_listesi) - P: nokta basina temel tahmin medyani."""
    cv2.namedWindow(win, cv2.WINDOW_NORMAL)
    cv2.setWindowProperty(win, cv2.WND_PROP_FULLSCREEN, cv2.WINDOW_FULLSCREEN)

    def screen(dot=None, k=1.0, msg=None):
        img = np.zeros((sh, sw, 3), np.uint8)
        if dot is not None:
            cx, cy = int(dot[0] * sw), int(dot[1] * sh)
            r = int(36 - 22 * min(k * 2.5, 1))
            cv2.circle(img, (cx, cy), r, (0, 200, 255), -1)
            cv2.circle(img, (cx, cy), 4, (0, 0, 0), -1)
        if msg:
            size = cv2.getTextSize(msg, cv2.FONT_HERSHEY_SIMPLEX, 1.1, 2)[0]
            cv2.putText(img, msg, ((sw - size[0]) // 2, sh // 2 - 90), cv2.FONT_HERSHEY_SIMPLEX, 1.1, (255, 255, 255), 2)
        cv2.imshow(win, img)
        cv2.waitKey(1)

    t0 = time.time()
    while time.time() - t0 < 2.0:   # kisa hazirlik
        read_features()
        screen(msg="Noktalara bak (9 nokta, ~15 sn)")

    P, T, feats = [], [], []
    for tgt in calibration_points():
        preds = []
        t0 = time.time()
        while (el := time.time() - t0) < point_sec:
            f = read_features()
            screen(tgt, el / point_sec)
            if f is None or el < settle_sec:
                continue
            ear = (f[4] + f[9]) / 2
            if ear < 0.18:   # kirpma karelerini atla
                continue
            preds.append(model.predict(f[None])[0])
            feats.append((tgt, f))
        if len(preds) >= 5:
            P.append(np.median(preds, axis=0))
            T.append(tgt)
    cv2.destroyWindow(win)
    return np.array(P), np.array(T), feats
