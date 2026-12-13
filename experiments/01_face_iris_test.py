"""
Deney 01 - Yuz ve goz bebegi yapilabilirlik testi
================================================
Soru: Siradan bir web kamerasiyla goz bebegi hareketi, ekranin farkli
bolgelerine bakildigini ayirt edecek kadar olculebiliyor mu?

Akis:
  1) Ekran kararir, 3x3 = 9 noktada sirayla bir hedef belirir. Hedefe bak.
  2) Sonunda "2 kez goz kirp" yazar.
Cikti:
  data/exp01_<zaman>.csv  -> her kare icin goz ozellikleri (goruntu KAYDEDILMEZ)
  Konsola: yuz bulma orani, FPS, hedef basina ortalama / gurultu

ESC = iptal
"""
import csv
import ctypes
import os
import time

import cv2
import mediapipe as mp
import numpy as np

# MediaPipe Face Mesh nokta numaralari (refine_landmarks=True ile 478 nokta)
R_EYE = {"outer": 33, "inner": 133, "top": 159, "bottom": 145, "iris": 468,
         "ear": (33, 160, 158, 133, 153, 144)}
L_EYE = {"outer": 263, "inner": 362, "top": 386, "bottom": 374, "iris": 473,
         "ear": (362, 385, 387, 263, 373, 380)}
NOSE, FOREHEAD, CHIN = 1, 10, 152

TARGET_SEC = 2.5      # her hedefte kalma suresi
SETTLE_SEC = 0.8      # gozun hedefe oturmasi icin ilk kismi atla
BLINK_SEC = 5.0

user32 = ctypes.windll.user32
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    user32.SetProcessDPIAware()
SW, SH = user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)


def pt(lm, i, w, h):
    return np.array([lm[i].x * w, lm[i].y * h])


def ear(lm, idx, w, h):
    p = [pt(lm, i, w, h) for i in idx]
    return (np.linalg.norm(p[1] - p[5]) + np.linalg.norm(p[2] - p[4])) / (2 * np.linalg.norm(p[0] - p[3]) + 1e-6)


def eye_features(lm, eye, w, h):
    a, b = pt(lm, eye["outer"], w, h), pt(lm, eye["inner"], w, h)
    left, right = (a, b) if a[0] < b[0] else (b, a)
    iris = pt(lm, eye["iris"], w, h)
    width = np.linalg.norm(right - left) + 1e-6
    mid = (left + right) / 2
    hx = (iris[0] - left[0]) / width                 # 0 = sol kose, 1 = sag kose
    vy = (iris[1] - mid[1]) / width                  # kose cizgisine gore dikey
    return hx, vy, ear(lm, eye["ear"], w, h)


def main():
    os.makedirs(os.path.join(os.path.dirname(__file__), "..", "data"), exist_ok=True)
    out_path = os.path.join(os.path.dirname(__file__), "..", "data",
                            time.strftime("exp01_%Y%m%d_%H%M%S.csv"))
    cap = cv2.VideoCapture(0, cv2.CAP_DSHOW)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
    mesh = mp.solutions.face_mesh.FaceMesh(max_num_faces=1, refine_landmarks=True,
                                           min_detection_confidence=0.5, min_tracking_confidence=0.5)
    win = "deney01"
    cv2.namedWindow(win, cv2.WINDOW_NORMAL)
    cv2.setWindowProperty(win, cv2.WND_PROP_FULLSCREEN, cv2.WINDOW_FULLSCREEN)

    m = 0.08
    xs, ys = [m, 0.5, 1 - m], [m, 0.5, 1 - m]
    targets = [(x, y) for y in ys for x in xs]
    phases = [("bekle", None, 3.0)] + [(f"hedef{i}", t, TARGET_SEC) for i, t in enumerate(targets)] \
             + [("kirp", None, BLINK_SEC)]

    rows, frames, found = [], 0, 0
    t_start = time.time()
    pi, p_start = 0, time.time()
    while pi < len(phases):
        name, tgt, dur = phases[pi]
        now = time.time()
        if now - p_start >= dur:
            pi, p_start = pi + 1, now
            continue
        ok, frame = cap.read()
        if not ok:
            print("Kamera okunamadi"); break
        frames += 1
        h, w = frame.shape[:2]
        res = mesh.process(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))

        canvas = np.zeros((SH, SW, 3), np.uint8)
        face_ok = bool(res.multi_face_landmarks)
        if face_ok:
            found += 1
            lm = res.multi_face_landmarks[0].landmark
            rhx, rvy, rear = eye_features(lm, R_EYE, w, h)
            lhx, lvy, lear = eye_features(lm, L_EYE, w, h)
            nose = pt(lm, NOSE, w, h)
            face_h = np.linalg.norm(pt(lm, FOREHEAD, w, h) - pt(lm, CHIN, w, h))
            rows.append({
                "t": round(now - t_start, 3), "phase": name,
                "tx": tgt[0] if tgt else "", "ty": tgt[1] if tgt else "",
                "settled": int(tgt is not None and now - p_start >= SETTLE_SEC),
                "r_hx": rhx, "r_vy": rvy, "r_ear": rear,
                "l_hx": lhx, "l_vy": lvy, "l_ear": lear,
                "nose_x": nose[0] / w, "nose_y": nose[1] / h, "face_h": face_h / h,
            })

        # Ekran
        if name == "bekle":
            msg = "Kameraya bak, rahat otur. Bir nokta belirecek, ona bak."
        elif name == "kirp":
            msg = "Simdi 2 kez goz kirp"
        else:
            msg = ""
            cx, cy = int(tgt[0] * SW), int(tgt[1] * SH)
            k = (now - p_start) / dur
            r = int(40 - 25 * min(k * 2, 1))
            cv2.circle(canvas, (cx, cy), r, (0, 200, 255), -1)
            cv2.circle(canvas, (cx, cy), 5, (0, 0, 0), -1)
        if msg:
            size = cv2.getTextSize(msg, cv2.FONT_HERSHEY_SIMPLEX, 1.2, 2)[0]
            cv2.putText(canvas, msg, ((SW - size[0]) // 2, SH // 2), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (255, 255, 255), 2)
        cv2.putText(canvas, "yuz: " + ("VAR" if face_ok else "YOK"), (20, SH - 20),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0) if face_ok else (0, 0, 255), 2)
        cv2.imshow(win, canvas)
        if cv2.waitKey(1) & 0xFF == 27:
            print("Iptal edildi"); break

    elapsed = time.time() - t_start
    cap.release()
    cv2.destroyAllWindows()
    if rows:
        with open(out_path, "w", newline="") as f:
            wr = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            wr.writeheader(); wr.writerows(rows)
        print("Veri kaydedildi:", os.path.abspath(out_path))
    print(f"Kare: {frames}  FPS: {frames / elapsed:.1f}  Yuz bulma: %{100 * found / max(frames, 1):.0f}")


if __name__ == "__main__":
    main()
