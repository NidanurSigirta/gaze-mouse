"""
Experiment 05 - Finding clickable targets with Windows UI Automation
====================================================================
Question: can we get the positions of the clickable targets on the screen fast enough,
and completely enough, for live use?

Measured (privacy: element texts/names are NOT recorded, only position, size and kind):
  - A) walking the tree element by element  vs  B) one bulk query (FindAllBuildCache)
  - physical size of the targets (cm): how many are "small" compared with a 1.5 cm gaze error
  - docs/images/exp05_targets.png: boxes of the targets found (no screenshot is taken);
    ``--redraw data/targets_*.npz`` draws it again from a saved layout

Usage: python experiments/05_ui_targets.py [part_of_window_title]
  Without an argument: the first visible Chrome/Edge window, else the foreground window.
"""

import sys
import time
from pathlib import Path

import cv2
import numpy as np
import uiautomation as auto

from gaze_mouse import paths, win32
from gaze_mouse.targets import uia

ROOT = Path(__file__).resolve().parents[1]
COLORS = {
    "button": (0, 200, 255),
    "link": (255, 160, 60),
    "tab": (0, 255, 0),
    "menu_item": (200, 0, 200),
    "list_item": (180, 180, 0),
    "edit": (0, 0, 255),
    "combobox": (255, 255, 255),
}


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
    return auto.ControlFromHandle(win32.foreground_window())


def walk_slow(win, sw, limit_s=20):
    """A) Walk the tree: a separate cross-process query for every element."""
    out, t0 = [], time.time()
    for c, _ in auto.WalkControl(win, includeTop=False, maxDepth=60):
        if time.time() - t0 > limit_s:
            return out, True
        try:
            if c.ControlType not in uia.CLICKABLE_TYPES or c.IsOffscreen:
                continue
            r = c.BoundingRectangle
        except Exception:
            continue
        if r.width() >= 4 and r.height() >= 4 and r.right > 0 and r.left < sw:
            out.append(r)
    return out, False


def draw_figure(rects, kinds, sw, sh, scale=0.5):
    """Boxes of the targets, coloured by kind (no screenshot, no text)."""
    img = np.full((int(sh * scale), int(sw * scale), 3), 25, np.uint8)
    for (left, top, right, bottom), kind in zip(rects, kinds, strict=True):
        col = COLORS.get(kind, (160, 160, 160))
        p0 = (int(left * scale), int(top * scale))
        p1 = (int(right * scale), int(bottom * scale))
        cv2.rectangle(img, p0, p1, col, 1)
    counts = {k: list(kinds).count(k) for k in COLORS if k in kinds}
    cv2.rectangle(img, (4, 4), (150, 12 + 18 * len(counts)), (25, 25, 25), -1)  # legend background
    cv2.rectangle(img, (4, 4), (150, 12 + 18 * len(counts)), (90, 90, 90), 1)
    y = 20
    for k, n in counts.items():
        cv2.putText(img, f"{k} ({n})", (10, y), cv2.FONT_HERSHEY_SIMPLEX, 0.45, COLORS[k], 1)
        y += 18
    out = ROOT / "docs" / "images" / "exp05_targets.png"
    cv2.imwrite(str(out), img)
    print("Figure:", out)


# Layouts saved before the code was translated used Turkish kind names
LEGACY_KINDS = {"dugme": "button", "sekme": "tab", "yazi alani": "edit", "acilir liste": "combobox"}


def redraw(layout_path):
    """Draw the figure again from a saved target layout (``--redraw data/targets_*.npz``)."""
    d = np.load(layout_path)
    sw, sh = (int(v) for v in d["screen_px"])
    kinds = [LEGACY_KINDS.get(str(k), str(k)) for k in d["kinds"]]
    draw_figure(d["rects"], kinds, sw, sh)


def main():
    if len(sys.argv) > 2 and sys.argv[1] == "--redraw":
        redraw(sys.argv[2])
        return
    hint = sys.argv[1] if len(sys.argv) > 1 else None
    sw, sh = win32.screen_size_px()
    px_per_cm = win32.pixels_per_cm()
    win = pick_window(hint)
    hwnd = win.NativeWindowHandle
    r = win.BoundingRectangle
    print(f"Window: class={win.ClassName}  size={r.width()}x{r.height()}  (title not printed for privacy)")
    before = len(uia.find_targets(hwnd, sw, sh))
    if win32.enable_browser_accessibility(hwnd):
        time.sleep(1.0)
        print(f"Browser page content enabled: {before} -> {len(uia.find_targets(hwnd, sw, sh))} targets")

    times, found = [], []
    for _ in range(5):
        t0 = time.perf_counter()
        found = uia.find_targets(hwnd, sw, sh)
        times.append((time.perf_counter() - t0) * 1000)
    print(
        f"B) bulk query  : {len(found):4d} targets, median {np.median(times):.0f} ms "
        f"(first {times[0]:.0f} ms, fastest {min(times):.0f} ms)"
    )
    t0 = time.perf_counter()
    slow, timed_out = walk_slow(win, sw)
    print(
        f"A) tree walk   : {len(slow):4d} targets, {(time.perf_counter() - t0) * 1000:.0f} ms"
        + ("  (stopped at the 20 s limit)" if timed_out else "")
    )
    if not found:
        print("No targets found.")
        return
    kinds = {}
    for t in found:
        kinds[t.kind] = kinds.get(t.kind, 0) + 1
    print("Kinds:", ", ".join(f"{k} {v}" for k, v in sorted(kinds.items(), key=lambda x: -x[1])))
    W = np.array([t.w for t in found]) / px_per_cm
    H = np.array([t.h for t in found]) / px_per_cm
    small = np.minimum(W, H)
    print(f"Target size (cm): width median {np.median(W):.2f}, height median {np.median(H):.2f}")
    print(f"Targets with a short side < 1.5 cm (hard to hit directly): {(small < 1.5).mean() * 100:.0f}%")
    print(f"Targets with a short side < 0.8 cm                       : {(small < 0.8).mean() * 100:.0f}%")
    cx = np.array([t.cx for t in found])
    cy = np.array([t.cy for t in found])
    d = np.sqrt((cx[:, None] - cx[None]) ** 2 + (cy[:, None] - cy[None]) ** 2) / px_per_cm
    np.fill_diagonal(d, np.inf)
    print(
        f"Distance to the nearest other target (cm): median {np.median(d.min(1)):.2f}, "
        f"{(d.min(1) < 1.5).mean() * 100:.0f}% have another target within 1.5 cm"
    )

    draw_figure([(t.left, t.top, t.right, t.bottom) for t in found], [t.kind for t in found], sw, sh)
    # Target layout (rectangles and kinds only, no text) -> used by experiment 06
    layout = paths.profile_dir(create=True) / time.strftime("targets_%Y%m%d_%H%M%S.npz")
    np.savez(
        layout,
        rects=np.array([[t.left, t.top, t.right, t.bottom] for t in found]),
        kinds=np.array([t.kind for t in found]),
        screen_px=np.array([sw, sh]),
        px_per_cm=px_per_cm,
    )
    print("Target layout:", layout)


if __name__ == "__main__":
    main()
