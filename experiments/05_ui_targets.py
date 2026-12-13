"""
Deney 05 - Windows UI Automation ile tiklanabilir hedefleri bulma
================================================================
Soru: Imleci en yakin dugme/linke "yapistirmak" icin, ekrandaki tiklanabilir
hedeflerin konumlarini canli kullanima yetecek hizda ve kapsamda alabiliyor muyuz?

Olculenler (gizlilik: ogelerin yazilari/adlari KAYDEDILMEZ, sadece konum, boyut, tur):
  - A) agaci tek tek gezme  vs  B) tek toplu sorgu (FindAllBuildCache): sure ve hedef sayisi
  - hedeflerin fiziksel boyutlari (cm) -> 1.5 cm bakis hatasina gore ne kadari "kucuk"
  - docs/exp05_targets.png : bulunan hedeflerin kutulari (ekran goruntusu ALINMAZ)

Kullanim: python experiments/05_ui_targets.py [pencere_basligi_parcasi]
  Arguman verilmezse ilk gorunur Chrome/Edge penceresini, o da yoksa on plandaki pencereyi kullanir.
"""
import os
import sys
import time

import cv2
import numpy as np
import uiautomation as auto

ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, ROOT)
from gaze_mouse import screen, targets  # noqa: E402

COLORS = {"dugme": (0, 200, 255), "link": (255, 160, 60), "sekme": (0, 255, 0), "menu": (200, 0, 200),
          "liste": (180, 180, 0), "yazi alani": (0, 0, 255)}


def pick_window(hint):
    for w in auto.GetRootControl().GetChildren():
        try:
            if w.IsOffscreen or w.BoundingRectangle.width() < 200:
                continue
            title, cls = w.Name or "", w.ClassName or ""
        except Exception:
            continue
        if hint and hint.lower() in title.lower():
            return w
        if not hint and cls == "Chrome_WidgetWin_1" and ("Chrome" in title or "Edge" in title):
            return w
    return auto.ControlFromHandle(targets.foreground_window())


def walk_slow(win, sw, sh, limit_sec=20):
    """A) Agaci tek tek gez: her oge icin ayri, uygulamalar arasi sorgu."""
    out, t0 = [], time.time()
    for c, _ in auto.WalkControl(win, includeTop=False, maxDepth=60):
        if time.time() - t0 > limit_sec:
            return out, True
        try:
            if c.ControlType not in targets.CLICKABLE_TYPES or c.IsOffscreen:
                continue
            r = c.BoundingRectangle
        except Exception:
            continue
        if r.width() >= 4 and r.height() >= 4 and r.right > 0 and r.left < sw:
            out.append(r)
    return out, False


def main():
    hint = sys.argv[1] if len(sys.argv) > 1 else None
    sw, sh = screen.size_px()
    px_per_cm = sw / (screen.size_mm()[0] / 10)
    win = pick_window(hint)
    hwnd = win.NativeWindowHandle
    r = win.BoundingRectangle
    print(f"Pencere: sinif={win.ClassName}  boyut={r.width()}x{r.height()}  (baslik gizlilik icin yazilmadi)")
    before = len(targets.find_targets(hwnd, sw, sh))
    if targets.enable_browser_accessibility(hwnd):
        time.sleep(1.0)
        print(f"Tarayici sayfa icerigi acildi: {before} -> {len(targets.find_targets(hwnd, sw, sh))} hedef")

    # B) toplu sorgu - 5 tekrar
    times, found = [], []
    for _ in range(5):
        t0 = time.perf_counter()
        found = targets.find_targets(hwnd, sw, sh)
        times.append((time.perf_counter() - t0) * 1000)
    print(f"B) toplu sorgu      : {len(found):4d} hedef, sure medyan {np.median(times):.0f} ms "
          f"(ilk {times[0]:.0f} ms, en hizli {min(times):.0f} ms)")

    # A) agac gezme - bir kez (yavas olabilir)
    t0 = time.perf_counter()
    slow, timed_out = walk_slow(win, sw, sh)
    print(f"A) agaci tek tek gez: {len(slow):4d} hedef, sure {(time.perf_counter() - t0) * 1000:.0f} ms"
          + ("  (20 sn sinirinda kesildi)" if timed_out else ""))

    if not found:
        print("Hedef bulunamadi.")
        return
    kinds = {}
    for t in found:
        kinds[t.kind] = kinds.get(t.kind, 0) + 1
    print("Turler:", ", ".join(f"{k} {v}" for k, v in sorted(kinds.items(), key=lambda x: -x[1])))
    W = np.array([t.w for t in found]) / px_per_cm
    H = np.array([t.h for t in found]) / px_per_cm
    small = np.minimum(W, H)
    print(f"Hedef boyutu (cm): genislik medyan {np.median(W):.2f}, yukseklik medyan {np.median(H):.2f}")
    print(f"Kisa kenari 1.5 cm'den kucuk hedefler (bakisla dogrudan vurmak zor): %{(small < 1.5).mean() * 100:.0f}")
    print(f"Kisa kenari 0.8 cm'den kucuk hedefler                              : %{(small < 0.8).mean() * 100:.0f}")
    cx = np.array([t.cx for t in found]); cy = np.array([t.cy for t in found])
    d = np.sqrt((cx[:, None] - cx[None]) ** 2 + (cy[:, None] - cy[None]) ** 2) / px_per_cm
    np.fill_diagonal(d, np.inf)
    print(f"En yakin komsu hedefe uzaklik (cm): medyan {np.median(d.min(1)):.2f}, "
          f"%{(d.min(1) < 1.5).mean() * 100:.0f}'inin 1.5 cm icinde baska hedef var")

    scale = 0.5
    img = np.full((int(sh * scale), int(sw * scale), 3), 25, np.uint8)
    for t in found:
        col = COLORS.get(t.kind, (160, 160, 160))
        cv2.rectangle(img, (int(t.left * scale), int(t.top * scale)), (int(t.right * scale), int(t.bottom * scale)), col, 1)
    y = 20
    for k, col in COLORS.items():
        if k in kinds:
            cv2.putText(img, f"{k} ({kinds[k]})", (10, y), cv2.FONT_HERSHEY_SIMPLEX, 0.45, col, 1)
            y += 18
    out = os.path.join(ROOT, "docs", "exp05_targets.png")
    cv2.imwrite(out, img)
    print("Gorsel:", os.path.abspath(out))
    # Hedef duzenini kaydet (sadece dikdortgenler ve turler; yazi yok) -> deney 06 kullanir
    layout = os.path.join(ROOT, "data", time.strftime("targets_%Y%m%d_%H%M%S.npz"))
    np.savez(layout, rects=np.array([[t.left, t.top, t.right, t.bottom] for t in found]),
             kinds=np.array([t.kind for t in found]), screen_px=np.array([sw, sh]), px_per_cm=px_per_cm)
    print("Hedef duzeni:", os.path.abspath(layout))


if __name__ == "__main__":
    main()
