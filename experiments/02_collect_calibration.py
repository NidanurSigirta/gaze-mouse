"""
Deney 02 - Kalibrasyon verisi toplama
====================================
Ekranda gosterilen noktalara bakarken yuz noktalarini kaydeder.
Kamera goruntusu KAYDEDILMEZ, sadece MediaPipe nokta koordinatlari.

Bolumler:
  grid    : 5x4 = 20 noktaya sirayla bak            (egitim verisi)
  pursuit : ekranda yavasca gezen noktayi takip et  (ek egitim verisi)
  test    : 12 yeni rastgele noktaya bak            (modelin gormedigi, degerlendirme)
  blink   : "CIFT KIRP" yazinca cift kirp           (kirpma algilama ayari)

Cikti: data/calib_<zaman>.npz
SPACE = basla, ESC = iptal
"""
import math
import os
import sys
import time

import cv2
import mediapipe as mp
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from gaze_mouse import screen  # noqa: E402

SW, SH = screen.size_px()
POINT_SEC, SETTLE_SEC = 1.6, 0.6
PURSUIT_SEC = 24.0
MARGIN = 0.06


def build_phases():
    rng = np.random.default_rng(7)
    xs = np.linspace(MARGIN, 1 - MARGIN, 5)
    ys = np.linspace(MARGIN, 1 - MARGIN, 4)
    grid = [(x, y) for y in ys for x in xs]
    rng.shuffle(grid)
    test = [tuple(rng.uniform(MARGIN, 1 - MARGIN, 2)) for _ in range(12)]
    phases = [("grid", tuple(p), POINT_SEC) for p in grid]
    phases.append(("pursuit", None, PURSUIT_SEC))
    phases += [("test", tuple(p), POINT_SEC) for p in test]
    for _ in range(3):
        phases += [("blink_rest", (0.5, 0.5), 3.0), ("blink_cue", (0.5, 0.5), 3.0)]
    phases.append(("blink_rest", (0.5, 0.5), 2.0))
    return phases


def pursuit_pos(t):
    x = 0.5 + (0.5 - MARGIN) * math.sin(2 * math.pi * t / 12.0)
    y = 0.5 + (0.5 - MARGIN) * math.sin(2 * math.pi * t / 8.0 + math.pi / 2)
    return x, y


def text_center(img, msg, y, scale=1.1, col=(255, 255, 255)):
    size = cv2.getTextSize(msg, cv2.FONT_HERSHEY_SIMPLEX, scale, 2)[0]
    cv2.putText(img, msg, ((img.shape[1] - size[0]) // 2, y), cv2.FONT_HERSHEY_SIMPLEX, scale, col, 2)


def draw_dot(img, x, y, k):
    cx, cy = int(x * SW), int(y * SH)
    r = int(36 - 22 * min(k * 2.5, 1))
    cv2.circle(img, (cx, cy), r, (0, 200, 255), -1)
    cv2.circle(img, (cx, cy), 4, (0, 0, 0), -1)


def main():
    data_dir = os.path.join(os.path.dirname(__file__), "..", "data")
    os.makedirs(data_dir, exist_ok=True)
    out = os.path.abspath(os.path.join(data_dir, time.strftime("calib_%Y%m%d_%H%M%S.npz")))

    cap = cv2.VideoCapture(0, cv2.CAP_DSHOW)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
    mesh = mp.solutions.face_mesh.FaceMesh(max_num_faces=1, refine_landmarks=True,
                                           min_detection_confidence=0.5, min_tracking_confidence=0.5)
    win = "kalibrasyon"
    cv2.namedWindow(win, cv2.WINDOW_NORMAL)
    cv2.setWindowProperty(win, cv2.WND_PROP_FULLSCREEN, cv2.WINDOW_FULLSCREEN)

    # Giris ekrani: kullanici hazir olunca SPACE
    while True:
        ok, frame = cap.read()
        res = mesh.process(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)) if ok else None
        face = bool(res and res.multi_face_landmarks)
        img = np.zeros((SH, SW, 3), np.uint8)
        text_center(img, "KALIBRASYON (~1.5 dk)", SH // 2 - 120, 1.4, (0, 200, 255))
        text_center(img, "Rahat otur, ekrana normal mesafede bak.", SH // 2 - 50)
        text_center(img, "Turuncu noktanin ortasindaki siyah benege bak. Nokta hareket ederse takip et.", SH // 2)
        text_center(img, "'CIFT KIRP' yazinca iki kez goz kirp.", SH // 2 + 50)
        text_center(img, "Hazir olunca SPACE", SH // 2 + 130, 1.2, (0, 255, 0))
        text_center(img, "yuz: " + ("VAR" if face else "YOK - kameraya bak"), SH - 40, 0.8,
                    (0, 255, 0) if face else (0, 0, 255))
        cv2.imshow(win, img)
        key = cv2.waitKey(1) & 0xFF
        if key == 27:
            cap.release(); cv2.destroyAllWindows(); print("Iptal"); return
        if key == 32:
            break

    phases = build_phases()
    rec = {k: [] for k in ("lm", "t", "phase", "tx", "ty", "settled", "point_id")}
    frames = missing = 0
    t0 = time.time()
    pi, p_start = 0, time.time()
    w = h = None
    while pi < len(phases):
        name, tgt, dur = phases[pi]
        now = time.time()
        k = (now - p_start) / dur
        if k >= 1:
            pi, p_start = pi + 1, now
            continue
        if name == "pursuit":
            tgt = pursuit_pos(now - p_start)

        ok, frame = cap.read()
        if not ok:
            print("Kamera okunamadi"); break
        frames += 1
        h, w = frame.shape[:2]
        res = mesh.process(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
        if res.multi_face_landmarks:
            lm = res.multi_face_landmarks[0].landmark
            rec["lm"].append(np.array([(p.x, p.y, p.z) for p in lm], np.float32))
            rec["t"].append(now - t0)
            rec["phase"].append(name)
            rec["tx"].append(tgt[0]); rec["ty"].append(tgt[1])
            settled = name == "pursuit" or (now - p_start) >= SETTLE_SEC
            rec["settled"].append(settled)
            rec["point_id"].append(pi)
        else:
            missing += 1

        img = np.zeros((SH, SW, 3), np.uint8)
        if name == "pursuit":
            draw_dot(img, tgt[0], tgt[1], 1.0)
        else:
            draw_dot(img, tgt[0], tgt[1], k)
        if name == "blink_cue":
            text_center(img, "CIFT KIRP", SH // 2 - 80, 1.6, (0, 255, 255))
        labels = {"grid": "1/4 noktalara bak", "pursuit": "2/4 noktayi takip et", "test": "3/4 noktalara bak",
                  "blink_rest": "4/4 kirpma", "blink_cue": "4/4 kirpma"}
        cv2.putText(img, labels[name], (20, SH - 20), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (120, 120, 120), 1)
        cv2.imshow(win, img)
        if cv2.waitKey(1) & 0xFF == 27:
            print("Iptal edildi, veri kaydedilmedi")
            cap.release(); cv2.destroyAllWindows(); return

    elapsed = time.time() - t0
    cap.release()
    cv2.destroyAllWindows()
    mm = screen.size_mm()
    np.savez_compressed(
        out, lm=np.stack(rec["lm"]), t=np.array(rec["t"]), phase=np.array(rec["phase"]),
        tx=np.array(rec["tx"]), ty=np.array(rec["ty"]), settled=np.array(rec["settled"]),
        point_id=np.array(rec["point_id"]), frame_w=w, frame_h=h,
        screen_px=np.array([SW, SH]), screen_mm=np.array(mm))
    print("Kaydedildi:", out)
    print(f"Kare: {frames}  FPS: {frames / elapsed:.1f}  Yuz bulunamayan kare: {missing}")


if __name__ == "__main__":
    main()
