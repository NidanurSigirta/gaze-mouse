"""
Gaze Mouse - canli goz ile imlec kontrolu
=========================================
  Baslangic : 9 noktaya bak (~15 sn oturum kalibrasyonu)
  Imlec     : baktigin yere gelir
  Tik       : gozunu ~0.6 sn kapali tut (uzun kirpma)
  F8        : duraklat / devam
  F9        : kapat

Once experiments/02_collect_calibration.py ve 03_train_evaluate.py ile
data/gaze_model.joblib olusturulmus olmali.
"""
import os
import time
from collections import deque

import cv2
import joblib
import mediapipe as mp
import numpy as np
from pynput import keyboard
from pynput.mouse import Button, Controller

from . import calibration, features, screen
from .blink import BlinkDetector
from .calibration import SessionCorrection
from .filters import FixationStabilizer

ROOT = os.path.join(os.path.dirname(__file__), "..")
MODEL_PATH = os.path.join(ROOT, "data", "gaze_model.joblib")
CLICK_LOOKBACK = 0.12        # tik, goz kapanmaya baslamadan bu kadar onceki konuma
REOPEN_HOLD = 0.25           # goz acildiktan sonra imlec bu kadar bekler
CLICK_HOLD = 0.6             # tiktan sonra imlec bu kadar sabit kalir
USE_DOUBLE_BLINK = False     # ilk kullanici testinde cift kirpma zor bulundu; uzun kapatma varsayilan
# Imlec: 2. kullanici testinde "hala hareketli, goz yoruluyor". Deney 04 taramasinda en iyisi:
# sicramayi 4 kare onayla (titreme 0.99 -> 0.80 mm/kare); kayarak gecis (glide) her ayarda kotulestirdi.
STABILIZER = dict(radius=90, window=6, break_frames=4, drift=0.01, glide=0.0)

EAR_IDX = (features.FEATURE_NAMES.index("r_ear"), features.FEATURE_NAMES.index("l_ear"))


class State:
    paused = False
    quit = False


def on_key(key):
    if key == keyboard.Key.f8:
        State.paused = not State.paused
        print("DURAKLATILDI" if State.paused else "DEVAM", flush=True)
    elif key == keyboard.Key.f9:
        State.quit = True


def open_camera():
    cap = cv2.VideoCapture(0, cv2.CAP_DSHOW)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
    return cap


def read_features(cap, mesh):
    ok, frame = cap.read()
    if not ok:
        return None
    h, w = frame.shape[:2]
    res = mesh.process(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
    if not res.multi_face_landmarks:
        return None
    lm = np.array([(p.x, p.y, p.z) for p in res.multi_face_landmarks[0].landmark], np.float32)
    return features.extract(lm, w, h)


def session_calibration(cap, mesh, model, sw, sh, px_per_cm):
    """9 noktali oturum kalibrasyonu; duzeltmeyi ve olculen hatayi doner."""
    P, T, _ = calibration.run(lambda: read_features(cap, mesh), model, sw, sh)
    corr = SessionCorrection()
    if len(P) < 6:
        print("Oturum kalibrasyonu yapilamadi (yuz yeterince bulunamadi), duzeltmesiz devam", flush=True)
        return corr, P, T
    corr.fit(P, T)
    to_cm = np.array([sw, sh]) / px_per_cm
    before = np.linalg.norm((P - T) * to_cm, axis=1)
    loo = np.linalg.norm(SessionCorrection.loo_errors(P, T) * to_cm, axis=1)
    loo_xy = np.abs(SessionCorrection.loo_errors(P, T) * to_cm)
    print(f"Oturum kalibrasyonu ({len(P)} nokta):", flush=True)
    print(f"  duzeltmesiz hata  : medyan {np.median(before):.2f} cm, en kotu {before.max():.2f} cm", flush=True)
    print(f"  duzeltmeli hata*  : medyan {np.median(loo):.2f} cm, en kotu {loo.max():.2f} cm "
          f"(yatay {np.median(loo_xy[:, 0]):.2f}, dikey {np.median(loo_xy[:, 1]):.2f})", flush=True)
    print("  * her nokta, kendisi disaridayken egitilen duzeltmeyle olculdu", flush=True)
    print(f"  olcek x{corr.A[0, 0]:.2f} / y{corr.A[1, 1]:.2f}, kayma x{corr.b[0] * sw:+.0f} px / y{corr.b[1] * sh:+.0f} px",
          flush=True)
    return corr, P, T


def lookback(history, t):
    past = [p for p in history if p[0] <= t]
    return past[-1][1:] if past else (history[0][1:] if history else None)


def main():
    if not os.path.exists(MODEL_PATH):
        raise SystemExit("Model yok: once 02_collect_calibration.py ve 03_train_evaluate.py calistir.")
    bundle = joblib.load(MODEL_PATH)
    model = bundle["model"]
    print(__doc__, flush=True)

    keyboard.Listener(on_press=on_key, daemon=True).start()
    mouse = Controller()
    sw, sh = screen.size_px()
    mm_w, _ = screen.size_mm()
    px_per_cm = sw / (mm_w / 10) if mm_w else 37.8
    cap = open_camera()
    mesh = mp.solutions.face_mesh.FaceMesh(max_num_faces=1, refine_landmarks=True,
                                           min_detection_confidence=0.5, min_tracking_confidence=0.5)

    corr, cal_P, cal_T = session_calibration(cap, mesh, model, sw, sh, px_per_cm)
    blink = BlinkDetector(bundle["open_level"])
    smooth = FixationStabilizer(**STABILIZER)
    history = deque(maxlen=60)        # (t, x, y) imlec konumlari
    freeze_pos = None                 # goz kapanirken imlecin dondugu konum
    first_blink_pos = None            # cift kirpmanin ilk kirpmasindaki konum
    hold_until = 0.0
    flash, flash_until = "", 0.0
    clicks = []
    log = {k: [] for k in ("t", "feat", "base", "gaze", "cursor")}
    fps_t, fps_n, fps = time.time(), 0, 0.0

    win = "Gaze Mouse"
    cv2.namedWindow(win, cv2.WINDOW_AUTOSIZE)
    cv2.moveWindow(win, 10, 10)

    try:
        while not State.quit:
            f = read_features(cap, mesh)
            now = time.time()
            fps_n += 1
            if now - fps_t >= 1:
                fps, fps_n, fps_t = fps_n / (now - fps_t), 0, now

            status = "yuz yok"
            if f is not None:
                ear = (f[EAR_IDX[0]] + f[EAR_IDX[1]]) / 2
                event = blink.update(now, ear)
                closing = blink.closed or blink.eyes_closing(ear)
                if event == "double" and not USE_DOUBLE_BLINK:
                    event = None

                if closing:
                    if freeze_pos is None:
                        freeze_pos = lookback(history, now - CLICK_LOOKBACK)
                    hold_until = max(hold_until, now + REOPEN_HOLD)
                if event == "blink":
                    first_blink_pos = freeze_pos
                elif event in ("double", "long") and not State.paused:
                    # cift kirpmada ilk kirpmanin, uzun kapatmada bu kapatmanin konumu
                    pos = first_blink_pos if event == "double" else freeze_pos
                    if pos is not None:
                        mouse.position = (int(pos[0]), int(pos[1]))
                        mouse.click(Button.left)
                        clicks.append((now, pos[0], pos[1]))
                        flash, flash_until = "TIK!", now + 0.8
                        kind = "cift kirpma" if event == "double" else "uzun kapatma"
                        print(f"TIK #{len(clicks)} [{kind}] ({int(pos[0])}, {int(pos[1])})", flush=True)
                        hold_until = now + CLICK_HOLD
                    first_blink_pos = None

                base = model.predict(f[None])[0]
                g = corr(base)
                if not closing and now >= hold_until:
                    freeze_pos = None
                    x = float(np.clip(g[0], 0, 1)) * (sw - 1)
                    y = float(np.clip(g[1], 0, 1)) * (sh - 1)
                    x, y = smooth(x, y, now)
                    history.append((now, x, y))
                    if not State.paused:
                        mouse.position = (int(x), int(y))
                log["t"].append(now); log["feat"].append(f); log["base"].append(base)
                log["gaze"].append(g); log["cursor"].append(history[-1][1:] if history else (np.nan, np.nan))
                status = "DURAKLATILDI (F8)" if State.paused else ("kirpma" if closing else "AKTIF")

            panel = np.zeros((90, 300, 3), np.uint8)
            col = (0, 255, 255) if State.paused else (0, 255, 0) if status == "AKTIF" else (0, 165, 255)
            cv2.putText(panel, status, (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.8, col, 2)
            cv2.putText(panel, f"FPS {fps:.0f}  tik {len(clicks)}  F8 dur  F9 kapat", (10, 60),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.45, (200, 200, 200), 1)
            if now < flash_until:
                cv2.putText(panel, flash, (200, 32), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 140, 255), 2)
            cv2.imshow(win, panel)
            cv2.setWindowProperty(win, cv2.WND_PROP_TOPMOST, 1)
            if cv2.waitKey(1) & 0xFF == 27:
                break
    finally:
        cap.release()
        cv2.destroyAllWindows()
        if log["t"]:
            path = os.path.join(ROOT, "data", time.strftime("session_%Y%m%d_%H%M%S.npz"))
            np.savez_compressed(path, t=np.array(log["t"]), feat=np.array(log["feat"]),
                                base=np.array(log["base"]), gaze=np.array(log["gaze"]),
                                cursor=np.array(log["cursor"], dtype=float), clicks=np.array(clicks),
                                cal_P=cal_P, cal_T=cal_T, A=corr.A, b=corr.b,
                                screen_px=np.array([sw, sh]), px_per_cm=px_per_cm)
            print("Oturum kaydi:", os.path.abspath(path), flush=True)
        print(f"Kapandi. Toplam tik: {len(clicks)}", flush=True)


if __name__ == "__main__":
    main()
