"""Choosing the webcam: a friend's USB camera was not camera 0 (live test 33)."""

import numpy as np
import pytest

from gaze_mouse import paths
from gaze_mouse.tracking import camera


class FakeCapture:
    """Camera i: ``works[i]`` is the largest width that gives a picture (0: black frames,
    None: not plugged in)."""

    works: dict | None = None
    opened: list | None = None

    def __init__(self, index, backend):
        self.index, self.width = index, 0
        FakeCapture.opened.append(index)

    def isOpened(self):
        return self.works.get(self.index) is not None

    def set(self, prop, value):
        if prop == camera.cv2.CAP_PROP_FRAME_WIDTH:
            self.width = value

    def read(self):
        limit = self.works.get(self.index) or 0
        bright = 0 < self.width <= limit or (limit and self.width == 0)
        return True, np.full((4, 4, 3), 120 if bright else 0, np.uint8)

    def release(self):
        pass


@pytest.fixture
def cams(monkeypatch, data_dir):
    FakeCapture.opened, FakeCapture.works = [], {}
    monkeypatch.setattr(camera.cv2, "VideoCapture", FakeCapture)
    return FakeCapture


def test_first_camera_that_gives_a_picture(cams):
    cams.works = {0: 0, 1: 1280}  # camera 0 only sends black frames
    assert camera.Camera().index == 1


def test_old_camera_falls_back_to_640x480(cams):
    cams.works = {0: 640}
    assert camera.Camera().index == 0


def test_saved_camera_is_tried_first_and_switching_goes_round(cams):
    cams.works = {0: 1280, 2: 1280}
    camera.save_camera(2)
    cam = camera.Camera()
    assert cam.index == 2 and cams.opened[0] == 2
    assert cam.next() and cam.index == 0
    assert cam.next() and cam.index == 2


def test_no_camera_says_so(cams):
    cams.works = {}
    with pytest.raises(SystemExit, match="Kamera bulunamadi"):
        camera.Camera()
    assert camera.saved_camera() is None
    paths.camera_file().write_text("bozuk")
    assert camera.saved_camera() is None
