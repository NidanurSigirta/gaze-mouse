"""Speaking out loud, and the help alarm (Windows).

* :class:`Speaker` says phrases with the Windows voice of the menu language (Windows 10/11
  ship a Turkish voice, "Tolga", among the newer "OneCore" voices; no internet, no cost).
  Phrases are queued and spoken by a background thread, so the gaze loop never waits.
* :class:`Alarm` repeats a siren and the help phrase until it is stopped.

While the talk board is open, and while the alarm rings, it is a *loud moment*
(:class:`LoudMoment`): a playing video or song is paused, every other program is muted and the
speakers go to 100 %; everything is put back afterwards. Live test 29: "with the volume low
the phrases are quiet too", "the call for help is not heard over the music". Live test 30:
"right after a phrase the video sound came back - it should stay off until I go back to that
page", so the moment lasts as long as the board, not one phrase.

Nothing is recorded or written to disk.
"""

from __future__ import annotations

import contextlib
import io
import os
import queue
import threading
import wave

import numpy as np

# Speech token registries: the newer OneCore voices (with the Turkish one) and the classic ones
_VOICE_CATEGORIES = (
    r"HKEY_LOCAL_MACHINE\SOFTWARE\Microsoft\Speech_OneCore\Voices",
    r"HKEY_LOCAL_MACHINE\SOFTWARE\Microsoft\Speech\Voices",
)
_LANG_IDS = {"tr": "41f", "en": "409"}  # Windows language ids (hex) as voices list them
LOUD_VOLUME = 1.0
# Live test 42: "it said 'anne gel' far too fast - it should be easy to understand for the
# person listening". Of three speeds played (0, -2, -4 on SAPI's -10..10 scale), -2 was chosen.
SPEECH_RATE = -2
VK_MEDIA_PLAY_PAUSE = 0xB3
SESSION_ACTIVE = 1  # AudioSessionStateActive: the program is playing sound right now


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
                break
        else:
            continue
        break
    voice.Volume = 100
    voice.Rate = SPEECH_RATE
    return voice


HI_LO_HZ = (587.0, 440.0)  # the classic two-tone ambulance call (D5 - A4)
TONE_S = 0.6


def siren_wav(cycles: int = 2, rate: int = 22050) -> bytes:
    """The well-known two-tone ambulance call ("dee-daa") as WAV bytes.

    Live test 30: a sweeping siren with overtones sounded "like a screeching cat". Two calm,
    familiar notes, a soft attack and release on each, and only a light second harmonic."""
    n = int(TONE_S * rate)
    t = np.arange(n) / rate
    env = np.minimum(1, np.minimum(t, TONE_S - t) / 0.03)  # 30 ms fade in and out: no clicks
    tones = []
    for f in HI_LO_HZ:
        ph = 2 * np.pi * f * t
        tones.append((np.sin(ph) + 0.2 * np.sin(2 * ph)) * env)
    wave_ = np.tile(np.concatenate(tones), cycles)
    samples = (wave_ * 0.85 / np.abs(wave_).max() * 32767).astype("<i2")
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(samples.tobytes())
    return buf.getvalue()


# Screen recorders capture the speakers through an audio session of their own: muting it made
# the talk board silent in the demo video (the phrases and the alarm were not recorded).
RECORDERS = frozenset(
    {"obs64.exe", "obs32.exe", "obs.exe", "gamebar.exe", "gamebarftserver.exe", "sharex.exe", "bdcam.exe"}
)


def _program(session) -> str:
    with contextlib.suppress(Exception):
        return session.Process.name().lower()
    return ""


def mute_others(sessions, own_pid: int) -> list:
    """Mute the audio sessions of other programs, screen recorders excepted; returns what to
    restore."""
    muted = []
    for s in sessions:
        try:
            if s.ProcessId == own_pid or _program(s) in RECORDERS:
                continue
            vol = s.SimpleAudioVolume
            muted.append((vol, vol.GetMute()))
            vol.SetMute(1, None)
        except Exception:
            continue
    return muted


def others_playing(sessions, own_pid: int) -> bool:
    """Is another program (a browser with a video, a music player) playing sound right now?"""
    for s in sessions:
        with contextlib.suppress(Exception):
            if s.ProcessId not in (own_pid, 0) and s.State == SESSION_ACTIVE:
                return True
    return False


def _press_media_key() -> None:
    import ctypes

    user32 = ctypes.windll.user32
    user32.keybd_event(VK_MEDIA_PLAY_PAUSE, 0, 0, 0)
    user32.keybd_event(VK_MEDIA_PLAY_PAUSE, 0, 2, 0)  # key up


class LoudMoment:
    """Speakers at 100 % and other programs muted; :meth:`end` puts everything back.

    ``pause_media``: also pause a playing video or song (the media Play/Pause key) and resume
    it at the end. Live test 29: muting alone left YouTube paused after the alarm."""

    def __init__(self, pause_media: bool = False):
        self.pause_media = pause_media
        self._saved: tuple[float, int] | None = None
        self._muted: list = []
        self._paused = False

    def begin(self) -> None:
        try:
            from pycaw.pycaw import AudioUtilities

            ev = AudioUtilities.GetSpeakers().EndpointVolume
            sessions = AudioUtilities.GetAllSessions()
        except Exception:
            return  # no audio control: speak at the current volume
        pid = os.getpid()
        if self.pause_media and others_playing(sessions, pid):
            _press_media_key()
            self._paused = True
        self._muted = mute_others(sessions, pid)
        with contextlib.suppress(Exception):
            self._saved = (ev.GetMasterVolumeLevelScalar(), ev.GetMute())
            ev.SetMute(0, None)
            ev.SetMasterVolumeLevelScalar(LOUD_VOLUME, None)

    def end(self) -> None:
        if self._saved is not None:
            with contextlib.suppress(Exception):
                from pycaw.pycaw import AudioUtilities

                ev = AudioUtilities.GetSpeakers().EndpointVolume
                ev.SetMasterVolumeLevelScalar(self._saved[0], None)
                ev.SetMute(self._saved[1], None)
        for vol, was_muted in self._muted:
            with contextlib.suppress(Exception):  # the program was closed meanwhile
                vol.SetMute(was_muted, None)
        if self._paused:
            _press_media_key()  # play again what the alarm paused
        self._saved, self._muted, self._paused = None, [], False


class Speaker:
    """Says phrases one after another in a background thread, loud and clear."""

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
    """A repeating siren and the help phrase, until :meth:`stop`."""

    def __init__(self, lang: str = "tr"):
        self.lang = lang
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._loud = LoudMoment(pause_media=True)
        self._siren = siren_wav()

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self, phrase: str) -> None:
        if self.running:
            return
        self._stop.clear()
        self._loud.begin()
        self._thread = threading.Thread(target=self._run, args=(phrase,), name="alarm", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=5)
        self._thread = None
        self._loud.end()

    def _run(self, phrase: str) -> None:
        import winsound

        import comtypes

        comtypes.CoInitialize()
        try:
            voice = _make_voice(self.lang)
        except Exception:
            voice = None
        while not self._stop.is_set():
            winsound.PlaySound(self._siren, winsound.SND_MEMORY)  # 2 x dee-daa, 2.4 s
            if voice is not None and not self._stop.is_set():
                voice.Speak(phrase)
            self._stop.wait(0.2)
