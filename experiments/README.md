# Experiments

Each script answers one question that shaped the program. They run on recordings made with
`gaze-mouse calibrate` (face landmark coordinates only, never camera images); recordings stay in
`data/` on the machine that made them and are not part of the repository.

| # | Question | Answer | Became |
|---|---|---|---|
| [01](01_face_iris_test.py) | Does the iris move enough on an ordinary webcam to tell where on the screen the user looks? | Yes: face and iris found in 917 of 917 frames at 30 fps, and the eye features follow a 3 × 3 grid of dots | MediaPipe Face Mesh with iris landmarks |
| [02](02_collect_calibration.py) | What should a calibration recording contain? | A grid, a moving dot to follow, 12 unseen test dots and blink cues | `gaze-mouse calibrate` |
| [03](03_train_evaluate.py) | Which model maps eye features to the screen best? | Linear ridge on grid + pursuit data: **1.47 cm** median error on unseen dots; polynomial and kernel models overfit | `tracking/model.py` |
| [04](04_cursor_stability.py) | How can the cursor stop shaking without becoming slow? | A fixation lock keeps the cursor still in 89 % of frames (raw: 6 %) at the same accuracy | `tracking/filters.py` |
| [05](05_ui_targets.py) | Can the clickable elements of a page be found fast enough? | One bulk UI Automation query: ~40 ms instead of seconds; most targets are smaller than the gaze error | `targets/uia.py` |
| [06](06_snap_simulation.py) | With that gaze error, how often would a click hit the intended target? | Direct click 8 %, snap to nearest 23 %, zoom 54 % | The block menu |
| [07](07_train_multi_session.py) | Does a model still work on another day, in another sitting position? | No (7.64 cm), but a 15-second 9-dot correction brings it to **2.23 cm** | `tracking/correction.py` |
| [08](08_readme_figures.py) | - | Draws the README pictures of the menu, the taskbar tiles and the keyboard from synthetic pages | `docs/images/` |

## Running

```powershell
pip install -e .[dev]
python experiments/03_train_evaluate.py data/calib_<time>.npz
```

Figures are written to [`docs/images/`](../docs/images).
