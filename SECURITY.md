# Security and privacy

Gaze Mouse controls the mouse and keyboard and looks at the screen, so it is built to be careful:

- Camera images are never written to disk or displayed.
- Screenshots used to build the menu are kept in memory only.
- Session logs contain gaze numbers and event kinds and timings - no typed text, no element names.
- Nothing is sent over the network; the program has no network code.
- The system tray and window title-bar buttons are never offered as menu targets.

## Reporting a vulnerability

If you find a way the program could leak personal data or perform an action the user did not
choose, please open a GitHub security advisory (Security → Report a vulnerability) instead of a
public issue. You will get an answer within a week.
