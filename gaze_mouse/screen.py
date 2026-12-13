"""Ekran cozunurlugu ve fiziksel boyutu (Windows)."""
import ctypes
from ctypes import wintypes

_user32 = ctypes.windll.user32
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    _user32.SetProcessDPIAware()


def size_px():
    """Ekran boyutu (genislik, yukseklik) piksel."""
    return _user32.GetSystemMetrics(0), _user32.GetSystemMetrics(1)


def size_mm():
    """Ekranin fiziksel boyutu (genislik, yukseklik) milimetre; bilinmiyorsa (0, 0)."""
    # Tipleri acikca ver: 64-bit tutamaclar (HDC) varsayilan int'e sigmaz ve baska
    # kutuphaneler (orn. uiautomation) bu fonksiyonlarin tiplerini degistirebilir.
    user32 = ctypes.WinDLL("user32")
    gdi = ctypes.WinDLL("gdi32")
    user32.GetDC.argtypes, user32.GetDC.restype = [wintypes.HWND], wintypes.HDC
    user32.ReleaseDC.argtypes, user32.ReleaseDC.restype = [wintypes.HWND, wintypes.HDC], ctypes.c_int
    gdi.GetDeviceCaps.argtypes, gdi.GetDeviceCaps.restype = [wintypes.HDC, ctypes.c_int], ctypes.c_int
    hdc = user32.GetDC(None)
    try:
        return gdi.GetDeviceCaps(hdc, 4), gdi.GetDeviceCaps(hdc, 6)  # HORZSIZE, VERTSIZE
    finally:
        user32.ReleaseDC(None, hdc)
