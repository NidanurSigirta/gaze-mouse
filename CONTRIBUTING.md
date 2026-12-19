# Contributing

Thank you for helping! Gaze Mouse is an accessibility tool, so changes are judged by one question:
**does it make the computer easier to use for someone who can only use their eyes?**

## Setup

```bash
python -m venv .venv && .venv\Scripts\activate
pip install -e ".[dev]"
pre-commit install
pytest
```

## Ground rules

- **Privacy first.** Never save or display camera images. Never log typed text or the names of
  on-screen elements. Screenshots stay in memory.
- **Safety.** Nothing that can change system settings (system tray, window close buttons) may
  become a menu target.
- **Measure.** A change to the gaze pipeline or to a timing value should come with a number:
  an experiment, a test, or a live-session report (`gaze-mouse report`). Record the reasoning in
  [docs/DESIGN.md](docs/DESIGN.md).
- **Keep the logic testable.** Code that touches the camera, Windows or OpenCV windows lives behind
  the `Desktop` / `Display` protocols in `interaction/desktop.py`; everything else gets unit tests.
- Code, comments and commit messages in English; user-facing text goes through `i18n.py`.

## Pull requests

1. One topic per pull request, with a short description of the problem and how it was checked.
2. `ruff check .`, `ruff format --check .` and `pytest` must pass (CI runs them on Windows,
   Python 3.10-3.12).
3. New behaviour needs a test. Bug fixes need a test that failed before the fix.

## Reporting a problem

Open an issue with your Windows version, webcam, what you did, what you expected and what
happened. Please **do not attach session logs or screenshots** that might contain personal data.
