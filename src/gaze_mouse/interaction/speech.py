"""Speaking out loud, and the help alarm (Windows).

* :class:`Speaker` says phrases with the Windows voice of the menu language (Windows 10/11
  ship a Turkish voice, "Tolga", among the newer "OneCore" voices; no internet, no cost).
  Phrases are queued and spoken by a background thread, so the gaze loop never waits.
* :class:`Alarm` repeats a loud two-tone signal and the help phrase until it is stopped.
  While it runs the computer is unmuted and at least at 80 % volume (restored afterwards):
  a muted laptop must not swallow a call for help.

Nothing is recorded or written to disk.
"""

from __future__ import annotations

import queue
import threading

# Speech token registries: the newer OneCore voices (with the Turkish one) and the classic ones
_VOICE_CATEGORIES = (
    r"HKEY_LOCAL_MACHINE\SOFTWARE\Microsoft\Speech_OneCore\Voices",
    r"HKEY_LOCAL_MACHINE\SOFTWARE\Microsoft\Speech\Voices",
)
_LANG_IDS = {"tr": "41f", "en": "409"}  # Windows language ids (hex) as voices list them
ALARM_MIN_VOLUME = 0.8


def _make_voice(lang: str):
    """A SAPI voice for ``lang`` (the default voice if there is none for it)."""
    import comtypes.client as cc

    voice = cc.CreateObject("SAPI.SpVoice")
    want = _LANG_IDS.get(lang, "409")
    for cat_id in _VOICE_CATEGORIES:
        try:
            cat = cc.CreateObject("SAPI.SpObjectTokenCategory")
            cat.SetId(cat_id, False)
            tokens = cat.EnumerateTokens()
        except Exception:
            continue
        for i in range(tokens.Count):
            tok = tokens.Item(i)
            langs = tok.GetAttribute("Language").lower().split(";")
            if want in langs or want.zfill(4) in langs:
                voice.Voice = tok
                voice.Volume = 100
                return voice
    voice.Volume = 100
    return voice


class Speaker:
    """Says phrases one after another in a background thread."""

    def __init__(self, lang: str = "tr"):
        self.lang = lang
        self._queue: queue.Queue[str | None] = queue.Queue()
        self._thread = threading.Thread(target=self._run, name="speaker", daemon=True)
        self._thread.start()

    def say(self, text: str) -> None:
        if text.strip():
            self._queue.put(text)

    def close(self) -> None:
        self._queue.put(None)

    def _run(self) -> None:
        import comtypes

        comtypes.CoInitialize()
        try:
            voice = _make_voice(self.lang)
        except Exception as e:
            print("no speech voice:", type(e).__name__, flush=True)
            return
        while (text := self._queue.get()) is not None:
            try:
                voice.Speak(text)
            except Exception as e:
                print("could not speak:", type(e).__name__, flush=True)


class Alarm:
    """A repeating help signal: two tones, then the help phrase, until :meth:`stop`."""

    def __init__(self, lang: str = "tr"):
        self.lang = lang
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._saved_volume: tuple[float, int] | None = None

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self, phrase: str) -> None:
        if self.running:
            return
        self._stop.clear()
        self._raise_volume()
        self._thread = threading.Thread(target=self._run, args=(phrase,), name="alarm", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=5)
        self._thread = None
        self._restore_volume()

    def _run(self, phrase: str) -> None:
        import winsound

        import comtypes

        comtypes.CoInitialize()
        try:
            voice = _make_voice(self.lang)
        except Exception:
            voice = None
        while not self._stop.is_set():
            for _ in range(3):
                if self._stop.is_set():
                    return
                winsound.Beep(1400, 250)
                winsound.Beep(900, 250)
            if voice is not None and not self._stop.is_set():
                voice.Speak(phrase)
            self._stop.wait(0.4)

    # The speakers' master volume through Windows Core Audio (pycaw); skipped if unavailable
    def _endpoint(self):
        try:
            from pycaw.pycaw import AudioUtilities

            return AudioUtilities.GetSpeakers().EndpointVolume
        except Exception:
            return None

    def _raise_volume(self) -> None:
        ev = self._endpoint()
        if ev is None:
            return
        try:
            self._saved_volume = (ev.GetMasterVolumeLevelScalar(), ev.GetMute())
            ev.SetMute(0, None)
            if self._saved_volume[0] < ALARM_MIN_VOLUME:
                ev.SetMasterVolumeLevelScalar(ALARM_MIN_VOLUME, None)
        except Exception:
            self._saved_volume = None

    def _restore_volume(self) -> None:
        ev, saved = self._endpoint(), self._saved_volume
        self._saved_volume = None
        if ev is None or saved is None:
            return
        try:
            ev.SetMasterVolumeLevelScalar(saved[0], None)
            ev.SetMute(saved[1], None)
        except Exception:
            pass
