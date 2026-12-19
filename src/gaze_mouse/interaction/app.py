"""The live program: camera -> gaze -> controller, plus calibration and session logging.

Usage::

    gaze-mouse run [--profile NAME]

* start: look at 9 dots (~15 s session calibration)
* cursor: follows your gaze
* menu: keep your eyes closed for ~0.6 s; look at a block and wait to select it
* F8 pause / resume, F9 quit
"""

from __future__ import annotations

import contextlib
import json
import time
from pathlib import Path

import numpy as np

from .. import i18n, paths
from ..config import DEFAULT, Config
from ..targets.layout import Screen
from ..tracking import model as gaze_model
from ..tracking.blink import BlinkDetector
from ..tracking.camera import FaceTracker
from ..tracking.correction import SessionCorrection, calibration_points, evaluate
from ..tracking.features import eye_openness
from ..tracking.posture import PostureMonitor
from ..ui import screens
from ..ui.talk import load_phrases
from .controller import Controller
from .desktop import OpenCVDisplay, WindowsDesktop


class _Keys:
    """F8 / F9 from a global keyboard hook (works while other windows have focus)."""

    def __init__(self):
        from pynput import keyboard

        self.paused = False
        self.quit = False
        self._kb = keyboard
        keyboard.Listener(on_press=self._on_press, daemon=True).start()

    def _on_press(self, key):
        if key == self._kb.Key.f8:
            self.paused = not self.paused
            print("paused" if self.paused else "resumed", flush=True)
        elif key == self._kb.Key.f9:
            self.quit = True


def calibrate_session(
    tracker: FaceTracker, model, screen: Screen, cfg: Config, intro_key="calibration_intro"
):
    """Nine-point session calibration, repeated once if the error is above the limit.

    Returns ``(correction, P, T, quality, head_reference)`` of the best attempt; the head
    reference is the median feature vector during the calibration (see ``tracking.posture``).
    """
    c = cfg.calibration
    screen_cm = np.array([screen.width, screen.height]) / screen.px_per_cm
    best = None
    for attempt in range(c.max_tries):
        if attempt:
            screens.show_message(screen.width, screen.height, i18n.text("calibration_retry", cfg.language))
        seen: list[np.ndarray] = []

        def read_features(seen=seen):
            f = tracker.features()
            if f is not None:
                seen.append(f)
            return f

        P, T = screens.run_calibration(
            read_features,
            model.predict,
            calibration_points(),
            screen.width,
            screen.height,
            i18n.text(intro_key, cfg.language),
            c.point_s,
            c.settle_s,
            c.blink_ear,
            c.intro_s if intro_key == "calibration_intro" else c.recalibration_intro_s,
        )
        if len(P) < c.min_points:
            print("calibration failed: the face was not found often enough", flush=True)
            continue
        keep = SessionCorrection.robust_keep(P, T)
        if not keep.all():
            print(f"  {int(np.sum(~keep))} badly measured calibration dot(s) dropped", flush=True)
        P, T = P[keep], T[keep]
        corr = SessionCorrection().fit(P, T)
        q = evaluate(P, T, screen_cm)
        print(
            f"Session calibration ({len(P)} dots): error {q['median_cm']:.2f} cm median, "
            f"{q['max_cm']:.2f} cm worst (x {q['x_median_cm']:.2f}, y {q['y_median_cm']:.2f}); "
            f"without correction {q['raw_median_cm']:.2f} cm",
            flush=True,
        )
        if best is None or q["median_cm"] < best[3]["median_cm"]:
            best = (corr, P, T, q, np.median(seen, axis=0))
        if q["median_cm"] <= c.retry_above_cm:
            break
        print(f"  error above {c.retry_above_cm} cm", flush=True)
    if best is None:
        raise SystemExit("Calibration failed. Check the light and that your face is visible to the camera.")
    return best


class App:
    def __init__(
        self, profile: str = paths.DEFAULT_PROFILE, config: Config = DEFAULT, show_gaze: bool = False
    ):
        from .. import win32

        model_file = paths.model_path(profile)
        if not model_file.exists():
            raise SystemExit(
                f"No gaze model for profile '{profile}'. Run 'gaze-mouse calibrate --profile {profile}' "
                f"(2-3 times) and then 'gaze-mouse train --profile {profile}'."
            )
        self.profile, self.cfg = profile, config
        self.model = gaze_model.load(model_file)
        sw, sh = win32.screen_size_px()
        self.screen = Screen(sw, sh, win32.pixels_per_cm(), win32.work_area_bottom())
        self.tracker = FaceTracker()
        corr, self.cal_P, self.cal_T, self.cal_quality, head_ref = calibrate_session(
            self.tracker, self.model, self.screen, config
        )
        self.posture = PostureMonitor(head_ref, config.posture)
        self.blink = BlinkDetector(self.model.open_level)
        self.overlay = None
        if show_gaze:
            from ..ui.overlay import GazeOverlay

            self.overlay = GazeOverlay()
        self.display = OpenCVDisplay(before_capture=self.overlay.hide if self.overlay else None)
        desktop = WindowsDesktop(config.menu.mouse_nudge_wait_s, config.language)
        self.controller = Controller(self.screen, desktop, self.display, corr, config)
        # The talk board's phrases: the profile's own phrases.txt if the family wrote one
        self.controller.phrases = load_phrases(config.language, paths.profile_dir(profile) / "phrases.txt")
        self.log: dict[str, list] = {k: [] for k in ("t", "feat", "base", "gaze", "cursor")}

    def run(self) -> None:
        from .. import win32

        keys = _Keys()
        lang = self.cfg.language
        self.display.create_status()
        fps_t, fps_n, fps = time.time(), 0, 0.0
        last_enable = 0.0
        ctl = self.controller
        try:
            while not keys.quit:
                f = self.tracker.features()
                now = time.time()
                fps_n += 1
                if now - fps_t >= 1:
                    fps, fps_n, fps_t = fps_n / (now - fps_t), 0, now
                if now - last_enable > 2.0:  # turn on browser page accessibility ahead of time
                    with contextlib.suppress(Exception):  # best effort; retried every 2 s
                        win32.enable_browser_accessibility(win32.foreground_window())
                    last_enable = now

                status = i18n.text("status_no_face", lang)
                if f is not None:
                    ear = eye_openness(f)
                    event = self.blink.update(now, ear)
                    closing = self.blink.closed or self.blink.eyes_closing(ear)
                    moved = self.posture.update(now, f)
                    if ctl.mode == "cursor":  # the open menu keeps the buttons it was built with
                        ctl.offer_recalibration = moved
                    base = self.model.predict(f)
                    g = ctl.corr(base)
                    ctl.step(now, g, event, closing, keys.paused)
                    self._record(now, f, base, g)
                    if ctl.recalibration_requested:
                        self._recalibrate(now)
                        continue
                    moved = moved and ctl.mode == "cursor" and not keys.paused
                    if keys.paused:
                        status = i18n.text("status_paused", lang)
                    elif ctl.mode == "menu":
                        status = i18n.text("status_menu", lang)
                    elif moved:
                        status = i18n.text("status_posture", lang)
                    else:
                        status = i18n.text("status_blink" if closing else "status_active", lang)
                    if self.overlay is not None:
                        self.overlay.update(ctl.cursor_position if ctl.mode == "cursor" else None)

                ok = status in (i18n.text("status_active", lang), i18n.text("status_menu", lang))
                color = (0, 255, 255) if keys.paused else (0, 255, 0) if ok else (0, 165, 255)
                flash = ctl.flash if now < ctl.flash_until else ""
                panel = screens.status_panel(status, fps, i18n.text("status_help", lang), flash, color)
                self.display.show_status(panel, visible=ctl.mode != "menu")
                if self.display.poll_key() == 27:
                    break
        finally:
            with contextlib.suppress(Exception):
                ctl.desktop.alarm(False)  # never leave the alarm ringing
            with contextlib.suppress(Exception):
                ctl.desktop.quiet(False)  # give the other programs their sound back
            self.tracker.close()
            if self.overlay is not None:
                self.overlay.close()
            self.display.close_all()
            self.save()

    def _recalibrate(self, now: float) -> None:
        """The user sits differently now: a new 9-dot calibration for the new position."""
        self.display.hide_status()
        if self.overlay is not None:
            self.overlay.update(None)
        corr, _, _, q, head_ref = calibrate_session(
            self.tracker, self.model, self.screen, self.cfg, "recalibration_intro"
        )
        self.posture.reset(head_ref)
        self.blink = BlinkDetector(self.model.open_level)
        self.controller.set_correction(time.time(), corr, q["median_cm"])

    def _record(self, now, f, base, g):
        pos = self.controller.cursor_position
        self.log["t"].append(now)
        self.log["feat"].append(f)
        self.log["base"].append(base)
        self.log["gaze"].append(g)
        self.log["cursor"].append(pos if pos else (np.nan, np.nan))

    def save(self) -> Path | None:
        """Session log: gaze numbers, calibration and event kinds/timings. No images, no text."""
        if not self.log["t"]:
            return None
        out = paths.profile_dir(self.profile, create=True) / time.strftime("session_%Y%m%d_%H%M%S.npz")
        ctl = self.controller
        np.savez_compressed(
            out,
            t=np.array(self.log["t"]),
            feat=np.array(self.log["feat"]),
            base=np.array(self.log["base"]),
            gaze=np.array(self.log["gaze"]),
            cursor=np.array(self.log["cursor"], dtype=float),
            events=json.dumps(ctl.events),
            cal_P=self.cal_P,
            cal_T=self.cal_T,
            cal_error_cm=self.cal_quality["median_cm"],
            A=ctl.corr.A,
            b=ctl.corr.b,
            screen_px=np.array([self.screen.width, self.screen.height]),
            px_per_cm=self.screen.px_per_cm,
        )
        n_menu = sum(e["type"] == "menu_open" for e in ctl.events)
        n_sel = sum(e["type"] == "select" for e in ctl.events)
        print(f"Session saved: {out}\nMenu opened {n_menu} times, {n_sel} selections", flush=True)
        return out
