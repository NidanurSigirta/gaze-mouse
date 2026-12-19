"""Small Win32 helpers: screen size, windows, focus and browser accessibility.

Everything that talks to Windows directly through ``ctypes`` lives here, so the rest of the
package stays platform independent and testable.
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes

_user32 = ctypes.WinDLL("user32")
_gdi32 = ctypes.WinDLL("gdi32")
_oleacc = ctypes.WinDLL("oleacc")

try:  # report real pixels on scaled (high-DPI) screens
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    _user32.SetProcessDPIAware()

# Explicit signatures: 64-bit handles do not fit the default int, and other libraries
# (for example uiautomation) may change the signatures of the shared windll functions.
_user32.GetDC.argtypes, _user32.GetDC.restype = [wintypes.HWND], wintypes.HDC
_user32.ReleaseDC.argtypes, _user32.ReleaseDC.restype = [wintypes.HWND, wintypes.HDC], ctypes.c_int
_gdi32.GetDeviceCaps.argtypes, _gdi32.GetDeviceCaps.restype = [wintypes.HDC, ctypes.c_int], ctypes.c_int
_user32.WindowFromPoint.argtypes, _user32.WindowFromPoint.restype = [wintypes.POINT], wintypes.HWND
_user32.GetAncestor.argtypes, _user32.GetAncestor.restype = [wintypes.HWND, wintypes.UINT], wintypes.HWND
_user32.GetForegroundWindow.restype = wintypes.HWND
_user32.FindWindowW.argtypes, _user32.FindWindowW.restype = (
    [wintypes.LPCWSTR, wintypes.LPCWSTR],
    wintypes.HWND,
)
_user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
_user32.SetForegroundWindow.argtypes = [wintypes.HWND]
_ENUM_PROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
_user32.EnumChildWindows.argtypes = [wintypes.HWND, _ENUM_PROC, wintypes.LPARAM]

SYSTEM_CLASSES = frozenset(
    {
        "Shell_TrayWnd", "Shell_SecondaryTrayWnd", "Progman", "WorkerW",
        "Windows.UI.Core.CoreWindow", "NotifyIconOverflowWindow",
        "TopLevelWindowForOverflowXamlIsland",
        "Main HighGUI class",  # Gaze Mouse's own OpenCV windows
        "TkTopLevel",  # Gaze Mouse's demo gaze ring
    }
)  # fmt: skip


# ---------------------------------------------------------------- screen
def screen_size_px() -> tuple[int, int]:
    return _user32.GetSystemMetrics(0), _user32.GetSystemMetrics(1)


def screen_size_mm() -> tuple[int, int]:
    """Physical screen size in mm; (0, 0) if unknown."""
    hdc = _user32.GetDC(None)
    try:
        return _gdi32.GetDeviceCaps(hdc, 4), _gdi32.GetDeviceCaps(hdc, 6)  # HORZSIZE, VERTSIZE
    finally:
        _user32.ReleaseDC(None, hdc)


def pixels_per_cm() -> float:
    sw, _ = screen_size_px()
    mm_w, _ = screen_size_mm()
    return sw / (mm_w / 10) if mm_w else 37.8  # unknown: assume 96 dpi


def work_area_bottom() -> int:
    """Top edge of the taskbar (bottom of the work area)."""
    r = wintypes.RECT()
    if _user32.SystemParametersInfoW(48, 0, ctypes.byref(r), 0):  # SPI_GETWORKAREA
        return r.bottom
    return screen_size_px()[1]


# ---------------------------------------------------------------- windows
def foreground_window() -> int | None:
    return _user32.GetForegroundWindow()


def window_at(x: float, y: float) -> int | None:
    """Top-level window at a screen point."""
    h = _user32.WindowFromPoint(wintypes.POINT(int(x), int(y)))
    return _user32.GetAncestor(h, 2) if h else None  # GA_ROOT


def window_class(hwnd: int) -> str:
    buf = ctypes.create_unicode_buffer(256)
    _user32.GetClassNameW(hwnd, buf, 256)
    return buf.value


def is_system_window(hwnd: int) -> bool:
    """Taskbar, desktop, notification and quick-settings panels, and our own windows."""
    return window_class(hwnd) in SYSTEM_CLASSES


def taskbar_window() -> int | None:
    return _user32.FindWindowW("Shell_TrayWnd", None) or None


def activate_window(hwnd: int | None) -> bool:
    """Bring a window to the front (keyboard focus).

    Windows blocks background programs from taking the foreground; a short Alt key press
    lifts that block. A *lone* Alt press, though, moves Chrome's keyboard focus to its menu
    button: live test 24 typed into nothing and Enter opened Chrome's menu on the right
    instead of searching. An unassigned key (0xE8) between Alt down and up makes the press
    not lone, so no application reacts to it.
    """
    if not hwnd:
        return False
    if _user32.GetForegroundWindow() == hwnd:
        return True
    _user32.keybd_event(0x12, 0, 0, 0)  # VK_MENU (Alt) down
    _user32.keybd_event(0xE8, 0, 0, 0)  # unassigned key: masks the Alt press
    _user32.keybd_event(0xE8, 0, 0x0002, 0)
    _user32.keybd_event(0x12, 0, 0x0002, 0)  # Alt up
    return bool(_user32.SetForegroundWindow(hwnd))


# ---------------------------------------------------------------- browser accessibility
# Chromium-based browsers only put the page content (links, buttons) into the
# accessibility tree once they notice an assistive technology. An MSAA request to the page
# window (Chrome_RenderWidgetHostHWND) triggers that (verified in experiment 05).
class _GUID(ctypes.Structure):
    _fields_ = [
        ("a", ctypes.c_ulong),
        ("b", ctypes.c_ushort),
        ("c", ctypes.c_ushort),
        ("d", ctypes.c_ubyte * 8),
    ]


_IID_IACCESSIBLE = _GUID(
    0x618736E0, 0x3C3D, 0x11CF, (ctypes.c_ubyte * 8)(0x81, 0x0C, 0x00, 0xAA, 0x00, 0x38, 0x9B, 0x71)
)
_enabled_hwnds: set[int] = set()


def enable_browser_accessibility(hwnd: int | None) -> int:
    """Turn on the page accessibility tree of a Chromium window (once per window)."""
    if not hwnd:
        return 0
    found: list[int] = []

    def cb(h, _):
        if window_class(h) == "Chrome_RenderWidgetHostHWND" and h not in _enabled_hwnds:
            found.append(h)
        return True

    _user32.EnumChildWindows(hwnd, _ENUM_PROC(cb), 0)
    for h in found:
        p = ctypes.c_void_p()
        _oleacc.AccessibleObjectFromWindow(
            wintypes.HWND(h),
            ctypes.c_long(-4),  # OBJID_CLIENT
            ctypes.byref(_IID_IACCESSIBLE),
            ctypes.byref(p),
        )
        _enabled_hwnds.add(h)
    return len(found)
