"""Where calibration data, models and session logs are stored.

Each person has a *profile*: their own calibration recordings, their own gaze model
and their own session logs. A gaze model trained on one person does not work for
another, so friends who try the program each get a profile.

Layout::

    data/                         (profile "default", kept for older recordings)
    data/profiles/<name>/         (any other profile)
        calib_*.npz               calibration recordings (face landmark numbers only)
        gaze_model.joblib         trained gaze model
        session_*.npz             live-session logs (gaze numbers and event counts)

The data folder is the ``data`` directory of the source checkout, the ``data`` folder next to
``GazeMouse.exe`` in the packaged program, or the folder in the ``GAZE_MOUSE_DATA``
environment variable.
"""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path

DEFAULT_PROFILE = "default"
_VALID = re.compile(r"^[A-Za-z0-9_-]{1,32}$")


def data_root() -> Path:
    env = os.environ.get("GAZE_MOUSE_DATA")
    if env:
        return Path(env)
    if getattr(sys, "frozen", False):  # GazeMouse.exe: a portable folder, data stays next to it
        return Path(sys.executable).resolve().parent / "data"
    # src/gaze_mouse/paths.py -> project root
    return Path(__file__).resolve().parents[2] / "data"


def profile_dir(profile: str = DEFAULT_PROFILE, create: bool = False) -> Path:
    if not _VALID.match(profile):
        raise ValueError("profile names may use letters, digits, '-' and '_' (at most 32)")
    root = data_root()
    path = root if profile == DEFAULT_PROFILE else root / "profiles" / profile
    if create:
        path.mkdir(parents=True, exist_ok=True)
    return path


def model_path(profile: str = DEFAULT_PROFILE) -> Path:
    return profile_dir(profile) / "gaze_model.joblib"


def calibration_files(profile: str = DEFAULT_PROFILE) -> list[Path]:
    return sorted(profile_dir(profile).glob("calib_*.npz"))


def session_files(profile: str = DEFAULT_PROFILE) -> list[Path]:
    return sorted(profile_dir(profile).glob("session_*.npz"))


def camera_file() -> Path:
    """The camera chosen on this computer (shared by all profiles)."""
    return data_root() / "camera.txt"


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def profiles() -> list[str]:
    root = data_root()
    names = [DEFAULT_PROFILE] if any(root.glob("calib_*.npz")) else []
    if (root / "profiles").is_dir():
        names += sorted(p.name for p in (root / "profiles").iterdir() if p.is_dir())
    return names
