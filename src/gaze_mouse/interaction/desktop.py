"""The boundary to the real desktop: mouse, keyboard, screenshots, windows.

:class:`~gaze_mouse.interaction.controller.Controller` only talks to the two protocols
below. The Windows implementations live here; tests use fakes (``tests/fakes.py``).
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Protocol

import cv2
import numpy as np

from ..targets.target import Target

MENU_WINDOW = "Gaze Mouse - menu"
STATUS_WINDOW = "Gaze Mouse"
_OFFSCREEN = (-3000, -3000)


@dataclass
class Capture:
    screenshot: np.ndarray  # BGR, memory only
    targets: list[Target] = field(default_factory=list)
    focus_window: int | None = None  # where keys and "back" must go


class Desktop(Protocol):
    def move(self, x: float, y: float) -> None: ...
    def click(self, x: float, y: float, double: bool = False) -> None: ...
    def opens_on_double_click(self, window: int | None) -> bool: ...  # File Explorer
    def scroll(self, x: float, y: float, up: bool, steps: int, pause: float) -> None: ...
    def type_text(self, text: str) -> None: ...
    def press(self, key: str) -> None: ...  # "backspace" or "enter"
    def go_back(self) -> None: ...
    def volume(self, kind: str, steps: int) -> None: ...  # "volume_up" / "volume_down" / "volume_mute"
    def focus(self, window: int | None) -> None: ...
    def capture(self, x: float, y: float, taskbar: bool) -> Capture: ...
    def find_again(self, target: Target) -> Target | None: ...  # where is the element now? None: gone
    def speak(self, text: str) -> None: ...  # out loud, without waiting
    def alarm(self, on: bool, phrase: str = "") -> None: ...  # the help alarm
    def quiet(self, on: bool) -> None: ...  # pause media, mute others, full volume (talk board)
    def sleep(self, seconds: float) -> None: ...


class Display(Protocol):
    def show_menu(self, image: np.ndarray) -> None: ...
    def update_menu(self, image: np.ndarray) -> None: ...
    def close_menu(self) -> None: ...
    def hide_status(self) -> None: ...


# ---------------------------------------------------------------- Windows implementation
class WindowsDesktop:
    """Mouse and keyboard through pynput, windows through Win32, elements through UI Automation."""

    def __init__(self, mouse_nudge_wait: float = 0.15, lang: str = "tr"):
        from pynput.keyboard import Controller as KeyController
        from pynput.keyboard import Key
        from pynput.mouse import Button
        from pynput.mouse import Controller as MouseController

        from .. import win32
        from ..targets import uia

        self._win32, self._uia = win32, uia
        self._mouse, self._keys = MouseController(), KeyController()
        self._button, self._key = Button, Key
        self._nudge_wait = mouse_nudge_wait
        self.size = win32.screen_size_px()
        self._lang = lang
        self._speaker = self._alarm = self._quiet = None  # started on first use

    def quiet(self, on):
        from .speech import LoudMoment

        if on and self._quiet is None:
            self._quiet = LoudMoment(pause_media=True)
            self._quiet.begin()
        elif not on and self._quiet is not None:
            self._quiet.end()
            self._quiet = None

    def speak(self, text):
        from .speech import Speaker

        if self._speaker is None:
            self._speaker = Speaker(self._lang)
        self._speaker.say(text)

    def alarm(self, on, phrase=""):
        from .speech import Alarm

        if self._alarm is None:
            self._alarm = Alarm(self._lang)
        if on:
            self._alarm.start(phrase)
        else:
            self._alarm.stop()

    def move(self, x, y):
        self._mouse.position = (int(x), int(y))

    def click(self, x, y, double=False):
        self.move(x, y)
        self._mouse.click(self._button.left, 2 if double else 1)

    def opens_on_double_click(self, window):
        """File Explorer only selects a file or folder on a click; a double click opens it."""
        return bool(window) and self._win32.window_class(window) in ("CabinetWClass", "ExploreWClass")

    def scroll(self, x, y, up, steps, pause):
        self.move(x, y)
        for _ in range(steps):
            self._mouse.scroll(0, 1 if up else -1)
            time.sleep(pause)

    def type_text(self, text):
        self._keys.type(text)

    def press(self, key):
        k = {"backspace": self._key.backspace, "enter": self._key.enter}[key]
        self._keys.press(k)
        self._keys.release(k)

    def go_back(self):
        # The browser's own Back key (VK_BROWSER_BACK), handled by the browser itself. Alt+Left
        # reaches the page first, and on a YouTube watch page the player took it: live test
        # 21 pressed Back three times without leaving the video.
        from pynput.keyboard import KeyCode

        back = KeyCode.from_vk(0xA6)
        self._keys.press(back)
        self._keys.release(back)

    def volume(self, kind, steps):
        """The keyboard's media keys: Windows changes the volume and shows its own indicator."""
        from pynput.keyboard import KeyCode

        vk = {"volume_mute": 0xAD, "volume_down": 0xAE, "volume_up": 0xAF}[kind]
        key = KeyCode.from_vk(vk)
        for _ in range(1 if kind == "volume_mute" else steps):  # each press is 2 %
            self._keys.press(key)
            self._keys.release(key)

    def focus(self, window):
        if window:
            self._win32.activate_window(window)
            time.sleep(0.05)

    def sleep(self, seconds):
        time.sleep(seconds)

    def capture(self, x, y, taskbar):
        w = self._win32
        # Safety: only elements of the application window are offered. Taskbar and system
        # panels never are (in live test 4 the gaze slid onto the taskbar and the network
        # icon was clicked) - except the taskbar's own app buttons when the user looks there.
        if taskbar:
            hwnd, focus = w.taskbar_window(), w.foreground_window()
        else:
            hwnd = w.window_at(x, y)
            if not hwnd or w.is_system_window(hwnd):
                hwnd = w.foreground_window()
            if hwnd and w.is_system_window(hwnd):
                hwnd = None
            focus = hwnd
        # Move the mouse by 1 px: video players hide their controls while the mouse is still,
        # and with gaze control it is still most of the time.
        px, py = self._mouse.position
        self._mouse.position = (px + 1, py)
        self._mouse.position = (px, py)
        time.sleep(self._nudge_wait)
        shot = grab_screen()
        found: list[Target] = []
        if hwnd:
            try:
                w.enable_browser_accessibility(hwnd)
                found = self._uia.find_targets(hwnd, *self.size)
                if not found:  # the browser tree is empty for a moment right after enabling it
                    time.sleep(0.3)
                    found = self._uia.find_targets(hwnd, *self.size)
            except Exception as e:  # no accessibility: the cards from the screenshot remain
                print("could not read UI elements:", type(e).__name__, flush=True)
        self._hwnd = hwnd
        return Capture(shot, found, focus)

    def find_again(self, target):
        """Live test 21: "pressing Skip stops the video". The menu stays open for seconds; the
        ad ends meanwhile, the Skip button disappears and the click lands on the video, which
        pauses it. Before clicking, the element is looked up again (~40 ms)."""
        if not getattr(self, "_hwnd", None):
            return target
        try:
            now = self._uia.find_targets(self._hwnd, *self.size)
        except Exception:
            return target  # cannot check: behave as before
        return relocate(target, now)


MOVE_PX = 150  # a page that reflowed under the menu moves an element by a line or two


def relocate(target: Target, now: list[Target]) -> Target | None:
    """Where ``target`` is on the page now. Live test 41: 5 of 9 links were "gone" because the
    page had shifted a little or the link's text had changed (a counter, a time) while the menu
    was open; only a missing element must not be clicked. In order:

    * the same name near the old place (the nearest one, at its new place);
    * an element of the same kind covering the old click point, about as large (text changed);
      for a link any larger link there too - demo recording: YouTube swaps a video's links
      for a preview player while the gaze rests on it, and clicking it opens the same video;
    * a link with nothing clickable at its click point now: the target itself. The sibling's
      first test (p02): 5 of 5 YouTube videos were "gone". The video's thumbnail is a link only
      while its hover preview plays; the gaze cursor resting on it starts the preview, the
      menu covering the page stops it, and the link leaves the tree. Clicking the thumbnail
      still opens the video;
    * otherwise None: the element is gone (the ad's Skip button, a button with the video
      under it).
    """
    cx, cy = target.click_point
    same = [
        t for t in now if t.name == target.name and abs(t.cx - target.cx) + abs(t.cy - target.cy) <= MOVE_PX
    ]
    if same:
        return min(same, key=lambda t: abs(t.cx - target.cx) + abs(t.cy - target.cy))
    area = max(target.area, 1)
    for t in now:
        ratio = t.area / area
        if t.kind == target.kind and t.contains(cx, cy) and ratio >= 0.5 and (ratio <= 2 or t.kind == "link"):
            return t
    if target.kind == "link" and not any(t.contains(cx, cy) for t in now):
        return target
    return None


def grab_screen() -> np.ndarray:
    import mss

    with mss.mss() as s:
        shot = np.array(s.grab(s.monitors[1]))
    return cv2.cvtColor(shot, cv2.COLOR_BGRA2BGR)


class OpenCVDisplay:
    """Full-screen, always-on-top OpenCV windows for the menu, plus a small status panel."""

    def __init__(self, before_capture=None):
        self._status_hidden = False
        self._before_capture = before_capture  # e.g. hide the demo gaze ring

    def show_menu(self, image):
        cv2.namedWindow(MENU_WINDOW, cv2.WINDOW_NORMAL)
        cv2.setWindowProperty(MENU_WINDOW, cv2.WND_PROP_FULLSCREEN, cv2.WINDOW_FULLSCREEN)
        cv2.imshow(MENU_WINDOW, image)
        cv2.setWindowProperty(MENU_WINDOW, cv2.WND_PROP_TOPMOST, 1)
        cv2.waitKey(1)

    def update_menu(self, image):
        cv2.imshow(MENU_WINDOW, image)

    def close_menu(self):
        cv2.destroyWindow(MENU_WINDOW)
        cv2.waitKey(1)
        time.sleep(0.15)  # let the window disappear so the click reaches the app below

    def hide_status(self):
        """Keep the status panel out of screenshots (it was framed in the menu in live test 14)."""
        if self._before_capture is not None:
            self._before_capture()
        try:
            cv2.moveWindow(STATUS_WINDOW, *_OFFSCREEN)
            cv2.waitKey(1)
            self._status_hidden = True
        except cv2.error:
            pass

    def create_status(self):
        cv2.namedWindow(STATUS_WINDOW, cv2.WINDOW_AUTOSIZE)
        cv2.moveWindow(STATUS_WINDOW, 10, 10)

    def show_status(self, panel: np.ndarray, visible: bool):
        """While the menu is open the panel is moved off screen (it covered the menu title)."""
        if visible and self._status_hidden:
            cv2.moveWindow(STATUS_WINDOW, 10, 10)
            self._status_hidden = False
        elif not visible and not self._status_hidden:
            self.hide_status()
        cv2.imshow(STATUS_WINDOW, panel)
        if visible:
            cv2.setWindowProperty(STATUS_WINDOW, cv2.WND_PROP_TOPMOST, 1)

    def poll_key(self) -> int:
        return cv2.waitKey(1) & 0xFF

    def close_all(self):
        cv2.destroyAllWindows()
