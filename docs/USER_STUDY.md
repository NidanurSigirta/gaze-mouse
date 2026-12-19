# User study protocol

A short, informal study to see how Gaze Mouse works for people other than its first user.
It takes about **30 minutes per person** and needs no extra hardware.

## Before you start

- **Consent.** Explain what is recorded and ask for a yes (form below). Participation is voluntary
  and can stop at any moment.
- **What is recorded:** face landmark coordinates during calibration, gaze numbers and event
  timings during use. **No camera images, no screenshots, no typed text, no names of on-screen
  elements.** Data stays on this computer; remote participants send only their session numbers
  (see below).
- **Profile name:** use a code such as `p01`, not the person's name. Reports show P1, P2, ...
- Close private windows (messages, e-mail) and turn on Windows *Do not disturb*.
- Same room, normal lighting, the person sits at their usual distance from the screen.

## Steps

| # | Step | Time | Command |
|---|---|---|---|
| 1 | Explain the program and the tasks; answer questions | 3 min | |
| 2-3 | Calibration recording twice (stand up and sit down again in between), then training | 2 x 2 min | `gaze-mouse setup --profile p01` |
| 4 | Practice: open and close the menu, scroll, select | 3 min | `gaze-mouse run --profile p01` |
| 5 | Tasks (below), in the same session | ~10 min | (same session) |
| 6 | Short questionnaire | 3 min | |

Do not help with the mouse during the tasks. If a task takes more than 3 minutes, note it as not
completed and move on.

## Tasks

1. On the YouTube home page, open the second video of the first row.
2. Scroll down once, then go back to the top.
3. Pause the video with the player's controls.
4. Go back to the home page.
5. Switch to another program on the taskbar and back to the browser.
6. Search YouTube for a three-letter word with the eye keyboard and open a result.

Record per task: completed (yes / no), time, number of wrong selections.

## Questionnaire (1 = strongly disagree, 5 = strongly agree)

1. I could make the cursor go where I wanted.
2. Selecting by looking and waiting was comfortable.
3. My eyes got tired. *(reverse)*
4. The menu was easy to understand.
5. Typing with the eye keyboard was possible.
6. I would use this if I could not use my hands.
7. Free text: what was the most annoying thing?

## Remote participants (on their own computer)

Send them the release zip (`GazeMouse-<version>-windows.zip`). Its `OKU-BENI.txt` explains the
calibration, a short task list and how to send the results back. When they quit with F9, the
program writes `gaze-mouse-sonuclar-<date>.zip` next to `GazeMouse.exe`: their session logs, i.e.
gaze numbers and event timings only (no images, no text; calibration recordings stay on their
computer). They send that zip with a few sentences of feedback, and the study lead adds it under
a participant code:

```bash
gaze-mouse import gaze-mouse-sonuclar-20270105-201500.zip --profile p02
```

Ask for consent first (form below) - by message is fine.

## Results

```bash
gaze-mouse report p01 p02 p03 --json study.json
```

prints one anonymous row per participant (calibration error, time per selection, timeouts, time
per letter, deletes per letter). Put the table, the task completion rates and the questionnaire
medians in the README. Report what did not work too.

## Consent form

> I agree to take part in a test of Gaze Mouse. I understand that face landmark coordinates and
> anonymous usage timings are recorded on this computer, that no camera images, screenshots or
> typed text are recorded, that my name does not appear in any result, and that I can stop at any
> time and ask for my data to be deleted.
>
> Date: ______  Participant code: ______  Signature: ______
