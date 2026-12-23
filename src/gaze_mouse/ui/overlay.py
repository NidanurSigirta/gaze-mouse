"""A ring that shows where the user is looking, for demo recordings.

In a screen recording the mouse cursor is small and viewers cannot tell what is driven by
the eyes. With ``gaze-mouse run --show-gaze`` a ring follows the gaze cursor. The window is
click-through and never takes focus, so it does not change how the program works. It is
hidden while the menu is open and before every screenshot.
"""

from __future__ import annotations

import ctypes
import tkinter as tk

SIZE = 56  # was 90: "a little smaller would be enough" (demo recording, live test 43)
_KEY_COLOR = "#ff00fe"  # drawn transparent
_GWL_EXSTYLE = -20
_WS_EX_LAYERED, _WS_EX_TRANSPARENT = 0x00080000, 0x00000020
_WS_EX_TOOLWINDOW, _WS_EX_NOACTIVATE = 0x00000080, 0x08000000


class GazeOverlay:
    def __init__(self, color: str = "#3b82f6"):
        self.root = tk.Tk()
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        self.root.config(bg=_KEY_COLOR)
        self.root.attributes("-transparentcolor", _KEY_COLOR)
        canvas = tk.Canvas(self.root, width=SIZE, height=SIZE, bg=_KEY_COLOR, highlightthickness=0)
        canvas.pack()
        canvas.create_oval(5, 5, SIZE - 5, SIZE - 5, outline=color, width=4)
        canvas.create_oval(SIZE / 2 - 3, SIZE / 2 - 3, SIZE / 2 + 3, SIZE / 2 + 3, fill=color, outline=color)
        self.root.update()
        hwnd = ctypes.windll.user32.GetParent(self.root.winfo_id()) or self.root.winfo_id()
        style = ctypes.windll.user32.GetWindowLongW(hwnd, _GWL_EXSTYLE)
        ctypes.windll.user32.SetWindowLongW(
            hwnd,
            _GWL_EXSTYLE,
            style | _WS_EX_LAYERED | _WS_EX_TRANSPARENT | _WS_EX_TOOLWINDOW | _WS_EX_NOACTIVATE,
        )
        self.visible = True

    def update(self, pos: tuple[float, float] | None) -> None:
        if pos is None:
            self.hide()
            return
        x, y = int(pos[0] - SIZE / 2), int(pos[1] - SIZE / 2)
        if not self.visible:
            self.root.deiconify()
            self.visible = True
        self.root.geometry(f"{SIZE}x{SIZE}+{x}+{y}")
        self.root.update()

    def hide(self) -> None:
        if self.visible:
            self.root.withdraw()
            self.root.update()
            self.visible = False

    def close(self) -> None:
        self.root.destroy()
