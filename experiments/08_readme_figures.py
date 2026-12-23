"""Experiment 08: the README pictures of the menu, the taskbar tiles and the eye keyboard.

Drawn from a synthetic page, so the pictures show no real screen and never a face.

    python experiments/08_readme_figures.py
"""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

from gaze_mouse.targets.target import CARD, Target
from gaze_mouse.ui.keyboard import GazeKeyboard
from gaze_mouse.ui.menu import BlockMenu

SW, SH = 1920, 1080
OUT = Path(__file__).resolve().parents[1] / "docs" / "images"
BG = (15, 15, 15)


def _thumbnail(img, x, y, w, h, hue):
    """A soft gradient picture with a simple 'subject', like a video thumbnail."""
    yy, xx = np.mgrid[0:h, 0:w]
    hsv = np.zeros((h, w, 3), np.uint8)
    hsv[..., 0] = (hue + xx * 20 // w) % 180
    hsv[..., 1] = 150
    hsv[..., 2] = (110 + 100 * (1 - yy / h)).astype(np.uint8)
    img[y : y + h, x : x + w] = cv2.cvtColor(hsv, cv2.COLOR_HSV2BGR)
    cv2.circle(img, (x + w // 2, y + h // 2), h // 4, (235, 235, 235), -1)
    cv2.rectangle(img, (x + w - 70, y + h - 34), (x + w - 10, y + h - 10), (20, 20, 20), -1)


def _text(img, x, y, w, n=2, color=(215, 215, 215)):
    for i in range(n):
        ww = w if i < n - 1 else int(w * 0.6)
        cv2.rectangle(img, (x, y + i * 30), (x + ww, y + i * 30 + 14), color, -1)


def video_page():
    """A video site: search box, category chips and a grid of video cards."""
    img = np.full((SH, SW, 3), BG, np.uint8)
    targets: list[Target] = []
    cv2.rectangle(img, (640, 30), (1240, 80), (60, 60, 60), 2)
    targets.append(Target(640, 30, 1240, 80, "combobox", "Search"))
    for i in range(7):
        x = 300 + i * 150
        cv2.rectangle(img, (x, 110), (x + 130, 150), (50, 50, 50), -1)
        targets.append(Target(x, 110, x + 130, 150, "button", "chip"))
    for i in range(8):
        cv2.rectangle(img, (30, 200 + i * 70), (220, 230 + i * 70), (45, 45, 45), -1)
        targets.append(Target(30, 200 + i * 70, 220, 230 + i * 70, "link", "menu"))
    cards = []
    for r in range(2):
        for c in range(3):
            x, y = 300 + c * 530, 190 + r * 420
            _thumbnail(img, x, y, 500, 281, hue=25 * (3 * r + c))
            _text(img, x, y + 300, 460)
            cards.append(Target(x, y, x + 500, y + 360, CARD, "video", click=(x + 250, y + 140)))
    img[1020:] = (32, 32, 32)  # taskbar
    return img, cards, targets


def taskbar_tiles():
    img = np.full((SH, SW, 3), BG, np.uint8)
    img[1020:] = (32, 32, 32)
    apps = []
    for i, hue in enumerate([0, 15, 30, 60, 90, 105, 120, 150, 165]):
        x = 700 + 56 * i
        hsv = np.uint8([[[hue, 170, 220]]])
        col = tuple(int(c) for c in cv2.cvtColor(hsv, cv2.COLOR_HSV2BGR)[0, 0])
        cv2.rectangle(img, (x + 10, 1032), (x + 46, 1068), col, -1)
        cv2.circle(img, (x + 28, 1050), 8, (250, 250, 250), -1)
        apps.append(Target(x, 1024, x + 56, 1076, "button", f"App {i + 1}"))
    return BlockMenu(SW, SH, (950, 1050), apps, img, zoom_region=(0, 0, 1, 1), tiles=True, lang="en")


def save(name, img):
    small = cv2.resize(img, (SW // 2, SH // 2), interpolation=cv2.INTER_AREA)
    cv2.imwrite(str(OUT / name), small)
    print("wrote", OUT / name)


def main():
    page, cards, targets = video_page()
    menu = BlockMenu(SW, SH, (850, 400), cards + targets[:1], page, lang="en")
    save("menu_cards.png", menu.render(highlight=1, progress=0.55))
    tiles = taskbar_tiles()
    save("menu_taskbar.png", tiles.render(highlight=3, progress=0.4))
    kb = GazeKeyboard(SW, SH, text="today wea", lang="en")  # suggestions replace the number row
    k = next(i for i, it in enumerate(kb.items) if it.label == "weather")
    save("eye_keyboard.png", kb.render(highlight=k, progress=0.7))


if __name__ == "__main__":
    main()
