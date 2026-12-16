"""
Gaze Mouse - canli goz ile bilgisayar kontrolu
==============================================
  Baslangic : 9 noktaya bak (~15 sn oturum kalibrasyonu)
  Imlec     : baktigin yere gelir
  Menu      : gozunu ~0.6 sn kapali tut -> blok menusu acilir: sayfanin kendisi,
              tiklanabilir her sey (her video) ayri bir parlak blok; buyuk blok
              yoksa bakilan bolge buyutulur. Sagda yukari / asagi / geri / kapat.
  Secim     : istedigin bloga bak ve bekle (halka dolunca secilir)
              Yukari/asagi bir kez kaydirir ve menuyu kapatir (sayfa okunabilir)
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

from . import calibration, features, screen, targets, vision
from .blink import BlinkDetector
from .calibration import SessionCorrection
from .filters import FixationStabilizer
from .keyboard import GazeKeyboard
from .menu import BlockMenu, view_rect

ROOT = os.path.join(os.path.dirname(__file__), "..")
MODEL_PATH = os.path.join(ROOT, "data", "gaze_model.joblib")
CLICK_LOOKBACK = 0.12        # menu, goz kapanmaya baslamadan bu kadar onceki bakis noktasinda acilir
REOPEN_HOLD = 0.25           # goz acildiktan sonra imlec bu kadar bekler
ACTION_HOLD = 0.8            # bir eylemden sonra imlec bu kadar sabit kalir
MENU_GRACE = 1.5             # menu acildiktan sonra okuma payi: bu sure boyunca secim sayilmaz
FOCUS_ZOOM = 1.6             # kucuk ogelerde: bakisin cevresindeki ekranin 1/1.6'si buyutulur
BIG_TARGET_CM = 2.5          # bakilan oge en az bu kadar buyukse (video karti) buyutme yok
TASKBAR_REACH_CM = 0.3       # bakis gorev cubuguna bu kadar yakinsa gorev cubugu menusu
TASKBAR_APPS_MAX_X = 0.80    # gorev cubugunda bu orandan sagi sistem tepsisi (ag, ses, saat):
                             # asla aday olmaz. 1920 px'te uygulamalar ~1460'a, tepsi 1658'den baslar
STATUS_WIN = "Gaze Mouse"
# Gozle yazma klavyesi (canli test 16)
TEXT_KINDS = {"yazi alani", "acilir liste"}  # secilince klavye acilir (Google/YouTube arama kutusu)
KB_GRACE = 1.0               # klavye acilinca tuslara bakip yerlesme payi
KEY_DWELL_SEC = 1.3          # harf tusu icin bakma suresi (menudeki 2 sn yazarken cok yavas)
KEY_PAUSE = 0.35             # bir harften sonra kisa ara: ayni harf hemen tekrar yazilmasin
SCROLL_STEPS = 4            # canli test 6: 5 adim + otomatik tekrar "cok hizli kayiyor";
                             # artik tekrar yok, her kaydirma tek secim -> biraz daha uzun adim
SCROLL_STEP_PAUSE = 0.08     # adimlar arasi bekleme: sayfa ziplamak yerine yumusak kayar
# Bakip bekle secimi: kullanici "surekli goz kapatmak asiri yoruyor" (15.12.2026).
# Canli test 6: 1.0 sn ile "okuyamadan seciliyor" -> okuma ve yonlendirme ayni gozle
# yapildigi icin sure uzun olmali.
DWELL_SEC = 2.0              # kutuya bu kadar bakinca secilir
DWELL_SCROLL_SEC = 1.5       # kaydirma oklari (tekrarli kullanim)
DWELL_BREAK_SEC = 0.3        # bakis bu kadar kisa sure kutudan cikarsa sayac sifirlanmaz
MENU_TIMEOUT = 30.0          # hicbir sey secilmezse menu kendiliginden kapanir
OFFSET_GAIN = 0.25           # kendini duzelten kalibrasyon: her secimde farkin %25'i
OFFSET_MAX_STEP_CM = 1.0     # tek secimde en fazla bu kadar duzeltme
OFFSET_MAX_BLOCK_CM = 5.0    # sadece bundan kucuk kutulardan ogren (dugmeler, buyutecteki linkler)
# Imlec: 2. kullanici testinde "hala hareketli, goz yoruluyor". Deney 04 taramasinda en iyisi:
# sicramayi 4 kare onayla (titreme 0.99 -> 0.80 mm/kare); kayarak gecis (glide) isabeti kotulestirdi.
# Canli test 6: "mouse cok hizli kipirdiyor, sakin olsun". Artik tiklama menuden yapildigi ve menu
# imlecin degil bakisin kilit noktasinda acildigi icin glide'in gecikmesi isabeti etkilemiyor:
#   break_frames 8 : okurken yapilan kisa bakislar (<0.27 sn) imleci oynatmaz
#   glide 0.12     : imlec yeni noktaya ziplamaz, ~0.6 sn'de yumusakca kayar
# Canli test 7'de glide 0.06 / break 12 (gecis ~1.6 sn) "asiri yavas, normalin azicik yavasi
# olsun" dendi -> ara ayar (gecis ~0.9 sn). Canli test 5 verisinde ortalama hiz:
#   eski 22.6 cm/sn (gecis 0.13 sn)  |  bu ayar 14.7 cm/sn  |  cok yavas 9.4 cm/sn
STABILIZER = dict(radius=100, window=8, break_frames=8, drift=0.01, glide=0.12)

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


CAL_RETRY_CM = 3.0           # canli test 8: 4.7 cm'lik kalibrasyonla tum oturum zor gecti
CAL_MAX_TRIES = 2


def _show_message(sw, sh, text, sec=2.0):
    img = np.zeros((sh, sw, 3), np.uint8)
    size = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, 1.4, 3)[0]
    cv2.putText(img, text, ((sw - size[0]) // 2, sh // 2), cv2.FONT_HERSHEY_SIMPLEX, 1.4, (255, 255, 255), 3)
    cv2.namedWindow("Gaze Mouse - mesaj", cv2.WINDOW_NORMAL)
    cv2.setWindowProperty("Gaze Mouse - mesaj", cv2.WND_PROP_FULLSCREEN, cv2.WINDOW_FULLSCREEN)
    cv2.imshow("Gaze Mouse - mesaj", img)
    cv2.waitKey(int(sec * 1000))
    cv2.destroyWindow("Gaze Mouse - mesaj")


def _calibrate_once(cap, mesh, model, sw, sh, px_per_cm):
    """Bir 9 noktali kalibrasyon turu: (duzeltme, P, T, medyan hata cm) - basarisizsa hata inf."""
    P, T, _ = calibration.run(lambda: read_features(cap, mesh), model, sw, sh)
    corr = SessionCorrection()
    if len(P) < 6:
        print("Kalibrasyon yapilamadi (yuz yeterince bulunamadi)", flush=True)
        return corr, P, T, np.inf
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
    return corr, P, T, float(np.median(loo))


def session_calibration(cap, mesh, model, sw, sh, px_per_cm):
    """9 noktali oturum kalibrasyonu. Olculen hata CAL_RETRY_CM'den kotuyse bir kez daha
    yapilir ve iki denemeden iyisi kullanilir."""
    best = None
    for attempt in range(CAL_MAX_TRIES):
        if attempt:
            _show_message(sw, sh, "Kalibrasyon iyi olmadi - bir kez daha. Basini sabit tut.")
        res = _calibrate_once(cap, mesh, model, sw, sh, px_per_cm)
        if best is None or res[3] < best[3]:
            best = res
        if res[3] <= CAL_RETRY_CM:
            break
        print(f"  hata {res[3]:.2f} cm > {CAL_RETRY_CM} cm", flush=True)
    if len(best) and best[3] > CAL_RETRY_CM:
        print(f"  en iyi deneme kullaniliyor ({best[3]:.2f} cm)", flush=True)
    return best[0], best[1], best[2]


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
        self.work_bottom = vision.work_area_bottom()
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
        self.menu_smooth = None
        self.events = []
        self.log = {k: [] for k in ("t", "feat", "base", "gaze", "cursor")}
        self.flash, self.flash_until = "", 0.0

    # ---------------- menu ----------------
    def open_menu(self, pos, now, auto=False):
        """auto=True: kaydirmadan sonra kendiliginden yeniden acilis (bekleme suresi yok)."""
        x, y = pos
        t0 = time.perf_counter()
        # Guvenlik: sadece ondeki uygulama penceresinin ogeleri aday olur. Gorev cubugu ve
        # sistem panelleri asla aday olmaz (canli test 4'te bakis ekranin altina kayinca
        # menu gorev cubugunda acildi ve ag simgesine tiklandi).
        # Istisna: gorev cubuguna bakiliyorsa sadece UYGULAMA dugmeleri (Chrome, YouTube...)
        # aday olur; sistem tepsisi (ag, ses, saat) asla. Kullanici (canli test 16): "youtubedeyim,
        # asagida gozlerimi kapatiyorum, Google'a gecemiyorum".
        bottom = self.work_bottom or self.sh
        on_taskbar = bottom < self.sh and y >= bottom - TASKBAR_REACH_CM * self.px_per_cm
        if on_taskbar:
            hwnd = targets.taskbar_window()
        else:
            hwnd = targets.window_at(x, y)
            if not hwnd or targets.is_system_window(hwnd):
                hwnd = targets.foreground_window()
            if hwnd and targets.is_system_window(hwnd):
                hwnd = None
        # "Geri" tusu bu pencereye gitmeli (gorev cubugunda: ondeki uygulama)
        self.menu_hwnd = targets.foreground_window() if on_taskbar else hwnd
        n_all, found = 0, []
        # Durum penceremiz ekran goruntusune ve hedeflere girmesin (canli test 14: "kirpma"
        # yazisi ve pencere dugmeleri menude cercevelenmisti)
        try:
            cv2.moveWindow(STATUS_WIN, -3000, -3000)
            cv2.waitKey(1)
        except cv2.error:
            pass  # durum penceresi yoksa (testler)
        # Imleci 1 px oynat: YouTube oynaticisi imlec durunca dugmelerini (ayarlar, altyazi, hiz)
        # gizler; gozle bakarken imlec sabit kaldigi icin menude bu dugmeler yoktu (canli test 15).
        mouse = getattr(self, "mouse", None)
        if mouse is not None:
            px, py = mouse.position
            mouse.position = (px + 1, py)
            mouse.position = (px, py)
            time.sleep(0.15)  # dugmelerin belirme animasyonu
        else:
            time.sleep(0.03)
        shot = grab_screen()
        if hwnd:
            try:
                targets.enable_browser_accessibility(hwnd)
                found = targets.find_targets(hwnd, self.sw, self.sh)
                if not found:  # tarayici erisilebilirligi yeni acildiysa agac bir an bos gelir
                    time.sleep(0.3)
                    found = targets.find_targets(hwnd, self.sw, self.sh)
                n_all = len(found)
            except Exception as e:  # erisilebilirlik yoksa sadece goruntudeki kartlar kalir
                print("Hedefler alinamadi:", e, flush=True)
        vx0, vy0, vx1, vy1 = view_rect(self.sw, self.sh)
        zw = self.sw / FOCUS_ZOOM
        zh = zw * (vy1 - vy0) / (vx1 - vx0)  # menu alaniyla ayni oran: bos serit yok

        def zoom_at(y_lo, y_hi):
            zx0 = int(np.clip(x - zw / 2, 0, self.sw - zw))
            zy0 = int(np.clip(y - zh / 2, y_lo, max(y_hi - zh, y_lo)))
            return (zx0, zy0, int(zx0 + zw), int(min(zy0 + zh, y_hi)))

        if on_taskbar:
            # Gorev cubugu: sadece uygulama dugmeleri, buyutulmus
            cards = []
            rest = [t for t in found if t.top >= bottom - 4 and t.cx < TASKBAR_APPS_MAX_X * self.sw]
            zoom = zoom_at(0, self.sh)
            blocks = rest
        else:
            # Video kartlari ekran goruntusunden (kullanicinin gordugu gibi); diger ogeler UIA'dan,
            # ama sadece ekranda gercekten gorunenler (eski sayfanin gizli ogeleri elenir).
            cards, rest = vision.build_units(found, shot, max_y=self.work_bottom)
            els = vision.page_elements(rest, self.sw, bottom)
            # Buyutme karari BAKILAN OGENIN BOYUTUNA gore. Kullanici (canli test 16): "buyuk
            # olan yerler (videonun buyuk her yeri tiklayinca aciliyor) buyumesin; araclar
            # sekmesi gibi tiklama alani kucuk olan yerlerde buyusun".
            big_px = BIG_TARGET_CM * self.px_per_cm
            is_big = lambda t: min(t.w, t.h) >= big_px
            pad = 0.4 * self.px_per_cm
            pool = cards + els
            under = [t for t in pool if t.left - pad <= x <= t.right + pad and t.top - pad <= y <= t.bottom + pad]
            looked = (min(under, key=lambda t: t.w * t.h) if under else
                      (targets.nearest(pool, x, y, k=1, max_dist=1.5 * self.px_per_cm) or [None])[0])
            if looked is not None and is_big(looked):
                # Buyuk hedef (video karti, oynayan onizleme...): tum ekran, buyuk her sey blok
                blocks, zoom = cards + [t for t in els if is_big(t)], None
            else:
                # Kucuk hedefler: bakisin cevresi buyutulur, bolgedeki her oge blok olur
                zoom = zoom_at(0, bottom)
                inreg = lambda t: zoom[0] <= t.cx <= zoom[2] and zoom[1] <= t.cy <= zoom[3]
                blocks = [t for t in pool if inreg(t)]
        cands = blocks
        self.menu = BlockMenu(self.sw, self.sh, (x, y), blocks, shot, zoom_region=zoom)
        self._show_menu(now, grace=0.0 if auto else MENU_GRACE)
        ms = (time.perf_counter() - t0) * 1000
        self.events.append({"t": now, "type": "menu_open", "x": int(x), "y": int(y), "auto": auto,
                            "targets": n_all, "cards": len(cards), "candidates": len(cands),
                            "candidate_cards": sum(c.kind == "kart" for c in cands),
                            "zoom": zoom is not None, "visible": len(rest), "ms": round(ms)})
        print(f"MENU acildi ({len(cands)} aday / {n_all} hedef, {ms:.0f} ms)", flush=True)

    def _show_menu(self, now, grace):
        cv2.namedWindow(MENU_WIN, cv2.WINDOW_NORMAL)
        cv2.setWindowProperty(MENU_WIN, cv2.WND_PROP_FULLSCREEN, cv2.WINDOW_FULLSCREEN)
        cv2.imshow(MENU_WIN, self.menu.render())
        cv2.setWindowProperty(MENU_WIN, cv2.WND_PROP_TOPMOST, 1)
        cv2.waitKey(1)
        self.mode, self.menu_opened = "menu", now
        self.menu_ready = now + grace
        self.menu_hl = None
        self.dwell_idx, self.dwell_start, self.dwell_seen = None, now, now
        self.dwell_gaze = []
        self.last_frame = now
        self.menu_smooth = FixationStabilizer(radius=70, window=6, break_frames=3)

    # ---------------- klavye ----------------
    def open_keyboard(self, now):
        """Yazi alani secildikten sonra gozle yazma klavyesi (canli test 16: Google arama
        kutusu secildi ama yazilamadigi icin takildi)."""
        self.kb_text = ""
        self.menu = GazeKeyboard(self.sw, self.sh)
        self._show_menu(now, grace=KB_GRACE)
        # Goz hala az once secilen yazi kutusunun menudeki yerinde
        gx, gy = getattr(self, "last_select_xy", (None, None))
        self.kb_block = self.menu.hit(gx, gy) if gx is not None else None
        self.events.append({"t": now, "type": "keyboard_open"})
        print("KLAVYE acildi", flush=True)

    def press_key(self, idx, now, how):
        """Klavye tusu: harfi odaktaki yazi alanina gonder, klavye acik kalir.
        Gizlilik: yazilan harfler kayda / konsola YAZILMAZ, sadece tus turu."""
        item = self.menu.items[idx]
        learned = self.learn_offset(idx) if how == "dwell" else None
        self.events.append({"t": now, "type": "key", "kind": item.kind, "how": how,
                            "wait_s": round(now - self.menu_opened, 2), "offset_step_cm": learned})
        if item.kind == "close":
            self.close_menu()
            print("klavye kapatildi", flush=True)
            self.hold_until = now + ACTION_HOLD
            self.smooth.reset()
            return
        # Tuslar tarayiciya gitsin: klavye penceremiz ustte kalir ama odak tarayicida olmali
        if getattr(self, "menu_hwnd", None):
            targets.activate_window(self.menu_hwnd)
            time.sleep(0.05)
        if item.kind == "char":
            self.keys.type(item.label)
            self.kb_text += item.label
        elif item.kind == "space":
            self.keys.type(" ")
            self.kb_text += " "
        elif item.kind == "backspace":
            self.keys.press(Key.backspace); self.keys.release(Key.backspace)
            self.kb_text = self.kb_text[:-1]
        elif item.kind == "enter":
            self.keys.press(Key.enter); self.keys.release(Key.enter)
            self.close_menu()
            print("ARA (Enter)", flush=True)
            self.hold_until = now + ACTION_HOLD
            self.smooth.reset()
            return
        # Klavye acik kalir; ayni tus ancak yeniden tam sure bakilinca tekrar yazilir
        self.menu.set_text(self.kb_text)
        self.kb_block = idx                         # ayni tus, goz baska tusa gecmeden tekrar yazilmaz
        self.menu_opened = now                      # zaman asimi her tusta yeniden baslar
        self.menu_ready = now + KEY_PAUSE
        self.dwell_idx, self.dwell_start, self.dwell_seen = None, now, now
        self.dwell_gaze, self.menu_hl = [], None
        cv2.imshow(MENU_WIN, self.menu.render())
        try:
            cv2.setWindowProperty(MENU_WIN, cv2.WND_PROP_TOPMOST, 1)
        except cv2.error:
            pass

    def close_menu(self):
        self.kb_block = None
        cv2.destroyWindow(MENU_WIN)
        cv2.waitKey(1)
        time.sleep(0.15)  # menu penceresi kapansin, tik alttaki uygulamaya gitsin
        self.mode, self.menu = "cursor", None

    def learn_offset(self, idx):
        """Kendini duzelten kalibrasyon: bakip bekleyerek secilen kutunun ortasi ile o sirada
        olculen bakisin medyani arasindaki farkin kucuk bir kismini oturum duzeltmesine ekle.
        Kullanici kutunun tam ortasina bakmayabilir, bu yuzden kazanc dusuk ve adim sinirli;
        sistematik kayma (canli test 8: "ortadakine bakmak icin saga sola bakmam gerekiyor")
        birkac secimde azalir."""
        if len(self.dwell_gaze) < 15:
            return None
        x0, y0, x1, y1 = self.menu.items[idx].rect
        if max(x1 - x0, y1 - y0) > OFFSET_MAX_BLOCK_CM * self.px_per_cm:
            return None  # buyuk blokta (video karti) goz merkeze degil resme bakar: kayma sanma
        center = np.array([(x0 + x1) / 2 / self.sw, (y0 + y1) / 2 / self.sh])
        err = center - np.median(np.array(self.dwell_gaze), axis=0)
        step = OFFSET_GAIN * err
        limit = OFFSET_MAX_STEP_CM * self.px_per_cm / np.array([self.sw, self.sh])
        step = np.clip(step, -limit, limit)
        self.corr.b = self.corr.b + step
        return (step * np.array([self.sw, self.sh]) / self.px_per_cm).round(2).tolist()

    def execute(self, idx, now, how="dwell"):
        if isinstance(self.menu, GazeKeyboard):
            return self.press_key(idx, now, how)
        item = self.menu.items[idx]
        open_kb = False
        x0, y0, x1, y1 = item.rect
        self.last_select_xy = ((x0 + x1) / 2, (y0 + y1) / 2)  # secim aninda gozun menudeki yeri
        learned = self.learn_offset(idx) if how == "dwell" else None
        gx, gy = self.menu.gaze_xy
        self.close_menu()
        ev = {"t": now, "type": "select", "kind": item.kind, "how": how,
              "wait_s": round(now - self.menu_opened, 2), "offset_step_cm": learned}
        # Not: eskiden kaydirmadan sonra menu kendiliginden yeniden aciliyordu (surekli kaydirma).
        # Canli test 7: "yorumlari okumak istiyorum ama istemeden menu aciliyor ve asagi kayiyor,
        # benden bagimsiz acilmasin" -> her kaydirmadan sonra menu kapanir, sayfa okunabilir.
        if item.kind in ("scroll_up", "scroll_down"):
            self.mouse.position = (int(gx), int(gy))
            for _ in range(SCROLL_STEPS):
                self.mouse.scroll(0, 1 if item.kind == "scroll_up" else -1)
                time.sleep(SCROLL_STEP_PAUSE)
            msg = "KAYDIR " + ("YUKARI" if item.kind == "scroll_up" else "ASAGI")
        elif item.kind == "target":
            t = item.target
            px, py = t.click if t.click else (t.cx, t.cy)
            self.mouse.position = (int(px), int(py))
            self.mouse.click(Button.left)
            ev["target_kind"] = t.kind
            ev["rank"] = idx  # 0 = bakisa en yakin aday
            msg = "TIK: " + (item.label[:30] or t.kind)
            open_kb = t.kind in TEXT_KINDS  # arama kutusu: yazmak icin klavye
        elif item.kind == "here":
            self.mouse.position = (int(gx), int(gy))
            self.mouse.click(Button.left)
            msg = "TIK: bakis noktasi"
        elif item.kind == "back":
            # Canli test 12: "geriye basinca sayfadan cikmadi". Menu kapaninca klavye odagi
            # tarayiciya degil durum penceremize geciyordu; once menunun acildigi pencereyi one al.
            if getattr(self, "menu_hwnd", None):
                targets.activate_window(self.menu_hwnd)
                time.sleep(0.05)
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
        if open_kb:
            time.sleep(0.2)  # tiklama yazi alanina odaklansin
            self.open_keyboard(now)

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
                # Menu, imlecin (kayan, gecikmeli) degil bakisin kilit noktasinda acilir
                self.history.append((now, *self.smooth.anchor))
                if not State.paused:
                    self.mouse.position = (int(x), int(y))
        else:
            self.menu_step(g, gx, gy, closing, event, now)
        return base, g, closing

    def menu_step(self, g, gx, gy, closing, event, now):
        """Menu: bakip bekle ile secim. Kapatma "Kapat" dugmesiyle (kullanici: ekran disina
        bakarak kapatmak sacma) ya da uzun sure hicbir sey secilmezse kendiliginden."""
        dt, self.last_frame = now - self.last_frame, now
        # Uzun kapatma da hala secer (bakip beklemeye alternatif)
        if event == "long" and now > self.menu_ready and self.menu_hl is not None:
            self.execute(self.menu_hl, now, how="blink")
            return
        if closing:
            # Kirpma sirasinda sayaclar durur (kirpma secimi bozmasin)
            self.dwell_start += dt
            self.dwell_seen = now
            cv2.imshow(MENU_WIN, self.menu.render(self.menu_hl))
            return

        if now - self.menu_opened > MENU_TIMEOUT:
            self.close_menu()
            self.events.append({"t": now, "type": "select", "kind": "close", "how": "timeout",
                                "wait_s": round(now - self.menu_opened, 2)})
            print("menu kapatildi (zaman asimi)", flush=True)
            self.hold_until = now + ACTION_HOLD
            self.smooth.reset()
            return

        # Bakip bekle
        mx, my = self.menu_smooth(gx, gy, now)
        hl = self.menu.hit(mx, my)
        if getattr(self, "kb_block", None) is not None:
            # Klavye: acilista bakisin altindaki tus ve az once basilan tus, goz baska bir
            # tusa gecene kadar secilmez (aksi halde istemeden harf / ayni harf tekrar tekrar)
            if hl == self.kb_block:
                hl = None
            elif hl is not None:
                self.kb_block = None
        if hl is not None and hl == self.dwell_idx:
            self.dwell_seen = now
            self.dwell_gaze.append(np.array(g, float))
        elif hl is not None:
            if self.dwell_idx is None or now - self.dwell_seen > DWELL_BREAK_SEC:
                self.dwell_idx, self.dwell_start, self.dwell_seen = hl, now, now
                self.dwell_gaze = []
        elif self.dwell_idx is not None and now - self.dwell_seen > DWELL_BREAK_SEC:
            self.dwell_idx = None
        self.menu_hl = self.dwell_idx

        progress = 0.0
        if self.dwell_idx is not None and now > self.menu_ready:
            kind = self.menu.items[self.dwell_idx].kind
            if isinstance(self.menu, GazeKeyboard) and kind in ("char", "space", "backspace"):
                need = KEY_DWELL_SEC  # yazarken her harf icin 2 sn cok yavas
            else:
                need = DWELL_SCROLL_SEC if kind in ("scroll_up", "scroll_down") else DWELL_SEC
            progress = (now - max(self.dwell_start, self.menu_ready)) / need
            if progress >= 1:
                self.execute(self.dwell_idx, now)
                return
        cv2.imshow(MENU_WIN, self.menu.render(self.menu_hl, progress))

    def run(self):
        win = STATUS_WIN
        cv2.namedWindow(win, cv2.WINDOW_AUTOSIZE)
        cv2.moveWindow(win, 10, 10)
        fps_t, fps_n, fps = time.time(), 0, 0.0
        last_enable = 0.0
        panel_hidden = False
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
                # Menu acikken durum penceresi menunun basligini kapatmasin (canli test 8)
                hide = self.mode == "menu"
                if hide != panel_hidden:
                    pos = (-3000, -3000) if hide else (10, 10)
                    cv2.moveWindow(win, *pos)
                    panel_hidden = hide
                cv2.imshow(win, panel)
                if not hide:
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
