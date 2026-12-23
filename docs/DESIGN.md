# Design decisions

Gaze Mouse was designed together with its first user, in more than 40 live tests over twelve
days, and then tried by a second person who had never seen it. Each test was logged (gaze
numbers and event timings only) and followed by feedback. This document
records what was tried, what the user said, and what changed - the reasons behind the values in
[`config.py`](../src/gaze_mouse/config.py).

Quotes are translated from Turkish.

## 1. Estimating the gaze

| Finding | Decision |
|---|---|
| 16 eye + head features from MediaPipe landmarks; linear ridge 1.47 cm, polynomial and kernel models overfit (experiment 03) | Linear ridge on standardised features |
| Adding a moving dot to follow (pursuit) improved every model | Calibration = 20 grid dots + 24 s pursuit + 12 test dots |
| A model from one session drifted up to 27 cm on another day (live test 4) | Train on all recordings of a person (experiment 07) |
| Head position shifts *and* scales predictions; a one-point offset only fixes the shift | 9-dot affine correction at every session start, regularised towards identity; 7.64 → 2.23 cm |
| One bad calibration dot (a blink, a glance away) ruined a session (4.7 cm, live test 8) | Drop outlier dots (leave-one-out); repeat the calibration once if the error is > 3 cm |
| A systematic offset remained during use: "to select the middle one I have to look left and right" (live test 8) | Every dwell selection moves the correction 25 % towards the selected block's centre, at most 1 cm, only for blocks < 5 cm |

### Sitting position (live test 18)

"Yesterday's test was great, today it was awful. And not every patient sits in the same place -
shouldn't it notice that?" The cursor stuck to the bottom of the screen; the user could not even
reach the Close button.

The code was not the cause: the new code reproduced the previous day's logged predictions
exactly. The model was. Attributing the gaze change to each feature showed that a head movement
of ~2 cm in the camera image moved the predicted gaze by **12-14 cm**, where geometry says
2-3 cm. During calibration people nod slightly towards each dot, so "head lower" and "looking
lower" always came together and the model could not tell them apart.

| Change | Evidence |
|---|---|
| Calibration gets a **head phase**: eyes on a dot, head moving slowly up-down, left-right, closer-farther (5 dots x 9 s; 2 dots held out) | Synthetic face with realistic nodding: error with a moving head 16.9 cm → 1.0 cm (`tests/test_head_movement.py`) |
| `gaze-mouse train` reports the error with a still and with a moving head | Makes the improvement measurable on real recordings |
| A **posture monitor** compares the head position with the one at the session calibration. After a lasting change (2 cm or 10 % distance, 3 s) the status panel says so and the menu offers a **Recalibrate** button (9 dots, 4 s to get ready) | Replayed on the last 6 sessions: flags the bad start of test 18 and 5 % of the good session of the day before; 1.5 cm / 2 s flagged 15 % of the good one |
| Real data, 2 head-phase recordings, each tested with a model that never saw it (median cm) | Still head 10.3 / 5.0 → **3.5 / 2.7**; moving head 16.2 / 13.7 → **5.9 / 6.9**; cursor shift for a 0.05 head move 10.8 → 3.5-4.3 cm |
| Fixing the head effect to its geometric value instead of learning it | Rejected: 11 → 2 cm head sensitivity, but still-head accuracy 2.79 → 3.28 cm |

Live test 19 (new model, 5.6 min): 19 menus, 19 selections, no timeouts (test 18: 2 of 5
timed out). Two complaints, both visible in the log:

| Feedback | Log | Change |
|---|---|---|
| "It suddenly says the position changed. I tried to open the menu and it was gone" | The eye closure started a recalibration instead of the menu; the first attempt failed both times (14, 10 cm) | The eye closure always opens the menu; recalibration is a button in it, shown only after a change of position; 4 s to get ready |
| "It magnified where I didn't want" | All 5 menus magnified next to video cards were closed unused; all 4 whole-screen ones led to a selection | No zoom when a big target is within 3 cm (the gaze error) of the gaze |

Live test 20 (5.6 min, calibration 1.66 cm, 23 menus, no timeouts): "I could not switch to
Google, I could not use the keyboard, it still magnifies the YouTube home page, sometimes it
does not find where I look".

| Feedback | Log | Change |
|---|---|---|
| "Couldn't switch to Google" | 6 taskbar menus; selections took up to 22 s, one ended on the wrong button | The taskbar menu shows the app buttons as **big tiles** (icon enlarged, name below, ~6 x 6 cm) instead of a magnified strip of ~1 cm buttons |
| "Couldn't use the keyboard" | No text field was selected: next to video cards the menu no longer magnified (test 19 change), and the whole-screen view only had big blocks | Text fields are always blocks in the whole-screen view |
| "Don't magnify the home page" | 2 menus on the card page still magnified: the gaze was in the gap between rows | No zoom anywhere inside a grid of at least 3 cards in 2+ columns (a one-column sidebar does not count) |
| "Sometimes it doesn't find where I look" | The self-correction learned from taskbar and action buttons and moved the cursor **6.4 cm** up over the session | Learn only from blocks up to 3 cm, never on the taskbar, at most 2 cm in total |

Live test 21 (10.6 min, the longest so far): **40 menus, 40 selections, no timeouts, 4 closed
unused** (test 20: 6 of 23). Taskbar selections 3.5-5.3 s (test 20: up to 22 s). Two searches
typed with the eye keyboard (7 letters, 2.2 s per key). Learned offset over the whole session:
0.15 / 0.12 cm (test 20: 6.4 cm). The user: "enlarging the taskbar was great, I pressed it
easily". Three problems remained:

| Feedback | Cause | Change |
|---|---|---|
| "Pressing Skip stops the video" | The menu is open for seconds; the ad ends meanwhile, the Skip button disappears and the click lands on the video, which pauses it | Before clicking, the element is looked up again in the accessibility tree (~40 ms); if it is gone, nothing is clicked and the status says so |
| "I pressed Back 3 times, it did not leave the video" | Back was Alt+Left, which reaches the page first; the YouTube player took it | The browser's own Back key (`VK_BROWSER_BACK`), handled by the browser |
| Live test 22: "I wanted to turn the sound down at the bottom right, it ignored it" | The system tray is never offered (live test 4 clicked the network icon by mistake), and Windows' volume slider is far too small to drag with the eyes | The taskbar menu has its own big Volume +, Volume - and Mute tiles (media keys, 10 % per selection). The menu stays open after each, so looking on turns it further |
| Live test 24 (14.4 min, 40 menus): "on the channel page I could not get to Videos / Shorts" | One wide featured video was the only card; the gaze fell on it, so the menu showed the whole screen with only that card. 5 menus in a row were closed unused | The no-zoom rules apply only to pages with at least 2 cards; a lone card (featured video, the player) is zoomed like any page and stays a block |
| "On Google it never searched what I typed; something opened on the right and got stuck" | Before every key, a short Alt press brings the browser to the front. A lone Alt press moves Chrome's keyboard focus to its menu button, so Enter opened Chrome's menu (on the right) instead of searching. Keyboard: 44 letters, 20 deletions | The Alt press is masked with an unassigned key (0xE8), so no application reacts; and it is skipped when the browser is already in front |
| Live test 25 (17.8 min, 75 menus, 4.6 s per selection): "typing is hard, it keeps sliding until it stops on the letter I want" | Keys are ~2.5 cm and the gaze wanders ~1 cm; crossing into the neighbouring key restarted the ring. A simulated drift of a third of a key typed nothing at all | The key being dwelt on extends by half its size (at most 80 px) until the gaze is clearly elsewhere |
| Live test 37-38: "writing is very hard" | The Q layout has 12 keys in a row: 2.6 cm wide keys, while the gaze is ~2 cm off | Tried 9 alphabetical columns (3.6 cm keys) and went back to Q: "I kept mixing up where the letters are". A familiar layout matters more than 1 cm of key width |
| Demo recording: "the help call and the spoken phrases are not heard in the video at all" | The video's sound is digital silence from the moment the talk board opens until it closes: muting "every other program" also muted OBS, which records the speakers through an audio session of its own | Screen recorders (OBS, Game Bar, ShareX, Bandicam) are never muted |
| Demo recording: 2 of 3 YouTube links "gone" again | While the gaze rests on a video, YouTube swaps its links for a preview player: neither the name nor the size matches | For a link, any larger link under the old click point counts (it opens the same video). Buttons stay strict (the ad's Skip button) |
| A new user's first session (p02): 5 of 5 YouTube videos "gone" | Measured on the page: a video's thumbnail is a link only while its hover preview plays. The gaze cursor resting on it starts the preview, the menu covering the page stops it, and the link leaves the tree before the recheck | A link with nothing clickable at its click point any more is still clicked (the thumbnail opens the video). A vanished button is still never clicked |
| Live test 42: "it says 'anne gel' far too fast; it should be slower so the other person understands easily - and the voice is very robotic" | Phrases were spoken at SAPI's default rate. The only Turkish voice on Windows is "Tolga" | Speaking rate -2 (chosen out of 0, -2 and -4 played aloud). A neural offline voice (Piper) was offered and declined for now: Tolga stays, no extra 60 MB |
| Live test 41: "in WhatsApp I could not select a chat; everything else was detected very well" | A chat row holds a small menu arrow, so it counted as a container and only the arrow was a block; grid rows (role=row) were not read at all | A list row stays a block while its children cover less than 40 % of it; grid rows (DataItem) are read as list rows |
| Live tests 40-41 (from source, good light): camera 27.8 fps, calibration 2.25 then 1.70 cm, jitter 0.90 then 0.68 cm; 0 of 5 letters deleted, 2.85 s per letter. But 5 of 9 links "that button is gone - not clicked" | Light, not the exe, made the difference (exe runs were at 17 fps). The recheck before a click wanted the same name within 30 px; the page had shifted or a link's text changed while the menu was open | An element is looked up by name within 150 px and clicked where it is now; one of the same kind and size under the old point counts too. Only a missing element is refused |
| Live test 39 (Q keyboard back, camera at 17 fps): 3 of 8 letters deleted | With the time-based median, the menu and keyboard took 3 frames instead of 6 at 17 fps, so the point under the gaze was noisier | The menu / keyboard stabiliser counts frames again (the cursor stays time-based) |
| Live test 37: "YouTube never found the comments button of a Short; I opened a picture on Google and could not close it - its X was not detected" | Both lie on (or right next to) a big card: UI elements inside a card were dropped as "part of the card", and the card page only shows cards | Buttons on a card are kept; on the card page the small buttons within 3 cm of the gaze are blocks too, and where one lies on a card the smaller block wins |
| Live test 36: "the mouse did not move nicely at all, it was much better before the .exe" | The .exe libraries gave the same predictions and 30 fps in a side-by-side measurement. But the camera ran at ~16 fps instead of ~31 in 10 of 33 sessions (with and without the .exe), and the cursor filter counted frames: a 1000 px jump took 1.70 s instead of 0.90 s | The filter works in seconds (0.91 s at 16 fps, unchanged at 31 fps); replayed on the slow sessions, the cursor is 4.99 instead of 6.23 cm from the gaze on average. The 9-dot correction is regularised more (0.02 -> 0.3): lower error in 24 of 33 calibrations and less magnified noise |
| Live test 35-36: "the cursor moves while I watch a video - stop it with a double blink?" | 72 unintended double blinks in 184 min of use (one every 2.5 min), so a double blink would pause by accident | A *Pause cursor* menu button was tried and removed: it took a sixth of the button column and made the other buttons smaller ("it took too much room") |
| Live test 34 (first use with a fresh 2-recording model): "it types the wrong key, it slides to the one next to it" | In the first user's 9 sessions with typing, 20 of 113 letters (18 %) were deleted right after being typed; a letter took 4-5 s for a 1.3 s dwell. Keys were never used by the self-correction: at 3.1 cm they were 1 mm over its 3 cm limit | Near the edge of a key (30 % of a key into it), the neighbour that continues a word of the built-in list wins; the middle of a key always types it, and unknown words are not affected. Letters now teach the self-correction, and a letter deleted at once takes back what it taught |
| "On the flower shop it still magnified, though it is a page like YouTube" | Product pictures are square, so the screenshot finds no video cards; the products are big links, but each contains a small button and so was dropped as a container | Big links and list items (the innermost of a nest, up to 15 % of the screen) count as cards for the page decision and are blocks |
| "I wanted to close the pop-up with its X, it got no frame" | Not visible in the log. Likely too small: elements needed 14 px sides and 40 visible pixels | 10 px sides; small elements need 15 % of their area visible. If a site's X is not exposed to accessibility at all, it still cannot be offered |
| "Next to the video it doesn't find the videos one by one" | Shorts on the watch-page shelf are ~4 px apart; closing small gaps joined three pictures into one block (or dropped it as too wide) | A box is split at its empty columns when every piece is Short-shaped and they are about the same width |

## 2. The cursor

| Feedback | Decision |
|---|---|
| "The cursor shakes too much, I can't click" (live test 1) | Fixation lock instead of a One Euro filter: jitter 3x lower (experiment 04) |
| "It moves too fast, it should be calm" (live test 6) | The cursor glides to a new point (~0.9 s) instead of jumping |
| "Way too slow" with a 1.6 s glide (live test 7) | In between: `glide = 0.12`, `break_frames = 8` |
| The menu opened where the gliding cursor was, not where the user looked | The menu opens at the gaze anchor from 0.12 s before the eyes started to close |

## 3. Selecting

Experiment 06 simulated clicking real page targets with the measured gaze error: direct
clicking hit the right target 8 % of the time. Some form of magnification or choice is required.

| Version | Feedback | Change |
|---|---|---|
| Double blink to click | Worked, but tiring | Long eye closure opens a menu instead |
| 6 candidate boxes with type labels | "Confusing, someone who doesn't know wouldn't understand" | Fewer, larger candidates |
| Selection by blinking in the menu | "Constantly closing my eyes is exhausting" | **Dwell**: look and wait |
| Dwell 1.0 s | "It selects before I can read" | 2.0 s, plus 1.5 s reading time after the menu opens |
| Scrolling repeated by itself | "It should not open independently of me" | One scroll per selection, then the menu closes |
| Close by looking off-screen | "Looking outside to close is silly" | A big Close button |
| Cropped tiles with text | "Pointless text without pictures", "two Shorts in one frame - which one opens?" | **Block menu**: the page itself, every clickable thing framed separately |
| Block menu | "I love that it shows everything on the screen" | Kept |

## 4. Finding what can be clicked

| Problem | Decision |
|---|---|
| UI Automation does not contain YouTube thumbnails, and reports hidden elements of the previous page | Video cards are detected in the screenshot (background colour → content mask → 16:9 / 9:16 rectangles → grid alignment → title block); UIA elements over empty background are dropped |
| Half-visible cards were framed: "only the complete ones" | Thumbnails touching the top or bottom edge, and cards whose title runs under the taskbar, are dropped |
| Only 3 of 5 Shorts framed; two in one frame | 9:16 and 2:3 aspects accepted; vertical-only closing kernel so 8 px gaps do not merge cards |
| Watch-page sidebar not detected: YouTube's ambient light joined the player and the list | A second pass with a hard threshold; list vs grid decided by what is right of the thumbnail |
| The player's settings button vanished: players hide controls while the mouse is still | Move the mouse by 1 px and wait 0.15 s before the screenshot |
| The browser's Close button appeared in a menu | Title-bar controls are never blocks |
| The status window was framed in the menu | It is moved off screen before every screenshot |

## 5. Zoom

| Feedback | Decision |
|---|---|
| "Don't take little pieces, take what the eye sees" | Whole-screen view with every element |
| "The screen is big, it can't find where my eyes are - bring what's around the mouse" | Zoom 1.6x around the gaze |
| "It zoomed at the wrong time: YouTube's home page should not zoom. A video opens wherever you click on it; small things like the tools tab should zoom" | **Zoom by the size of the looked-at element**: ≥ 2.5 cm → whole screen; smaller → magnify |

## 6. Leaving the page

| Feedback | Decision |
|---|---|
| "Back didn't leave the page" | The Back key went to our own window; the page window is focused first |
| Live test 30, File Explorer: "the keyboard opens instead of the file" | Explorer shows each file name as an edit field inside the file's row; text fields inside list rows are dropped, so the row is the block |
| Live test 28, File Explorer: "the CV did not open, and I could not open Downloads on the left" | A click only selects a file there: files and folders in Explorer get a double click. Three big "Recommended" cards had made the window a card page that showed only them: gaze more than 1.5 cm outside the cards' area now magnifies around the gaze |
| "I'm on YouTube, I close my eyes down here and can't switch to Google" | Taskbar menu: app buttons only. The system tray (network, sound, clock) is never offered |

## 7. Typing

| Feedback | Decision |
|---|---|
| "I select the search box but I can't type" (live test 16) | Eye keyboard opens after a text field is selected |
| 2 s per letter would be very slow | 1.3 s per key, 0.35 s pause between keys |
| Staring at a key would type it again and again | The key just typed is blocked until the eyes move to another key |
| The key under the gaze when the keyboard opens could be typed by accident | It starts blocked too |

Live test 17: YouTube was opened from the taskbar, a search typed with the eye keyboard, a video
opened and made full screen; then two Google searches - 22 letters at ~3.3 s each, 7 deletes.

Word suggestions replace the number row while a word is being typed: the keyboard keeps the same
items in the same order (hidden ones move off screen), because the dwell logic works with item
indices. The list is built in and nothing typed is learned - that would mean storing what the
user writes.

## 7b. Talking and calling for help

People who cannot use their hands often cannot speak either (ALS). The talk board is one button
away in every menu (*Talk*, between *Back* and *Close*).

| Question | Decision |
|---|---|
| Which voice? | The Windows voice of the menu language (Turkish "Tolga" is one of the OneCore voices); offline and free |
| Does the gaze loop wait while it speaks? | No: a background thread speaks queued phrases |
| Staring at a phrase would repeat it | The phrase just said is blocked until the eyes move away, like a key |
| The *Talk* button and *Type, speak* are at the same place | The board item under the eyes starts blocked |
| What if the laptop is muted? | The alarm unmutes and sets the volume to 100 %, then restores it |
| Live test 28: "music was playing on YouTube, *I need help* was not heard" | Every other program's audio session is muted while the alarm rings (restored on *Stop*); first version only raised the volume to 80 % |
| Live test 29: "the music did not come back after *Stop*" | The sessions were unmuted, but YouTube had paused. The alarm now pauses playing media itself (media Play/Pause key, only if another program is playing) and resumes it on *Stop* |
| Live test 29: "with the volume low the phrases are quiet" | Speech at 100 % with other programs muted |
| Live test 29: "add an alarm sound, the voice alone is not heard" | A siren (650-1500 Hz sweep with overtones) replaced the two beeps |
| Live test 30: the siren "sounds like a screeching cat" | The familiar two-tone ambulance call: 587 / 440 Hz, 0.6 s each, soft attack and release |
| Live test 30: "after a phrase the video sound comes back at once - someone who needs to say something urgent is not interested in the background" | The loud moment lasts while the talk board (and its keyboard) is open: media paused, others muted, 100 %; leaving the board puts everything back |

Live test 32 (with `GazeMouse.exe`): 19 menus, 19 selections, no timeouts; a file opened in File
Explorer, the alarm rang and stopped twice, a Google search typed. The user: "everything worked
very well" - the ambulance call, the paused music on the talk board and its return.
| Could the alarm stop by itself? | No: no timeout while it rings; only *Stop*, or quitting the program |
| Is what the person says logged? | No: only "talk" and the item kind |
| Five buttons in the right column | 3.4 cm each (2.7 cm with *Recalibrate*), as big as the keyboard keys that worked in live test 26 |

Live test 27 (1.9 min): 13 phrases spoken at 3.2 s each (web-page selections take 5.4 s on
average: the tiles are big and always in the same place), a sentence typed and spoken with one
word suggestion, the alarm started and stopped. The user: "the word hints close to what I was
typing helped a lot".

## 8. Safety and privacy rules

- The system tray and window title-bar buttons are never menu targets.
- Camera images are never stored or displayed; screenshots stay in memory.
- Element names and typed text are never logged. `tests/test_controller.py` checks the log.
- The menu never opens by itself, and closes after 30 s without a selection - except the help
  alarm, which stays until it is stopped.
