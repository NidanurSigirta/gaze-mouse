"""Ekrandaki tiklanabilir hedefleri (dugme, link, sekme...) Windows UI Automation ile bulur.

Windows, ekran okuyucular icin her uygulamanin arayuz agacini sunar. Burada bu agactan
tiklanabilir ogelerin ekran dikdortgenleri alinir; boylece bakis tahmini 1-2 cm
hatali olsa bile imlec en yakin gercek hedefe "yapisabilir".

Hiz icin tek bir toplu sorgu kullanilir (FindAllBuildCache): tum ogeler ve
dikdortgenleri tek cagrida, uygulamalar arasi gidip gelmeden alinir.
"""
import ctypes
from ctypes import wintypes
from dataclasses import dataclass

import uiautomation as auto
from uiautomation.uiautomation import _AutomationClient

_client = _AutomationClient.instance()
UIA = _client.UIAutomationCore        # comtypes ile uretilmis UIAutomationClient arayuzleri
_ua = _client.IUIAutomation

CLICKABLE_TYPES = {
    auto.ControlType.ButtonControl: "dugme",
    auto.ControlType.HyperlinkControl: "link",
    auto.ControlType.MenuItemControl: "menu",
    auto.ControlType.TabItemControl: "sekme",
    auto.ControlType.ListItemControl: "liste",
    auto.ControlType.CheckBoxControl: "onay kutusu",
    auto.ControlType.RadioButtonControl: "secenek",
    auto.ControlType.ComboBoxControl: "acilir liste",
    auto.ControlType.EditControl: "yazi alani",
    auto.ControlType.TreeItemControl: "agac",
    auto.ControlType.SplitButtonControl: "dugme",
}

_PID_ControlType = 30003
_PID_BoundingRectangle = 30001
_PID_IsOffscreen = 30022
_PID_IsEnabled = 30010
_PID_Name = 30005


@dataclass
class Target:
    left: int
    top: int
    right: int
    bottom: int
    kind: str
    name: str = ""   # ogenin erisilebilirlik adi (sadece ekranda gosterilir, kaydedilmez)

    @property
    def cx(self):
        return (self.left + self.right) / 2

    @property
    def cy(self):
        return (self.top + self.bottom) / 2

    @property
    def w(self):
        return self.right - self.left

    @property
    def h(self):
        return self.bottom - self.top


def _condition():
    type_conds = [_ua.CreatePropertyCondition(_PID_ControlType, t) for t in CLICKABLE_TYPES]
    any_type = type_conds[0]
    for c in type_conds[1:]:
        any_type = _ua.CreateOrCondition(any_type, c)
    visible = _ua.CreatePropertyCondition(_PID_IsOffscreen, False)
    enabled = _ua.CreatePropertyCondition(_PID_IsEnabled, True)
    return _ua.CreateAndCondition(_ua.CreateAndCondition(any_type, visible), enabled)


_COND = None
_CACHE = None


def _cache_request():
    req = _ua.CreateCacheRequest()
    req.AddProperty(_PID_ControlType)
    req.AddProperty(_PID_BoundingRectangle)
    req.AddProperty(_PID_Name)
    return req


def find_targets(hwnd, screen_w=None, screen_h=None, min_size=4):
    """Pencerenin (hwnd) icindeki gorunur, tiklanabilir hedefler - tek toplu sorgu."""
    global _COND, _CACHE
    if _COND is None:
        _COND, _CACHE = _condition(), _cache_request()
    root = _ua.ElementFromHandle(hwnd)
    arr = root.FindAllBuildCache(UIA.TreeScope_Descendants, _COND, _CACHE)
    out = []
    for i in range(arr.Length if arr else 0):
        el = arr.GetElement(i)
        r = el.CachedBoundingRectangle
        if r.right - r.left < min_size or r.bottom - r.top < min_size:
            continue
        if screen_w is not None and (r.right <= 0 or r.bottom <= 0 or r.left >= screen_w or r.top >= screen_h):
            continue
        try:
            name = el.CachedName or ""
        except Exception:
            name = ""
        out.append(Target(r.left, r.top, r.right, r.bottom, CLICKABLE_TYPES.get(el.CachedControlType, "?"), name))
    return out


def nearest(targets_, x, y, k=6, max_dist=None):
    """(x, y) noktasina en yakin k hedef (dikdortgen mesafesi; icindeyse 0).
    Neredeyse ayni kutuya sahip tekrarlar (orn. link ve icindeki dugme) elenir."""
    scored = []
    for t in targets_:
        dx = max(t.left - x, 0, x - t.right)
        dy = max(t.top - y, 0, y - t.bottom)
        d = (dx * dx + dy * dy) ** 0.5
        if max_dist is None or d <= max_dist:
            scored.append((d, t.w * t.h, t))
    scored.sort(key=lambda s: (s[0], s[1]))
    out = []
    for _, _, t in scored:
        dup = any(abs(t.left - o.left) < 6 and abs(t.top - o.top) < 6 and
                  abs(t.right - o.right) < 6 and abs(t.bottom - o.bottom) < 6 for o in out)
        if not dup:
            out.append(t)
        if len(out) == k:
            break
    return out


def foreground_window():
    return ctypes.windll.user32.GetForegroundWindow()


_user32_wfp = ctypes.WinDLL("user32")
_user32_wfp.WindowFromPoint.argtypes = [wintypes.POINT]
_user32_wfp.WindowFromPoint.restype = wintypes.HWND
_user32_wfp.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
_user32_wfp.GetAncestor.restype = wintypes.HWND


SYSTEM_CLASSES = {"Shell_TrayWnd", "Shell_SecondaryTrayWnd", "Progman", "WorkerW",
                  "Windows.UI.Core.CoreWindow", "NotifyIconOverflowWindow", "TopLevelWindowForOverflowXamlIsland",
                  "Main HighGUI class"}  # sonuncusu: Gaze Mouse'un kendi OpenCV pencereleri


def is_system_window(hwnd):
    """Gorev cubugu, masaustu, bildirim / hizli ayarlar panelleri gibi sistem pencereleri."""
    buf = ctypes.create_unicode_buffer(256)
    ctypes.windll.user32.GetClassNameW(wintypes.HWND(hwnd), buf, 256)
    return buf.value in SYSTEM_CLASSES


def window_at(x, y):
    """(x, y) ekran noktasindaki ust duzey pencere."""
    h = _user32_wfp.WindowFromPoint(wintypes.POINT(int(x), int(y)))
    return _user32_wfp.GetAncestor(h, 2) if h else None  # GA_ROOT


# ---- Chrome / Edge: sayfa iceriginin erisilebilirlik agacini acma ----
# Chromium tabanli tarayicilar, performans icin sayfa icerigini (linkler, dugmeler) erisilebilirlik
# agacina ancak bir yardimci teknoloji fark ettiklerinde koyar. Sayfa penceresine
# (Chrome_RenderWidgetHostHWND) bir MSAA istegi gondermek bunu tetikler (deney 05'te dogrulandi).
_user32 = ctypes.WinDLL("user32")
_oleacc = ctypes.WinDLL("oleacc")
_ENUM_PROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
_user32.EnumChildWindows.argtypes = [wintypes.HWND, _ENUM_PROC, wintypes.LPARAM]
_user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]


class _GUID(ctypes.Structure):
    _fields_ = [("a", ctypes.c_ulong), ("b", ctypes.c_ushort), ("c", ctypes.c_ushort), ("d", ctypes.c_ubyte * 8)]


_IID_IAccessible = _GUID(0x618736E0, 0x3C3D, 0x11CF, (ctypes.c_ubyte * 8)(0x81, 0x0C, 0x00, 0xAA, 0x00, 0x38, 0x9B, 0x71))
_enabled_hwnds = set()


def enable_browser_accessibility(hwnd):
    """Pencere Chromium tabanliysa sayfa iceriginin erisilebilirlik agacini acar (pencere basina bir kez)."""
    found = []

    def cb(h, _):
        buf = ctypes.create_unicode_buffer(64)
        _user32.GetClassNameW(h, buf, 64)
        if buf.value == "Chrome_RenderWidgetHostHWND" and h not in _enabled_hwnds:
            found.append(h)
        return True

    _user32.EnumChildWindows(hwnd, _ENUM_PROC(cb), 0)
    for h in found:
        p = ctypes.c_void_p()
        _oleacc.AccessibleObjectFromWindow(wintypes.HWND(h), ctypes.c_long(-4),  # OBJID_CLIENT
                                           ctypes.byref(_IID_IAccessible), ctypes.byref(p))
        _enabled_hwnds.add(h)
    return len(found)
