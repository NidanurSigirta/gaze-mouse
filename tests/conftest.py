import numpy as np
import pytest

from gaze_mouse.targets.layout import Screen


@pytest.fixture
def rng():
    return np.random.default_rng(0)


@pytest.fixture
def screen():
    """1920 x 1080 on a 15.6" laptop: 55.8 px per cm, taskbar from y = 1020."""
    return Screen(1920, 1080, 55.8, 1020)


@pytest.fixture
def data_dir(tmp_path, monkeypatch):
    """A temporary data folder, so tests never touch real recordings."""
    monkeypatch.setenv("GAZE_MOUSE_DATA", str(tmp_path))
    return tmp_path
