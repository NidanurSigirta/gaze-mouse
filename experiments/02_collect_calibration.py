"""
Experiment 02 - Collecting calibration data
===========================================
This experiment became the ``gaze-mouse calibrate`` command (``gaze_mouse/collect.py``):
grid dots for training, a moving dot to follow, 12 unseen test dots and double-blink cues.
Camera images are NOT saved, only face landmark coordinates.

Usage:  python experiments/02_collect_calibration.py [--profile NAME]
"""

import sys

from gaze_mouse.cli import main

if __name__ == "__main__":
    raise SystemExit(main(["calibrate", *sys.argv[1:]]))
