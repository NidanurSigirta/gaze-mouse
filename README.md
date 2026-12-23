# Gaze Mouse

[![CI](https://github.com/NidanurSigirta/gaze-mouse/actions/workflows/ci.yml/badge.svg)](https://github.com/NidanurSigirta/gaze-mouse/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.10%20%7C%203.11%20%7C%203.12-blue)
![Platform](https://img.shields.io/badge/platform-Windows%2010%20%7C%2011-lightgrey)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

**Hands-free computer control with an ordinary webcam.**

A free, open-source accessibility tool for people who cannot use their hands (paralysis, ALS,
spinal cord injury). Move the cursor with your eyes, select by looking, type with an eye
keyboard, and **say everyday needs out loud or call for help** with a talk board. No extra
hardware, no internet connection, no camera images stored.

🇹🇷 [Türkçe README](README.tr.md)

**Demo (3:42):** eye-gaze browsing, YouTube, the eye keyboard and the talk board, used by the author.

https://github.com/user-attachments/assets/6e534b5c-4075-4b24-a665-92f69eadba36

| Block menu: the page itself, every clickable thing framed | Eye keyboard with word suggestions |
|---|---|
| ![Block menu on a video page](docs/images/menu_cards.png) | ![Eye keyboard](docs/images/eye_keyboard.png) |
| **Taskbar: apps as big tiles, plus volume** | |
| ![Taskbar tiles](docs/images/menu_taskbar.png) | *Drawn from synthetic pages ([experiment 08](experiments/08_readme_figures.py)). The ring in the corner fills while you look; when it is full, the block is selected.* |

## Highlights

- **1.47 cm** median gaze error with a laptop webcam, on dots the model never saw.
- **4 hours of real use in 52 sessions**: browsing YouTube, shops and WhatsApp, switching apps,
  searching Google by typing with the eyes - with the eyes only.
- **A second person**, who had never seen the program, set it up and used it in their first
  6 minutes at the same speed as the first user's average.
- **212 tests** that drive the whole interaction with a simulated user, CI on Python 3.10-3.12.
- **Designed with its user**: more than 40 live tests, each logged and followed by feedback;
  every rule is explained in [docs/DESIGN.md](docs/DESIGN.md).

## Why?

Commercial eye trackers that let people use a computer with their eyes are expensive and not
available everywhere. Almost every laptop has a webcam. This project tries to meet the same need
**without extra hardware and at no cost**, and measures honestly how far that gets.

## What it does

| | |
|---|---|
| **Cursor** | follows your gaze; a fixation lock keeps it still while you read |
| **Menu** | close your eyes for ~0.6 s: the screen itself is shown, every clickable thing framed as a block |
| **Select** | look at a block and wait (a ring fills). No blinking needed |
| **Zoom by size** | pages of cards (videos, products) are shown as they are; around small things (buttons, links, player controls) the screen is magnified 1.6× |
| **Taskbar** | look at the taskbar: apps become big tiles, with Volume +/- and Mute; the system tray is never offered |
| **Eye keyboard** | opens when a text field is selected; large Turkish / English keys; the key you look at is "sticky", so small gaze drift does not change it; **word suggestions** complete a word after its first letters |
| **Talk board** | big phrase tiles ("I'm thirsty", "I'm in pain", ...) spoken out loud with the Windows voice at full volume, background media paused; *Type, speak* says a typed sentence; a family can add the person's own phrases in `phrases.txt` |
| **Help alarm** | a red screen, the two-tone ambulance call and "I need help" spoken; music is paused and other programs muted until *Stop* is selected, then everything is put back |
| **Safe clicks** | just before clicking, the element is looked up again: a button that vanished (an ad's *Skip*) is never clicked, a link that moved is clicked where it is now |
| **Self-correcting** | every selection nudges the calibration towards where you really look |
| **Follows your posture** | if you sit differently, the menu offers a 15-second recalibration |

## How it works

```mermaid
flowchart TB
    subgraph tracking["tracking/ · where is the user looking?"]
        direction LR
        CAM[Webcam] --> FM[MediaPipe Face Mesh<br/>478 landmarks + irises]
        FM --> FE[16 eye and head features] --> RM[Personal ridge model]
        RM --> SC[9-dot session correction] --> FS[Fixation stabiliser]
        FM --> BL[Blink detector]
    end
    subgraph targets["targets/ · what can be clicked?"]
        direction LR
        UIA[Windows UI Automation] --> LY[Menu layout and zoom]
        VC[Video cards in the screenshot<br/>OpenCV] --> LY
    end
    subgraph interaction["interaction/ · what should happen?"]
        direction LR
        CT[Controller<br/>pure logic] <--> DW[Dwell selection]
    end
    subgraph ui["ui/ · what the user sees"]
        direction LR
        MN[Block menu] ~~~ KB[Eye keyboard] ~~~ TB[Talk board]
    end
    tracking -->|gaze point · eye closure| interaction
    targets -->|clickable blocks| interaction
    interaction <--> ui
    interaction -->|click · scroll · keys · speech| DK[Windows desktop]
```

1. **MediaPipe Face Mesh** finds 478 face points per frame, irises included.
2. [`tracking/features.py`](src/gaze_mouse/tracking/features.py) turns them into 16 features: iris
   position relative to the eye corners and lids, eye openness, head position and rotation.
3. A personal **ridge regression** maps the features to a screen point
   ([`tracking/model.py`](src/gaze_mouse/tracking/model.py)); a regularised 9-dot affine
   correction adapts it to the day's sitting position
   ([`tracking/correction.py`](src/gaze_mouse/tracking/correction.py)).
4. When the menu opens, clickable elements come from **Windows UI Automation**
   ([`targets/uia.py`](src/gaze_mouse/targets/uia.py)). Video thumbnails are often missing from
   that tree, so video cards are also found **in the screenshot** with OpenCV
   ([`targets/vision.py`](src/gaze_mouse/targets/vision.py)).
5. [`targets/layout.py`](src/gaze_mouse/targets/layout.py) decides what the menu shows and whether
   to magnify.
6. The [`Controller`](src/gaze_mouse/interaction/controller.py) holds the whole interaction as
   pure logic: it talks to the desktop and the display only through two small protocols
   ([`interaction/desktop.py`](src/gaze_mouse/interaction/desktop.py)), so the tests replace them
   with fakes and run without a camera or a screen.

## Results

All numbers come from the [experiments](experiments) and from logged live sessions (gaze
numbers and event timings only).

**Gaze accuracy** - laptop webcam (720p, 30 fps), 15.6" screen, 12 test dots the model never
trained on ([experiment 03](experiments/03_train_evaluate.py)):

| Measure | Result |
|---|---|
| Median gaze error | **1.47 cm** (~4 % of the screen width) |
| 90 % of errors below | 2.09 cm |
| Horizontal / vertical median error | 0.83 cm / 1.09 cm |

![Predictions on unseen test dots](docs/images/exp03_test_predictions.png)

*Green: the dot looked at; blue: model predictions; red: the error.*

With little data, complex models overfit (median error, cm):

| Training data | Linear ridge | Polynomial ridge (2nd degree) | Kernel ridge (RBF) |
|---|---|---|---|
| 20-dot grid only | 1.89 | 4.23 | 4.14 |
| Grid + following a moving dot | **1.47** | 1.96 | 1.50 |

**A new day, a new sitting position** - leave-one-session-out
([experiment 07](experiments/07_train_multi_session.py)):

| | Median error |
|---|---|
| Model trained on the same session (upper bound) | 1.58 cm |
| Model from other sessions, no correction | 7.64 cm |
| **+ 9-dot calibration at session start (15 s)** | **2.23 cm** |

Head position shifts *and* scales the predictions; a regularised affine correction fixes both.
That is why every session starts with 9 dots.

**Why a menu instead of clicking where you look?** With that error, clicking directly hits the
intended target **8 %** of the time on a real page, snapping to the nearest target 23 %,
zooming 54 % ([experiment 06](experiments/06_snap_simulation.py)). Hence the block menu.

**Live use** (`gaze-mouse report`, anonymous):

| Person | Sessions | Minutes | Session calibration | Selections | Time per selection | Time per letter | Deletes per letter |
|---|---|---|---|---|---|---|---|
| First user, all sessions | 52 | 245 | 2.04 cm | 932 | 4.7 s | 2.8 s | 0.29 |
| Second person, first session | 1 | 6 | 1.90 cm | 18 | 4.4 s | 3.1 s | 0.08 |

The second person's first session also found a bug the first user never hit: they looked at
video **thumbnails**, whose link only exists while YouTube's hover preview plays. It was measured
on the page and fixed the same day ([DESIGN.md](docs/DESIGN.md)).

## Quick start

Needs Windows 10/11, a webcam and [Python 3.10-3.12](https://www.python.org/downloads/) (tick
*Add python.exe to PATH* when installing).

1. Download the project ([ZIP](https://github.com/NidanurSigirta/gaze-mouse/archive/refs/heads/master.zip))
   and unzip it.
2. Double-click **`install.bat`** - once; it installs everything into a private `.venv` and
   offers a desktop shortcut.
3. Double-click **`start.bat`** - every time. The first time it asks you to look at dots twice
   (~2 minutes each); after that, 15 seconds of dots and you are in. **F8** pauses, **F9** quits.

Good light on your face matters more than anything else.

<details>
<summary>Command line</summary>

```bash
git clone https://github.com/NidanurSigirta/gaze-mouse.git
cd gaze-mouse
python -m venv .venv && .venv\Scripts\activate
pip install -e .

gaze-mouse setup            # first use: 2 calibrations (~2 min each) + training
gaze-mouse run              # 15 s of dots, then use it. F8 pause, F9 quit
gaze-mouse report           # anonymous summary of all sessions
```

- Several people on one computer: add `--profile NAME` to each command (or `start.bat NAME`).
- `--lang en` switches the on-screen text to English.
- `gaze-mouse calibrate` adds a recording and `gaze-mouse train` retrains; recordings made in
  different sitting positions make the model more robust.
- `gaze-mouse run --show-gaze` draws a small ring where you look, for demo recordings
  ([how to record without your face](docs/DEMO.md)).

</details>

## Project structure

```
src/gaze_mouse/
  tracking/      camera, features, model, session correction, filters, blinks, posture
  targets/       UI Automation, video cards in screenshots, menu layout and zoom
  interaction/   controller (pure logic), dwell selection, desktop adapter, speech, live app
  ui/            block menu, eye keyboard, word suggestions, talk board, calibration screens
  cli.py         gaze-mouse setup | run | calibrate | train | report | start | export | import | selftest
tests/           212 tests on synthetic pages and faces, with a simulated user
experiments/     the measurements behind the design, one question each (see its README)
docs/            design decisions, user-study protocol, demo guide, figures
packaging/       PyInstaller recipe for a portable GazeMouse.exe
```

## Development

```bash
pip install -e ".[dev]"
pre-commit install          # ruff lint + format before every commit
pytest                      # 212 tests, ~1 min, no camera or screen needed
```

The tests run on synthetic data: pages drawn like YouTube (grids, Shorts, a watch-page sidebar,
rows cut off by the taskbar) and synthetic face landmarks. A simulated user with realistic gaze
noise drives the whole interaction - open the menu, select the search box, type, search - through
fake desktop and display objects. CI runs lint and tests on Python 3.10, 3.11 and 3.12.

**Portable build:** pushing a version tag (`git tag v1.0.0 && git push origin v1.0.0`) makes the
[release workflow](.github/workflows/release.yml) run the tests, build `GazeMouse.exe` with
PyInstaller, run `GazeMouse.exe selftest` (it loads MediaPipe, the model, the menus, UI
Automation and the voice without a camera) and publish a zip that needs no Python.

## Privacy

- **Camera images are never saved or shown.** Only face landmark coordinates are kept.
- Screenshots taken for the menu stay **in memory only**.
- **Typed text and the names of on-screen elements are never logged**; session logs hold gaze
  numbers, event kinds and timings. A test checks this.
- Nothing is sent over the network.

## Limitations

- Tested by two people so far. Accuracy depends on light, glasses and sitting position: session
  calibration was 1.3-3.0 cm in 9 of 10 sessions, but up to 15 cm at night in poor light.
- Windows only (UI Automation, Win32).
- Typing is slow (~3 s per letter). Word suggestions come from a small built-in list, by design
  without learning from what you type.
- Elements a website does not expose to accessibility (some pop-up close buttons) cannot always
  be offered.
- The help alarm only sounds in the room: it does not call or message anyone, and it needs the
  program to be running. Do not rely on it as the only way to call for help.
- This is a research prototype, **not a medical device**.

## Roadmap

- [x] Face and iris tracking, personal calibration, accuracy measured in cm
- [x] Multi-session model and 9-dot session correction
- [x] Block menu, dwell selection, video-card detection, zoom by target size, taskbar tiles
- [x] Eye keyboard with sticky keys and word suggestions
- [x] Talk board and help alarm
- [x] Install and start with a double click; portable build from a version tag
- [ ] A user study with more participants ([protocol](docs/USER_STUDY.md))
- [ ] Choose between the session correction and none by their measured errors (it is slightly
      worse in ~10 % of sessions)
- [ ] Faster typing: measure the suggestions, frequent letters in the centre

## License

[MIT](LICENSE)
