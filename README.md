# frc-match-tracker

Prototype that turns one FRC "Full Field" broadcast video into scouting data: it reads the score bar,
detects the six robots in the wide-angle field camera, maps them onto the field in metres, tracks them
with team identities through the match, detects ball launches ("shots"), estimates how much fuel each
robot scored, and renders review outputs (annotated video, path plots, heatmaps, zone charts, fuel
charts, a one-row-per-team scouting summary). Built and measured on 2026 REBUILT, Qualification 31
(`qm31`); also run on Qualification 27 (`qm27`, same venue and camera) with the per-match inputs listed
under "Running a new match".

Video layout (1920x1080; qm31 is 30 fps, qm27 is 29.97 fps, read per match from the file): top half (y 0-539) is one fixed wide-angle camera on the whole
field, red end on the left; bottom half shows the two hub close-ups with the score bar over them.

## Running it on the existing match

Python 3.12 via uv; ffmpeg must be on the PATH (or at `/opt/homebrew/bin/ffmpeg`).

```sh
uv sync                                    # installs the frc-tracker command
uv run frc-tracker run qm31                # all stages; stages whose outputs exist are skipped
uv run frc-tracker render qm31 --force     # re-render review.mp4 + figures (~50 s)
uv run frc-tracker render qm31 --force --no-video   # figures only (~2 s)
uv run frc-tracker render qm31 --start 3150 --preview 10   # 10 s preview -> review_preview.mp4
uv run frc-tracker fuel qm31 --force       # per-robot fuel estimates (~3 s, CSVs only)
uv run frc-tracker --help
```

`run <match>` executes overlay -> detect -> track -> shots -> fuel -> render, skipping a stage whose
outputs all exist unless `--force`; once a stage has run, the later ones run too. Each stage can also be
run on its own (`frc-tracker overlay|detect|track|shots|fuel|render <match> [--force]`) or as a module
(`uv run python -m frc_tracker.<module> --match <match>`). Calibration is not part of `run` (see
below); if `data/out/<match>/calibration.json` is missing, `run` reuses the calibration of the match
named by `calibration_from` in `match.json` after checking it against this video, or stops with a message.
Stage skipping looks only at whether a stage's outputs exist: after re-running one stage with
`--force`, re-run the later stages with `--force` too.
`frc-tracker detect` runs the neural network over the whole video and `frc-tracker shots` streams the video
once (~150 s); on qm31 both outputs already exist.

## Pipeline

| Stage | Module | Input | Output (`data/out/<match>/`) |
|---|---|---|---|
| Score bar | `overlay.py` | video | `overlay.csv` (per frame: timer, scores, fuel counters and targets, shift k/6 and countdown, hub arrows, phase), `overlay_summary.json` (match start / auto end / teleop start / match end frames) |
| Calibration (per camera position) | `field.py`, `field_landmarks.py` | video, `landmarks.json` | `calibration.json`, `calibration_overlay.png`, `calibration_topdown.png`, `field_diagram.png` |
| Detection | `detect.py` (+ `detect_train.py`, `detect_eval.py`) | video, `data/work/models/robot_pose.pt` | `detections.csv` (box, alliance, confidence, bumper-centre point per detection) |
| Tracking | `track.py` (+ `track_milp.py`, `track_identity.py`, `track_appearance.py`, `track_report.py`) | detections, calibration, overlay summary, `bumper_reads.json` | `tracks.csv` (six rows per frame: slot, team, field x/y in metres, speed, image point, matched box, `detected`/`coasted`, zone), `identities.json`, `identity_sheet.png`, `robot_summary.csv`, `track_report.json` |
| Shots | `shots.py` (+ `shots_detect.py`, `shots_fit.py`, `shots_verify.py`) | video, calibration, tracks, overlay summary | `launches.csv` (one row per detected ball flight: launch frame, launcher slot or candidates, target own_hub / pass / unknown, fit), `shooting.csv` (six rows per frame: shooting flag, launch rates), `shots_summary.csv`, `shots_report.json` |
| Fuel | `fuel.py` (+ `fuel_validate.py`, `fuel_plot.py`) | overlay, launches, shooting, tracks, robot summary | `fuel_timeline.csv` (six rows per frame: cumulative fuel estimate with low/high), `fuel_alliance_timeline.csv` (per alliance and frame: counter = robots + human player + unattributed), `robot_fuel.csv` (robot x period), `alliance_fuel.csv`, `scouting_summary.csv` / `.md` (one row per team), `fuel_report.json`, `fuel.png` |
| Review | `render.py` | tracks, overlay, video (+ shooting, fuel outputs when present) | `review.mp4`, `paths.png`, `heatmaps.png`, `zones.png` |

Display units: everything people read (review video, figure titles, `scouting_summary.md`, the dashboard) shows
speeds in ft/s and distances in feet; all data files, the tracker and the field model stay in metres
(conversion in `src/frc_tracker/units.py` and `dashboard/js/data.js` only).

Field coordinates are the WPILib blue-origin frame: x = 0 at the blue alliance wall, +x toward red
(16.541 m), y = 0 at the far guardrail (scoring-table side), 8.069 m at the near guardrail. All
top-down figures are drawn as the camera sees the field: red end on the left, far side at the top.

### Measured accuracy (qm31)

- **Score bar** (`data/work/qm31/overlay/eval_result.json`): 36 hand-read frames (chosen apart from
  the frames the digit templates were cut from); all 12 fields (timer, both scores, both fuel
  counters and targets, shift number/total/countdown, both hub arrows) correct in 36/36, before and
  after the temporal cleaning pass. 0 unreadable frames in auto/transition/teleop
  (`overlay_summary.json`).
- **Calibration** (`calibration.json` `fit_summary`): Kannala-Brandt fisheye + pose fitted to 171
  landmark constraints (26 points, 145 line samples); held-out (leave-one-out) error RMS 0.84 px
  (max 3.3 px), equivalent to RMS 0.035 m on the field (far half 0.051 m, near half 0.014 m).
- **Detection**: see "Detector" below (v2 weights, trained on qm31 + qm27; measured on both matches).
- **Tracking** (`track_report.json`):
  (v2 detector; v1 figures in `data/work/qm31/before_retrain/track_report.json`)
  - Position vs. the 214 hand-labelled robots of the detector evaluation: median 10.7 px / 0.27 m,
    90th percentile 23.0 px / 0.76 m; 97.2% within the detector matching radius (98.5% for frames
    where the robot is `detected`, 82.4% where it is `coasted`). v1: 97.7%, p90 23.4 px.
  - Detected fraction per robot over the match: R1 0.810, R2 0.908, R3 0.675, B1 0.745, B2 0.888,
    B3 0.897 (v1: 0.832, 0.894, 0.568, 0.706, 0.854, 0.902). Longest coasted gaps 9.6 s (B1, frames
    4928-5215, running past the end of the match) and 5.0 s (R1, 5113-5262).
  - Identity: bumper reads split into two halves by alternating 20 s blocks; stitching with one half
    puts the other half's reads on the right robot 56/57 and 46/47 (the other read of each half lies
    on no track; none on a wrong robot; v1 57/57 and 47/47; without any reads 85/104, v1 71/104).
    Eye review of 12 points: 12/12 identities correct. Known v2 error: R3 (610) attached to the red
    human player at frames 4188-4262 (Known limits).
  - Physical checks: max speed 4.49 m/s, 0 frames outside the field; 4 episodes (28 frames) where
    two track centres are closer than 0.5 m, each with at least one robot coasting.
  - `tracks.csv` is byte-identical between runs with the same code and inputs.
- **Shots** (`shots_report.json` `verification`; 42 one-second clips labelled by eye in
  `data/work/qm31/shots/truth.json`):
  - Robot-clip "shooting" precision 0.548, recall 0.773 overall (sure labels only: 0.677 / 0.913; v1
    0.559 / 0.750). Per robot: R1 0.63 / 0.50, R2 0.00 / 0.00, R3 0.63 / 0.92, B1 0.92 / 0.86,
    B2 0.44 / 1.00, B3 0.14 / 1.00.
    R2 and B3 mostly push balls and defend next to a hub; their detected launches are mostly balls
    bouncing off or falling out of the hub.
  - Every robot-clip labelled and detected as hub shooting was called `own_hub` (33/33); the 4
    labelled pass clips were not detected as passing.
  - Balls detected per ball counted by hand (8 clips): 1.0-1.2 for R3, B1, B2 at their hubs, 0.39 for
    R1's dense stream at frames 1400-1429 (7 of 18+-3); pooled 0.83.
  - Against the score bar: detected hub launches red 445 / counter 463, blue 398 / 547; best lag 2.6-2.7 s,
    correlation 0.78 (red) and 0.84 (blue) (v1: 449, 406, 0.76, 0.83).
  - The ball-count and target checks above were made with v1 tracks; launches do not depend on the
    detector, only their attribution does.
- **Fuel** (`fuel_report.json`): alliance totals are exact by construction (robots + human player +
  unattributed = counter at every frame and in every period). The per-robot split was checked as follows.
  - Solo-shooter windows (labelled clips where only one robot of an alliance shoots, extended only where
    the detector has no partner evidence, counter frames whose whole plausible launch window lies inside):
    6 windows, 51 counted balls, share given to the true shooter 0.984 pooled (lowest window 0.83; v1:
    5 windows, 50 balls, 0.983). Most
    labelled clips could not be isolated from the 1.1-5.7 s lag spread, so this check is small and
    mainly tests false partner launches.
  - Two-shooter windows judged by eye from long-exposure composites (`data/work/qm31/fuel/eye_checks.json`;
    rough, +-0.15-0.2): 6 windows (2 red R1+R3, 4 blue B1+B2); mean absolute difference between the
    method's and the eye's share 0.054, largest 0.11 (v1 0.047). One further red window (R1 and R3 side
    by side, frames 4350-4529) could not be split by eye.
  - Spread between the named assumptions (total balls, estimate and low-high): R1 1114 196 (193-217),
    R3 610 246 (226-251), B1 340 335 (330-363), B2 4678 172 (146-177), R2 11428 0 (0-7), B3 10015 0 (0-8).
    v1: 198, 234, 337, 170, 0, 0. About 8-12 of 610's balls are red human-player throws wrongly put on
    610 (Known limits); v1's 234 is the more believable figure for 610. The largest driver of the
    ranges is the per-robot efficiency assumption.

## Detector

`data/work/models/robot_pose.pt` is **v3** (byte-identical to `robot_pose_v3.pt`, installed 2026-12-04): YOLO11s-pose
(COCO base), same 2 classes + bumper-centre keypoint, 30 epochs on the MPS GPU. Training set
(`data/work/combined/v3/yolo`, 4740 tiles): the home frames (qm27, qm31) plus hand-labelled frames of eight
more venues (2026onwat/onham/onwel/onbar/onwin/oncmp2/onsca/onnob qualification matches, ~140-150 frames each).
On the frozen single-frame test set it roughly doubles recall at unseen venues (0.38 -> 0.83 at conf 0.3) and
is about level at home (`data/work/v3/FINAL_MODEL.txt`, `data/work/v3/test/results.json`). End-to-end trial
(tracking, shots, fuel, dashboard; thresholds unchanged): `data/work/v3/trial/` (ADOPT.md has the rollback).
Detect speed: ~31 ms/frame vs 17 for v2 (MPS), about 160-210 s per full match. Optional per-match
`"detect_band": [y0, y1]` in match.json sets the detector's rows (see detect.py); the eight training venues have one, home and Humber use the default rows 176-496.
Without one, `detect --band-from-calibration` (or `FRC_DETECT_BAND=calibration`, the batch runner's default) derives
the rows from the match's calibration (`detect.band_rows`). Device and speed options (`--device`, `--fast`,
`--cudnn`, `--half`, `--batch`, `--prefetch`, or the `FRC_DETECT_*` variables; see detect.py) only change behaviour
on a CUDA/ROCm GPU; on the Mac the defaults are unchanged (MPS, batch 8, FP32).
v2 is kept as `robot_pose_v2.pt`; to go back, copy it to `robot_pose.pt` and re-run `detect` and later stages
with `--force`. The rest of this section describes v2.

v2 (`robot_pose_v2.pt` = `robot_pose_detect.pt`): YOLO11n-pose, 2 classes
(red, blue) + 1 keypoint (bumper centre), fine-tuned on the CPU from v1 (`robot_pose_v1.pt`, qm31 only)
for 40 epochs (64 min) on a combined set (`data/work/combined/detect/`): 41 hand-labelled qm31 frames
(26 original + 15 added) and 38 hand-checked qm27 frames, each as frames f-2, f, f+2 cut into four
640x320 tiles (864 training tiles, 84 validation). The qm27 labels started as pseudo-labels from the
tracker's matched boxes and were corrected by eye frame by frame (alliance of robots the old model got
wrong, coasted robots boxed by hand, people/ambiguous regions marked `ign`); no unverified pseudo-label
is in the set. Frames were chosen for near-side robots, occlusion, crowding near the hubs, the robots the
old model gave the wrong alliance (2935 read blue, 4678/1229 read red) and post-match/off-field people.
No training frame (with its +-2 offsets) is within 45 frames of an evaluation frame of the same match
(`check_eval_separation`). Evaluation is still on the same two matches (same lighting, camera and
robots), so these figures are optimistic for a new event.

Measured against blind hand labels (`detect_eval.py --compare`; qm27: `eval_labels_ext.json`, 36 frames,
159 scored robots, 12 of the frames labelled before any new model existed; qm31: `eval_labels.json`,
41 frames, 214 robots; results in `data/work/<match>/detect/cmp_v1_v2.json`):

| conf >= 0.3 | qm27 v1 | qm27 v2 | qm31 v1 | qm31 v2 |
|---|---|---|---|---|
| recall | 0.692 | 0.912 | 0.794 | 0.874 |
| precision (false positives) | 0.917 (10) | 0.960 (6) | 0.977 (4) | 0.949 (10) |
| recall near half / far half | 0.544 / 0.838 | 0.873 / 0.950 | 0.701 / 0.872 | 0.845 / 0.897 |
| recall clear / occluded or blurred | 0.837 / 0.521 | 1.000 / 0.808 | 0.912 / 0.455 | 0.950 / 0.655 |
| false positives with the wrong alliance on a real robot | 3 | 1 | 2 | 5 |
| false positives off the field | 5 | 0 | 0 | 0 |
| bumper-point error median / p90 px | 9.6 / 18.3 | 9.8 / 20.7 | 9.3 / 20.5 | 9.7 / 20.3 |

At the tracker's input threshold (all detections, conf >= 0.01): qm27 recall 0.849 -> 0.956, precision
0.649 -> 0.894; qm31 recall 0.907 -> 0.935, precision 0.660 -> 0.855. v2 is worse on qm31 in one
respect: more confident false positives (4 -> 10 at >= 0.3), mostly blue 10015 boxed as red (frames 200,
2950, 3450) and double boxes on one robot. v1 is kept as `robot_pose_v1.pt`; to go back,
`cp data/work/models/robot_pose_v1.pt data/work/models/robot_pose.pt` and re-run `detect` and later
stages with `--force`.

### Adding a new match's frames to training

1. Run the pipeline on the match with the current detector, including bumper reads (tracks with teams).
2. Blind evaluation labels first: pick ~24-36 frames spread over the match, label every robot by eye into
   `data/work/<match>/detect/eval_labels.json` (format: qm27's `eval_labels2_src.py`) before training.
3. Pick training frames >= 47 frames from every eval frame, favouring what the detector gets wrong
   (near side, occlusion, crowds, wrong alliance, people). Pseudo-label them from `tracks.csv` matched
   boxes (alliance from the slot's team), then check every frame by eye on gridded crops and fix boxes,
   alliances and missing robots; write them to `data/work/<match>/detect/train_labels_src.py`
   (same tuple format as qm31/qm27). Do not train on unchecked pseudo-labels.
4. `uv run python -m frc_tracker.detect_train background --match <match>` (if no `bg_full.png`), then
   `dataset`/`train` with `--match qm31,qm27,<match> --base data/work/models/robot_pose.pt --no-install`
   (commands in the `detect_train.py` docstring; CPU, ~1.5 min/epoch for ~900 tiles).
5. `detect_eval --compare old.pt new.pt` on every match's eval labels; install only if no match is worse.
6. Re-run `detect` and later stages with `--force` and re-check identities (`identity_sheet.png`,
   strips). The appearance cache (`data/work/<match>/track/appearance.npz`) is rebuilt automatically
   when it no longer matches the detections.

Slot names (R1..B3) follow `slot_teams` in `match.json` when given; otherwise the start position, which
can swap two slots when two robots start level (it did in qm31 with v2), and slot-keyed hand inputs
(`shots/truth.json`, `fuel/eye_checks.json`) then apply to the wrong robot.

## Review outputs

- `review.mp4` (H.264, yuv420p, 1920x1080, 30 fps; qm31: frames 103-5262, 172 s, 67 MB): top is the
  field camera with each robot's matched detection box (alliance colour), a marker at its tracked
  position (shape per robot number: 1 circle, 2 square, 3 triangle; shade per robot), a team label
  and a fading 2 s trail. Coasted (estimated) positions are hollow with a dashed ring, dashed dark
  label and dashed trail. Bottom left is a top-down minimap in the same orientation; bottom right
  shows clock, phase, shift n/6 with countdown, scores, fuel counters, which hub is counting (from the
  overlay arrows), a per-robot legend with zone and speed (ft/s), and the frame number.
- `paths.png`: one panel per robot (red row on top), path coloured by time (auto and teleop on
  separate colour scales), coasted segments dashed and faint, start (o) and end (X); title with
  distance driven (feet) and detected percentage.
- `heatmaps.png`: per-robot time density on the field.
- In `review.mp4`, when the shots and fuel stages have run: eight yellow rays around a robot's marker (camera
  view, minimap and panel legend) while it is inside a detected launch burst (`shooting.csv`); grey rays
  for robots whose detected hub launches the fuel stage treats as false (R2, B3 in qm31). The legend
  shows each robot's running fuel estimate with its range, and each alliance box the human-player and
  unattributed balls. The running estimate is in counter time (a ball appears ~2.7 s after its launch).
- `fuel.png`: per alliance, the score-bar fuel counter with the robots' cumulative estimates, human
  player and unattributed stacked under it (yellow background = hub counting, shift boundaries marked),
  each robot's cumulative estimate with its low-high band, and per-robot bars per period with range bars.
- `scouting_summary.md` / `.csv`: one row per team: distance (feet in the .md, metres in the .csv), detected coverage, zone seconds, seconds
  shooting, auto / teleop / total fuel with range, share of alliance fuel, wasted hub launches,
  confidence grade and the main caveat in words.
- `zones.png`: per-robot seconds in each zone for auto and each of the six teleop shifts. In qm31
  the overlay shows both hub arrows in auto and shifts 1 and 6, only red in shifts 2 and 4, only
  blue in shifts 3 and 5 (an observation from this match's data).

Distances and zone times agree with `robot_summary.csv` (distance = smoothed speed integrated above
0.15 m/s).

## Shots and fuel: method in brief

- **Shots** (`shots.py` docstring): moving yellow pixels are linked into image tracks, each track is fitted
  in 3D as a ballistic flight launched from one of the six tracked robots, a human player behind the
  alliance wall at the outpost, or the hub itself (balls falling out); a flight whose descent passes the
  robot's own hub opening is `own_hub`. A launch is attributed only when one robot explains it clearly
  better than the others; otherwise `candidates` lists the robots that fit about equally well.
- **Fuel** (`fuel.py` docstring has the exact model): each unit increase of an alliance's fuel counter is
  shared among the alliance's robots and its human player in proportion to their detected own-hub
  launches in the plausible launch window, weighted by the lag distribution between a launch and the
  counter increase. The lag is a gamma distribution fitted on the whole match (median 2.73 s, 5-95%
  1.5-4.6 s, window 1.1-5.7 s; about 1 s of flight plus the hub's own counting delay); per-robot,
  per-distance and flight-time-aligned variants did not fit better. Balls with no evidence in their
  window are `unattributed` (1 red ball in qm31). Balls are handed out as integers so every frame and
  period sums exactly. Balls the counter already shows before the first tracked frame (match start) count as
  an increase at that frame (since 2026-12-05; before, 2026onwat qm46 and sf12m1, each with one ball counted
  0.2-0.3 s before the detected match start, failed the conservation check in `fuel.run`). The range (`fuel_low`, `fuel_high`) is the min/max over named alternative
  assumptions, each computed in full: raw detected rates; per-robot or per-stream-density efficiency;
  R2/B3 launches real; unassigned launches ignored; lag -/+0.5 s; teleop human-player launches given to
  the robot nearest the outpost. The best estimate uses one efficiency per alliance (per-robot efficiency
  lost in blocked cross-validation on the counter and matched the eye checks worst), R2/B3 launches
  treated as false (hand-label precision 0/4 and 1/8), candidates split, the fitted lag.
- Periods in `robot_fuel.csv` are by estimated launch time (auto includes the disabled transition, which
  matches the official auto fuel); `fuel_timeline.csv` is cumulative in counter time.
- "Wasted" hub launches: own-hub launches whose expected counting time falls when the hub cannot count
  (arrow off for more than the 2.8 s counting tail measured on the counter). Launches whose balls would
  be counted after the buzzer are listed separately (`after_buzzer_hub_launches`).

## data/ layout

`data` and `.venv` are symlinks to `data.nosync` and `.venv.nosync`, so iCloud does not sync them.

```
data/videos/<match>.webm         input video
data/out/<match>/                stage outputs (table above) and the hand-made inputs
                                 landmarks.json, bumper_reads.json, identity_review.json
data/work/<match>/overlay/       ground truth and debug crops for the score-bar reader
data/work/<match>/field/         calibration crops
data/work/<match>/detect/        hand labels (train_labels*, eval_labels*), YOLO dataset, training run
data/work/<match>/track/         caches (end frame, appearance features), debug sheets
data/work/<match>/render/        scratch for the review outputs (snap.py: compose single frames)
data/work/<match>/shots/         shot-detector labels (truth.json), evaluation and debug images
data/work/<match>/fuel/          eye checks of two-shooter windows (eye_checks.json, composite.py,
                                 eye_*.png), snap_fuel.py (frames with shooting markers and fuel)
data/work/models/                detector weights (robot_pose.pt is the one detect.py loads)
```

## Running a new match

For another match from the same venue, camera position and broadcast graphic (as qm27 was):

1. Put the video at `data/videos/<match>.webm` (any frame rate; it is read from the file).
2. Write `data/out/<match>/match.json`. From The Blue Alliance (needs the read key in `.tba_key`):
   `uv run python -m frc_tracker.tba match-input 2026onham2 qm28` writes `event_key`, `teams` and `official`
   (an existing file is only compared with TBA and given missing keys, never overwritten); add
   `calibration_from` (and `slot_teams` if needed) by hand. By hand instead (~5 min; copy `data/out/qm27/match.json`):
   - `teams`: `{"red": [...], "blue": [...]}` from the schedule. Required in practice: the score-bar OCR
     of team numbers is only cross-checked against it (a mismatch is printed and recorded as
     `teams_check` in `overlay_summary.json`).
   - `official`: the results-screen fuel, `{"red": {"auto": .., "teleop": ..}, "blue": {...}}`, read by eye
     from the end of the video. Optional; without it the bar-vs-official note in the fuel report is skipped.
   - `event_key`: the TBA event key (e.g. `"2026onham2"`). Optional; read only by the dashboard export (TBA
     links, official result and per-period fuel). The TBA match key is `<event_key>_<match folder>`.
   - `youtube_id`, `youtube_offset_s`: optional, read only by the dashboard export. By default the dashboard
     plays the match's TBA video whose YouTube title contains "Full Field"; `youtube_id` overrides that choice,
     `youtube_offset_s` (seconds, default 0) is added when the YouTube upload is not the same cut as the local
     video (YouTube time = local video time + offset). See `dashboard/README.md`.
   - `calibration_from`: a match filmed from the same camera position (e.g. `"qm31"`). `run` reuses that
     calibration only if the hub AprilTags land within 2 px of their projections and the image shift is
     under 1 px (shift measured on match-time frames once the overlay stage has run, else on the first ~12 s
     of video; see the batch calibration notes below), and writes `calibration_overlay.png` to look at; otherwise it stops and the camera needs
     its own landmark picks (see below). Manual check: look at the overlay (~1 min).
3. `uv run frc-tracker run <match>`. The first run has no team identities.
4. Bumper reads into `data/out/<match>/bumper_reads.json` (the main manual cost, ~30 min for qm27):
   read the default crop sheets (`uv run python -m frc_tracker.track_identity --match <match> --crops`;
   about half the crops are legible), re-run `frc-tracker track <match> --force`, look at
   `identity_sheet.png` and at crops of each slot along the match for swaps, and add a read or two
   just after each swap. qm27 ended with 88 reads (42 distinct reading moments); a study re-running the
   tracker with subsets found, with the v1 detector (`data/work/qm27/track/minreads/minreads.json`), one
   read per moment (42) reproduced every track while 12-25 well-spread reads left 5-16% of some robot's
   frames different; with the v2 detector (`data/work/qm27/track/minreads_v2/minreads.json`) 30 reads one
   per 20 s reproduced every track, 42 (one per moment) left at most 1.7%, first+last read per robot (12)
   at most 2.6%, 16-25 thinned reads 6.5-9% for the worst robot, one read per robot 25%. "Different from
   the all-reads run" is not "wrong": the all-reads v2 run still has two identity errors (Known limits).
5. `frc-tracker shots|fuel|render <match> --force` (stage skipping does not notice the new tracks).
6. Optional validation inputs: `data/work/<match>/overlay/ground_truth.json` (hand-read bar values,
   `overlay_eval.py`), `data/work/<match>/detect/eval_labels.json` (hand-marked robots, `detect_eval.py`),
   `data/work/<match>/shots/truth.json` (labelled 1 s clips; without it `LOWPREC` cannot flag robots
   whose detected launches are unreliable) and `data/work/<match>/fuel/eye_checks.json` (eye-judged
   two-shooter splits).

## A new match or a new event

The code runs on any match video with the same broadcast layout, but several inputs were made by
hand from qm31 only (qm27 reused all of them except the detector, which is now trained on both; see the
qm27 notes in `data/work/qm27/`):

- **Score bar**: region rectangles and digit templates (`overlay.py`, `overlay_templates.py`) come
  from this one video. A different broadcast graphic or resolution needs new rectangles and
  templates; check a new match against a few hand-read frames (`overlay_eval.py`). The team-number
  templates had no '9' until qm27's team glyphs were added (`TEAM_SOURCES` in `overlay_templates.py`);
  a team number with a digit never seen before can still be misread, which the `teams` cross-check in
  `match.json` reports.
- **Detector**: trained on hand-labelled/hand-checked qm31 and qm27 frames (one venue, one camera).
  Another venue, lighting or camera needs new labels and training ("Adding a new match's frames to
  training" above); evaluate with `detect_eval.py` on frames not used for training.
- **Calibration**: landmarks are per camera position. A moved camera or another venue needs new
  picks in `landmarks.json` (`field_landmarks.py`), then
  `uv run python -m frc_tracker.field --match <id>`; check `calibration_overlay.png`.
- **Team identities**: the tracker needs team numbers read by a person from bumpers into
  `data/out/<match>/bumper_reads.json` (crops: `uv run python -m frc_tracker.track_identity --match
  <id> --crops`). Without it the tracks have no team numbers (labels show the slot, e.g. `R1`).
  Check `identity_sheet.png` and `track_report.json` afterwards. Opt-in alternative: automatic reads
  ("Automatic team identification (opt-in)" below), with `identity.json` saying which alliances a person should check.
- **Shots**: colour thresholds, the human-player and hub-exit hypotheses and the outpost positions are
  tuned on qm31. Label a few one-second clips into `data/work/<match>/shots/truth.json` (format and
  aids in that folder) so `shots_report.json` measures precision per robot; without labels the fuel
  stage cannot tell which robots' launches are unreliable (`LOWPREC`) and keeps all of them.
- **Fuel**: the lag kernel, efficiencies and counting tail are refitted per match from the counter.
  The results-screen fuel (used for the bar-vs-official gap note) is `official` in
  `data/out/<match>/match.json`; without it the note is skipped. Eye checks of
  two-shooter windows (`data/work/<match>/fuel/eye_checks.json`) are optional; without them that
  validation is reported as unavailable.

## Running a whole event

`frc_tracker/batch.py` runs every stage over many matches, unattended and resumable (no review videos, no
bumper reads, so tracks are labelled by slot R1..B3). Videos are read in place from the NAS archive
(`<nas>/<event_key> - <name>/<tba_match_key>.<ext>`; `--nas`, `FRC_NAS_DIR`, or the PC/Mac mount found first).
Nothing is written to the NAS. Teams and official fuel come from the cached `data/tba/` files; no network, no TBA key.

```bash
uv run python -m frc_tracker.batch prepare 2026onham --quals-only    # match.json per video (fills missing keys only)
uv run python -m frc_tracker.batch run 2026onham --quals-only        # all stages; re-run to resume / retry
uv run python -m frc_tracker.batch status 2026onham                  # verdicts and timings
uv run python -m frc_tracker.batch approve-calibration 2026onham_qm40   # after looking at a new camera position
uv run python -m frc_tracker.batch approve-calibration 2026onham_qm40 --by "Claude (main session, delegated by the owner)"
```

`approve-calibration --by "<text>"` records who looked at the fit (`calibration_batch.json` `approved_by`, default
`"person"`; approvals from before 2026-12-05 read as `"person"`). It is carried into the root's entry in `cameras.json`
(`approved_by`) and into every reusing match's `status.json` (`info.calibration.root_approved_by`), so a report can
tell a fit checked by the owner from one checked by an agent the owner delegated the review to.

- Match ids are full TBA keys (`2026onham_qm22`). `--matches a b c` runs a list; `--until STAGE` stops early;
  `--from STAGE` / `--force` re-run on purpose. On the Mac use `--workers 1`.
  - `--until calibration` runs only precheck, overlay and the calibration decision (CPU only; with `CPU_ONLY=1` on the
    PC no GPU is touched). Matches end `incomplete:detect` (flag "calibration root ... needs review" when their root is
    an unapproved automatic fit), `needs_calibration`, `layout_unsupported` or `no_bar`; a later run without `--until`
    continues with detect (precheck/overlay/calibration are done and skipped).
  - Downstream re-runs (fixed 2026-12-05): the post stages (track ... trim) run in one task, and the list is built
    in order counting the stages already in it as run (`Runner.post_todo`). Before, each stage was asked on its own,
    so after a re-decided calibration of a complete match track and shots re-ran but fuel, figures, export and trim
    were skipped as done (worked around with a second `--from fuel` pass). `--dry-run` lists stages the same way.
  - `calibration_from` in `match.json` (fixed 2026-12-05): set after every calibration decision to the match whose
    calibration was reused (= `calibration.json` `reused_from`), removed when the match gets its own automatic fit; a
    different earlier value moves to `calibration_from_before`. Before, it was only added when missing, so after a
    re-decision it could name an old root (it is also the first reuse candidate on `--redo-calibration` and what
    `frc-tracker run` reuses when `calibration.json` is missing). `calibration.json` `reused_from` stays the authority.
- Calibration: a calibrated match of the same event is reused when its check passes (hub tags within
  2 px, image shift under 1 px); otherwise a fresh automatic calibration is made, flagged
  `needs_calibration_review` until a person checks `calibration_overlay.png` and runs `approve-calibration`.
  Since 2026-12-05 (`data/work/calibration_fix_20261205/`):
  - Reuse candidates are the trusted roots first (hand fits and approved automatic fits; `calibration_from` first
    among them, then nearest in match order), then the unapproved automatic fits, up to `--max-reuse-candidates`
    (every trusted root is always tried). Before, the nearest passing root won whatever its kind, so 2026onwat
    qm7-14 took qm6's unapproved fit although the hand fit qm22 passed too.
  - An automatic calibration is pinned to the event's trusted fit when there is one (the nearest hand fit, else
    the nearest approved fit): the camera mount is fixed within an event, so the camera centre, lens distortion,
    aspect and principal point are held and only the aim (rotation) and the focal length (zoom) are fitted
    (`landmarks.json` `pin`, `calibration.json` `pinned_to`). On 2026onwat (pinned to qm22) the 18 automatic fits
    land on qm22's camera; qm1-6 (same view) reproduce qm22 to 0.1-0.3 px.
  - Without a trusted fit (the first fit of an event) `field_landmarks.build_auto` searches the camera position:
    on a grid of camera y/z, rotation and focal come from the tags with the centre held, and each cell is scored by
    how many line-trace samples (rails, far floor edge, centre line) lie within 1 px of the projected lines; the
    best distinct cells are refined (lens first held rectilinear, then free under a weak rectilinear prior,
    `fit_prior: "rectilinear"`), and the hypothesis with the most aligned samples wins (`auto_log` lists all).
    The old focal scan picked f~1300 on 2026onwat's coplanar hub tags (tags 2, 11, 21 all at one height), which
    gave the 15-17 m, 5 m-high cameras with a strong fisheye lens. A first fit still needs a person to look at
    the overlay and approve it, after which the event's later automatic fits are pinned to it.
  - Every new fit goes through `field.check_camera` before `calibration.json` is written: plausible camera height,
    distance, focal, aspect, principal point and residual, at least half the field in view, and a one-to-one
    field-to-image mapping (lens polynomial increasing up to the widest field angle + 0.05 rad, round trip within
    1 cm, finite 1-px neighbours). A refused fit writes `calibration_refused.json` (with the overlay) and no
    `calibration.json`; the batch then tries the first-fit path (when the pinned fit was refused, its record is kept
    as `calibration_refused_pinned.json`), and when every try is refused it renames `landmarks.json` to
    `landmarks_refused.json` and sets verdict `needs_calibration` with the reasons. 2026onwat qm52's old fit is such a
    camera (lens turning back at 0.66 rad inside the view); it gave the tracker NaN costs ("`c` must be a
    one-dimensional array of finite numbers"). `track` now refuses a calibration that fails the mapping checks
    with a readable message, and `field.reuse_check` refuses such a source.
  The image shift is the phase correlation of a median of up to 40 frames from match time (match start to end
  from the overlay stage) against the source's `reference_field.png` (a median over the source video: the whole
  video for hand fits, match time for automatic fits). Until 2026-12-05 it used the first ~12 s of the video,
  which refused 2026onwat qm1-31 (camera tilted up at the stands before the match; tags within 0.3 px, "shift"
  250 px). Without a match period it still uses the first 12 sampled frames; `shift_measured_on` in the check
  says which. The test applies whatever the correlation response, so a weak peak can only refuse a reuse.
  `--max-auto-calibrations N` (default 6) caps fresh fits per event; an event whose camera is re-aimed often
  needs more (2026onwat needed 18).
  `--no-auto-calibration` stops such matches instead (verdict `needs_calibration`).
- One detection process (model loaded once) plus `--workers` CPU processes (default 3).
- Per match: `data/out/<match>/status.json` (stage status, seconds, traceback tail, metrics). Per event in
  `data/work/batch/events/<event>/`: `status.jsonl`, `status.csv`, `cameras.json` (matches sharing a camera
  position), `batch.log`. Per-match logs: `data/work/<match>/batch/log.txt`.
- Verdicts: `ok_no_identity`, `needs_calibration_review`, `needs_calibration`, `layout_unsupported` (no split
  field view), `no_bar` (no score bar, so no match period), `failed:<stage>`, `interrupted:<stage>` (the
  batch was stopped during it; re-run to resume), `incomplete:<stage>`; with `--identity` also `ok_auto_identity`
  and `needs_identity_check` (see "Automatic team identification" below).
- Calibration reuse ignores a hub tag seen in fewer than 3 of the sampled frames (`field.REUSE_MIN_TAG_FRAMES`;
  one stray detection 250 px off had refused 2026onham_qm14, whose camera had not moved).
- Overlay timing without the transition graphic: when the timer goes from the auto countdown straight into the
  running teleop countdown (no 0:00 / static 2:20 read; 2026onham qm2, qm32, qm47), teleop start comes from the
  median of the first 10 teleop countdown changes (value v first shown at frame f -> f - (140 - v) s; they must
  agree within 2 s), auto end from the last auto countdown change, and match end from the countdown as usual;
  `overlay_summary.json` then has `teleop_start_note`. Matches that read normally are unaffected (byte-identical
  `overlay.csv` and summary on five McMaster matches).
- `--trim light` (default) stores `identity_sheet` as JPEG and removes tracker scratch; `appearance.npz` is kept.
- Dashboard JSON is exported per match into `data/dashboard/` of the machine running it (`FRC_DASH_DIR`
  redirects it; `--no-export` skips it).
- `FRC_OUT_DIR`, `FRC_WORK_DIR` and `FRC_VIDEO_DIR` redirect the output, work and local video folders.

### Faster shots stage (opt-in)

Off by default (the Mac and any run without these variables use the original code). The stage reads them itself,
so the batch runner passes them through unchanged (set them in the environment of `batch run`):

- `FRC_SHOTS_FAST=1` (= `fit,batch,link,prefetch,cc`; or a comma list of those and `blobs`; `frc_tracker.shots --fast`
  sets it):
  `fit` solves all launch hypotheses of a track in one stacked least-squares call with the normal equations built
  from per-point sums (`shots_fastfit.py`), `batch` fits all tracks of the match in stacked batches after linking,
  `link` is an array version of the track linker, `prefetch` decodes the video in a background thread. Same model
  and decisions: on qm31 and 2026onham_qm22 every shots and fuel output file is byte-identical to the original
  path (Mac and PC; `data/work/gpuport/results.txt`). PC, one worker: qm31 156 -> 46 s, 2026onham_qm22 106 -> 37 s;
  Mac qm31 149 -> 36 s. Peak memory ~0.6 GB (0.4 GB before).
- `FRC_SHOTS_DEVICE=cuda` (PC only, with `FRC_SHOTS_FAST`): the batched fits run on the GPU with torch (float64;
  outputs still byte-identical; PC 35 / 32 s, ~1.9 GiB VRAM, ~2 GB RAM). With `blobs` named in `FRC_SHOTS_FAST` the
  moving-yellow masks run there too (`shots_gpu.py`, bit-identical masks) but that measured no faster.
  `torch-cpu` runs the torch code on the CPU (testing). `FRC_SHOTS_GPU_ROWPOINTS` / `FRC_SHOTS_GPU_BATCH` size the
  GPU work per call.
- `FRC_OVERLAY_FAST=1`: the score-bar reader reuses the previous result when a region's pixels are byte-identical
  to the previous frame's (common in H.264 files, rare in AV1); outputs identical.

### Automatic team identification (opt-in)

Off by default: without `FRC_IDENTITY_AUTO` nothing changes (with the edited code and the option off, qm31's
`tracks.csv`, `identities.json` and `robot_summary.csv` are byte-identical to `data/out/qm31`, Mac and PC). It needs
the optional dependency `transformers` (`uv sync --extra identity`; the Mac's normal install does not have it) and,
in practice, a CUDA/ROCm GPU; the model (`microsoft/trocr-large-str`, ~2.4 GB) comes from the Hugging Face cache
(`HF_HOME`). Inference only, a pretrained model; nothing is trained.

Reader "version C" switches (2026-12-09, off by default; details in the `identity.py` docstring):
`FRC_IDENTITY_ADAPTER=<checkpoint>` loads the fine-tuned low-rank adapter of experiment 4
(`data/work/identity_models/ft_legible_r8_ckpt_step003200.pt`) on top of the pretrained recogniser, and
`FRC_IDENTITY_ENDVIEW=1` adds reads from the two end-camera views (`identity_endview.py`; they are tied to robots
through a previous run's tracks, `FRC_IDENTITY_ENDVIEW_TRACKS=<out root>`, default the match's own `tracks.csv`).
The site was re-run with both on (margin 10, few4, `FRC_IDENTITY_FAST=0`) on 2026-12-09:
`data/work/site_rerun_readerC_20261209/` (report, how to switch back).

```bash
FRC_IDENTITY_AUTO=1 uv run frc-tracker run <match>         # identify runs before track; track uses the reads
uv run frc-tracker identify <match> [--force]              # the reading stage alone -> auto_reads.json
uv run frc-tracker track <match> --force --auto-identity   # (= FRC_IDENTITY_AUTO=1 for this command)
```

- `identify` (`identity.py`): crops of every detection with conf >= 0.3 on every 10th match frame; windows of the
  bumper band; for each window the recogniser's log-probability of each of the match's six team numbers (closed
  set, teams from `overlay_summary.json`, i.e. `match.json` / the schedule); minus each number's median over the
  match; best window per crop; margin = best minus second best of the crop's alliance. Crops with margin >= 10 are
  automatic reads in `data/out/<match>/auto_reads.json` (frame, bumper point, team, margin; marked automatic);
  every scored crop is in `auto_read_scores.csv`; raw window scores in `data/work/<match>/identity/window_scores.npz`.
  It never writes `bumper_reads.json`.
- `track` with the option on: automatic reads become constraints like hand reads; hand reads win where both exist
  (an automatic read is dropped on a tracklet that has a hand read, or when a hand read puts the same team on an
  overlapping tracklet). Slots still unnamed after elimination get a **vote fill**: confident crops (margin >= 4)
  along each slot vote, and the assignment of the remaining teams with most votes wins. `identities.json` methods:
  `bumper_read` (hand), `auto_read`, `elimination`, `fill`. `identity.json` (new, only with the option) lists per
  slot how it was named, its confident reads, conflicting automatic reads and crop votes, and per alliance whether a
  person should check it (`needs_check`, reasons): >= 2 robots with < 5 confident reads, a slot named by
  elimination or fill, a fill margin < 5 votes, or a slot with >= 2 automatic reads of another team.
- Appearance with automatic identity (since 2026-12-04, `FRC_IDENTITY_APP`, default `q95`): the stitcher's colour
  cost compares each tracklet with the reference histogram of every team that has reads; a team without reads has
  no reference and gets a fixed distance. That distance was the 75th percentile of the read tracklets' distances to
  their own team, so any tracklet that looked less like its read team than one read tracklet in four already does
  was cheaper on the unread team, by more than the motion cost of breaking continuity. In 2026onham_qm22 this moved
  11 s of 11428's track onto 1114 (elimination, 0 reads) where they pass 1 m apart. Now the 95th percentile: an
  unread team takes a tracklet on appearance only when it is less like the read team than 95 % of read tracklets
  are like their own. Hand-read runs keep the 75th percentile (identity off: qm31 outputs byte-identical). Checks
  (`data/work/identity_build/swapfix_results.txt`): qm27 / qm31 with hand reads hidden 0.910 / 0.944 unchanged;
  McMaster 57: 11 slot labels change, eye-checked: same robot-to-team naming or a removed swap (qm18, qm57), one
  fill coin flip (qm14, flagged before and after).
- Settings: `FRC_IDENTITY_WINDOWS` (`all` = band + 8 windows, the prototype's and the default; `few4` = 4 windows,
  44% of the GPU work, recommended for whole events, see below), `FRC_IDENTITY_STEP` (10), `FRC_IDENTITY_MARGIN`
  (10), `FRC_IDENTITY_FILL_MARGIN` (4), `FRC_IDENTITY_MIN_BOX_W` / `FRC_IDENTITY_MAX_OVERLAP` (skip small /
  overlapped boxes; off), `FRC_IDENTITY_DEVICE`, `FRC_IDENTITY_BATCH` (48), `FRC_IDENTITY_MODEL`; same names as
  flags of `python -m frc_tracker.identity`.
- Speed settings (study 2026-12-04, `data/work/identity_build/speed_results.txt`; both off in the code):
  `FRC_IDENTITY_FAST=1` gives the decoder each image's encoder states once instead of a copy per candidate team
  (the cross-attention of the six candidates is computed together; the same maths, FP16 rounding only): on
  McMaster qm3-qm12 (295 W cap) identify 873 -> 647 s (median 89 -> 68 s per match), peak VRAM 2.4 -> 1.7 GiB;
  `tracks.csv` byte-identical to the few4 result on all 10 (and qm20 / qm48; qm27 / qm31 hand-read agreement
  unchanged); 2 of ~4,000 reads moved across the margin-10 line (FP16), so the code default stays off and the batch
  runner turns it on. `FRC_IDENTITY_CASCADE=P:T` (e.g. `30:4`) reads every
  P-th frame first and then only the step-10 crops next to a pass-1 crop with margin >= T (same alliance, box IoU
  >= `FRC_IDENTITY_CASCADE_IOU`, 0.2); with FAST, qm3-qm12 in 399 s (median 41 s), but it loses reads exactly where a robot is hard
  to read, and the eye checks found tracks swapped that the reference had right and that were not flagged, so it
  is not recommended. Fewer frames (step 20 / 15), fewer windows, no 3x upscale and the smaller `trocr-base-str`
  reader were measured and rejected for the same reason or for changed reads.
- Measured (PC GPU, `data/work/identity_build/results.txt`): with the hand reads hidden, worst robot's share of
  frames agreeing with the hand-read tracks qm27 0.910, qm31 0.944 (the prototype's numbers; no reads at all: 0.47 /
  0.81); with hand reads and automatic reads together 0.997 / 0.991 (hand reads alone 1.000). Reads with margin
  >= 10: 146 / 120 per match, 1 wrong against the hand reference. Robots that are never read (qm31: 1114, 610, 340)
  are named by elimination or the fill. Cost per match: `all` ~150-170 s of GPU, `few4` ~65-90 s, ~5 GB VRAM.
  McMaster qualifications (57 matches, `few4`): 87% of slots named from automatic reads, 10% by elimination, 4%
  by the fill; 40% of alliances flagged for a person (50% in the 18 calibration-review matches; calibration does not
  enter the reading); median 40 confident reads per robot, 13% of robots never read; GPU ~88 s per match.
- Dashboard: the export copies `identity.json` into `meta.json` (`robots[slot].identity_reads`, `identity_check`);
  the page shows team numbers instead of R1-R3 / B1-B3, marks automatic reads "A" and elimination / fill / flagged
  alliance identities "?" (unconfirmed), and shows "team unknown" for a slot with no team (`dashboard/README.md`).
  Exported this way: 2026onham_qm22 (same six teams as the prototype's eye check; both alliances flagged) and
  2026onwat_qm22 (not identified confidently: only 5409 and 11227 hold up to an eye check; all marked unconfirmed).
- Batch runner: `batch run ... --identity` (or `FRC_IDENTITY_AUTO=1` in its environment) adds an `identify` stage
  between `detect` and `track`, run in the same long-lived GPU process right after that match's detection (the
  reader stays loaded next to the detector); `FRC_IDENTITY_WINDOWS` defaults to `few4` there, `FRC_IDENTITY_FAST`
  to 1 (since 2026-12-04; set it to 0 for the old path) and `HF_HUB_OFFLINE` to 1. A failed identify stops the match (`failed:identify`; track never runs on hand reads only by accident).
  Verdicts from `identity.json`: `ok_auto_identity`, or `needs_identity_check` with the alliance reasons as flags
  (`ok` when hand reads named all six slots); `needs_calibration_review` still takes precedence. `status.json` gets
  `info.identity` (reads, windows, GPU time, peak VRAM, per-slot `named_by` / confident reads, per-alliance reasons);
  `status.csv` gets `s_identify`, `identity_verdict`, `auto_reads`, `min_slot_reads`, `named_by` (e.g. `AAEAAF`,
  H/A/E/F = hand read / automatic read / elimination / fill), only when some match ran it. `--trim` keeps
  `auto_reads.json` and `auto_read_scores.csv`; `--trim max` drops `window_scores.npz`. Without the switch the batch
  and its outputs are as before (checked: verdicts, `status.csv`, `status.jsonl` identical for all 60 McMaster
  matches). On the PC: `IDENTITY=1 ./run_batch.sh <unit> ...` uses `~/frc-train/identity/venv` (transformers on the
  same ROCm torch) and the offline model cache `~/frc-train/identity/hf`.

## Known limits

- Robots near the near guardrail are often hidden behind people standing at the field edge; their
  positions are then coasted.
- Coasted positions (`status = coasted`) are estimates from the smoother across detection gaps (up
  to ~8 s during qm31), not observations; the review video draws them hollow/dashed.
- When robots touch, the detector often draws one box around two robots; the video then shows that
  box for one of them (qm27 frames 2605-2688: one box over 1229 and 4678 at the blue hub, so 1229's
  launches there are left ambiguous).
- Very low-confidence detections (conf < 0.05) on people at the field edge can capture a coasting
  track: in qm31 at frames 4188-4262 R3 (610) was put on the red human player, and about 15 of the
  human player's throws were credited to 610.
- Identity still depends on bumper reads: with v2 and qm27's unchanged 88 reads, 340 is tracked as R3
  6135 in auto (frames ~312-481; "340" is legible on its bumper at frame 395) and B1 2609's track
  follows 1229 at frames 1740-1950. One added read at each place would likely fix them.
- Alliance fuel totals are exact (score bar); per-robot fuel is an estimate with a range. Its accuracy
  depends on the shot detector: when two partners shoot together the split follows their detected
  launch counts, and a robot whose stream is undercounted (R1's dense streams, ~0.4 of balls detected
  in one hand-counted clip) can lose balls to a partner shooting at the same time.
- Passes are essentially not detected (0 of 4 labelled pass clips); `pass` rows in `launches.csv` are
  unreliable in existence, launcher and landing zone.
- Robots defending or pushing next to a hub get false launches (balls bouncing off or falling out of the
  hub): in qm31 R2 and B3; the fuel stage treats their hub launches as false in the best estimate.
- Human-player launches are inferred from where a flight starts; the red outpost is in the corner
  where R1/R3 shoot, so some teleop "human player" balls (qm31 with v2: red 8, blue 17) may be robot fuel
  (this is one of the named alternatives in the range); the reverse also happens (610 above).
- The score bar stops counting at the buzzer: the official totals are higher than the bar by 16 (red)
  and 21 (blue). Those balls are not attributed to anyone.
- Score-bar points other than fuel (e.g. climbing) are not split per robot.
- Tracks start at match start; the 2 s pre-roll of the video shows no robots.
- The accuracy figures above are measured on qm31 (and, for the detector, qm27) only: one venue, one camera.

## License

MIT. See [LICENSE](LICENSE).
