"""Canli kirpma, cift kirpma ve uzun kapatma algilama.

Goz acikligi (EAR) iki esikle izlenir (histerezis):
  EAR < close_ratio * acik_seviye  -> goz kapandi
  EAR > open_ratio  * acik_seviye  -> goz acildi
Bu sayede esik civarindaki titreme tek kirpmayi birden fazla saydirmaz.

Tiklama hareketleri (kayitli veride dogal kirpmalarla karsilastirilarak secildi):
  - "double": iki DERIN kirpma, aralarinda en fazla max_gap sn
              (dogal kirpmalar arasi neredeyse hep > 0.7 sn, bilincli cift kirpma 0.04-0.45 sn)
  - "long"  : goz long_min..long_max sn kapali tutuldu
              (dogal kirpmalar < 0.4 sn surdu)
Acik goz seviyesi, isik ve mesafe degisimlerine uymak icin yavasca guncellenir.
"""


class BlinkDetector:
    def __init__(self, open_level, close_ratio=0.6, open_ratio=0.8, freeze_ratio=0.7,
                 min_dur=0.04, max_dur=0.5, max_gap=0.5, max_depth=0.4,
                 long_min=0.6, long_max=1.5, adapt=0.001):
        self.open_level = open_level
        self.close_ratio, self.open_ratio, self.freeze_ratio = close_ratio, open_ratio, freeze_ratio
        self.min_dur, self.max_dur, self.max_gap, self.max_depth = min_dur, max_dur, max_gap, max_depth
        self.long_min, self.long_max, self.adapt = long_min, long_max, adapt
        self.closed = False
        self.start = 0.0
        self.min_ear = 1.0
        self.last_blink_end = None

    def eyes_closing(self, ear):
        """Goz kapanmaya basladi mi (imleci dondurmak icin, kapanma esiginden once tetiklenir)."""
        return ear < self.freeze_ratio * self.open_level

    def update(self, t, ear):
        """Yeni olcum. Donus: None, 'blink', 'double' veya 'long'."""
        if not self.closed and ear > self.open_ratio * self.open_level:
            self.open_level += self.adapt * (ear - self.open_level)
        if not self.closed:
            if ear < self.close_ratio * self.open_level:
                self.closed, self.start, self.min_ear = True, t, ear
            return None
        self.min_ear = min(self.min_ear, ear)
        if ear <= self.open_ratio * self.open_level:
            return None
        # goz yeniden acildi
        self.closed = False
        dur = t - self.start
        deep = self.min_ear <= self.max_depth * self.open_level
        if self.long_min <= dur <= self.long_max and deep:
            self.last_blink_end = None
            return "long"
        if not (self.min_dur <= dur <= self.max_dur) or not deep:
            self.last_blink_end = None
            return None
        if self.last_blink_end is not None and self.start - self.last_blink_end <= self.max_gap:
            self.last_blink_end = None
            return "double"
        self.last_blink_end = t
        return "blink"
