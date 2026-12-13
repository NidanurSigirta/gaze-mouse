"""
MediaPipe Face Mesh noktalarindan (478 nokta, refine_landmarks=True) bakis ozellikleri.

Ozellikler iki gruba ayrilir:
  - Goz: goz bebeginin goz kapaklari ve koselerine gore konumu, goz acikligi
  - Bas: basin goruntudeki konumu, uzakligi ve yaklasik donus acilari
Goz ozellikleri "goz nereye bakiyor", bas ozellikleri "yuz nereye donuk" bilgisini verir;
model ikisini birlestirerek ekrandaki bakis noktasini tahmin eder.
"""
import numpy as np

R_EYE = {"outer": 33, "inner": 133, "top": 159, "bottom": 145, "iris": 468,
         "ear": (33, 160, 158, 133, 153, 144)}
L_EYE = {"outer": 263, "inner": 362, "top": 386, "bottom": 374, "iris": 473,
         "ear": (362, 385, 387, 263, 373, 380)}
NOSE_TIP, FOREHEAD, CHIN = 1, 10, 152

FEATURE_NAMES = [
    "r_hx", "r_vy", "r_top", "r_bot", "r_ear",
    "l_hx", "l_vy", "l_top", "l_bot", "l_ear",
    "head_x", "head_y", "head_scale", "yaw", "pitch", "roll",
]


def _eye(p, eye):
    a, b = p[eye["outer"]], p[eye["inner"]]
    left, right = (a, b) if a[0] < b[0] else (b, a)
    width = np.linalg.norm(right - left) + 1e-6
    mid = (left + right) / 2
    iris = p[eye["iris"]]
    e = [p[i] for i in eye["ear"]]
    ear = (np.linalg.norm(e[1] - e[5]) + np.linalg.norm(e[2] - e[4])) / (2 * np.linalg.norm(e[0] - e[3]) + 1e-6)
    return [
        (iris[0] - left[0]) / width,                 # yatay: 0 sol kose .. 1 sag kose
        (iris[1] - mid[1]) / width,                  # dikey: koseler cizgisine gore
        (iris[1] - p[eye["top"]][1]) / width,        # ust kapaga uzaklik
        (p[eye["bottom"]][1] - iris[1]) / width,     # alt kapaga uzaklik
        ear,                                         # goz acikligi
    ]


def eye_aspect_ratio(landmarks, w, h):
    """Iki gozun ortalama acikligi (kirpma algilama icin)."""
    p = landmarks[:, :2] * (w, h)
    return (_eye(p, R_EYE)[4] + _eye(p, L_EYE)[4]) / 2


def extract(landmarks, w, h):
    """landmarks: (478, 3) normalize MediaPipe noktalari -> ozellik vektoru (len(FEATURE_NAMES))."""
    p = landmarks[:, :2] * (w, h)
    r_out, l_out = p[R_EYE["outer"]], p[L_EYE["outer"]]
    iod = np.linalg.norm(l_out - r_out) + 1e-6       # goz koseleri arasi mesafe
    eyes_mid = (r_out + l_out) / 2
    nose = p[NOSE_TIP]
    head = [
        eyes_mid[0] / w, eyes_mid[1] / h,            # basin goruntudeki konumu
        iod / w,                                     # kameraya uzaklik (buyuk = yakin)
        (nose[0] - eyes_mid[0]) / iod,               # saga-sola donus (yaw) yaklasimi
        (nose[1] - eyes_mid[1]) / iod,               # yukari-asagi egim (pitch) yaklasimi
        np.arctan2(l_out[1] - r_out[1], l_out[0] - r_out[0]),  # yana yatma (roll)
    ]
    return np.array(_eye(p, R_EYE) + _eye(p, L_EYE) + head, dtype=np.float64)
