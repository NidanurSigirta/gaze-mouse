"""Ekran goruntusunden gorsel kartlari (video kucuk resimleri) bulma.

Neden: canli test 8-9'da adaylar sadece erisilebilirlik agacindan (UIA) aliniyordu.
YouTube bu agacta kucuk resimleri hic vermiyor, ustelik sayfa degisince eski sayfanin
gizli ogelerini hala bildiriyor. Sonuc: menude "resimsiz, sacma yazilar" (kullanici).
Burada kartlar kullanicinin gordugu sekilde, goruntunun kendisinden bulunur:
  1. Sayfa zemin rengi (en sik renk) bulunur; zeminden farkli pikseller "dolu" maskedir.
  2. Kucuk resim = buyuk, neredeyse tamamen dolu dikdortgen (yazi bloklari seyrektir).
  3. Kart = kucuk resim + altindaki (izgara) ya da sagindaki (liste) yazi blogu.
Tiklama noktasi kucuk resmin ortasidir (videoyu acar).
"""
import cv2
import numpy as np

from .targets import Target

HARD_THR = 45  # ikinci gecis esigi: soluk zemin renklerini (fark ~25-35) gormez


def page_background(shot):
    """En sik renk (kaba nicemlemeyle) = sayfa zemini."""
    q = (shot[::8, ::8] // 8).reshape(-1, 3).astype(np.int32)
    code = (q[:, 0] << 10) | (q[:, 1] << 5) | q[:, 2]
    c = int(np.bincount(code, minlength=1 << 15).argmax())
    return np.array([(c >> 10) & 31, (c >> 5) & 31, c & 31], np.int16) * 8 + 4


def bg_diff(shot, bg=None):
    """Her pikselin sayfa zemininden en buyuk kanal farki (0-255)."""
    if bg is None:
        bg = page_background(shot)
    ref = np.empty_like(shot)
    ref[:] = np.asarray(bg, np.uint8)  # zemin 4..252 araliginda, uint8'e sigar
    return cv2.absdiff(shot, ref).max(axis=2)  # uint8'de tasmasiz mutlak fark


def content_mask(shot, bg=None, thr=14, diff=None):
    if diff is None:
        diff = bg_diff(shot, bg)
    return (diff > thr).astype(np.uint8)


def _text_extent(mask, x0, x1, y_from, step, limit, quiet_needed=14):
    """y_from'dan step yonunde yazi bloku nereye kadar suruyor (bos satira kadar)."""
    h = mask.shape[0]
    y, end, quiet, seen = y_from, None, 0, False
    for _ in range(limit):
        if not 0 <= y < h:
            break
        if mask[y, x0:x1].mean() > 0.01:
            end, quiet, seen = y, 0, True
        else:
            quiet += 1
            if (seen and quiet >= quiet_needed) or (not seen and quiet > 30):
                break
        y += step
    return end


def work_area_bottom():
    """Gorev cubugunun ust kenari (calisma alaninin alti)."""
    import ctypes
    from ctypes import wintypes
    r = wintypes.RECT()
    if ctypes.windll.user32.SystemParametersInfoW(48, 0, ctypes.byref(r), 0):  # SPI_GETWORKAREA
        return r.bottom
    return None


def detect_cards(shot, min_w=140, min_h=75, top_ignore=100, max_y=None, mask=None, diff=None):
    """Ekran goruntusundeki gorsel kartlar -> Target(kind="kart") listesi.
    max_y: kartlar bu y'nin altina tasmaz (gorev cubugu)."""
    sh, sw = shot.shape[:2]
    if diff is None:
        diff = bg_diff(shot)
    if mask is None:
        mask = content_mask(shot, diff=diff)
    bottom = max_y or sh

    def prep(mk):
        mk = mk.copy()
        mk[:top_ignore] = 0  # tarayici sekme/adres cubugu
        if max_y:
            mk[max_y:] = 0   # gorev cubugu: alttaki kartlari birbirine baglamasin (canli test 10)
        return mk

    def find_thumbs(mk):
        # Koyu resimlerde bircok piksel zemine yakin: kucuk bosluklari kapat, dis hatti doldur.
        # 9 px kapatma, resim-baslik arasi (~12 px) bosluklari birlestirmez.
        # Kanal sayfasi raflarinda kartlar arasi bosluk ~8 px (canli test 11): yatayda dar kapat.
        closed = cv2.morphologyEx(mk, cv2.MORPH_CLOSE, np.ones((9, 5), np.uint8))
        contours, _ = cv2.findContours(closed, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        out = []
        for cnt in contours:
            x, y, w, h = cv2.boundingRect(cnt)
            if w < min_w or h < min_h or w > sw * 0.6 or h > sh * 0.6:
                continue
            aspect = w / h
            fill = cv2.contourArea(cnt) / (w * h)
            # Video resmi 16:9 (yaklasik 1.5-2.0) ya da shorts 9:16. Koyu resimlerde (konser,
            # gece) pikseller zemine karisir ve dis hat tam kapanmaz: oran tutuyorsa %50 doluluk yeter.
            # Kenarli reklam kutulari gibi biraz farkli oranlar ancak neredeyse tam doluysa kabul.
            # Shorts resimleri 9:16 ya da 2:3 (canli test 10: 301x452 = 0.67)
            if (1.5 <= aspect <= 2.0 or 0.5 <= aspect <= 0.75) and fill >= 0.5:
                out.append([x, y, w, h, fill])
            elif 1.2 <= aspect <= 2.1 and fill >= 0.85:
                out.append([x, y, w, h, fill])
            elif 1.2 <= aspect <= 2.1 and fill >= 0.5:
                # Supheli (kenari koyu resim, orn. siyah zeminli): ancak izgara/liste sutununa
                # oturursa kabul edilir. Doluluk eksi isaretle "supheli" diye isaretlenir.
                out.append([x, y, w, h, -fill])
        return out

    m = prep(mask)
    thumbs = find_thumbs(m)
    # Ikinci gecis, sert esikle: soluk zemin renkleri (YouTube sinema isigi oynaticinin
    # etrafini boyar; imlecin altindaki kartin gri arka plani) resimleri birbirine ya da
    # oynaticiya baglar (canli test 12: izleme sayfasi yan listesi, 5 shorts'tan 2'si).
    # Bu gecis sadece ilk geciste bulunmayan resimleri ekler.
    m_hi = prep(content_mask(shot, thr=HARD_THR, diff=diff))
    for t in find_thumbs(m_hi):
        cx, cy = t[0] + t[2] / 2, t[1] + t[3] / 2
        if not any(u[0] <= cx <= u[0] + u[2] and u[1] <= cy <= u[1] + u[3] for u in thumbs):
            thumbs.append(t + [True])
    thumbs = [t if len(t) == 6 else t + [False] for t in thumbs]
    hard = [(t[0] + t[2] / 2, t[1] + t[3] / 2) for t in thumbs if t[5]]  # izgara hizalamasi x'i oynatabilir
    thumbs = _snap_to_grid([t[:5] for t in thumbs])
    # Kullanici (canli test 11): "sadece tam gorunen videolar olsun". Ekranin ust/alt
    # kenarina degen resimler yarim gorunuyordur.
    thumbs = [t for t in thumbs if t[1] > top_ignore + 2 and t[1] + t[3] < bottom - 3]

    def text_like(region):  # yazi seyrektir; komsu bir resim ise neredeyse tamamen doludur
        return region.size and 0.02 <= region.mean() <= 0.6

    cards = []
    for x, y, w, h, _ in thumbs:
        # Sert esikle bulunan resmin cevresi soluk renkli: yaziyi da sert maskede ara
        # (yazi parlak, soluk zemin degil).
        mk = m_hi if any(x <= cx <= x + w and y <= cy <= y + h for cx, cy in hard) else m
        right = mk[y:y + h // 2, x + w + 6:min(x + w + 200, sw)]
        left, top, rgt, bot = x, y, x + w, y + h
        # Sagda yazi varsa liste (izleme sayfasi yan listesi); izgarada sagda komsu resim olur.
        # Izgarada hemen sagda komsu resim vardir (koyu olsa da yazi sanilmasin: canli test 9)
        thumb_right = any(x + w < t[0] <= x + w + 40 and t[1] < y + h and t[1] + t[3] > y
                          for t in thumbs)
        is_list = text_like(right) and not thumb_right
        if not is_list:
            e = _text_extent(mk, x, x + w, y + h + 4, 1, 110)  # baslik (2 satir) + kanal satiri
            if e is not None:
                if e >= bottom - 8 and bottom - (y + h) < 50:
                    continue  # basligi gorunmuyor, ekranin altinda kesik: yarim kart (canli test 11)
                bot = e + 4  # (baslik gorunuyorsa alttaki tasma tarayicinin link balonu olabilir)
        else:
            # Liste: yazi saga dogru; satirlarin sag ucunu bul
            cols = mk[y:y + h, x + w + 4:min(x + w + 600, sw)].mean(axis=0) > 0.01
            last, gap = None, 0
            for i, filled in enumerate(cols):  # 15 px bosluktan sonrasi baska oge (kaydirma cubugu)
                if filled:
                    last, gap = i, 0
                elif last is not None:
                    gap += 1
                    if gap > 15:
                        break
            if last is not None:
                rgt = x + w + 4 + last + 4
        cards.append(Target(int(left), int(top), int(rgt), int(min(bot, max_y or sh)), "kart", "",
                            click=(x + w / 2, y + h / 2)))
    return cards


def _snap_to_grid(thumbs, tol=12, reach=80):
    """Izgarada ayni sutundaki resimler ayni genisliktedir. Net bulunan resimlere (doluluk
    >= %90) gore sutun sol kenarlarini ve tipik boyutu cikar; kenari koyu oldugu icin kesik
    ya da komsusuyla birlesmis resimleri bu hizaya oturt (canli test 9: BLOK3 / reklam)."""
    good = [t for t in thumbs if t[4] >= 0.85]  # izleme sayfasi yan listesi: 0.87-0.89
    if len(good) < 2:
        return [t for t in thumbs if t[4] > 0]  # supheliler hizalanamadan kabul edilmez
    w_med = float(np.median([t[2] for t in good]))
    h_med = float(np.median([t[3] for t in good]))
    cols = []
    for t in sorted(good, key=lambda t: t[0]):
        if not cols or t[0] - cols[-1] > tol:
            cols.append(t[0])
    # Net resmi olmayan sutunlari duzenli araliktan cikar (orn. orta sutunda iki koyu resim)
    filled = []
    for a, b in zip(cols, cols[1:]):
        filled.append(a)
        k = round((b - a) / (w_med + 16))
        if k >= 2 and abs((b - a) / k - (w_med + 16)) < 0.1 * w_med:
            filled += [int(a + (b - a) * i / k) for i in range(1, k)]
    cols = filled + cols[-1:]
    out = []
    for x, y, w, h, fill in thumbs:
        snapped = False
        if fill < 0.9 or abs(w - w_med) > 0.04 * w_med:
            near = [c for c in cols if abs(c - x) <= reach]
            ok_size = abs(h - h_med) <= 0.35 * h_med and (fill > 0 or w >= 0.6 * w_med)
            if near and ok_size:
                c = min(near, key=lambda c: abs(c - x))
                x, w, snapped = c, int(w_med), True
                if h < h_med and h_med - h <= 0.1 * h_med:  # kesik alt kenar; asla kisaltma
                    h = int(h_med)
        if fill < 0 and not snapped:
            continue  # supheli ve hicbir sutuna oturmuyor
        out.append([x, y, w, h, abs(fill)])
    # Ayni resmi iki kez sayma (biri digerinin icindeyse kucugu at)
    uniq = []
    for t in sorted(out, key=lambda t: -t[2] * t[3]):
        cx, cy = t[0] + t[2] / 2, t[1] + t[3] / 2
        if not any(u[0] <= cx <= u[0] + u[2] and u[1] <= cy <= u[1] + u[3] for u in uniq):
            uniq.append(t)
    return uniq


def visible(t, mask, min_fill=0.003, min_px=40):
    """Oge gercekten ekranda gorunuyor mu? (Gizli ogelerin bolgesi bos zemindir.)
    Oran dusuk tutulur: Google oneri satiri genis ama yazisi kisa (~%1 dolu); eskiden
    %1.5 esigi bu satirlari 'gizli' sayip atiyordu (canli test 14)."""
    x0, y0 = max(t.left, 0), max(t.top, 0)
    x1, y1 = min(t.right, mask.shape[1]), min(t.bottom, mask.shape[0])
    if x1 - x0 < 2 or y1 - y0 < 2:
        return False
    n = int(mask[y0:y1, x0:x1].sum())
    return n >= min_px and n >= min_fill * (x1 - x0) * (y1 - y0)


WINDOW_CONTROLS = {"küçült", "geri yükle", "kapat", "ekranı kapla", "simge durumuna küçült",
                   "minimize", "maximize", "restore", "close"}


def is_window_control(t):
    """Pencerenin baslik cubugundaki kucult / buyut / KAPAT dugmeleri: yanlislikla secilirse
    tarayici kapanir, menuye asla girmez (canli test 13 hazirligi)."""
    return t.top < 60 and t.name.strip().lower() in WINDOW_CONTROLS


def page_elements(rest, sw, bottom, min_side=14, max_area=0.35):
    """Karti olmayan sayfada menu bloklari: gorunur tiklanabilir ogelerin 'yapraklari'.
    - Ekranin buyuk kismini kaplayan ogeler (sayfa / oynatici kaplari) blok olmaz.
    - Icinde baska bir oge barindiran kap ogeler atilir, icindekiler kalir (canli test 13:
      Google oneri listesinin ustunde bos, buyuk bir cerceve vardi).
    - Ust uste binen neredeyse ayni kutular tek sayilir."""
    els = [t for t in rest if t.w >= min_side and t.h >= min_side and t.top < bottom
           and t.w * t.h <= max_area * sw * bottom and not is_window_control(t)]
    def inside_frac(o, t):  # o'nun alaninin ne kadari t'nin icinde
        iw = min(o.right, t.right) - max(o.left, t.left)
        ih = min(o.bottom, t.bottom) - max(o.top, t.top)
        return max(iw, 0) * max(ih, 0) / max(o.w * o.h, 1)

    leaves = []
    for t in els:
        has_child = any(o is not t and o.w * o.h < 0.8 * t.w * t.h and inside_frac(o, t) >= 0.85
                        for o in els)
        # Isimsiz ve baska ogelerin ustune binen kutu (Google'daki bos cerceve) blok olmaz
        # (kaplar sayilmaz: isimsiz bir simge dugmesi buyuk bir kabin icinde olabilir)
        covered = sum(inside_frac(t, o) for o in els
                      if o is not t and o.name and o.w * o.h < 2 * t.w * t.h)
        if not has_child and not (not t.name.strip() and covered >= 0.5):
            leaves.append(t)
    out = []
    for t in sorted(leaves, key=lambda t: t.w * t.h):
        if not any(abs(t.cx - o.cx) < 8 and abs(t.cy - o.cy) < 8 for o in out):
            out.append(t)
    return out


def build_units(uia_targets, shot, max_y=None):
    """Menu adaylari: goruntuden bulunan kartlar + gorunur ve karta ait olmayan UIA ogeleri.
    Kartlarin adi, icine dusen en uzun adli linkten alinir (sadece kayit/tani icin)."""
    diff = bg_diff(shot)
    mask = content_mask(shot, diff=diff)
    cards = detect_cards(shot, max_y=max_y, mask=mask, diff=diff)
    for c in cards:
        inside = [t for t in uia_targets if c.left <= t.cx <= c.right and c.top <= t.cy <= c.bottom
                  and visible(t, mask) and t.h <= 80]
        names = [t.name for t in inside if t.kind == "link" and t.name]
        if names:
            c.name = max(names, key=len)
    rest = [t for t in uia_targets if visible(t, mask) and
            not any(c.left - 4 <= t.cx <= c.right + 4 and c.top - 4 <= t.cy <= c.bottom + 4 for c in cards)]
    return cards, rest
