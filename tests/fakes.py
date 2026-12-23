"""Stand-ins for the real desktop, so the controller runs without a screen or Windows."""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from gaze_mouse.interaction.desktop import Capture
from gaze_mouse.targets.target import Target


@dataclass
class FakeDesktop:
    screenshot: np.ndarray
    targets: list[Target] = field(default_factory=list)
    focus_window: int | None = 1
    log: list[tuple] = field(default_factory=list)
    typed: str = ""
    captures: list[tuple] = field(default_factory=list)
    gone: list[Target] = field(default_factory=list)  # elements that vanished after the capture
    moved: dict[int, Target] = field(default_factory=dict)  # id(element) -> where it is now
    file_explorer: bool = False  # the captured window is File Explorer

    def move(self, x, y):
        self.log.append(("move", round(x), round(y)))

    def click(self, x, y, double=False):
        self.log.append(("double_click" if double else "click", round(x), round(y)))

    def opens_on_double_click(self, window):
        return self.file_explorer

    def scroll(self, x, y, up, steps, pause):
        self.log.append(("scroll", "up" if up else "down", steps))

    def type_text(self, text):
        self.typed += text
        self.log.append(("type",))

    def press(self, key):
        if key == "backspace":
            self.typed = self.typed[:-1]
        elif key == "enter":
            self.typed += "<ENTER>"
        self.log.append(("press", key))

    def go_back(self):
        self.log.append(("back",))

    def volume(self, kind, steps):
        self.log.append(("volume", kind, steps))

    def focus(self, window):
        self.log.append(("focus", window))

    def capture(self, x, y, taskbar):
        self.captures.append((round(x), round(y), taskbar))
        return Capture(self.screenshot, list(self.targets), self.focus_window)

    def find_again(self, target):
        return None if any(target is g for g in self.gone) else self.moved.get(id(target), target)

    def speak(self, text):
        self.log.append(("speak", text))

    def alarm(self, on, phrase=""):
        self.log.append(("alarm", on))

    def quiet(self, on):
        self.log.append(("quiet", on))

    def sleep(self, seconds):
        pass

    def actions(self, kind):
        return [e for e in self.log if e[0] == kind]


@dataclass
class FakeDisplay:
    shown: list[str] = field(default_factory=list)
    last_image: np.ndarray | None = None

    def show_menu(self, image):
        self.shown.append("show")
        self.last_image = image

    def update_menu(self, image):
        self.last_image = image

    def close_menu(self):
        self.shown.append("close")

    def hide_status(self):
        self.shown.append("hide_status")
