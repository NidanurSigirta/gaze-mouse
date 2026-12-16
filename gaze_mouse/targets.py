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

import numpy as np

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
    click: tuple = None  # tiklanacak nokta; None ise kutunun ortasi (kartlarda: baslik linki)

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


def _is_more_button(t, title):
    """Basligin sagindaki kucuk kare "⋮" (diger islemler) dugmesi. Kartin sag kenarinda durur;
    baslik kisaysa (canli test 8: "Tuzlu Kahve | 15.Bolum") basligin ucundan uzakta kalir."""
    return (t.kind == "dugme" and 30 <= t.w <= 60 and 30 <= t.h <= 60
            and title.right - 80 <= t.left <= title.right + 220
            and t.top < title.bottom + 10 and t.bottom > title.top - 10)


def _busy(pixels, bg, thr=10, frac=0.03):
    """Bu satir/sutun resim mi? Sayfa zemini tek renktir; piksellerin en az %3'u zemin
    renginden belirgin farkliysa resimdir. (Sadece sapmaya bakmak koyu resimlerde
    yaniliyordu: koyu bir kucuk resim siyah zeminden ayirt edilemiyordu.)"""
    diff = np.abs(pixels.astype(np.int16) - bg).max(axis=-1)
    return np.mean(diff > thr) > frac


def _image_extent(shot, x0, x1, y_from, step, limit, bg_rows=10):
    """Ekran goruntusunde (y_from'dan step yonunde) baslayan resmin diger ucunu bul.
    Doner: resmin uzak ucunun y'si, resim yoksa None."""
    h = shot.shape[0]
    bg = np.median(shot[min(max(y_from, 0), h - 1), x0:x1].astype(np.int16), axis=0)
    y, seen_img, end, quiet = y_from, False, None, 0
    for _ in range(limit):
        if not 0 <= y < h:
            break
        busy = _busy(shot[y, x0:x1], bg)
        if busy:
            seen_img, end, quiet = True, y, 0
        elif seen_img:
            quiet += 1
            if quiet >= bg_rows:
                break
        elif abs(y - y_from) > 40:  # basligin hemen yaninda resim yok
            break
        y += step
    return end


def _image_extent_x(shot, y0, y1, x_from, step, limit, bg_cols=10, bg=None):
    """Ayni arama, yatay yonde (basligin solundaki kucuk resim icin).
    bg verilmezse zemin rengi baslangic sutunundan alinir."""
    w = shot.shape[1]
    if bg is None:
        bg = np.median(shot[y0:y1, min(max(x_from, 0), w - 1)].astype(np.int16), axis=0)
    x, seen_img, end, quiet = x_from, False, None, 0
    for _ in range(limit):
        if not 0 <= x < w:
            break
        busy = _busy(shot[y0:y1, x], bg)
        if busy:
            seen_img, end, quiet = True, x, 0
        elif seen_img:
            quiet += 1
            if quiet >= bg_cols:
                break
        elif abs(x - x_from) > 40:
            break
        x += step
    return end


def group_cards(targets_, shot):
    """Video kartlarini birlestir (kullanici: "her video menude tek tek gorunsun").

    YouTube gibi sitelerde bir video; baslik linki, kanal resmi, kanal adi ve "⋮" dugmesi
    olarak AYRI ogeler halinde gelir, kucuk resim (thumbnail) ise erisilebilirlik agacinda
    hic yoktur. Kural: sag ucunda "⋮" dugmesi olan genis bir link = kart basligi.
    Kartin uyeleri (avatar, kanal adi, ⋮) baslikla ayni sutunda/satirda olan ogelerdir.
    Kucuk resim ekran goruntusunden bulunur: basligin ustunde (izgara) ya da solunda (liste).
    Doner: kartlar + karta girmeyen diger ogeler.
    """
    def avatar_left(a, title):  # basligin hemen solundaki kucuk kare kanal resmi
        return (a is not title and 28 <= a.w <= 60 and 28 <= a.h <= 60
                and 0 <= title.left - a.right <= 25 and abs(a.top - title.top) < 20)

    # "⋮" bazen sadece fare ustundeyken gorunur: kanal resmi de kart isareti sayilir
    titles = [t for t in targets_ if t.kind == "link" and t.w >= 150 and 18 <= t.h <= 70
              and any(_is_more_button(b, t) or avatar_left(b, t) for b in targets_)]
    # Ayni baslik iki kez gelebilir (link + ic link): tekrarlari at
    uniq = []
    for t in sorted(titles, key=lambda t: -len(t.name)):
        if not any(abs(t.left - u.left) < 10 and abs(t.top - u.top) < 10 for u in uniq):
            uniq.append(t)
    cards, used = [], set()
    for title in uniq:
        if id(title) in used:
            continue
        # Birden fazla aday varsa basliga en yakin "⋮" (komsu kartinki degil)
        more = sorted([b for b in targets_ if _is_more_button(b, title)], key=lambda b: b.left)[:1]
        # Uyeler: basligin solundaki avatar, altindaki kanal/izlenme satirlari, ⋮ dugmesi
        col_right = more[0].right + 5 if more else title.right + 5
        members = [o for o in targets_ if o is title or o in more or (
            o.cx >= title.left - 60 and o.cx <= col_right and
            title.top - 8 <= o.cy <= title.bottom + 55 and o.h <= 60)]
        left = min(m.left for m in members)
        right = max(m.right for m in members)
        top, bottom = min(m.top for m in members), max(m.bottom for m in members) + 6
        # Kucuk resim: once basligin ustunde ara (izgara), yoksa solunda (yan liste)
        img_top = _image_extent(shot, left + 12, right - 12, title.top - 6, -1, 700)
        if img_top is not None and title.top - img_top > 40:
            top = img_top
            if not more:  # sag kenar bilinmiyor: kucuk resmin sag ucunu goruntuden bul
                ym = (img_top + title.top) // 2
                page_bg = np.median(shot[max(title.top - 4, 0), title.left:title.right].astype(np.int16), axis=0)
                img_right = _image_extent_x(shot, ym - 4, ym + 4, title.left, 1, 900, bg=page_bg)
                if img_right is not None:
                    right = max(right, img_right)
        else:
            img_left = _image_extent_x(shot, title.top, min(title.top + 90, shot.shape[0]),
                                       title.left - 8, -1, 500)
            if img_left is not None and title.left - img_left > 60:
                left = img_left
                bottom = max(bottom, title.top + int((title.left - img_left) * 9 / 16))
        cards.append(Target(int(left), int(top), int(right), int(bottom), "kart", title.name,
                            click=(title.cx, title.cy)))
        used.update(id(m) for m in members)
    rest = [t for t in targets_ if id(t) not in used and
            not any(c.left <= t.cx <= c.right and c.top <= t.cy <= c.bottom for c in cards)]
    return cards + rest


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


def taskbar_window():
    """Ana gorev cubugu penceresi."""
    return ctypes.windll.user32.FindWindowW("Shell_TrayWnd", None) or None


def activate_window(hwnd):
    """Pencereyi one getir (klavye odagi). Windows, arka plandaki bir programin pencere
    one getirmesini engeller; kisa bir Alt basimi bu engeli kaldirir."""
    if not hwnd:
        return False
    u = ctypes.windll.user32
    u.keybd_event(0x12, 0, 0, 0)        # VK_MENU (Alt) bas
    u.keybd_event(0x12, 0, 0x0002, 0)   # birak
    return bool(u.SetForegroundWindow(wintypes.HWND(hwnd)))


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
