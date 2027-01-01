---
name: fit-camera
description: Make, judge and approve the camera fit that turns picture positions into places on the field - the first fit at a venue, wall tags read by hand, a fit that looks right but is wrong, a camera that was moved or moves during the match. Use when asked to "fit the camera", "calibrate", "approve the calibration", "read the wall tags", or when the batch says needs_calibration or needs_calibration_review.
---

# Fit the camera

**When:** a new venue or camera position, and every `needs_calibration_review` or `needs_calibration`. **Not for:** finding the field picture on the screen (`teach-screen-layout`).
Background: `docs/pipeline.md`, "The first fit of a new layout or camera position" and "Calibration in the batch".

`python` below is the project's: `uv run python`, or `.venv/bin/python` with `PYTHONPATH=src`.

**You need:** the match folder with its video measured (`batch run <event> --until calibration --max-auto-calibrations 0`). Work in an out folder of your own (`FRC_OUT_DIR`), one fit of a match at a time.

## Rules

- **A small error proves nothing.** Fits with an error of 0.6 and 0.9 pixels put the wall tags 3 to 70 pixels off. Only points at both end walls, and tags the fit has not seen, say that it holds.
- **Whoever made the points does not approve the fit.** A second agent looks, with the pictures and without your opinion.
- An agent may approve (owner's decision, December 2026). Say who it was: `--by "Claude agent (delegated)"`. Never record it as a person's check.

## First fit at a venue

1. Choose a match from the middle of the day with a clear picture and few people in front. Its `reference_field.png` (1920 x 540) is the picture you read in.
2. Decoded tags: `experiments/pc_rematch/ref_tags.py <folder>`.
3. **Read more points by hand,** 10 to 13 in all: at least two on **each** alliance wall, both hub fronts, both trench tags. Enlarge with `experiments/pc_rematch/tag_tiles.py <folder> <out.png> x,y ...`
   and read the **middle of the black square** to half a pixel. Which tag is which: [tags.md](tags.md).
4. Write them: `PYTHONPATH=src python experiments/pc_rematch/make_picks.py <folder> --by "<who>" tag27_c,801.5,300 tag29_c,212,331,1.5 ...`
   (sigma 1; 1.5 to 2 where a bar or a person covers a part; `,d` when the tag was decoded).
5. Fit: `python -m frc_vision_scout.field_landmarks --match <id> --auto`, then `python -m frc_vision_scout.field --match <id>`.
6. Judge it (below). If one point is far off, read that point again; do not remove it because it is off.
7. Approve: `python -m frc_vision_scout.batch approve-calibration <match> --by "..."`. Every other match of the group then keeps that camera position and only aims and zooms.

## Judge a fit

- `experiments/pc_rematch/fit_check.py <folder>` writes `check.jpg` and `corners.jpg`. Look at both: the lines lie on the picture at the left end, in the middle and at the right end, also where there was no point.
- `PYTHONPATH=src python experiments/pc_rematch/left_out_tags.py <folder> [far_floor ...]` fits again without one group of tags at a time. With a line named it also says whether that line does harm.
- Compare camera place, height and zoom with the other fits of the event. `batch status <event> --long` shows the flags.

| Measure | Good | Look | Refuse |
|---|---|---|---|
| Left-out tags, distance from their place | worst under 8 in and middle under 4 in | between | worst over 12 in |
| Mean error of the points | under about 1 px, most points under 2.5 px | | a point over 4 px that cannot be explained |
| The two tags of one wall | under 4 in | 4 to 6 in | over 6 in |
| Camera | along the field 25 to 31 ft, 13 to 39 ft outside the near rail, 10 to 36 ft high | outside that | under the floor or over the field |
| Neighbour matches of the same camera | within 4 px | over 4 px | |
| Robots after detection | 95 % of the shift under 8 in | | over 12 in at any time |

The limits come from the first fits of December 2026; `field.py` and `batch.py` hold the ones the program applies by itself. For an approval by a reader of pictures, ask one
question a picture: "How many pixels lie between the drawn line and the edge in the picture at the left, in the middle, at the right?" About 5 is the most.

## The other matches, and cameras that move

- Same position: `batch run <event> --until calibration`. At most six automatic fits an event unless you say `--max-auto-calibrations <n>`.
- **Moved between matches:** each group needs its own approved fit: `experiments/pc_rematch/venue_groups.sh`. The batch alone takes the nearest approved match by number, which can be from before the move.
  `--allow-camera-move` lets a match have another position; `--accept-alone` approves one that lies apart, after a look.
- **Moves during the match** (somebody bumps it, it is still being aimed): under 0.5 s at the start: no starting places. A known stretch without the fitted view: `no_picture` in `match.json`
  (`no_picture_enter.py`). A steady drift: the video has to be steadied first; leave the match out until then.
- **Robots off the floor afterwards** (`needs_calibration` after detection): look at the picture first, then `--accept-robot-check`, or fit again.

## Mistakes that happened

- **Two tags exchanged.** The error is 15 px or more at just those two and small elsewhere. The nearer and the farther tag of an outpost are the usual pair.
- **The far floor line traced on the wrong edge** (the dark gap under the far guardrail, about 4 px above the real edge, where the white centre tape ends). The fit gives way by squeezing the picture: `fy / fx` 0.945 to 0.950
  instead of about 1. When the left-out tags lie closer without the line, set `"check_only": true` at it in `landmarks.json` and fit again. When they do not, leave it in: a guardrail can hold an end of the field.
- **Too few points:** the camera comes out far from the middle of the field, or the zoom is implausible. Add wall points; do not widen the limits.
- **A guardrail that bows** pulls the lens at the ends of the field. Same test, same answer.
- **Wrong fits showed up as robots at nearly 29 ft/s** in the finished tables. At implausible speeds look at the fit first.
- **Two fits of the same match at once** overwrote each other.

## Record and report

`landmark_picks.json` keeps who read the points; `approve-calibration --by` who approved. Note each group with its anchor match. Report per group: matches, points used, error, left-out tags (worst / middle), who made
and who approved, and every match without a usable fit with the reason. Unsure = not approved, and say what would settle it.
