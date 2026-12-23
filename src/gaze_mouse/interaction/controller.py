"""What happens with the gaze: cursor mode, the block menu and the eye keyboard.

One call to :meth:`Controller.step` per camera frame. The controller has no camera and
no Windows code: it receives the corrected gaze point and the blink events, and acts
through a :class:`~gaze_mouse.interaction.desktop.Desktop` and a
:class:`~gaze_mouse.interaction.desktop.Display`. That is what makes it testable.

Interaction (each rule comes from a live test, see ``docs/DESIGN.md``):

* **cursor** - the mouse follows the stabilised gaze;
* **long eye closure** (~0.6 s) - opens the block menu where the gaze was just before the
  eyes closed (not where the gliding cursor happens to be);
* **menu** - look at a block and wait; scrolling scrolls once and closes the menu;
  the menu never opens by itself;
* **text field selected** - the eye keyboard opens and stays open while typing;
* **Talk** - the talk board: phrases spoken out loud, a keyboard whose text is spoken, and
  a Help alarm that only stops when "Stop" is selected (it never times out).

Privacy: events record kinds, counts and timings only. Element names and typed text are
never logged.
"""

from __future__ import annotations

import time
from collections import deque

import numpy as np

from .. import i18n
from ..config import DEFAULT, Config
from ..targets import layout, vision
from ..targets.target import CARD, TEXT_INPUT_KINDS, Target
from ..tracking.correction import SessionCorrection
from ..tracking.filters import FixationStabilizer
from ..ui.keyboard import TYPING_KINDS, GazeKeyboard
from ..ui.menu import RECALIBRATE, VOLUME_KINDS, BlockMenu, MenuItem, view_aspect
from ..ui.talk import TalkBoard
from .desktop import Desktop, Display
from .dwell import DwellSelector

SCROLL_KINDS = frozenset({"scroll_up", "scroll_down"})


class Controller:
    def __init__(
        self,
        screen: layout.Screen,
        desktop: Desktop,
        display: Display,
        correction: SessionCorrection,
        config: Config = DEFAULT,
    ):
        self.screen, self.desktop, self.display, self.corr, self.cfg = (
            screen,
            desktop,
            display,
            correction,
            config,
        )
        c = config.cursor
        self.cursor = FixationStabilizer(c.radius_px, c.window, c.break_frames, c.drift, c.glide)
        self.history: deque[tuple[float, float, float]] = deque(maxlen=60)  # (t, x, y) gaze anchor
        self.mode = "cursor"
        self.menu: BlockMenu | GazeKeyboard | TalkBoard | None = None
        self.selector = DwellSelector(config.dwell.break_s)
        self.menu_cursor: FixationStabilizer | None = None
        self.highlight: int | None = None
        self.menu_opened = 0.0
        self.last_frame = 0.0
        self.freeze_pos: tuple[float, float] | None = None
        self.hold_until = 0.0
        self.focus_window: int | None = None
        self.typed = ""  # shown on the keyboard only, never logged
        self.last_select_xy: tuple[float, float] | None = None
        self.events: list[dict] = []
        self.flash, self.flash_until = "", 0.0
        # Set by the app when the user sits differently than at the calibration: the menu then
        # offers a "recalibrate" button; selecting it sets ``recalibration_requested``.
        self.offer_recalibration = False
        self.recalibration_requested = False
        self.learned = np.zeros(2)  # offset learned from selections since the calibration
        self.last_key_step: np.ndarray | None = None  # learned from the last typed letter
        self.menu_on_taskbar = False
        self.phrases = list(i18n.PHRASES.get(config.language, i18n.PHRASES["en"]))
        self.speak_mode = False  # the keyboard's text is spoken, not typed into a page
        self.talk_quiet = False  # the talk board (or its keyboard) has silenced the background

    # ------------------------------------------------------------ per frame
    def step(
        self, now: float, gaze: np.ndarray, event: str | None, closing: bool, paused: bool = False
    ) -> None:
        """``gaze``: corrected, normalised gaze point. ``event``: blink event of this frame."""
        gx = float(np.clip(gaze[0], 0, 1)) * (self.screen.width - 1)
        gy = float(np.clip(gaze[1], 0, 1)) * (self.screen.height - 1)
        if self.mode == "cursor":
            self._cursor_step(now, gx, gy, event, closing, paused)
        else:
            self._menu_step(now, gaze, gx, gy, event, closing)

    def set_correction(self, now: float, correction: SessionCorrection, error_cm: float) -> None:
        """A new session calibration (the user's sitting position changed)."""
        self.corr = correction
        self.cursor.reset()
        self.history.clear()
        self.freeze_pos = None
        self.hold_until = now + self.cfg.cursor.action_hold_s
        self.recalibration_requested = False
        self.offer_recalibration = False
        self.learned = np.zeros(2)
        self.last_key_step = None
        self._log(now, "recalibration", error_cm=round(float(error_cm), 2))

    @property
    def cursor_position(self) -> tuple[float, float] | None:
        return self.history[-1][1:] if self.history else None

    def _cursor_step(self, now, gx, gy, event, closing, paused):
        c = self.cfg.cursor
        if closing:
            if self.freeze_pos is None:
                self.freeze_pos = self._gaze_before(now - c.menu_lookback_s)
            self.hold_until = max(self.hold_until, now + c.reopen_hold_s)
        if event == "long" and not paused and self.freeze_pos is not None:
            self.open_menu(self.freeze_pos, now)
            self.freeze_pos = None
        elif not closing and now >= self.hold_until:
            self.freeze_pos = None
            x, y = self.cursor(gx, gy, now)
            # The menu opens at the gaze anchor, not at the (gliding, delayed) cursor
            self.history.append((now, *self.cursor.anchor))
            if not paused:
                self.desktop.move(x, y)

    def _gaze_before(self, t: float) -> tuple[float, float] | None:
        past = [p for p in self.history if p[0] <= t]
        if past:
            return past[-1][1:]
        return self.history[0][1:] if self.history else None

    # ------------------------------------------------------------ menu
    def open_menu(self, pos: tuple[float, float], now: float) -> None:
        x, y = pos
        t0 = time.perf_counter()
        taskbar = layout.on_taskbar(self.screen, y, self.cfg.menu)
        self.menu_on_taskbar = taskbar
        self.display.hide_status()
        cap = self.desktop.capture(x, y, taskbar)
        self.focus_window = cap.focus_window
        aspect = view_aspect(self.screen.width, self.screen.height)
        if taskbar:
            plan = layout.plan_taskbar(cap.targets, x, y, self.screen, aspect, self.cfg.menu)
        else:
            cards, rest = vision.build_units(cap.targets, cap.screenshot, max_y=self.screen.work_bottom)
            plan = layout.plan_page(cards, rest, x, y, self.screen, aspect, self.cfg.menu)
        menu = BlockMenu(
            self.screen.width,
            self.screen.height,
            (x, y),
            plan.blocks,
            cap.screenshot,
            zoom_region=plan.zoom,
            lang=self.cfg.language,
            hit_tolerance=self.cfg.menu.hit_tolerance_px,
            offer_recalibration=self.offer_recalibration,
            tiles=plan.taskbar,
        )
        self._show(menu, now, self.cfg.dwell.menu_grace_s)
        ms = (time.perf_counter() - t0) * 1000
        self._log(
            now,
            "menu_open",
            x=int(x),
            y=int(y),
            targets=len(cap.targets),
            cards=plan.cards,
            candidates=len(plan.blocks),
            candidate_cards=sum(b.kind == "card" for b in plan.blocks),
            zoom=plan.zoom is not None,
            taskbar=plan.taskbar,
            recalibration_offered=self.offer_recalibration,
            visible=plan.visible,
            ms=round(ms),
        )
        print(
            f"menu opened ({len(plan.blocks)} blocks / {len(cap.targets)} elements, {ms:.0f} ms)", flush=True
        )

    def open_keyboard(self, now: float, speak: bool = False) -> None:
        """``speak``: the text is said out loud with the Enter key ("Speak") instead of being
        typed into the page."""
        self.typed = ""
        self.last_key_step = None
        self.menu_on_taskbar = False
        self.speak_mode = speak
        lang = self.cfg.language
        enter = i18n.text("say", lang) if speak else None
        kb = GazeKeyboard(self.screen.width, self.screen.height, lang=lang, enter_label=enter)
        # The eyes are still where the text field was in the menu: block the key there
        blocked = kb.hit(*self.last_select_xy) if self.last_select_xy else None
        self._show(kb, now, self.cfg.dwell.keyboard_grace_s, blocked)
        self._log(now, "keyboard_open", speak=speak)
        print("keyboard opened", flush=True)

    def open_talk(self, now: float, blocked: int | None = None) -> None:
        self.menu_on_taskbar = False
        self.speak_mode = False
        if not self.talk_quiet:  # background media paused and muted until the board is left
            self.desktop.quiet(True)
            self.talk_quiet = True
        board = TalkBoard(
            self.screen.width,
            self.screen.height,
            self.phrases,
            lang=self.cfg.language,
            hit_tolerance=self.cfg.menu.hit_tolerance_px,
        )
        if blocked is None and self.last_select_xy:  # the eyes are still on the button pressed
            blocked = board.hit(*self.last_select_xy)
        self._show(board, now, self.cfg.dwell.menu_grace_s, blocked)
        self._log(now, "talk_open")
        print("talk board opened", flush=True)

    def _show(self, menu, now, grace, blocked=None):
        d = self.cfg.dwell
        self.menu, self.mode = menu, "menu"
        self.menu_opened = self.last_frame = now
        self.highlight = None
        self.selector.reset(now, grace, blocked)
        self.menu_cursor = FixationStabilizer(
            d.menu_radius_px, d.menu_window, d.menu_break_frames, time_based=False
        )
        self.display.show_menu(menu.render())

    def _sticky_hit(self, x: float, y: float) -> int | None:
        """The item being dwelt on keeps the gaze until it is clearly elsewhere.

        Live test 25: "typing is hard, it keeps sliding until it stops on the letter I want".
        Keys are ~2.5 cm and the gaze wanders ~1 cm, so it crossed into the neighbouring key
        and restarted the ring. Now the current item extends by half its size (at most
        ``sticky_max_px``) for as long as it is being dwelt on."""
        hit = self.menu.hit(x, y)
        cur = self.selector.idx
        if cur is None or hit == cur or cur >= len(self.menu.items):
            return hit
        x0, y0, x1, y1 = self.menu.items[cur].rect
        d = self.cfg.dwell
        pad = min(d.sticky_frac * min(x1 - x0, y1 - y0), d.sticky_max_px)
        if x0 - pad <= x <= x1 + pad and y0 - pad <= y <= y1 + pad:
            return cur
        return hit

    def _dwell_time(self, idx: int) -> float:
        d = self.cfg.dwell
        kind = self.menu.items[idx].kind
        if isinstance(self.menu, GazeKeyboard) and kind in TYPING_KINDS:
            return d.key_s
        return d.scroll_s if kind in SCROLL_KINDS else d.select_s

    def _menu_step(self, now, gaze, gx, gy, event, closing):
        dt, self.last_frame = now - self.last_frame, now
        # A long eye closure still selects the highlighted item (alternative to waiting)
        if event == "long" and now > self.selector.ready and self.highlight is not None:
            self._execute(self.highlight, now, how="blink")
            return
        if closing:  # timers stop during a blink
            self.selector.pause(dt, now)
            self.display.update_menu(self.menu.render(self.highlight))
            return
        alarm_on = isinstance(self.menu, TalkBoard) and self.menu.alarm
        if now - self.menu_opened > self.cfg.dwell.timeout_s and not alarm_on:
            self._log(now, "select", kind="close", how="timeout", wait_s=round(now - self.menu_opened, 2))
            self._close(now)
            print("menu closed (timeout)", flush=True)
            return
        mx, my = self.menu_cursor(gx, gy, now)
        state = self.selector.update(self._sticky_hit(mx, my), now, gaze, self._dwell_time)
        self.highlight = state.highlight
        if state.selected is not None:
            self._execute(state.selected, now, how="dwell")
            return
        self.display.update_menu(self.menu.render(self.highlight, state.progress))

    def _close(self, now: float) -> None:
        if self.talk_quiet:  # back to the page: its sound comes back (live test 30)
            self.desktop.quiet(False)
            self.talk_quiet = False
        self.display.close_menu()
        self.mode, self.menu = "cursor", None
        self.selector.blocked = None
        self.hold_until = now + self.cfg.cursor.action_hold_s
        self.cursor.reset()

    # ------------------------------------------------------------ actions
    def _learn_offset(self, item: MenuItem) -> list[float] | None:
        """Self-correcting calibration.

        After a dwell selection, the centre of the chosen block and the median gaze measured
        while dwelling differ by the remaining calibration error plus where exactly the user
        looked inside the block. A small, capped fraction of that difference is added to the
        session correction, so a systematic offset shrinks over a few selections.
        """
        lc, s = self.cfg.learning, self.screen
        if len(self.selector.samples) < lc.min_samples or self.menu_on_taskbar:
            return None  # taskbar: the eyes are at the screen edge, where the gaze is least reliable
        x0, y0, x1, y1 = item.rect
        # On a big block (video card) the eye looks at the picture, not the centre. A letter key
        # (3.1 cm tall) is looked at in the middle, where the letter is; keys were never learned
        # from before live test 34 only because they were 1 mm over the limit.
        is_letter = isinstance(self.menu, GazeKeyboard) and item.kind == "char"
        if max(x1 - x0, y1 - y0) > lc.max_block_cm * s.px_per_cm and not is_letter:
            return None
        size = np.array([s.width, s.height])
        center = np.array(item.center) / size
        err = center - np.median(np.array(self.selector.samples), axis=0)
        limit = lc.max_step_cm * s.px_per_cm / size
        total = lc.max_total_cm * s.px_per_cm / size
        step = np.clip(lc.gain * err, -limit, limit)
        step = np.clip(self.learned + step, -total, total) - self.learned
        self.learned = self.learned + step
        self.corr.nudge(step)
        return (step * size / s.px_per_cm).round(2).tolist()

    def _execute(self, idx: int, now: float, how: str) -> None:
        if isinstance(self.menu, GazeKeyboard):
            self._press_key(idx, now, how)
            return
        if isinstance(self.menu, TalkBoard):
            self._talk(idx, now, how)
            return
        item = self.menu.items[idx]
        self.last_select_xy = item.center
        if item.kind == "talk":
            self._log(now, "select", kind="talk", how=how, wait_s=round(now - self.menu_opened, 2))
            self.open_talk(now)
            return
        if item.kind in VOLUME_KINDS:
            # The menu stays open: keep looking at "Volume +" to turn it up step by step
            self.desktop.volume(item.kind, self.cfg.menu.volume_steps)
            self._log(now, "select", kind=item.kind, how=how, wait_s=round(now - self.menu_opened, 2))
            print(item.kind.replace("_", " "), flush=True)
            self._show(self.menu, now, self.cfg.dwell.menu_grace_s)
            return
        learned = self._learn_offset(item) if how == "dwell" and item.kind != RECALIBRATE else None
        gx, gy = self.menu.gaze_xy
        self._close(now)
        ev = {
            "kind": item.kind,
            "how": how,
            "wait_s": round(now - self.menu_opened, 2),
            "offset_step_cm": learned,
        }
        open_keyboard = False
        mc = self.cfg.menu
        if item.kind in SCROLL_KINDS:
            # One scroll per selection; the menu closes so the page can be read
            self.desktop.scroll(gx, gy, item.kind == "scroll_up", mc.scroll_steps, mc.scroll_step_pause_s)
            msg = "scroll up" if item.kind == "scroll_up" else "scroll down"
        elif item.kind == "target":
            t = item.target
            ev["target_kind"] = t.kind
            # Elements from the accessibility tree are checked again: one that vanished while the
            # menu was open (an ad's Skip button) would turn the click into a click on the video.
            found: Target | None = t
            if t.kind != CARD and self.cfg.menu.recheck_before_click:
                found = self.desktop.find_again(t)
                if found is not None and found.click_point != t.click_point:
                    ev["moved"] = True
                t = found if found is not None else t
            if found is None:
                ev["gone"] = True
                msg = i18n.text("target_gone", self.cfg.language)
            else:
                # Live test 28: "the CV did not open" - File Explorer selects a file on a click
                double = (
                    t.kind == "list_item"
                    and mc.double_click_explorer
                    and self.desktop.opens_on_double_click(self.focus_window)
                )
                self.desktop.click(*t.click_point, double=double)
                ev["double"] = double
                msg = ("double click: " if double else "click: ") + t.kind
                open_keyboard = t.kind in TEXT_INPUT_KINDS
        elif item.kind == "back":
            # Keyboard focus must go back to the page, not to our own window
            self.desktop.focus(self.focus_window)
            self.desktop.go_back()
            msg = "back"
        elif item.kind == RECALIBRATE:
            self.recalibration_requested = True  # the app runs the 9 dots (it owns the camera)
            msg = "recalibrate"
        else:
            msg = "menu closed"
        self._log(now, "select", **ev)
        self.flash, self.flash_until = msg, now + 1.2
        print(msg, flush=True)
        if open_keyboard:
            self.desktop.sleep(0.2)  # let the click focus the text field
            self.open_keyboard(now)

    def _talk(self, idx: int, now: float, how: str) -> None:
        """Talk board. Spoken phrases are not logged, only that something was said."""
        board: TalkBoard = self.menu
        item = board.items[idx]
        self.last_select_xy = item.center
        self._log(now, "talk", kind=item.kind, how=how, wait_s=round(now - self.menu_opened, 2))
        lang = self.cfg.language
        if item.kind == "close":
            self._close(now)
            print("talk board closed", flush=True)
            return
        if item.kind == "write":
            self.open_keyboard(now, speak=True)
            return
        if item.kind == "say":
            self.desktop.speak(item.label)
            print("spoken", flush=True)
        elif item.kind == "help":
            self.desktop.alarm(True, i18n.text("alarm_title", lang))
            board.set_alarm(True)
            print("HELP alarm on", flush=True)
        elif item.kind == "stop":
            self.desktop.alarm(False)
            board.set_alarm(False)
            print("alarm stopped", flush=True)
        # The board stays open; the same phrase is only said again after looking away
        self._show(board, now, self.cfg.dwell.key_pause_s, idx if item.kind == "say" else None)

    def _press_key(self, idx: int, now: float, how: str) -> None:
        if self.speak_mode:
            self._speak_key(idx, now, how)
            return
        item = self.menu.items[idx]
        if item.kind == "backspace" and self.last_key_step is not None:
            # The letter just typed was the wrong one: what was learned from it pointed the
            # wrong way, so it is taken back (live test 34)
            self.learned = self.learned - self.last_key_step
            self.corr.nudge(-self.last_key_step)
        before = self.learned
        learned = self._learn_offset(item) if how == "dwell" else None
        self.last_key_step = (self.learned - before) if learned is not None and item.kind == "char" else None
        self._log(
            now,
            "key",
            kind=item.kind,
            how=how,
            wait_s=round(now - self.menu_opened, 2),
            offset_step_cm=learned,
        )
        if item.kind == "close":
            self._close(now)
            print("keyboard closed", flush=True)
            return
        self.desktop.focus(self.focus_window)  # keys must reach the browser, not our window
        if item.kind == "char":
            self.desktop.type_text(item.label)
            self.typed += item.label
        elif item.kind == "space":
            self.desktop.type_text(" ")
            self.typed += " "
        elif item.kind == "word":
            rest = self.menu.completion(idx)
            self.desktop.type_text(rest)
            self.typed += rest
        elif item.kind == "backspace":
            self.desktop.press("backspace")
            self.typed = self.typed[:-1]
        elif item.kind == "enter":
            self.desktop.press("enter")
            self._close(now)
            print("search (enter)", flush=True)
            return
        # The keyboard stays open. The same key is only typed again after looking elsewhere.
        self.menu.set_text(self.typed)
        self.menu_opened = now  # the timeout restarts with every key
        self.selector.reset(now, self.cfg.dwell.key_pause_s, blocked=idx)
        self.highlight = None
        self.display.show_menu(self.menu.render())  # also puts the keyboard back on top

    def _speak_key(self, idx: int, now: float, how: str) -> None:
        """The keyboard of the talk board: keys build a sentence on screen; "Speak" says it and
        goes back to the board. Nothing is sent to the page underneath."""
        item = self.menu.items[idx]
        self._log(now, "key", kind=item.kind, how=how, wait_s=round(now - self.menu_opened, 2), speak=True)
        if item.kind in ("close", "enter"):
            if item.kind == "enter" and self.typed.strip():
                self.desktop.speak(self.typed)
                print("spoken", flush=True)
            self.typed = ""
            self.last_select_xy = item.center
            self.open_talk(now)
            return
        if item.kind == "char":
            self.typed += item.label
        elif item.kind == "space":
            self.typed += " "
        elif item.kind == "word":
            self.typed += self.menu.completion(idx)
        elif item.kind == "backspace":
            self.typed = self.typed[:-1]
        self.menu.set_text(self.typed)
        self.menu_opened = now
        self.selector.reset(now, self.cfg.dwell.key_pause_s, blocked=idx)
        self.highlight = None
        self.display.show_menu(self.menu.render())

    def _log(self, now: float, event_type: str, **fields) -> None:
        self.events.append({"t": now, "type": event_type, **fields})
