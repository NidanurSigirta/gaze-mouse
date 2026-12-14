"""
Gaze Mouse - canli goz ile bilgisayar kontrolu
==============================================
  Baslangic : 9 noktaya bak (~15 sn oturum kalibrasyonu)
  Imlec     : baktigin yere gelir
  Menu      : gozunu ~0.6 sn kapali tut -> eylem menusu acilir
              (baktigin yerdeki ogeler + kaydir / geri / kapat)
  Secim     : menude istedigin kutuya bak, gozunu ~0.6 sn kapali tut
  F8        : duraklat / devam
  F9        : kapat

Once experiments/02_collect_calibration.py ve 03_train_evaluate.py ile
data/gaze_model.joblib olusturulmus olmali.
"""
import json
import os
import time
from collections import deque

import cv2
import joblib
import mediapipe as mp
import mss
import numpy as np
from pynput import keyboard
from pynput.keyboard import Controller as KeyController, Key
from pynput.mouse import Button, Controller

from . import calibration, features, screen, targets
from .blink import BlinkDetector
from .calibration import SessionCorrection
from .filters import FixationStabilizer
from .menu import ActionMenu

ROOT = os.path.join(os.path.dirname(__file__), "..")
MODEL_PATH = os.path.join(ROOT, "data", "gaze_model.joblib")
CLICK_LOOKBACK = 0.12        # menu, goz kapanmaya baslamadan bu kadar onceki bakis noktasinda acilir
REOPEN_HOLD = 0.25           # goz acildiktan sonra imlec bu kadar bekler
ACTION_HOLD = 0.8            # bir eylemden sonra imlec bu kadar sabit kalir
MENU_GRACE = 0.6             # menu acildiktan sonra bu sure boyunca gelen kirpmalar yok sayilir
MENU_CANDIDATES = 6
MENU_RADIUS_CM = 4.0         # menuye en fazla bu uzakliktaki ogeler alinir
SCROLL_STEPS = 5
# Imlec: 2. kullanici testinde "hala hareketli, goz yoruluyor". Deney 04 taramasinda en iyisi:
# sicramayi 4 kare onayla (titreme 0.99 -> 0.80 mm/kare); kayarak gecis (glide) her ayarda kotulestirdi.
STABILIZER = dict(radius=90, window=6, break_frames=4, drift=0.01, glide=0.0)

EAR_IDX = (features.FEATURE_NAMES.index("r_ear"), features.FEATURE_NAMES.index("l_ear"))
MENU_WIN = "Gaze Mouse - menu"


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
    keep = SessionCorrection.robust_keep(P, T)
    if not keep.all():
        print(f"  {np.sum(~keep)} kalibrasyon noktasi bozuk olculdu, atildi", flush=True)
    P, T = P[keep], T[keep]
    corr.fit(P, T)
    to_cm = np.array([sw, sh]) / px_per_cm
    before = np.linalg.norm((P - T) * to_cm, axis=1)
    loo_xy = np.abs(SessionCorrection.loo_errors(P, T) * to_cm)
    loo = np.linalg.norm(loo_xy, axis=1)
    print(f"Oturum kalibrasyonu ({len(P)} nokta):", flush=True)
    print(f"  duzeltmesiz hata  : medyan {np.median(before):.2f} cm, en kotu {before.max():.2f} cm", flush=True)
    print(f"  duzeltmeli hata*  : medyan {np.median(loo):.2f} cm, en kotu {loo.max():.2f} cm "
          f"(yatay {np.median(loo_xy[:, 0]):.2f}, dikey {np.median(loo_xy[:, 1]):.2f})", flush=True)
    print("  * her nokta, kendisi disaridayken egitilen duzeltmeyle olculdu", flush=True)
    return corr, P, T


def lookback(history, t):
    past = [p for p in history if p[0] <= t]
    return past[-1][1:] if past else (history[0][1:] if history else None)


def grab_screen():
    with mss.mss() as s:
        shot = np.array(s.grab(s.monitors[1]))
    return cv2.cvtColor(shot, cv2.COLOR_BGRA2BGR)


class App:
    def __init__(self):
        bundle = joblib.load(MODEL_PATH)
        self.model = bundle["model"]
        self.mouse, self.keys = Controller(), KeyController()
        self.sw, self.sh = screen.size_px()
        mm_w, _ = screen.size_mm()
        self.px_per_cm = self.sw / (mm_w / 10) if mm_w else 37.8
        self.cap = open_camera()
        self.mesh = mp.solutions.face_mesh.FaceMesh(max_num_faces=1, refine_landmarks=True,
                                                    min_detection_confidence=0.5, min_tracking_confidence=0.5)
        self.corr, self.cal_P, self.cal_T = session_calibration(self.cap, self.mesh, self.model,
                                                                self.sw, self.sh, self.px_per_cm)
        self.blink = BlinkDetector(bundle["open_level"])
        self.smooth = FixationStabilizer(**STABILIZER)
        self.history = deque(maxlen=60)
        self.freeze_pos = None
        self.hold_until = 0.0
        self.mode = "cursor"
        self.menu = None
        self.menu_opened = 0.0
        self.menu_hl = None
        self.menu_hl_before_close = None
        self.menu_smooth = None
        self.events = []
        self.log = {k: [] for k in ("t", "feat", "base", "gaze", "cursor")}
        self.flash, self.flash_until = "", 0.0

    # ---------------- menu ----------------
    def open_menu(self, pos, now):
        x, y = pos
        t0 = time.perf_counter()
        # Guvenlik: sadece ondeki uygulama penceresinin ogeleri aday olur. Gorev cubugu ve
        # sistem panelleri asla aday olmaz (canli test 4'te bakis ekranin altina kayinca
        # menu gorev cubugunda acildi ve ag simgesine tiklandi).
        hwnd = targets.window_at(x, y)
        if not hwnd or targets.is_system_window(hwnd):
            hwnd = targets.foreground_window()
        if hwnd and targets.is_system_window(hwnd):
            hwnd = None
        cands, n_all = [], 0
        if hwnd:
            try:
                targets.enable_browser_accessibility(hwnd)
                found = targets.find_targets(hwnd, self.sw, self.sh)
                n_all = len(found)
                cands = targets.nearest(found, x, y, k=MENU_CANDIDATES, max_dist=MENU_RADIUS_CM * self.px_per_cm)
            except Exception as e:  # uygulama erisilebilirlik vermiyorsa sadece "buraya tikla" kalir
                print("Hedefler alinamadi:", e, flush=True)
        self.menu = ActionMenu(self.sw, self.sh, (x, y), cands, grab_screen())
        cv2.namedWindow(MENU_WIN, cv2.WINDOW_NORMAL)
        cv2.setWindowProperty(MENU_WIN, cv2.WND_PROP_FULLSCREEN, cv2.WINDOW_FULLSCREEN)
        cv2.imshow(MENU_WIN, self.menu.render())
        cv2.setWindowProperty(MENU_WIN, cv2.WND_PROP_TOPMOST, 1)
        cv2.waitKey(1)
        self.mode, self.menu_opened = "menu", now
        self.menu_hl = self.menu_hl_before_close = None
        self.menu_smooth = FixationStabilizer(radius=70, window=6, break_frames=3)
        ms = (time.perf_counter() - t0) * 1000
        self.events.append({"t": now, "type": "menu_open", "x": int(x), "y": int(y),
                            "targets": n_all, "candidates": len(cands), "ms": round(ms)})
        print(f"MENU acildi ({len(cands)} aday / {n_all} hedef, {ms:.0f} ms)", flush=True)

    def close_menu(self):
        cv2.destroyWindow(MENU_WIN)
        cv2.waitKey(1)
        time.sleep(0.15)  # menu penceresi kapansin, tik alttaki uygulamaya gitsin
        self.mode, self.menu = "cursor", None

    def execute(self, idx, now):
        item = self.menu.items[idx]
        gx, gy = self.menu.gaze_xy
        self.close_menu()
        ev = {"t": now, "type": "select", "kind": item.kind, "wait_s": round(now - self.menu_opened, 2)}
        if item.kind == "target":
            t = item.target
            self.mouse.position = (int(t.cx), int(t.cy))
            self.mouse.click(Button.left)
            ev["target_kind"] = t.kind
            ev["rank"] = idx  # 0 = bakisa en yakin aday
            msg = "TIK: " + (item.label[:30] or t.kind)
        elif item.kind == "here":
            self.mouse.position = (int(gx), int(gy))
            self.mouse.click(Button.left)
            msg = "TIK: bakis noktasi"
        elif item.kind in ("scroll_up", "scroll_down"):
            self.mouse.position = (int(gx), int(gy))
            self.mouse.scroll(0, SCROLL_STEPS if item.kind == "scroll_up" else -SCROLL_STEPS)
            msg = "KAYDIR " + ("YUKARI" if item.kind == "scroll_up" else "ASAGI")
        elif item.kind == "back":
            with self.keys.pressed(Key.alt):
                self.keys.press(Key.left); self.keys.release(Key.left)
            msg = "GERI"
        else:
            msg = "menu kapatildi"
        self.events.append(ev)
        self.flash, self.flash_until = msg, now + 1.2
        print(msg, flush=True)
        self.hold_until = now + ACTION_HOLD
        self.smooth.reset()

    # ---------------- ana dongu ----------------
    def step(self, f, now):
        ear = (f[EAR_IDX[0]] + f[EAR_IDX[1]]) / 2
        event = self.blink.update(now, ear)
        closing = self.blink.closed or self.blink.eyes_closing(ear)
        base = self.model.predict(f[None])[0]
        g = self.corr(base)
        gx = float(np.clip(g[0], 0, 1)) * (self.sw - 1)
        gy = float(np.clip(g[1], 0, 1)) * (self.sh - 1)

        if self.mode == "cursor":
            if closing:
                if self.freeze_pos is None:
                    self.freeze_pos = lookback(self.history, now - CLICK_LOOKBACK)
                self.hold_until = max(self.hold_until, now + REOPEN_HOLD)
            if event == "long" and not State.paused and self.freeze_pos is not None:
                self.open_menu(self.freeze_pos, now)
                self.freeze_pos = None
            elif not closing and now >= self.hold_until:
                self.freeze_pos = None
                x, y = self.smooth(gx, gy, now)
                self.history.append((now, x, y))
                if not State.paused:
                    self.mouse.position = (int(x), int(y))
        else:  # menu
            if closing and self.menu_hl_before_close is None:
                self.menu_hl_before_close = self.menu_hl
            if event == "long" and now - self.menu_opened > MENU_GRACE:
                choice = self.menu_hl_before_close if self.menu_hl_before_close is not None else self.menu_hl
                if choice is not None:
                    self.execute(choice, now)
                    return base, g, closing
            if not closing:
                self.menu_hl_before_close = None
                mx, my = self.menu_smooth(gx, gy, now)
                hl = self.menu.hit(mx, my)
                if hl is not None:
                    self.menu_hl = hl
            cv2.imshow(MENU_WIN, self.menu.render(self.menu_hl))
        return base, g, closing

    def run(self):
        win = "Gaze Mouse"
        cv2.namedWindow(win, cv2.WINDOW_AUTOSIZE)
        cv2.moveWindow(win, 10, 10)
        fps_t, fps_n, fps = time.time(), 0, 0.0
        last_enable = 0.0
        try:
            while not State.quit:
                f = read_features(self.cap, self.mesh)
                now = time.time()
                fps_n += 1
                if now - fps_t >= 1:
                    fps, fps_n, fps_t = fps_n / (now - fps_t), 0, now
                if now - last_enable > 2.0:  # tarayici iceriginin erisilebilirligini onceden ac
                    try:
                        targets.enable_browser_accessibility(targets.foreground_window())
                    except Exception:
                        pass
                    last_enable = now

                status = "yuz yok"
                if f is not None:
                    base, g, closing = self.step(f, now)
                    self.log["t"].append(now); self.log["feat"].append(f); self.log["base"].append(base)
                    self.log["gaze"].append(g)
                    self.log["cursor"].append(self.history[-1][1:] if self.history else (np.nan, np.nan))
                    if State.paused:
                        status = "DURAKLATILDI (F8)"
                    elif self.mode == "menu":
                        status = "MENU"
                    else:
                        status = "kirpma" if closing else "AKTIF"

                panel = np.zeros((90, 340, 3), np.uint8)
                col = (0, 255, 255) if State.paused else (0, 255, 0) if status in ("AKTIF", "MENU") else (0, 165, 255)
                cv2.putText(panel, status, (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.8, col, 2)
                cv2.putText(panel, f"FPS {fps:.0f}   F8 dur   F9 kapat", (10, 60),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.45, (200, 200, 200), 1)
                if now < self.flash_until:
                    cv2.putText(panel, self.flash[:28], (10, 82), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 140, 255), 1)
                cv2.imshow(win, panel)
                cv2.setWindowProperty(win, cv2.WND_PROP_TOPMOST, 1)
                if cv2.waitKey(1) & 0xFF == 27:
                    break
        finally:
            self.cap.release()
            cv2.destroyAllWindows()
            self.save()

    def save(self):
        if not self.log["t"]:
            return
        path = os.path.join(ROOT, "data", time.strftime("session_%Y%m%d_%H%M%S.npz"))
        np.savez_compressed(path, t=np.array(self.log["t"]), feat=np.array(self.log["feat"]),
                            base=np.array(self.log["base"]), gaze=np.array(self.log["gaze"]),
                            cursor=np.array(self.log["cursor"], dtype=float),
                            events=json.dumps(self.events),
                            cal_P=self.cal_P, cal_T=self.cal_T, A=self.corr.A, b=self.corr.b,
                            screen_px=np.array([self.sw, self.sh]), px_per_cm=self.px_per_cm)
        sel = [e for e in self.events if e["type"] == "select"]
        print(f"Oturum kaydi: {os.path.abspath(path)}", flush=True)
        print(f"Menu {sum(e['type'] == 'menu_open' for e in self.events)} kez acildi, {len(sel)} secim yapildi", flush=True)


def main():
    if not os.path.exists(MODEL_PATH):
        raise SystemExit("Model yok: once 02_collect_calibration.py ve 03_train_evaluate.py calistir.")
    print(__doc__, flush=True)
    keyboard.Listener(on_press=on_key, daemon=True).start()
    App().run()


if __name__ == "__main__":
    main()
