# Recording a demo video - without your face

Gaze Mouse **never shows the camera image** (not in calibration, the menu or the status panel), so a
screen recording does not contain your face. These steps also keep everything else private.

## 1. Prepare the screen

- Use a separate browser profile with no history, bookmarks or signed-in accounts.
- Turn on Windows *Do not disturb* (notifications would be recorded).
- Close messaging and e-mail windows. Check the taskbar for open apps you do not want visible.
- Pick public, non-copyrighted content where possible, and keep clips short.

## 2. Record

Use free tools:

- **Xbox Game Bar** (built into Windows): `Win + Alt + R` starts and stops recording of the active
  window. It records one window only, so it does not capture the menu window. Prefer OBS.
- **OBS Studio** (free, open source): add a single **Display Capture** source.
  **Do not add a Video Capture Device (webcam) source.** Record to MP4.

Start the program with the gaze ring, so viewers can see where you look:

```bash
gaze-mouse run --show-gaze
```

The ring follows the gaze cursor and hides itself while the menu is open and before every
screenshot, so it never ends up inside the menu.

## 3. Suggested script (~60 s)

1. The status panel shows *ACTIVE*; look around: the ring follows your eyes.
2. Close your eyes on a video: the block menu opens. Look at the video and wait: it opens.
3. Close your eyes on the player controls: the area is magnified. Pause the video.
4. Close your eyes on the search box, select it: the eye keyboard opens. Type a short word, *Search*.
5. Open a result. End with the title card: "Only a webcam. Only the eyes."

## 4. Make a GIF for the README

With [ffmpeg](https://ffmpeg.org/) (free):

```bash
ffmpeg -ss 0 -t 20 -i demo.mp4 -vf "fps=12,scale=960:-1:flags=lanczos,split[a][b];[a]palettegen[p];[b][p]paletteuse" docs/demo.gif
```

Keep the GIF under ~8 MB, put it in `docs/demo.gif`, and uncomment the demo line at the top
of the README. Upload the full video to YouTube (unlisted is fine) and link it.

## Privacy checklist before publishing

- [ ] No webcam source in the recording
- [ ] No notifications, names, e-mail addresses or account pictures visible
- [ ] Browser address bar shows only what you intend
- [ ] Taskbar shows no private apps
