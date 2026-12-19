"""Entry point of GazeMouse.exe (PyInstaller). A double click runs ``gaze-mouse start``."""

import sys

from gaze_mouse.cli import main

if __name__ == "__main__":
    sys.exit(main())
