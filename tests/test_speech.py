import io
import wave

import numpy as np

from gaze_mouse.interaction.speech import (
    HI_LO_HZ,
    SESSION_ACTIVE,
    TONE_S,
    mute_others,
    others_playing,
    siren_wav,
)


class FakeVolume:
    def __init__(self, muted=0):
        self.muted = muted

    def GetMute(self):
        return self.muted

    def SetMute(self, value, context):
        self.muted = value


class FakeProcess:
    def __init__(self, name):
        self._name = name

    def name(self):
        return self._name


class FakeSession:
    def __init__(self, pid, muted=0, state=0, program="chrome.exe"):
        self.ProcessId = pid
        self.SimpleAudioVolume = FakeVolume(muted)
        self.State = state
        self.Process = FakeProcess(program)


def test_music_playing_in_another_program_is_noticed():
    own_voice = FakeSession(10, state=SESSION_ACTIVE)
    assert not others_playing([own_voice, FakeSession(0, state=SESSION_ACTIVE)], own_pid=10)
    assert others_playing([own_voice, FakeSession(20, state=SESSION_ACTIVE)], own_pid=10)


def test_siren_is_the_familiar_two_tone_call():
    """Live test 30: the sweeping siren "sounded like a screeching cat"."""
    with wave.open(io.BytesIO(siren_wav())) as w:
        rate, n = w.getframerate(), w.getnframes()
        samples = np.frombuffer(w.readframes(n), "<i2").astype(float)
    assert 2.0 <= n / rate <= 3.0
    assert np.abs(samples).max() > 0.8 * 32767  # loud

    def pitch(seg):  # strongest frequency of a segment
        spec = np.abs(np.fft.rfft(seg * np.hanning(len(seg))))
        return np.fft.rfftfreq(len(seg), 1 / rate)[spec.argmax()]

    tone = int(TONE_S * rate)
    mid = slice(tone // 4, 3 * tone // 4)
    assert abs(pitch(samples[:tone][mid]) - HI_LO_HZ[0]) < 5
    assert abs(pitch(samples[tone : 2 * tone][mid]) - HI_LO_HZ[1]) < 5
    assert abs(samples[0]) < 500 and abs(samples[-1]) < 500  # soft start and end: no click


def test_alarm_mutes_every_other_program_and_can_restore_them():
    """Live test 28: with music on YouTube the call for help was not heard."""
    own, browser, player = FakeSession(10), FakeSession(20), FakeSession(30, muted=1)
    saved = mute_others([own, browser, player], own_pid=10)
    assert own.SimpleAudioVolume.muted == 0  # the alarm itself stays audible
    assert browser.SimpleAudioVolume.muted == 1 and player.SimpleAudioVolume.muted == 1
    for vol, was in saved:
        vol.SetMute(was, None)
    assert browser.SimpleAudioVolume.muted == 0
    assert player.SimpleAudioVolume.muted == 1  # was muted before: stays muted


def test_a_screen_recorder_is_not_muted():
    """Demo recording: the talk board was silent in the video - OBS records the speakers
    through an audio session of its own, and muting it muted the recording."""
    obs, browser = FakeSession(40, program="obs64.exe"), FakeSession(20)
    mute_others([obs, browser], own_pid=10)
    assert obs.SimpleAudioVolume.muted == 0 and browser.SimpleAudioVolume.muted == 1


def test_a_broken_session_is_skipped():
    class Broken:
        @property
        def ProcessId(self):
            raise OSError("gone")

    ok = FakeSession(20)
    assert len(mute_others([Broken(), ok], own_pid=10)) == 1
    assert ok.SimpleAudioVolume.muted == 1
