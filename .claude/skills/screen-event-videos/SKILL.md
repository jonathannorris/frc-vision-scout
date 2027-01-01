---
name: screen-event-videos
description: Look at an event's match videos before anything is processed and say which ones can be used - fixed camera or cuts, whole field, right play, late start, double speed, picture size, second recording. Use when asked to "look at the videos first", "check the recordings", "is this event usable", "why is this event on the problem list", or before the first run of a new event.
---

# Look at an event's videos first

**When:** before the first processing step of every new event, and for a single match whose numbers make no sense.
**Not for:** the camera fit (`fit-camera`), a new score bar (`teach-screen-layout`), or a finished event (`check-event`).

**You need:** the event key, the videos in the archive named by `FRC_NAS_DIR`, and `data/tba/` filled for the event
(`python -m frc_vision_scout.tba fetch <event>`). `all_starts.py`, `ffprobe` and `ffmpeg` run wherever the videos are; the tools of
steps 6 and 7 run in the run folder on the batch PC (`experiments/pc_rematch/README.md`).

## Rules

- **Match videos are never deleted, moved or overwritten.** The archive can be the only copy.
- **Fixed cameras only** (owner's rule, 30 Dec 2026): a broadcast that cuts between close-ups is left out. Everything else is to be rescued if it can be: a
  zoom, a shifted or odd-sized picture, a late start, a field partly hidden.
- The official score may say that a video shows another play. It never goes into our numbers.
- Nothing is dropped in silence: every match left out has a reason.

## Steps

0. **What kind of event is it?** `python3 -c "import json; d = json.load(open('data/tba/event__<event>.json'))['data']; print(d['event_type'], d['event_type_string'])"`.
   99 (off-season) or 100 (preseason): read [`add-event/off-season.md`](../add-event/off-season.md) before anything else. It says which ones the owner approved and whether this code can process them.
   Looking at the videos is fine for any event; running them is not.
1. **Count.** Files against the match list of The Blue Alliance; note missing, very short and very large files.
   `ffprobe -v error -select_streams v:0 -show_entries stream=width,height,r_frame_rate:format=duration -of csv=p=0 <file>` gives size, rate and length.
   A match needs about 3 minutes; recordings of 3 to 10 minutes are usual at some events, because they run on after the match.
2. **One small picture of every match** on one sheet: `experiments/pc_rematch/all_starts.py <event or folder> <out.jpg> [seconds]`. Look at it at 20, 90 and 150 s.
   Group the matches by camera position: each position needs its own first fit.
3. **Cuts.** For two or three matches of every group, one picture every 10 s **to the end of the recording**, on one sheet (a new, empty folder for each match):

   ```sh
   L=$(ffprobe -v error -show_entries format=duration -of csv=p=0 <file> | cut -d. -f1)
   for s in $(seq 5 10 $((L - 2))); do ffmpeg -v error -y -ss $s -i <file> -frames:v 1 -vf scale=480:-1 <folder>/f_$(printf %04d $s).jpg; done
   N=$(ls <folder> | grep -c '^f_'); ffmpeg -v error -y -pattern_type glob -i '<folder>/f_*.jpg' -vf tile=6x$(((N + 5) / 6)) -frames:v 1 <folder>/sheet.jpg
   ```

   Note the seconds of the match's start and end, of the results screen, and of anything after it: **some recordings show the match, or parts of it, again after the results screen**. Only the first showing counts. A replay
   that the score bar reader takes for play has to be cut off or the match left out: say so in the report.
   The same wide view of the field in every picture = fixed. Another angle in some of them = find out how long: seconds can be marked, minutes are a cut broadcast.
4. **A second recording.** Before a match or event is given up, look on The Blue Alliance for another video of it. Name the file `<match>_v2.<ext>` beside
   the first; `experiments/pc_rematch/video_links.py <event>` then builds a video folder that uses it. Check match and teams on its score bar.
5. **Screen layout.** Which one is it (`docs/pipeline.md`, "The layouts that are known")? Unknown: `teach-screen-layout`.
6. **After the score bars are read** (`batch run <event> --until calibration`, no graphics card):
   - `experiments/pc_rematch/right_play.py <out> <tba> <event>`: a video of another play of the match (autonomous more than 10 fuel off, or the total more than 60);
   - `experiments/pc_rematch/bar_empty.py <venue/out> <event>`: stretches without a score bar, and matches of an odd length;
   - `python -m frc_vision_scout.layout_change <match>`: the screen changes during the match.
7. **After the camera fits:**
   - `experiments/pc_rematch/view_right.py <venue/out> <event>`: seconds in which another view is shown; enter them with `no_picture_enter.py`;
   - `experiments/pc_rematch/late_starts.py <dashboard folder>`: field first shown more than 0.5 s after the start, so no starting places;
   - `experiments/pc_rematch/throws_shown.py <out>`: under 12 frames hardly any throw of a human player is found, and that fuel goes to robots.

## Limits

| What | Limit | From |
|---|---|---|
| Picture | 1280 x 720 and other 16:9 sizes from 700 rows are enlarged by themselves; other shapes (1280 x 704, 1280 x 716) need bars added or cut first | the batch's `precheck` |
| Fixed or cut, by numbers | mean colour change of the field strip between samples, at 320 x 180: 20 or less was fixed, 53 or more was cut | three Georgia district events only: a hint, not a verdict |
| Late start | more than 0.5 s: no starting places | `late_starts.py` |
| Speed | the match clock must run as fast as the video: `experiments/event_checks/clock_check.py` | ten recordings of one championship ran at double speed |
| Much of the floor missing | run ten matches first, then look at names and unseen time | `experiments/pc_rematch/README.md` |

Order of events: the best picture first.

## Mistakes that happened

- **An event was called unusable from one video.** 41 of 73 recordings at one Georgia event cut between cameras, yet second recordings on The Blue
  Alliance saved 112 or 113 of 114 matches at three events there. Look for the second one first.
- **Short gaps slip through samples.** One picture every 10 s misses a 4 s gap. Steps 6 and 7 are not optional.
- **"The picture is mirrored."** Before you say so, look at the text in the picture. A field tag that can be decoded proves that it is not.
- **Another play of the same match.** A replayed match has two videos; the official result belongs to one.
- **A recording of another match under the right name.** Read match number and teams on the bar.
- **A camera that moves between matches** was fitted once for the whole event. Every position is a group of its own; a camera that moves *during* a match is in `fit-camera`.

## Record and report

One line per event in the project's event notes: size and frame rate, share of the floor in the picture, people or things in front, side views, camera groups, layout. An event or
match that cannot be used goes on the problem list with one screenshot and the reason in plain words. Write "looked at by an agent", with the date.

Report: matches on The Blue Alliance / videos found / usable; the groups with one example match each; matches left out with the reason; second recordings found or
looked for in vain; what the next step is (`teach-screen-layout` or `fit-camera`). Say which matches you judged from single pictures only. Unsure = say so, do not run it.
