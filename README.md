# Gaze Mouse

[![CI](https://github.com/NidanurSigirta/gaze-mouse/actions/workflows/ci.yml/badge.svg)](https://github.com/NidanurSigirta/gaze-mouse/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.10%20%7C%203.11%20%7C%203.12-blue)
![Platform](https://img.shields.io/badge/platform-Windows-lightgrey)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

**Hands-free computer control with an ordinary webcam.**
A free, open-source accessibility tool for people who cannot use their hands
(paralysis, ALS, spinal cord injury): move the cursor with your eyes, select by looking,
type with an eye keyboard, and **speak out loud or call for help** with a talk board.
No extra hardware.

🇹🇷 [Türkçe README](README.tr.md)

> **Status:** working prototype, used for **2.5 hours over 26 live sessions** by its first user:
> browsing YouTube and a shop, switching apps, searching Google and YouTube by typing with the
> eyes - **with the eyes only**. A multi-user study is in progress ([protocol](docs/USER_STUDY.md)).

<!-- Demo: docs/demo.gif (recorded without the camera image, see docs/DEMO.md) -->

| Block menu: the page itself, every clickable thing framed | Eye keyboard |
|---|---|
| ![Block menu on a video page](docs/images/menu_cards.png) | ![Eye keyboard](docs/images/eye_keyboard.png) |
| **Taskbar: apps as big tiles, plus volume** | |
| ![Taskbar tiles](docs/images/menu_taskbar.png) | *Pictures drawn from synthetic pages ([experiment 08](experiments/08_readme_figures.py)). The ring in the corner fills while you look.* |

## Why?

Commercial eye trackers that let people use a computer with their eyes are expensive and not
available everywhere. Almost every laptop has a webcam. This project tries to meet the same
need **without extra hardware and at no cost**, and measures honestly how far that gets.

## What it does

| | |
|---|---|
| **Cursor** | follows your gaze; a fixation lock keeps it still while you read |
| **Menu** | close your eyes for ~0.6 s: the screen itself is shown with every clickable thing as a framed block |
| **Select** | look at a block and wait 2 s (a ring fills). No blinking needed |
| **Zoom by size** | on pages of cards (videos, shop products) nothing is magnified; around small things (buttons, links, player controls) the screen is magnified 1.6x |
| **Taskbar** | look at the taskbar: apps become big tiles, with Volume +/- and Mute; the system tray is never offered |
| **Eye keyboard** | opens when a search box is selected; large Turkish / English keys, 1.3 s per key; the key you are looking at is "sticky", so small gaze drift does not change it; **word suggestions** complete a word after its first letters |
| **Talk board** | *Talk* in the menu: big phrase tiles ("I'm thirsty", "I'm in pain", ...) spoken out loud with the Windows voice, at full volume whatever the volume setting, with videos and music paused while the board is open; *Type, speak* says a typed sentence; a family can put the person's own phrases in `phrases.txt` in the profile folder |
| **Help alarm** | the two-tone ambulance call and "I need help" spoken, on a red screen that never closes by itself; a playing video or song is paused, other programs are muted and the volume goes to 100 % until *Stop*, then everything is put back |
| **Safe clicks** | a button that disappeared while the menu was open (an ad's *Skip*) is not clicked |
| **Self-correcting** | every selection nudges the calibration towards where you really look |
| **Follows your posture** | calibration teaches the model head movement; if you sit differently, the menu offers a 15 s recalibration |

## Results

All numbers come from the experiments in [`experiments/`](experiments) and from logged live
sessions (gaze numbers and event timings only).

**Gaze accuracy** - ordinary laptop webcam (720p, 30 fps), 15.6" screen, on 12 test dots the model
never trained on:

| Measure | Result |
|---|---|
| Median gaze error | **1.47 cm** (~4 % of the screen width) |
| 90 % of errors below | 2.09 cm |
| Horizontal / vertical median error | 0.83 cm / 1.09 cm |
| Double-blink detection | 3/3 caught, 0 false alarms |

![Predictions on unseen test dots](docs/images/exp03_test_predictions.png)

*Green: the dot looked at; blue: model predictions (mean of the last 10 frames).*

Models compared (median error, cm). With little data, complex models overfit:

| Training data | Linear ridge | Polynomial ridge (2nd degree) | Kernel ridge (RBF) |
|---|---|---|---|
| 20-dot grid only | 1.89 | 4.23 | 4.14 |
| Grid + following a moving dot | **1.47** | 1.96 | 1.50 |

**A new day, a new sitting position** - leave-one-session-out over 4 recordings
([experiment 07](experiments/07_train_multi_session.py)):

| | Median error (mean of 4 sessions) |
|---|---|
| Model trained on the same session (upper bound) | 1.58 cm |
| Model from other sessions, no correction | 7.64 cm |
| **+ 9-dot calibration at session start (15 s)** | **2.23 cm** |

This is why every session starts with 9 dots: head position shifts *and* scales the predictions,
and a regularised affine correction fixes both.

**Live use** - all 26 sessions, 154 minutes (`gaze-mouse report`):

| Calibration error | Selections | Time per selection | Menus closed by timeout | Time per letter | Deletes per letter |
|---|---|---|---|---|---|
| 2.18 cm | 527 | 5.4 s | 2 % | 3.4 s | 0.31 |

The interface kept improving with each test. The longest session (17.8 min) made 75 menu
selections at 4.6 s each; after the keyboard keys became sticky, the last session typed two
searches at **2.3 s per letter with no deletions** (before: 3.7 s, 0.43 deletes per letter).

Why so much effort on the interface? [Experiment 06](experiments/06_snap_simulation.py) simulated
clicking real page targets with the measured gaze error: **direct clicking hits the right target
only 8 % of the time**, snapping to the nearest target 23 %, zooming 54 %. Hence the block menu.

## How it works

```mermaid
flowchart LR
    A[Webcam] --> B[MediaPipe Face Mesh<br/>478 landmarks]
    B --> C[16 eye + head features]
    C --> D[Personal ridge model]
    D --> E[9-dot session correction]
    E --> F[Fixation stabiliser]
    F --> G((Cursor))
    B --> H[Blink detector] -->|long closure| I[Block menu]
    S[Screenshot] --> J[Video cards<br/>OpenCV]
    U[Windows UI Automation] --> K[Clickable elements]
    J --> I
    K --> I
    I -->|dwell| L[Click / scroll / back / eye keyboard]
```

1. **MediaPipe Face Mesh** finds 478 face points per frame, irises included.
2. [`tracking/features.py`](src/gaze_mouse/tracking/features.py) turns them into 16 features: iris position
   relative to the eye corners and lids, eye openness, head position and rotation.
3. A personal **ridge regression** maps the features to a screen point; a 9-dot affine
   correction adapts it to the day's sitting position.
4. When the menu opens, clickable elements come from **Windows UI Automation**
   ([`targets/uia.py`](src/gaze_mouse/targets/uia.py)); YouTube thumbnails are not in that tree,
   so video cards are found **in the screenshot** with OpenCV
   ([`targets/vision.py`](src/gaze_mouse/targets/vision.py)).
5. [`targets/layout.py`](src/gaze_mouse/targets/layout.py) decides what the menu shows and whether
   to magnify; [`interaction/dwell.py`](src/gaze_mouse/interaction/dwell.py) implements dwell selection.

**Designed with its user.** Every interaction rule came out of a live test and the user's feedback -
for example "constantly closing my eyes is exhausting" led to dwell selection, and
"I select the search box but can't type" led to the eye keyboard. The full history is in
[docs/DESIGN.md](docs/DESIGN.md).

## Quick start

**Easiest - no Python needed:** download `GazeMouse-<version>-windows.zip` from the
[latest release](https://github.com/NidanurSigirta/gaze-mouse/releases/latest), unzip it and
double-click **`GazeMouse.exe`**. The first time it asks you to look at dots twice (~2 min each);
after that it starts directly. `OKU-BENI.txt` inside explains everything in Turkish. Windows may
warn that the program is not signed: *More info* → *Run anyway*.

**From source** (Windows 10/11, [Python 3.10-3.12](https://www.python.org/downloads/), a webcam):
download the project ([ZIP](https://github.com/NidanurSigirta/gaze-mouse/archive/refs/heads/master.zip)
or `git clone`), then double-click

1. **`install.bat`** - once; installs everything into a private `.venv` and offers a desktop shortcut.
2. **`start.bat`** - every time: the same as `GazeMouse.exe`. F8 pause, F9 quit.

**From the command line:**

```bash
git clone https://github.com/NidanurSigirta/gaze-mouse.git
cd gaze-mouse
python -m venv .venv && .venv\Scripts\activate
pip install -e .

gaze-mouse setup            # first use: 2 calibrations (~2 min each) + training
gaze-mouse run              # 15 s of dots, then use it. F8 pause, F9 quit
```

`gaze-mouse calibrate` adds one more recording and `gaze-mouse train` retrains - more recordings
on different sittings make the model more robust.

Several people on one computer: add `--profile NAME` to each command (or `start.bat NAME`) -
everyone gets their own model. `--lang en` switches the on-screen text to English. `gaze-mouse report` prints an
anonymous summary of all sessions.

## Development

```bash
pip install -e ".[dev]"
pre-commit install          # ruff lint + format before every commit
pytest --cov                # 177 tests, ~70 s, no camera or screen needed
```

The tests run on synthetic data: pages drawn like YouTube (grids, Shorts, a watch-page sidebar,
rows cut off by the taskbar) and synthetic face landmarks. A simulated user with realistic gaze
noise drives the whole interaction - open the menu, select the search box, type, search - through
fake desktop and display objects. CI runs lint and the tests on Python 3.10-3.12 for every push.

**Releases are automatic:** pushing a version tag (`git tag v1.0.0 && git push origin v1.0.0`)
runs the tests, builds `GazeMouse.exe` with PyInstaller
([recipe](packaging/GazeMouse.spec)), runs `GazeMouse.exe selftest` - which loads MediaPipe,
the model, the menus, UI Automation and the voice without a camera - and publishes the zip on
the Releases page ([workflow](.github/workflows/release.yml)). The self-test exists because the
first build crashed on a module MediaPipe loads only when the camera starts.

```
src/gaze_mouse/
  tracking/      camera, features, blink detection, filters, session correction, model
  targets/       UI Automation, card detection in screenshots, menu layout decisions
  ui/            block menu, eye keyboard, word suggestions, talk board, calibration screens
  interaction/   dwell selection, controller (pure logic), desktop adapters, speech, live app
  cli.py         gaze-mouse start | setup | calibrate | train | run | export | import | report | selftest
packaging/       PyInstaller recipe for GazeMouse.exe
experiments/     numbered experiments behind every number above
tests/           unit and end-to-end tests with synthetic data
docs/            design history, user-study protocol, demo guide, figures
```

## Privacy

- **Camera images are never saved or shown.** Only face landmark coordinates are kept.
- Screenshots taken for the menu stay **in memory only**.
- **Typed text and the names of on-screen elements are never logged**; session logs contain gaze
  numbers, event kinds and timings. A test checks this.
- Nothing is sent over the network.

## Limitations

- Tested with one user so far; accuracy varies with lighting, glasses and sitting position
  (session calibration 1.1-2.9 cm across days).
- Windows only (UI Automation, Win32).
- Typing is slow (2-3.5 s per letter). Word suggestions come from a small built-in list (no
  learning from what you type, by design); they have not been measured in a live session yet.
- Elements a website does not expose to accessibility (some pop-up close buttons) cannot be
  offered; video cards are found in the screenshot instead.
- The help alarm only sounds in the room: it does not call or message anyone, and it needs the
  program to be running. Do not rely on it as the only way to call for help.
- This is a research prototype, **not a medical device**.

## Roadmap

- [x] Face and iris tracking, personal calibration, accuracy measured in cm
- [x] Multi-session model + 9-dot session correction
- [x] Dwell selection, block menu, card detection, zoom by target size, taskbar
- [x] Eye keyboard with sticky keys
- [x] Taskbar tiles with volume control; safe clicks; recalibration when the posture changes
- [x] Tests, CI, profiles for several users, anonymous reports
- [ ] User study with several participants
- [x] Word suggestions on the eye keyboard
- [x] Talk board (spoken phrases, type and speak) and a help alarm
- [ ] Measure typing speed with suggestions; frequent letters in the centre
- [x] Double-click install and start (`install.bat`, `start.bat`)
- [x] `GazeMouse.exe` without Python, released automatically from a version tag

## License

[MIT](LICENSE)
