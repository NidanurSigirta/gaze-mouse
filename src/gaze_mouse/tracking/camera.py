"""Webcam capture and face landmarks.

Privacy: camera frames are only held in memory for the current frame. Nothing in this
project writes camera images to disk or shows them on screen; only the landmark numbers
(and features computed from them) are kept.

Which camera: the one chosen last time (``camera.txt`` in the data folder), otherwise the
first camera that gives a picture. A friend's old USB webcam showed "no face" in the first
packaged version: it was not camera 0, or gave no picture at 1280x720. So every camera is
tried, at 1280x720 and then at 640x480, with both Windows camera interfaces, and on the
calibration start screen the user can switch camera (``C``, or automatically after a few
seconds without a face).
"""

from __future__ import annotations

import contextlib

import cv2
import numpy as np

from .. import paths
from . import features

with contextlib.suppress(Exception):  # "can't capture by index" for every missing camera
    cv2.utils.logging.setLogLevel(cv2.utils.logging.LOG_LEVEL_ERROR)

MAX_CAMERAS = 4
SIZES = ((1280, 720), (640, 480))
WARMUP_FRAMES = 20  # some cameras send black frames while they start


def gives_picture(cap, frames: int = WARMUP_FRAMES) -> bool:
    """True if the camera sends a frame that is not all black (the frame is not kept)."""
    for _ in range(frames):
        ok, frame = cap.read()
        if ok and frame is not None and frame.size and int(frame.max()) > 20:
            return True
    return False


def open_camera(index: int, sizes=SIZES):
    """An opened ``cv2.VideoCapture`` for camera ``index`` that gives a picture, or ``None``."""
    for backend in (cv2.CAP_DSHOW, cv2.CAP_MSMF):
        cap = cv2.VideoCapture(index, backend)
        if not cap.isOpened():
            cap.release()
            continue
        for w, h in sizes:
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, w)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, h)
            if gives_picture(cap):
                return cap
        cap.release()
    return None


def saved_camera() -> int | None:
    with contextlib.suppress(OSError, ValueError):
        return int(paths.camera_file().read_text().strip())
    return None


def save_camera(index: int) -> None:
    with contextlib.suppress(OSError):
        paths.camera_file().parent.mkdir(parents=True, exist_ok=True)
        paths.camera_file().write_text(str(index))


class Camera:
    """The webcam in use, with switching to the next camera that works."""

    def __init__(self, index: int | None = None):
        self.cap, self.index = None, -1
        first = index if index is not None else saved_camera()
        order = ([first] if first is not None else []) + [i for i in range(MAX_CAMERAS) if i != first]
        for i in order:
            if self._use(i):
                return
        raise SystemExit(
            "Kamera bulunamadi: kameranin takili oldugunu ve baska bir programin kullanmadigini "
            "kontrol edin. / No camera found: check that it is plugged in and not used by another program."
        )

    def _use(self, index: int) -> bool:
        cap = open_camera(index)
        if cap is None:
            return False
        if self.cap is not None:
            self.cap.release()
        self.cap, self.index = cap, index
        return True

    def next(self) -> bool:
        """Switch to the next camera that gives a picture; False if there is no other."""
        for step in range(1, MAX_CAMERAS):
            i = (self.index + step) % MAX_CAMERAS
            if i != self.index and self._use(i):
                return True
        return False

    def read(self):
        return self.cap.read()

    def release(self) -> None:
        if self.cap is not None:
            self.cap.release()


class FaceTracker:
    """Reads the webcam and returns MediaPipe face landmarks for the current frame."""

    def __init__(self, camera_index: int | None = None):
        import mediapipe as mp  # heavy import, only needed when the camera is used

        self.camera = Camera(camera_index)
        self.mesh = mp.solutions.face_mesh.FaceMesh(
            max_num_faces=1,
            refine_landmarks=True,
            min_detection_confidence=0.5,
            min_tracking_confidence=0.5,
        )
        self.frame_size = (1280, 720)

    def landmarks(self) -> np.ndarray | None:
        """(478, 3) normalised landmarks of the current frame, or ``None`` if no face."""
        ok, frame = self.camera.read()
        if not ok or frame is None:
            return None
        self.frame_size = (frame.shape[1], frame.shape[0])
        res = self.mesh.process(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
        del frame  # never kept
        if not res.multi_face_landmarks:
            return None
        return np.array([(p.x, p.y, p.z) for p in res.multi_face_landmarks[0].landmark], np.float32)

    def features(self) -> np.ndarray | None:
        lm = self.landmarks()
        return None if lm is None else features.extract(lm, *self.frame_size)

    def next_camera(self) -> bool:
        return self.camera.next()

    def close(self) -> None:
        self.camera.release()
