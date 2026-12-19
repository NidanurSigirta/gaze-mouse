"""Webcam capture and face landmarks.

Privacy: camera frames are only held in memory for the current frame. Nothing in this
project writes camera images to disk or shows them on screen; only the landmark numbers
(and features computed from them) are kept.
"""

from __future__ import annotations

import cv2
import numpy as np

from . import features


class FaceTracker:
    """Reads the webcam and returns MediaPipe face landmarks for the current frame."""

    def __init__(self, camera_index: int = 0, width: int = 1280, height: int = 720):
        import mediapipe as mp  # heavy import, only needed when the camera is used

        self.cap = cv2.VideoCapture(camera_index, cv2.CAP_DSHOW)
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
        self.mesh = mp.solutions.face_mesh.FaceMesh(
            max_num_faces=1,
            refine_landmarks=True,
            min_detection_confidence=0.5,
            min_tracking_confidence=0.5,
        )
        self.frame_size = (width, height)

    def landmarks(self) -> np.ndarray | None:
        """(478, 3) normalised landmarks of the current frame, or ``None`` if no face."""
        ok, frame = self.cap.read()
        if not ok:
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

    def close(self) -> None:
        self.cap.release()
