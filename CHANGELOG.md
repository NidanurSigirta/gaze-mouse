# Changelog

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/); versions follow
[Semantic Versioning](https://semver.org/).

## [1.0.0] - 2026-12-19

First complete release: everything a person needs to use the computer, talk and call for help
with the eyes, installed with a double click.

### Added
- Talk board (*Talk* in the menu): phrase tiles spoken with the Windows voice of the menu
  language, *Type, speak* for a typed sentence, and the profile's own `phrases.txt`.
- Help alarm: a red screen, the two-tone ambulance call and the help phrase, with playing media
  paused, every other program muted and the volume at 100 % until *Stop* is selected (then all
  is put back); it never times out. While the talk board is open the background stays paused
  and muted too, and phrases are spoken at 100 %.
- Camera choice: the camera that gives a picture is found (all cameras, 1280x720 then
  640x480, both Windows camera interfaces), remembered, and can be switched with `C` on the
  calibration start screen (automatically after 4 s without a face).
- First-use setup shows "1/2", "2/2 (last round)"; cancelling the second round keeps the first.
- `GazeMouse.exe` writes its messages and any error to `gaze-mouse-log.txt` next to it.
- File Explorer: files and folders open with a double click; file name fields no longer open
  the keyboard; folders on the left are offered next to big "Recommended" file cards (gaze
  outside the cards' area magnifies instead).
- Screen recordings (OBS and others) keep the talk board's phrases and the help alarm.
- YouTube videos can be opened from their thumbnail again (the thumbnail's link only exists while its preview plays).
- Phrases on the talk board are spoken more slowly, so they are easy to understand.
- Chats in WhatsApp (and other list rows holding a small button) can be selected.
- A link that moved a little while the menu was open is clicked where it is now, instead of
  "that button is gone".
- Buttons on top of a card (a Short's like / comment / share, the X of Google's image viewer)
  can be selected when looked at.
- The cursor reacts equally fast with a slow camera (the filter counted frames; at 16 fps it took
  twice as long), and the 9-dot correction magnifies the gaze noise less.
- Word-aware keys: near the edge of a key, the neighbouring letter that continues a known word
  is typed (18 % of letters had been deleted right after typing). Letters now also feed the
  self-correcting calibration; a letter deleted at once takes back what it taught.
- Word suggestions on the eye keyboard: while a word is typed, the number row shows up to three
  completions from a built-in Turkish / English list.
- `gaze-mouse setup`: first use in one command (two calibrations, then training); `run` without a
  model points to it.
- `install.bat` and `start.bat`: install and start with a double click, optional desktop shortcut.
- README pictures of the menu, the taskbar tiles and the keyboard, drawn from synthetic pages
  (experiment 08).
- `GazeMouse.exe`: a portable program that needs no Python (PyInstaller); a double click runs
  the setup the first time, then live use, then writes the results zip.
- Release workflow: a version tag tests, builds the exe, runs `GazeMouse.exe selftest` and
  publishes the zip on GitHub Releases.
- `gaze-mouse start`, `export`, `import` and `selftest` commands; remote participants send their
  session logs as one zip, the study lead imports it under a participant code.
- `docs/KULLANIM.txt` (shipped as `OKU-BENI.txt`): Turkish guide for participants.
- The right menu column has five buttons (Talk added); they are 3.4 cm tall instead of 4 cm.

## [0.3.0] - 2026-12-17

### Added
- Head-movement phase in the calibration recording; `gaze-mouse train` reports the error with a
  still and with a moving head (live test 18: 2 cm of head movement moved the cursor 12 cm).
- Posture monitor: when the user sits differently than at the session calibration, the menu
  offers a Recalibrate button.
- `gaze-mouse` command: `calibrate`, `train`, `run`, `report`, `profiles`.
- Profiles: every person gets their own recordings and gaze model (`--profile NAME`).
- Anonymous session reports for user studies (`gaze-mouse report`), and a study protocol.
- English user interface (`--lang en`) next to Turkish.
- `--show-gaze`: a click-through ring that follows the gaze, for demo recordings.
- 152 tests (95 % coverage of the logic) on synthetic pages and faces; GitHub Actions CI on
  Windows with Python 3.10-3.12; ruff lint and format; pre-commit hooks.
- MIT license, English README, design history, contributing guide.

### Changed
- `src/` package layout with `pyproject.toml`; modules grouped into `tracking`, `targets`, `ui`
  and `interaction`.
- The controller no longer talks to the camera or Windows directly (`Desktop` / `Display`
  protocols), and dwell selection is its own class.
- All tunable values moved to `config.py`.
- Code, comments and messages in English.
- No zoom when a video card or other big target is within 3 cm of the gaze, or anywhere inside a
  grid of cards (live tests 19, 20). Text fields stay selectable without zoom.
- Taskbar menu: big tiles with the app's icon and name instead of a magnified strip, plus
  Volume +, Volume - and Mute tiles (the system tray itself stays out of the menu).
- Self-correcting calibration: only blocks up to 3 cm, never the taskbar, at most 2 cm in total
  (live test 20 drifted 6.4 cm).
- Back uses the browser's Back key instead of Alt+Left (the YouTube player swallowed it).

### Fixed
- A button that vanished while the menu was open (an ad's Skip) is no longer clicked; the click
  used to land on the video and pause it.
- Shorts a few pixels apart on the watch-page shelf are separate blocks.
- Typing: the Alt press that brings the browser to the front no longer moves Chrome's focus to
  its menu (Enter opened the menu instead of searching).
- A lone big card (a channel's featured video, the player) no longer hides the small controls
  around it: the menu zooms as usual.
- Eye keyboard: the key being dwelt on is sticky, so a small drift into the next key no longer
  restarts the ring.
- Shop pages: big product links count as cards, so the product grid is not magnified.
- Small elements (a pop-up's 12 px X) are offered as blocks.
- The bottom row of the eye keyboard ran 51 px off the right edge of the screen.
- Experiment 03 overwrote the multi-session gaze model with a single-session one.

### Removed
- Unused card grouping code based on the accessibility tree (replaced by screenshot detection).

## [0.2.0] - 2026-12-16

### Added
- Block menu, video card detection in screenshots, zoom by target size, taskbar app switching.
- Eye keyboard.
- Self-correcting calibration from dwell selections; calibration retry above 3 cm.

## [0.1.0] - 2026-12-13

### Added
- Webcam gaze estimation with personal calibration, measured accuracy in cm.
- Action menu opened by a long eye closure, multi-session model.
