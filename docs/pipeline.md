# Running the pipeline: detailed reference

This is the running reference for the `frc_vision_scout` package: commands, per-match inputs, output files, the
detector, the shots and fuel method, the batch runner for whole events, and the known limits. For what the project
is, start at the [README](../README.md); for how the parts fit together, see [architecture.md](architecture.md);
for robot identity, see [identity.md](identity.md).

This page grew out of the original README, written when the project was a prototype on two development matches
(`qm31` and `qm27`, from an offseason event that is no longer on the site). Measurements quoted under "Measured
accuracy" are from those two matches unless a section says otherwise.

## The broadcast frame

The pipeline reads FRC "Full Field" broadcast videos at 1920x1080 (frame rate read per match from the file; `qm31`
is 30 fps, `qm27` 29.97 fps): a wide field camera in rows 0-539, the two end-camera hub close-ups below it, and
the score bar drawn over the bottom half (diagram in [architecture.md](architecture.md#the-broadcast-frame)).
Rectangles are in `src/frc_vision_scout/config.py`. The batch runner's `precheck` stage refuses videos that do not have
this split layout or a score bar (verdicts `layout_unsupported`, `no_bar`).

**Composite layouts** (`layout.COMPOSITES`; experiment 48). The 2026 Championship (Houston) broadcasts are one
composite: the field camera fills rows 0-~702, a stone strip, two side views and a division banner sit below, and
the score bar is the small bar moved 900 rows up with blue on the left. `precheck` recognises it from the bar alone
when no split field view is found (layout `cmp2026`; its side views have a [section of their own](#side-views-of-the-houston-and-california-layout-frc_side_views-on-by-default)) and every stage reads frames through
`layout.normalise`. Its field camera sits on the scoring-table side (y < 0 in the field frame, the other side from
every Ontario camera): the automatic fit's line set, camera search grid, detection band, robots check and hub
constraint follow the camera's side (`field_landmarks.camera_side`). For these matches only, `check_camera` takes a
pixel aspect up to |log| 0.06 (`field.COMPOSITE_LIMITS`) and a refused first fit is tried once more with a lens that
may not fold back inside the field (`batch.NOFOLD_TRY`, `field.AUTO_PRIOR_RECT_NOFOLD`). Quals use a wide view and
playoffs a zoomed view of the same mount, so each is its own calibration root.

### The layouts that are known

`precheck` finds the layout and writes it to `match.json` `broadcast`; `layout.normalise` then redraws every frame into the split layout, so all pixels in the
output files are those of the redrawn frame. The names are those of `layout.COMPOSITES`.

| Layout | Used by (2026) | Bar | Alliance or side views |
|---|---|---|---|
| split (nothing in `match.json`) | Ontario | small, at the bottom | the two alliance views below the field |
| bar along the top (`large_top`) | Durham's last qualification matches and playoffs | large, squeezed, at the top | the alliance views at the usual place, nothing drawn over them |
| full-frame camera (`small` or `large` bar) | some matches of Durham and Humber, Kentwood | at the bottom | none |
| `cmp2026` | Houston, the California events, Utah, Israel, Tallahassee, South Florida, Rocket City | small, at the top, blue on the left | two [side views](#side-views-of-the-houston-and-california-layout-frc_side_views-on-by-default) below the field |
| `cmp2026_full` | single matches of the same events | the same | switched off |
| `cmp2026_red_left` | St. Louis, Turkey's regionals | small, at the top, red on the left | two side views below the field, read only where `match.json` names their place; without them `cmp2026_red_left_full` |
| `large_low_views` | Chesapeake | large, at the bottom | the alliance views above the field, cut to their upper 335 rows; put back below it, and a robot cut off at the last of them counts as cut. Until 27 Dec 2026 the bumper reader left out everything below the event's name in them (83 to 92% of the robot boxes there), so matches read before that have hardly any numbers from these views |
| `large_low_strip` | Wisconsin (not on the site) | large, at the bottom | two side views and a logo above the field, not read |
| `large_full_top` | Cabarrus; UNC Asheville and Mid-Atlantic with another field window | large, at the top | none |
| `large_top_short` | Indiana | large, at the top, blue on the left | two side views below the field, not read |
| `chezy_split` | Chezy Champs (an [off-season event](#off-season-events-since-1-jan-2027)) | its own (`seasons/y2026/chezy_bar.py`): over the field camera's picture, red on the left | the two alliance views below the field, without their upper 107 rows |
| `large_top_stone` | the divisions of Michigan's state championship (Apollo's screen is close to it) | large, at the top | two low cameras below the field, not read |

- **A field picture of fewer rows** than the window of 540 (`field_rows`) leaves the rest of the window black.
  A strip at the top can use `"field_y0": 0`. The batch check does not require a split at row 540 for either explicit row range.
- **A taller field picture** (necmp1 and necmp2) uses `field_tall` in the match's `broadcast` settings. Enter the
  measured rows by hand. For example, `{"field_tall": [75, 825], "bar": "large"}` selects rows 75 through 824.
  The range must span 541 to 1080 rows inside the 1920 × 1080 frame. After masking the bar, `normalise` shrinks the
  picture equally in both directions to 540 rows and centres it between black margins. Calibration, detections,
  tracks and shots use these canonical pixels. The dashboard converts them back to video pixels.
  Leave `field_y0` at zero and omit `field_rows`, `side_place`, `views_*` and `later`. Alliance and side views are
  off, and the shot finder reads no extra rows above the window.
- **Automatic recognition of a short field layout** needs one line in `COMPOSITES` and one in `STRIPS` (the coloured strip beside the field picture that tells it from others). Its side
  views are read only when [`side_place`](#side-views-elsewhere-broadcastside_place-in-matchjson) says where they are.
- **A broadcast that changes its layout during the match** is entered by hand: `"later": {"from_frame": ..., "field_dy": ..., "views": false}` in `broadcast`. `layout_change.py`
  warns of it for every match whose camera is fitted anew. A word in `broadcast` that the program does not know stops the match with its name ([seasons.md](seasons.md#a-new-season-step-by-step)).
- **Videos of 1280 x 720** (Israel) are enlarged to 1920 x 1080 as they are opened (`video.open_video`), so everything after that sees one size.

### Interlaced pictures (`FRC_DEINTERLACE`, on by default since 23 Dec 2026)

Some broadcasts weave a camera's two half pictures into one frame of a normal video: the even rows show one instant, the odd rows the next. Everything that moves is then
striped, and a number on a moving bumper cannot be read. `interlace.py` finds this per match and per picture part (field camera, alliance views) and undoes it in every frame, before any
stage sees it (`video._iter_raw`, `video.read_frame`). It keeps the even rows as they are and replaces an odd row only where the picture is striped, so still things keep their full height.
Other matches get their frames untouched, the same array. `FRC_DEINTERLACE=0` switches it off.

- **How it is found:** the comb of the moving places (`view_balls.row_comb`) on 14 pairs of frames, once per match (3 s), kept in `data/work/<match>/interlace.json` with the rows measured (another layout: measured again). Over 1.0 is woven.
- **Who has it** (one match of each of 21 events, experiment 101): Curie 1.5 to 2.1 in both parts; all others 0.54 or less, but for the field cameras of McMaster, Waterloo and Niagara,
  0.65 to 0.75. Those were woven and then scaled, so the rows no longer separate. ffmpeg's `idet` calls them interlaced too, but undoing it there (bwdif) changed nothing for the better:
  accepted reads 650 to 631 and 925 to 914, confirmed names 84.8 to 87.6 % and 88.9 to 89.3 %. They are left as they are.
- **Cost:** about 13 ms a frame and pass on four threads of an M-series Mac, only where it is undone. The pass for the score bar reads the frames as broadcast.

### Uneven recordings (`FRC_PICTURE_TIMES`, on by default since 28 Dec 2026)

Some broadcasts were recorded by a machine that could not keep up. The file has a steady rate, but some of its pictures are the one before once more, and at other places a picture is left
out. A ball in flight then seems to stop and to jump, and most of its flights are not found. `picture_times.py` finds the true time of every picture and `video.py` reads, for each analysis
frame, the file's picture nearest to that frame's time. Every stage gets the same pictures, and frame numbers keep their meaning (time = frame / FPS).

- **How it is found:** the change between neighbouring pictures is none for a repeated one, the usual one for the next and about twice that where one is left out. The steps are found for
  the whole video at once, under the condition that the count stays within six pictures of the file's clock. Three pieces of 8 s are measured first (3 to 5 s of work). Only when more than
  15% of the steps between analysis frames are wrong in at least two of the three is the whole video measured (about 30 s). The answer is kept in `data/work/<match>/picture_times.json`.
- **What stays as it was:** an even recording is read at every k-th frame as before, and so is a match whose robots were detected before this existed, because its boxes belong to those
  pictures. An interlaced video is left alone too: undoing it needs the file's own neighbours. `FRC_PICTURE_TIMES=0` switches it off.
- **Proof:** on three even videos (30 pictures a second, and two of 60 with every picture doubled) the old and the new code read the same pictures.
- **What it does** (four matches of the NE District Greater Boston Event, where 34 to 51% of the steps were wrong; the present fuel split in both runs): the fuel that no robot gets falls from
  328 to 211 of 2,310. In qualification 74, run from the detection on, the counted scoring attempts rise from 522 to 615, while boxes, positions (5 mm apart in the median), headings and jitter stay the same.
- **Where it does not help enough:** in two of three matches with a scorer known from the pictures the added autonomous fuel goes to that robot (qualification 49: 125 from 1 to 30;
  13: 2713 from 18 to 38). In qualification 1 it does not: 125 falls from 20 to 3, because hardly any attempts were seen (about 15 for 70 fuel) and the robot is out of sight from 16 s
  on. In qualification 74 two partners scored, and three slightly different timings divided
  their fuel 28 / 38, 13 / 47 and 0 / 63 (1 / 0 without the fix). Such a split is a guess, so an uneven recording still
  needs a look where much autonomous fuel has no robot.
- **Not solved:** where a picture was left out, the nearest one is still up to one file picture off its time. Using the exact times in the
  flight calculation as well has not been tried. Events that were on the site before keep their numbers until they are processed again.

## Setup

- Python 3.12 with [uv](https://docs.astral.sh/uv/): `uv sync` installs the `frc-vision-scout` command.
- `ffmpeg` on the `PATH` for `render` (review videos). `ffprobe`, if present, is used by the dashboard export to
  read a video's frame rate from its header.
- Automatic team identification reads bumpers with `data/work/models/small_bumper_reader.pt` when that file is there
  ([identity.md](identity.md#the-small-reader-experiment-106-25-dec-2026)). Without it, it needs the optional `transformers` dependency (`uv sync --extra identity`), the
  `microsoft/trocr-large-str` model in the Hugging Face cache (`HF_HOME`; about 2.4 GB), and in practice a CUDA or
  ROCm GPU.
- The trained models are not in the repository. One command downloads them from Hugging Face into `data/work/models/`, where every stage looks for them ([models.md](models.md));
  `detect` loads `robot_pose.pt` there.
- The Blue Alliance read key goes in `.tba_key` in the project root (git-ignored). It is only needed by
  `frc_vision_scout.tba` and the dashboard export; the batch runner works from the cached TBA files in `data/tba/`.

## Running one match

```sh
uv sync                                         # installs the frc-vision-scout command
uv run frc-vision-scout run qm31                # all stages; stages whose outputs exist are skipped
uv run frc-vision-scout render qm31 --force     # re-render review.mp4 and figures
uv run frc-vision-scout render qm31 --force --no-video          # figures only
uv run frc-vision-scout render qm31 --start 3150 --preview 10   # 10 s preview -> review_preview.mp4
uv run frc-vision-scout fuel qm31 --force       # per-robot fuel estimates (CSVs only, a few seconds)
uv run frc-vision-scout --help
```

`run <match>` executes overlay, detect, track, shots, fuel, render (with `FRC_IDENTITY_AUTO=1` or `--auto-identity`,
`identify` runs between detect and track). A stage whose outputs all exist is skipped unless `--force`; once a stage
has run, every later stage runs too. Each stage can also be run alone (`frc-vision-scout
overlay|detect|identify|track|shots|fuel|render <match> [--force]`) or as a module
(`uv run python -m frc_vision_scout.<module> --match <match>`).

Stage skipping looks only at whether a stage's outputs exist: after re-running one stage with `--force`, re-run the
later stages with `--force` too.

The video is looked up as `data/videos/<match>.webm`, `.mp4`, `.mkv` or `.mov` (first that exists), else, for a
full TBA match key such as `2026onwat_qm27`, in the NAS archive named by `FRC_NAS_DIR`.

Calibration is not part of `run`. If `data/out/<match>/calibration.json` is missing, `run` reuses the calibration
of the match named by `calibration_from` in `match.json` after checking it against this video, or stops with a
message.

## Stages and outputs

| Stage | Module | Input | Output (`data/out/<match>/`) |
|---|---|---|---|
| Score bar | `overlay.py` | video | `overlay.csv` (per frame: timer, scores, fuel counters and targets, shift k/6 and countdown, hub arrows, phase), `overlay_summary.json` (match start, auto end, teleop start, match end frames) |
| Calibration (per camera position) | `field.py`, `field_landmarks.py` | video, `landmarks.json` | `calibration.json`, `calibration_overlay.png`, `calibration_topdown.png`, `field_diagram.png` |
| Detection | `detect.py` (+ `detect_train.py`, `detect_eval.py`) | video, `data/work/models/robot_pose.pt` | `detections.csv` (box, alliance, confidence, bumper-centre point per detection) |
| Identity (opt-in) | `identity.py`, `identity_small.py` or the large text model, `identity_endview.py` | video, detections, overlay summary | `auto_reads.json`, `auto_read_scores.csv` |
| Tracking | `track.py` (+ `track_milp.py`, `track_identity.py`, `track_appearance.py`, `track_report.py`) | detections, calibration, overlay summary, `bumper_reads.json` and/or `auto_reads.json` | `tracks.csv` (six rows per frame: slot, team, field x/y in metres, speed, image point, matched box, `detected`/`coasted`, zone), `identities.json`, `identity.json` (with automatic identity), `identity_sheet.png`, `robot_summary.csv`, `track_report.json` |
| Shots | `shots.py` (+ `shots_detect.py`, `shots_fit.py`, `shots_fastfit.py`, `shots_gpu.py`, `shots_verify.py`) | video, calibration, tracks, overlay summary | `launches.csv` (one row per detected ball flight: launch frame, launcher slot or candidates, target `own_hub` / `pass` / `unknown` after the own-zone rule, `target_fit` before it, `target_rule`, fit), `shooting.csv` (six rows per frame: shooting flag, launch rates), `shots_summary.csv`, `shots_report.json` |
| Fuel | `fuel.py` (+ `fuel_validate.py`, `fuel_plot.py`) | overlay, launches, shooting, tracks, robot summary | `fuel_timeline.csv`, `fuel_alliance_timeline.csv` (counter = robots + human player + unattributed), `robot_fuel.csv` (robot x period), `alliance_fuel.csv`, `scouting_summary.csv` / `.md` (one row per team), `fuel_report.json`, `fuel.png` |
| Review | `render.py` | tracks, overlay, video (+ shooting and fuel outputs) | `review.mp4`, `paths.png`, `heatmaps.png`, `zones.png` |
| Dashboard export | `dashboard_export.py` | the files above | `data/dashboard/<match>/meta.json`, `frames.json` (see [dashboard/README.md](../dashboard/README.md)) |

The modules of the stages Shots and Fuel are 2026's own and lie in `src/frc_vision_scout/seasons/y2026/` ([seasons.md](seasons.md)). `python -m frc_vision_scout.fuel` and the
other old names go on working.

Display units: everything people read (review video, figure titles, `scouting_summary.md`, the dashboard) shows
speeds in ft/s and distances in feet; data files, the tracker and the field model stay in metres (conversion in
`src/frc_vision_scout/units.py` and `dashboard/js/data.js` only).

Field coordinates are the WPILib blue-origin frame: x = 0 at the blue alliance wall, +x toward red (54.3 ft,
16.541 m), y = 0 at the far guardrail (scoring-table side), 26.5 ft (8.069 m) at the near guardrail. Top-down
figures are drawn as the camera sees the field: red end on the left, far side at the top.

## Per-match inputs: `match.json`

Each match folder `data/out/<match>/` can hold a `match.json`. The batch runner writes it (`batch prepare`); for a
single match it can come from The Blue Alliance:

```sh
uv run python -m frc_vision_scout.tba match-input <event_key> <short match key>   # e.g. 2026onwat qm27
```

This writes `event_key`, `teams` and `official` (an existing file is only compared with TBA and given missing keys,
never overwritten). Keys:

- `teams`: `{"red": [...], "blue": [...]}` from the schedule. The score-bar reading of team numbers is only a
  cross-check against it (a mismatch is recorded as `teams_check` in `overlay_summary.json`).
- `official`: results-screen fuel per alliance and period. Optional; without it the bar-against-official note in
  the fuel report is skipped.
- `event_key`: the TBA event key. Read by the dashboard export (links, official result, per-period fuel) and by the
  off-season filter.
- `youtube_id`, `youtube_offset_s`: optional, dashboard only. By default the dashboard plays the TBA video whose
  YouTube title contains "Full Field"; `youtube_id` overrides that choice, and `youtube_offset_s` (seconds, default
  0) is added when the YouTube upload is not the same cut as the local file.
- `calibration_from`: a match filmed from the same camera position. `run` reuses that calibration only if the hub
  AprilTags land within 2 px of their projections and the image shift is under 1 px, and writes
  `calibration_overlay.png` to look at; otherwise it stops and the camera needs its own fit.
- `broadcast`: only for a broadcast layout other than the standard one, for example
  `{"field_y0": 250, "bar": "small", "bar_swap": false, "end_views": false}`. `field_y0` is the first row of the
  field camera's 540-row window; `bar` is `small`, `large` or `large_top`. The batch check writes it when it
  recognises such a layout; every stage then reads frames redrawn into the standard layout (`layout.py`). With the bar along
  the top and `end_views` true (`layout.open_end_views`; Durham's qm52 to qm56 and playoffs) the two alliance views lie at
  the standard place with nothing drawn over them. Every stage that looks at them (view pass, bumper reader, headings, shot
  counter) reads them as broadcast, and their cameras count as the event's standard ones. On five such matches (experiment 104)
  all ten cameras were placed; bumper reads rose from 441 to 634 a match, unknown names fell from 12% to 7% of robot time and robots
  unseen for more than a second from 3.7% to 2.8%. In two of the five the counter found only about half of the blue scoring
  attempts (pale balls before lamps and a white screen), so fuel per robot is unsure there although its range looks narrow.
- To add Durham's 22 full-picture matches (qm21 to qm43 without qm35) and qm17, qm53, run them in schedule order after qm2 to qm20 and with
  `--max-auto-calibrations 99` (the batch stops at six automatic camera fits an event). Their names rest on the visual matcher, which
  needs the photos of the earlier matches: with none it named nobody, with photos of five Durham matches it was sure for 92%, 36% and
  66% of robot time in three of them (not checked against the bumpers, which cannot be read there).
- `slot_teams`: optional, fixes which team is R1..B3. Without it slots follow start positions, which can swap two
  slots when two robots start level.
- `detect_band`: optional `[y0, y1]`, the image rows the detector scans (see "Detector").
- `view_places`: optional, `{"blue": [x, y, z], "red": [x, y, z]}` in metres: where an event's alliance cameras stand, when they stay in one place and are only turned
  ([below](#placing-the-alliance-view-cameras-frc_views_tags-auto-by-default)).
- `also_worn`: off-season matches only, entered by hand: `[{"team": 9990, "number": 7520, "why": ..., "checked_by": ...}]`, a listed robot that carries another
  number on some sides of its bumper. Crops that say the number speak for the team, from the reading of the numbers on (`offseason.count_worn`). A number that is part of a
  listed one, or one digit from it, is refused. The reading notes the entries it used; after a later change the match stops and
  says that the bumpers must be read again (`offseason.worn_when_read`).
- `no_picture`: stretches without a usable field picture, and `steadied`: stretches in which the picture was moved and has been laid back
  ([below](#broadcast-stalls-frc_stall_cut-on-by-default-since-21-dec-2026)).

## Calibration

The camera model is a Kannala-Brandt fisheye with a 6-DoF pose, fitted by robust least squares to field features
with known 3D positions (hub AprilTag corners, wall tags, tower uprights, guardrail top rails, floor edges and the
centre line). Pixel picks live in `data/out/<match>/landmarks.json`.

- Hand fit of a new camera position: pick landmarks into `landmarks.json` (`field_landmarks.py`), then
  `uv run python -m frc_vision_scout.field --match <id>`, and look at `calibration_overlay.png`.
- Reuse for the same camera: `calibration_from` in `match.json`, or
  `uv run python -m frc_vision_scout.field --match <id> --reuse-from <match>`.
- Automatic fits are made by the batch runner (below).

Measured on `qm31` (hand fit): 171 landmark constraints (26 points, 145 line samples); held-out (leave-one-out)
error RMS 0.84 px (max 3.3 px), about 1.4 in (0.035 m) on the field (far half 2.0 in, near half 0.6 in). The
architecture page records hand-picked fits at 0.7 to 0.8 px residual.

## Detector

`data/work/models/robot_pose.pt` is version 4 (installed 2026-12-22, experiments 83, 84 and 88): the same recipe as
version 3, trained again from the COCO weights on version 3's tiles, 2,400 tiles from 400 frames of hard moments (labels
by a Claude agent) and 6,017 tiles from six simulated matches: 12,917 training pictures. Over ten whole
matches robots went unseen for 562 s against 777 s with version 3 (-28%), and positions filled in between boxes fell 21%.
Most of the gain is at the provincials (-45% unseen); at five district matches it was -4%. It draws about twice as many
false boxes on single frames (59 against 27 on 372 frames), which did not turn into tracks. The owner marked 60 blind
cases, with all 8 check cases right: none of version 4's 8 boxes used by the tracker was "no robot", and over 12 place and name cases version 4 was
right 5 times, version 3 three times and 4 were undecided. Name confidence at the time: confirmed 2,093 against 1,969 s,
unknown 4,470 against 4,178 s. Which version made the matches on the site
is in the [status page](status.md); version 3 is kept as `robot_pose_v3.pt`.

Version 3 (installed 2026-12-04) is YOLO11s-pose from the COCO weights, two
classes (red robot, blue robot) and one keypoint at the bumper-ring centre, trained 30 epochs on the Mac
(about 3.5 h). Training set: 4,740 tiles of 640x320 px from the two development matches plus about 140 to 150
hand-labelled frames from each of eight more venues. Run at the native pixel scale (image size 1920) on a band of
the field view, with a confidence threshold of 0.01 on purpose: the tracker knows how many robots to expect (six,
or five when a team did not show up).

On a frozen test set of 143 frames and 664 robots (three venues held out of training entirely), at confidence 0.3
(source: the architecture page):

| | v2 recall | v3 recall | v2 precision | v3 precision |
|---|---|---|---|---|
| Held-out venues | 0.384 | 0.832 | 0.876 | 0.856 |
| Training venues | 0.610 | 0.921 | 0.851 | 0.919 |
| Development match `qm27` | 0.912 | 0.962 | 0.960 | 0.962 |
| Development match `qm31` | 0.874 | 0.930 | 0.949 | 0.930 |

Frames with all six robots detected over a whole match rose from 6.7% to 51.0% at McMaster and from 1.1% to 44.6%
at Humber.

Speed: about 31 ms per frame on the Mac (160 to 210 s per match); on the Linux PC's GPU, after tuning, 15.3 s per
match for one match and a median of 16 to 20 s per match inside whole-event runs.

- Band: optional `"detect_band": [y0, y1]` in `match.json` sets the rows; without it the default rows 176-496 are
  used, unless `--band-from-calibration` (or `FRC_DETECT_BAND=calibration`, the batch runner's default) derives the
  rows from the match's calibration (`detect.band_rows`).
- Device and speed options (`--device`, `--fast`, `--cudnn`, `--half`, `--batch`, `--prefetch`, or the
  `FRC_DETECT_*` variables; see `detect.py`) only change behaviour on a CUDA/ROCm GPU; on a Mac the
  finder runs as in the next point, or with MPS, batch 8 and FP32.
- **On a Mac the finder runs on the Neural Engine** (default since 2 Jan 2027; `FRC_NEURAL_ENGINE=0` or `off` is the way back to PyTorch on
  the graphics part). It needs `coremltools`, which `uv sync` installs on a Mac; without it one line in the log says so and PyTorch runs. Linux and
  `--device cpu` are not touched. The photo matcher has its own switch below. The networks for the robots' angles run on the Mac's graphics
  (MPS) too: with `FRC_ONE_PASS=1` in the detector's process, as before; in a run without it since 2 Jan 2027 (before, on the processor, about 20 s more for one match).
  `--detect-device cpu` keeps both on the processor. The number reader keeps its usual device.
  Each field band or pair of alliance views goes to Core ML one picture at a time: larger batches have silently given wrong answers. Decoding and
  suppression run in full precision on the processor. The first use builds a program for each picture size (a few seconds) under `FRC_NEURAL_CACHE`
  (default `WORK_DIR/neural_engine`) from the selected weights; the cache key holds their checksum, the size, software versions and export format.
  Each load checks the files and compares the outputs, strong boxes and bumper points with PyTorch on three pictures of the match. Those often show
  no robot yet, so the first three pictures with robots are compared too (until then also every 30th picture), and later every 1,000th. Wrong
  numbers or another robot (missing, extra, other colour, elsewhere) turn the option off for that detector at once, and the batch is done again with
  PyTorch. Where the same robot's strong box only moved by a few pixels, or a box of 0.3 to 0.4 is in only one of the two, the next picture is compared
  too, and the third such picture among the last 20 compared turns it off. Each picture size is counted for itself, on through the matches of one run: a
  size with under 1,000 pictures in a match may pass that match without a comparison. (Until 2 Jan 2027 the first was enough, and one box stopped it early in `2026cancmp_qm31`.) Each match's `status.json` has `neural_engine` in the `detect`
  result: pictures by size, and the reason of a refusal; `check_event.py` calls an event made both ways a fault. Remove a damaged cache entry before
  trying again.

  Measured on a base M4 Mac mini, 1 Jan 2027, whole matches, one after the other on a quiet machine (agent checks, no person). To save memory the PyTorch
  finder ran two pictures at a time (usual: 8) and the matcher and the number reader in small batches too, so an ordinary run may gain a somewhat
  other share. Of the 140 s at California about 15 s are in steps this does not touch.

  | Match (layout) | Finder step | Whole match | Scoring attempts, all robots | Fuel of one robot, largest change |
  |---|---|---|---|---|
  | `2026micmp2_qm10` (one field camera), two runs each | 221 -> 104 s | 400 -> 289 s | 1,014 -> 1,010 | 2 |
  | `2026cancmp_qm31` (side views) | 250 -> 133 s | 482 -> 342 s | 1,203 -> 1,203 | 2 |
  | `2026onwat_qm22` (end views) | 308 -> 131 s | 478 -> 292 s | 319 -> 306 | 1 |

  All 18 names were the same. Robots in sight stood at the same place (median difference under 0.01 ft). Differences are in moments
  without a sighting: one path of 1.5 s was filled in differently (417 ft driven in place of 400), and a robot that was seen for less than a second of
  the match got another guessed path. That path also explains nearly all of the attempts missing at Waterloo: it ran near the other alliance's wall,
  where such a robot competes for their fuel (a weakness of the counter, not of the finder). Every robot's attempts stayed inside the range it
  is shown with; the largest change was 32 -> 25.
  The same run repeated gives the same numbers. The results are not those of PyTorch to the last digit, so do not make half an event each way.
- Two GPU runs of the same match differ in the fourth decimal of about 0.3% of confidence values; compare runs from
  the same detections when byte-identical outputs matter.
- Older weights are kept beside it as `robot_pose_v3.pt`, `robot_pose_v2.pt` and `robot_pose_v1.pt`. To go back, copy one to
  `robot_pose.pt` and re-run `detect` and later stages with `--force`.
- **Weights per broadcast layout** (`detect.LAYOUT_WEIGHTS`; experiment 49). A 2026 Championship (`cmp2026`
  composite, with either alliance on the left) match loads `data/work/models/robot_pose_cmp2026.pt`; every other match, Ontario
  included, keeps `robot_pose.pt`. If the file is missing, the match's `detect` stage fails and says so (since 2 Jan 2027; before, it went on with
  `robot_pose.pt` and a printed note). `FRC_DETECT_LAYOUT_WEIGHTS=off` turns the per-layout choice off, on purpose. `check_event.py` calls a match
  whose finder is not its layout's a fault. `batch` keeps one loaded detector per
  weights file. The exp49 weights were trained from the COCO weights on the v3 tiles plus 3,120 Houston tiles
  (labels by a Claude agent, not a person). On 22 held-out Houston matches, recall at confidence 0.3 rose from 0.77 to
  0.93. They are slightly below v3 on Ontario validation (box mAP50 0.942 vs 0.947), so they are for the
  Championship layout only.

**The finder on every 2nd picture** was tried on 2 January 2027 and is not in the code. The boxes of the pictures left out were drawn in between. On 8 real matches on
an AMD card, with bumper numbers, matcher and everything after them made anew, the network took 7 s less a match, but the finder step took 1 s longer: reading
the video is then what everything waits for. All 48 robots kept their numbers and, where both runs saw them, nearly always their places. But the fuel of 6 of 47 robots moved by
more than 5, once by 57, while the same match run twice with every picture gives the same files. Drawn boxes are also no sightings: a robot seen only in a picture
left out is gone, and numbers would be read from boxes nobody saw.

### Adding a match's frames to training

1. Run the pipeline on the match with the current detector, including identities.
2. Blind evaluation labels first: pick about 24 to 36 frames spread over the match and label every robot into
   `data/work/<match>/detect/eval_labels.json` before training.
3. Pick training frames at least 47 frames from every evaluation frame, favouring what the detector gets wrong
   (near side, occlusion, crowds, wrong alliance, people). Pseudo-label them from `tracks.csv` matched boxes, then
   check every frame on gridded crops and fix boxes, alliances and missing robots
   (`data/work/<match>/detect/train_labels_src.py`). Do not train on unchecked pseudo-labels.
4. `uv run python -m frc_vision_scout.detect_train background --match <match>` (if there is no `bg_full.png`), then
   `dataset` and `train` with `--base data/work/models/robot_pose.pt --no-install` (commands in the
   `detect_train.py` docstring).
5. `uv run python -m frc_vision_scout.detect_eval --compare old.pt new.pt` on every match's evaluation labels; install
   only if no match is worse.
6. Re-run `detect` and later stages with `--force` and re-check identities. The appearance cache
   (`data/work/<match>/track/appearance.npz`) is rebuilt automatically when it no longer matches the detections.

## Tracking

`track.py` turns detections into six tracks (three red, three blue) in field metres, or five when the no-show rule
below finds that a team did not play:

1. Bumper points are mapped to the field and moved 0.15 m (0.49 ft) directly away from the camera (the position
   offset correction below); off-carpet points, duplicates and fixed-pixel false positives are dropped.
2. Detections are linked into short, conservative tracklets that end wherever robots meet.
3. One integer program (`track_milp.py`) stitches tracklets into six chains, using motion, alliance colour, a
   colour-histogram appearance cost (`track_appearance.py`) and the team reads as strong evidence
   ([below](#reads-as-evidence-overlapping-pieces-a-softer-jump-limit-frc_track_relax-on-by-default-since-22-dec-2026)).
4. A Kalman filter and smoother in field metres fills gaps; frames with no assigned detection are `coasted`.

### Boxes with the wrong alliance colour (`box_colours.py`, a step of its own since 26 Dec 2026)

The detector gives every box an alliance colour, and only a robot of that colour can own the box. Bumpers that are almost black come out red: 67 was seen
94 % of the time in red and 50 % in blue at the Michigan DTE division, because a third of its blue matches lay in red boxes that no red robot could own.

`python -m frc_vision_scout.box_colours --match <match>,<match> [--dry | --undo]` finds such pieces in what a named match already has, without a new detection and
without a graphics card. The reader scores each crop against all six numbers of the match and keeps the scores (`window_scores.npz`). A piece of the detector counts as the
other colour when no number of its own colour was read on it, and either (`number`) a number of the other alliance was read on it twice, or once while three more
robots of the box's colour are in sight. The other alliance must be a robot short during 90 % of the piece, and a piece whose colour the detector is certain of must show three more robots
of that colour for a part of it: at the Texas Apollo division, with small numbers in a poor picture, the reader read a number of the wrong alliance twice on 4 robots of plainly the right colour
(none of the right pieces of three events is lost by this). Or (`full`) all three robots of that colour are in sight elsewhere, the other alliance is a robot short, and this match has a piece
found by `number`. "In sight elsewhere" means: each with its own number read; or tracked by the match's first pass on boxes that do not touch this one, but then the crops must point to
the number that `number` found. Without that condition 6 of 73 pieces were red robots behind a referee, who have a box on either side of them. It works both ways round.

Look at a sample of the pieces at every event before the step runs (`experiments/pc_rematch/colour_sheet.py`): at the Michigan Aptiv division 4 of 102 were wrong, three of them because another robot
stood beside the box and its number was in the crop. A piece the look refuses goes into `box_colours_not.json` in the match's folder (`{"refused": [[first frame, last frame]], "checked_by": ...}`,
the frames as `--dry` prints them) and keeps the detector's colour.

It writes `box_colours.json` into the match's folder: the pieces with their evidence and the rows of `detections.csv` with the colour that counts. `detections.csv` stays as it is;
`load_detections` gives the colours that count. The reads on these boxes are answered again. Afterwards the match has to run again from `track_noreads`, because the pass without names, the matcher's
pictures and the photo store are made from the old colours: `experiments/pc_rematch/box_colours.sh` does it for the matches of a finished event.

Measured on two events (all 187 matches; the turned pieces looked at in the video by an agent, not by a person):

| Event | Matches changed | Pieces | Boxes | Looked at | Right |
|---|---|---|---|---|---|
| Michigan, DTE | 14 of 94 | 122 (109 say 67, 3 say 3620, 5907 and 10633, 10 no number) | 13,173 | 72, all of `full` among them | 72 |
| Michigan, Consumers Energy | 6 of 93 | 30 (all 3656) | 4,352 | 30 | 30 |
| Texas, Apollo | 2 of 99 | 2 (5411 and 5572) | 155 | 2 | 2 |

All were blue robots in red boxes. What it cannot bring back are the moments in which the detector gives no box at all.

`experiments/pc_rematch/colour_check.py <data/out> <event>` is the check that shows such teams: the share of the match each team is seen, in red against in blue, beside the usual difference of
the event. It belongs to the checks of every event before it goes out.

### Off-season events (since 1 Jan 2027)

`config.OFFSEASON_EVENTS` names the off-season events that are used: Chezy Champs, the Indiana Robotics Invitational, STEMley Cup Championship, Overtime Sunday and the two days of
Robots@Mary Ward. Every other off-season or preseason event stays out. The list alone decides: no environment variable is needed, and `FRC_INCLUDE_OFFSEASON=1`, which lets in any event, should not
be used for them. An official match takes the same steps as before; `tests/test_offseason_events.py` holds that, and one finished match was run from the tracker to the export and the season
files with the code before and after: the same bytes but for times and paths.

At these events a bumper's colour is not always the alliance and its number is not always on the match's list. The rules are in `offseason.py`:

| | At an official event | At an off-season event |
|---|---|---|
| A robot in the other alliance's colour | `box_colours.py`, started by hand after a look at the pieces | it runs by itself at the end of the reading, and the matcher's steps run again when the boxes' colours are not the ones they went by (every pass notes which). Three more rules: `worn` (a team's number read three times or more in the match on boxes of the other colour, and in 80 % of all its reads, hardly a number of the box's own colour on them, and one more sign: the line-up, a fourth robot of the colour, or eight reads over 10 s), `start` (it stands in the line-up of the other alliance, one such robot at most on each half, it drives off or has the other alliance's number, and it is not read as its own colour twice or more on the piece that follows; not all six need be in sight), `same robot` (pieces nobody could read that go on where such a robot's piece ends, or whose poor crops lean clearly to its number). All pieces are turned together, so that one robot of each alliance in the other colour is found too; a piece after which its alliance would have a fourth robot in sight stays |
| Side-view boxes of that colour | as the detector says | they follow the turned robot; while the field camera does not see it, boxes of that colour in the side views are not used |
| A side view whose camera is knocked round during the match | its one camera fit is used | the view is left out of the tracks and of the scoring counter when less than 60 % of 100 boxes or more are near a robot of the field camera (`turned_away`; 2026onham2_qm8, red) |
| A number that is not on the list | the best of the listed ones, if the small reader's floor allows it | no read, when the number the reader reads freely is 10 clearer than every listed one, or 3 clearer and the reader is sure of it (one read in eight on ten real matches). A robot whose crops mostly say one and the same unlisted number, two digits or more from its team's, gets no name from its reads. The small bumper reader is required: the run stops without it |
| A robot without a read | the last number of its alliance (`elimination`) | the last number only when the other five robots of the match are certain: named by enough reads or by photos, without a doubt or a longer contradiction, and in sight for half the time this one is. It is given last of all, after the corrections by hand and the doubts; else no name, and the reason is `why_unnamed` in `identities.json` |
| A number one digit from the team's, on nobody's list | nothing | noted in `identities.json` (`also_read`) and in the log; the name stays |
| A track hardly on a robot | the no-show rule: no read at all, seen in under 35 % of the match and its alliance's three robots hardly ever seen together | the same first, and then `hardly_seen`: under 5 reads, seen in under 35 % of the match in any picture, and named (by reads in either picture or by photos) on pieces of under 15 % of it. An entry in `no_show_checks.json` (`doubtful`, `played`) wins. No name, and `doubtful`, so that its numbers stay out. After a look at the video, `no_show_checks.json` says more (did not play, or hidden), as at an official event |
| A vote of weak reads (`fill`) | the best of the numbers left | only when it is 5 votes ahead |
| A broadcast on which no hub tag can be read (2026cc) | no camera fit is reused, every match makes its own | the surroundings of the tags, where the earlier match's fit puts them, are looked for in both median pictures (`field.plates`): six alike at least, two on each half, none moved by more than 2 px, and the whole picture by no more than 1 px. That says the camera stood still, not that the fit is right, so the source must be a fit by hand or one that was looked at and approved (`field.looked_at`) |
| Demo numbers (9970 to 9999, "Off-Season Demo Team" in TBA) | as any team | another robot at every event: no photo of another event is used |
| Photos for the matcher | never from an off-season event | from any other event |
| A recording that goes on (Chezy Champs' run for up to ten minutes) | the clock and the counters of the whole video are read | only the first match and the 10 s after its buzzer; the results screen is looked for to the end of the video |

**In the site's files:** `offseason: true` in `meta.json`, in the matches and events of `index.json` and in the events of `season.json`; `unofficial_teams` (the demo numbers) in the events of
`index.json`; and per robot in `meta.json`, only where it holds: `bumper_colour` (the colour it wears, if not its alliance's and the pixels of the bumper show it: black and two-coloured bumpers get no note), `bumper_number` (the number on it, if another one), `not_official`
and `unnamed` (why it has no name). A wrong name on a robot's page is worse than none, so `bumper_number` takes a lot: 12 clear crops over 10 seconds, 70 % of all that say a number,
and two digits away from every listed number. On eight real matches the reader's free answers were nearly always a listed number misread, the same way again and again (3045 as 3642).

**In no number of the season:** an off-season match counts for its own event only. `season.json` has official events alone in `season`, and a team without an official match has `"season": null`.
Robot sizes, the site's counts and the ratings (EPA takes official event types only) leave these matches out as well.

**Camera fits:** the automatic first fit read only the four hub tags at the four Ontario events and was wrong at both end walls although its error was small, and at Chezy Champs it found too few tags to
begin. With the wall tags' centres in `landmark_picks.json` ([the rule](#the-first-fit-of-a-new-layout-or-camera-position-check-the-walls-rule-since-23-dec-2026)) all five sit right. Chezy's camera is turned a little
from match to match, so most of its matches need a fit of their own, held to the first one's camera position.

**A team's second robot** (`frc1114B`) keeps its letter in the TBA lists. The pipeline knows robots by whole numbers, so `batch prepare` stops at a match with one; give it a
number of its own in `match.json`.

**Chezy Champs' results screen** has a layout of its own, comes 37 s to more than 3 minutes after the buzzer and is read by `chezy_bar.read_screen`: both scores, the five rows that add up to them, and the
match at the foot. On the three matches tried its fuel is the official count (241 and 552, 543 and 573, 753 and 633), 1 to 27 above the bar, which leaves the screen 3 s after the buzzer.
In the playoffs the foot reads "Match 2 – Round 1 Upper" or "Final 1"; the number before the dash names the semifinal. Of 14 playoff screens each was taken for its own match
and for none of the event's other 85; the recording of semifinal 6 ends before its screen. A team with a yellow card has its number on yellow in the bar.

Tried on a real official match whose labels were changed as if robots wore the other colour: one robot, two of the same alliance, and one of each alliance. Where the numbers could be read,
97 to 100 % of their boxes came back, with the right names and the fuel on the right alliance. With the number made unreadable they stayed without a name.
**The first trial** (1 Jan 2027, 17 matches of the six events, checked against the video by an agent, not by a person): 9990 at 2026onsca1_qm13 wore red and played blue. It was tracked in 55 % of the
match without a name, and with the rules above in 88 % by its name; for 2 s another robot's name is still on it. 5032 at 2026onham2_qm16 stood behind the hub all match and now has no numbers.
A match whose recording shows another camera without a score bar until teleop (2026onham1_qm5) cannot be used: the match's start is read from the clock in auto.

### Broadcast stalls (`FRC_STALL_CUT`, on by default since 21 Dec 2026)

Some broadcasts freeze inside a match and then play on from a moment a few seconds before the one they froze on
(experiment 85: 27 of the 78 Waterloo matches, qm32-qm44 and the playoffs from sf3m1, about 20 s of extra video per
match; also matches of oncmp1, oncmp2, onham, onsca, onwel and onwin). Others freeze and resume where they stopped.
Those frames are not match time. `stalls.py` finds them from the score bar's clock (it goes up again, or holds one
value too long and then counts on) and the field camera's detections (a frozen picture gives the same boxes frame
after frame), and cuts `[s, e)`: frame `s - 1` and frame `e` show consecutive moments of the match. When the picture
still moves a little after the clock has stopped (it stutters before it stands still), the cut starts where the
replayed clock shows the live clock would have ticked on, not where the picture stood still. When the picture
goes back less than a second before a tick, the higher clock reading shows for only a few frames; that counts as
a rewind only after a long hold, with a frozen picture and replayed boxes that clearly match (2026oncmp2_qm46). When it goes back
less than a second and stays inside the same clock second, the clock never rises at all: the held clock then counts as a stall when the
replayed boxes match at the clock's own delay and clearly worse a few frames beside it (2026onwin sf1m1, sf3m1, sf4m1, sf12m1, qm46). The same test finds a replay behind a score bar that stood still (2026onham_qm32, qm33). In every stage
the cut frames are left out of match time: the tracker links, stitches and smooths on match frames (the frames on
either side of a cut are consecutive), launches in a cut are dropped, fuel runs on match frames, and robot distance,
speeds, zone seconds, seen shares, identity seconds, shooting seconds, period lengths and hub-active shares count only
match frames. Robots' names do not come from the cut frames either: no weak read, no matcher picture and no picture
for the event's photo store is taken there. Frame numbers stay video frames everywhere (the page seeks the video by frame); every per-frame file
and field holds the frame before the cut inside it (`tracks.csv` keeps six rows per video frame). `meta.json` gets
`broadcast_stalls` (the stalls, how they were found, `cuts`) and `match_window.cuts` / `match_s`.
`uv run python -m frc_vision_scout.stalls survey --root data/out --csv stalls.csv` lists them read only.

A stretch in which the camera's fit does not hold, such as a broadcast camera that still zooms in when the match starts (2026nytr_qm6), is entered by
hand in the match's `match.json`: `"no_picture": [{"frames": [first, end], "why": "...", "checked_by": "..."}]`. It stays match time, but the field camera's
detections and launches there are not used, so there are no positions, speeds or attempts from it. `meta.json` `broadcast_stalls` lists it with its reason.
A stretch of 5 seconds or more, at the start of a match of 2 seconds or more, also gets a sentence for the match page in the stall's `note` (a video that begins 2 to 10 seconds late gets the same one), shown beside the notes on gaps in the recording; `"page_note": "..."` in the
entry gives the sentence itself. Fuel scored while no picture is shown goes to no robot. The same entry serves a black or broken picture anywhere in the match.
When the field is first shown more than half a second after the match start, because of such a stretch or because the video begins late, the auto view gives
no starting place (`start.not_shown_s` says how long), and the pages say so:
the first place seen later is not where a robot started. A video that begins within the first two seconds counts as well (27 Dec 2026): until then
its first frame was taken for the match start, up to 1.8 s late. On 26 Dec 2026 this took the starting places out of 21 Ontario matches whose video begins 1.9 to 4.2 s
into the match (Durham qualifications 29, 30, 33, 38, 39 and 42; Humber 19, 23, 24, 26, 28 and 31 to 40); nothing else in them changed. Look for these stretches before an event is detected (`experiments/pc_rematch/view_right.py`).
The same holds for a first place on the other alliance's half of the field (`start.other_half`, 29 Dec 2026): every robot starts on its own side, so such a
place is an estimate for a robot not seen yet, or another robot or thing taken for this one. The path stays as it was tracked.
`FRC_STALL_CUT=0` turns the rule off (every stage as before). One known gap, left as is: the batch's per-match
detection statistics in `status.json` (`detections`, `per_match_frame_conf_ge_0.3`, ...) still count the whole
match window, cut frames included; its tracking statistics leave the cuts out. These are run diagnostics, not records.

**A part of the match of which more than half was not shown is not known, not 0** (`not_shown.py`, 26 Dec 2026). At 2026txcmp2_qm6 the main camera was black for the
first 44 s, and all six robots stood in the tables with 0 fuel in auto (officially 42 and 97), which then counted in their averages. The parts are auto, the
transition, the four shifts and the end game. One counts as not shown when more than half of it is missing: because of the stretches above, because the
video begins later, or because the recording lacks it (at 2026alhu_qm11 14.6 of auto's 20 s: what was scored in the rest is no auto figure). The exporter then

- sets every number of the six robots for that part to null (fuel, attempts, passes, seconds), with `"not_shown": true` on the row, and the sums that need it
  too: teleop when a shift is missing, and everything counted over the whole match (fuel, attempts, distance, speeds, zones, grade) when any part is;
- gives no places where there was no picture: no position, path or heat; and for the whole part no zone seconds and no auto (`has_track` false,
  `start.not_shown_s`). A guess is no place; where the camera did see a robot, its place stays;
- writes `meta.json` `not_shown`: `{"rule", "periods", "shown_s"}`. The score bar, the official count and `alliance_fuel` stay: the fuel of that part has no source.

**In the season figures** a null is in no average, in no ranking and an empty field in the downloads. So a robot's auto average leaves out a match whose auto was not
shown, and its whole-match averages leave out a match with any part not shown; the parts that were shown still count where a figure is kept for auto and teleop apart.
`season.json` counts such matches of a team in `not_shown` (they are still in `n`), `season_matches.json` names the parts.

A part of which half or less is missing keeps its numbers: they are too low by what was not seen, and nothing says by how much. `python -m frc_vision_scout.not_shown` lists both
kinds. Of the 3,793 matches on the site that day none had a part with more than half missing; 130 had 140 parts of which 1.1 to 12.4 seconds are missing, 747 s
together. Most are ends that the recording skips (Windsor, Newton) and videos that begin late.

**Speeds keep the whole path; the distance says what it rests on** (`distance_seen.py`, 26 Dec 2026). `robot_summary` has two fields beside `distance_m`: `distance_seen_frac` (share of the
match time in which a camera saw the robot, side views included) and `distance_long_gap_frac` (share in gaps of more than 5 s, where the path is a guess); `season.json` has the mean of the
second as `dist_gap`. Matches exported before have neither; `python -m frc_vision_scout.distance_seen <folder> --match <id> --write` adds them from the stored frames.

Tried and dropped, do not try again: speeds from seen time only. 240 robots seen over 97 % of the match (six events) got the real gaps of badly seen ones (Vermont, Apollo, Asheville; 21 % cut,
smoothed again). Top speed, mean error and spread in ft/s: whole path -0.15 and 0.24, all gaps left out -0.59 and 0.58, straight lines over gaps of up to a second -0.24 and 0.44; average
speed -0.08 and 0.11, -0.22 and 0.25, -0.06 and 0.21. Robots are lost while they drive fast, so leaving gaps out makes them too slow. Wrong boxes and wrong joins were not part of the test.

**The field camera's picture moved for good inside a match** (another crop, or the camera was turned): the whole match has one camera fit, so after the move every
place would be feet off (99 pixels at 2026micmp1_qm35: 27 s of wrong positions). The mapping from the usual picture to the moved one is measured from still
points, the moved frames are laid back in a working copy of the video, and the match is measured from that copy. `match.json` keeps the mapping, so the copy can be
made again: `"steadied": [{"frames": [first, end], "usual_to_moved": [[...], [...], [...]], ...}]`, in pixels of the whole video picture. The page plays the original video;
the export puts points and boxes of those frames back to where they are in it (`dashboard_export.moved_picture`). Frames in which the camera is moving are "no picture".

**The field camera was turned back and forth by its operator** (2026arc_qm38: 80 s, up to 38 inches off on the floor): one mapping is not enough. The corners of the
field's tags are read in every frame, and with the lens of the match's own fit they give the camera's place (one for each stretch) and its turn (one for each
frame). Each pixel of the usual picture is followed to the floor and from there into the turned picture, so the frames of the turning itself are kept too. The entry
then holds `"rows"` (first row of the field camera's picture) and `"turned": {"camera": {...}, "place": [x, y, z], "turn": [[...], ...]}` instead of
`"usual_to_moved"`. The straightened picture is compared with the usual one on the field, without the tags; more than 2 pixels off, or blurred, stays "no picture".

**The end of the match.** The window ends at the first 0:00 of teleop, but never more than a second after the clock's last reading has run out: a
picture that freezes in the last seconds stands there until the recording jumps to a moment after the match, and 0:00 shows only then (29 matches of
Windsor ran 3 to 6 s too long). The frozen frames before the buzzer are match time without a picture ("unseen": no detections are used). The same
clock rule keeps auto from ending after teleop has begun (2026onham_qm37). Score bars stored before 23 Dec 2026 need no new reading: a batch run brings
`overlay.csv` and `overlay_summary.json` to these rules before it tracks a match (`overlay.recheck_end`); finished matches stay as they are.

**The start of the match** is one second before the clock first shows 0:19. Where that reading came in late, the whole countdown says so
(`overlay.start_by_countdown`, 2 Jan 2027): every change of the auto clock gives a start, and their median is taken when it is more than 0.2 s **earlier**. In 2026cc
qualification 34 nothing could be read until 0:19 was partly over (0.4 s late); nine recordings of 2026ontor begin 0.9 to 1.9 s into the match. Not when fewer than 6
changes were read or they disagree by more than 0.5 s (seconds missing in auto, a clock that ran unevenly): there the first change stands. Never later either: in 646 of 16,646 published
matches the median is more than 0.2 s later because the clock ran slowly, and their robots set off at the stored start like those of other matches. Never from a fixed time before teleop: the bar
takes 24.0 to 24.5 s from the start of auto to that of teleop at the season's events and 23.0 s at the off-season ones. 142 published matches would move, 129 of them by 0.3 s or more (81 of 2026mrcmp,
31 of 2026cc, 9 of 2026ontor). A batch run brings a stored score bar to the rule (`overlay.recheck_start`) before it detects or tracks the
match, and then runs the detector again, whose alliance views and headings are counted from the start. Without the video, and when a match only gets its fuel again, the
stored start stays; `match_start_note` in `overlay_summary.json` says where the rule set it.

**Records that stay short or long, rightly.** Where the recording skips the last seconds (0:13, then the field after the match; 52 matches of Windsor, 8 to
13 s) they are not on the video and the record is that much shorter. The first 63 or so
Newton matches of Houston 2026 last up to 174 s instead of 166 s, because the field's own clock ran unevenly there: single seconds of it took up to 1.5 s, others 0.7 s.
The picture is right (experiment 101, five matches): balls fall as fast per frame in a long clock second as in an ordinary one, no stretch is shown twice, the robots move until
the clock shows 0:00, and in the two matches where the end buzzer could be told apart in the sound, it comes as late. Never stretch or squeeze frame times to fit the clock: it would make speeds wrong.

### A score bar without the shift

Some broadcasts leave out the box under the clock with the shift ("3 / 6 :16"): four matches of McMaster and two of Durham. When not a single shift was read
in a match, `standstill.from_clock` takes the shifts from the match clock: they change at 2:10, 1:45, 1:20, 0:55 and 0:30. Which hub is active still comes from
the arrows shown on the bar, never from the clock. `overlay_summary.json` and `meta.json` then say `"shifts_from": "clock"`. A match with any shift read is left as it was.

### A score bar that stands still (`FRC_BAR_STANDSTILL`, on by default since Dec 2026)

Sometimes only the broadcast's graphic hangs: the clock, fuel, score and shift hold while the robots drive and score on, for 5 to 50 s,
then the bar catches up at once (up to 175 fuel in one frame). Seen on the pictures of McMaster 2026 (experiment 102). Taken as shown, all
that fuel went to whoever had fired in the last seconds, and a shift that began meanwhile seemed to begin at the thaw or was missing.

`standstill.py` finds it by the clock alone: it holds one value for over 2 s and has lost that time afterwards (after a frozen *video* it goes on
where it stopped). The fuel stage then works with a mended bar: the clock runs on, shifts begin where it has them, arrows are the shift's, and
the fuel of the catch-up goes to the attempts of the stretch by the usual delay, only while the hub counted. In three matches the clock thawed 3 to 8 s
before the fuel did, when that alliance's hub had long been off: such a jump is the catch-up too, and without attempts to go by it belongs to the last shift in which the hub was active. The bar's total never changes.
`overlay.csv` stays as read. The stage writes `bar_mended.json`, and the export takes the same bar from it (clock, fuel, shifts, the comparison
with the official count by period); `meta.json` `bar_standstills` and `fuel_report.json` `bar_standstill` name the stretches. A match where nothing was
caught up and no shift is affected stays byte for byte the same.

Against the official fuel by shift (The Blue Alliance) 40 matches at four events were off by 4,216 in all as shown and by 2,224 mended. On 21
simulated matches with the bar frozen twice, the error per robot (5.8 with a steady bar) went from 12.4 to 6.5 at 14 s and from 24.5 to 6.8 at 30 s,
the true value inside the range from 80% to 97% and from 58% to 95%. It happened in 19 of 56 matches at McMaster, 11 of 66 at Niagara, 6 of 77 at
Waterloo and 4 of 37 at Durham, and at none of nine other events, Half Moon Bay, Pinnacles and the Galileo division of Houston among them. `python -m frc_vision_scout.standstill <match> ...`
names the matches.

### Seconds missing from the recording (`FRC_CLOCK_GAP`, on by default since Dec 2026)

In some recordings a piece of the match is gone: from one frame to the next the clock loses more time than the video took, and the fuel jumps with it
(Southern California 2026: 39 to 47 s in four matches, up to 147 fuel for an alliance; at Windsor the last 4 to 13 s). Before, that fuel went to whoever fired beside
the gap: in 2026cascmp_qm103 all 95, so nothing looked wrong.

`clock_gap.py` finds a gap of 2.5 s or more by the clock alone, after the cuts for frozen and replayed video. The fuel stage then gives the jump's fuel to nobody
(it is "without a source"), lets no attempt and no throw from before the gap explain fuel after it, and leaves the jump out of the fitted delay and of the robots' ranges: they are the
ranges of the fuel that was seen. Nothing is made up for the missing time, so such a robot's numbers are short. `fuel_report.json` and `meta.json` name the gaps in
`clock_gaps` (first frame after it, clock before and after, seconds, fuel per alliance), in `meta.json` with a sentence for the page in `note`. A match without a gap stays
byte for byte the same. `check_event.py` reports a gap in the middle of a match as a fault when it is over 10 s: decide whether the match can stay. At the buzzer it is
only a look, because the last seconds are missing at whole events. It reads the clock itself, so it also finds the gaps of matches made before this rule.

### Checks on a finished event (since 28 Dec 2026)

Before an event goes on the site, a script compares the score bar's clock with the time of the video in every match, which finds recordings that run
at double speed, unmarked cuts and recordings that end before the match does. When more than 8% of an event's fuel is given to nobody, the cause has
to be found first (for example fuel that leaves the picture, or pale fuel), and where it is the picture, the match's page says so.

### The results screen (`FRC_RESULTS_SCREEN`, on by default since Dec 2026)

The score bar stops at 0:00, but fuel on its way still counts: about 9 an alliance on average, up to 47 at Houston. From 12 to 25 s after the buzzer the
broadcast shows the results with AUTO FUEL and TELEOP FUEL; their sum is the count that stands (experiment 108). `results_screen.py` reads it at the end of
the overlay stage from the last part of the video, as broadcast, five pictures a second until two in a row say the same, into `results_screen.json`.

A screen counts only when it is fully shown, both columns add up to the big score, the line at the top names this match, its auto fuel is within 5 of the
bar's and its total is not below the bar's. Otherwise the match stays as it is and `fuel_report.json` / `meta.json` `results_screen` say why.
The Turkish screen (YAKIT, KULE, "Sıralama 11 / 51", "Maç 4") is read like the English one. One column may show the score 0 with fuel in its rows: a red card in
the playoffs takes the score, not the fuel (2026tuhc_sf9m1); the other column still has to add up. At 2026tuhc 64 of 66 videos show the screen, and all 128
alliance totals read from it are exactly the official count.

The fuel stage adds what is missing in the 3 s after the end, where the attempts made before the buzzer should have counted by the usual delay, so the
split between robots treats it like any other fuel. Nothing after the buzzer enters tracks, times or attempts; the page shows the addition in the closing
step. When the bar was lost earlier (it hung to the end, or the number could not be read) the time from there on is filled the same way. More than 60 fuel
without such a loss is not taken. When the bar stood still across the end of auto, the screen's auto fuel says how much of the catch-up was auto.

On 2,025 matches of 23 events 1,898 show the screen (Windsor's videos end too early: 8 of 81). Of the 3,778 sums read from matches that were not replayed
3,777 are exactly the official count. Bar and official count were 8.6 fuel apart per alliance and are 0.5 now; more than 30 apart were 139 alliances, now 6
without a screen. No total got worse. On 21 simulated matches that end early, the error in how a robot's tail was given out is 0.16 fuel, against 0.74 when it is
shared by each robot's total.

When the scoreboard itself falls back and stays there (2026oncmp1_qm1: 68 and 80 fuel, then 0 to the end) and no results screen helps, the match has no
final fuel: `meta.final` is null for the alliance, and its robots' fuel is left out of the tables (`"fuel_not_known": true`), but for auto when that was over
before. Attempts, distance and the rest stay. So it enters no average.

`python -m frc_vision_scout.results_screen <match> ...` reads it again from the video. Finished matches need no video when the screens were read beforehand:
`refuel.py --screens <folder>`.

### The video of a replayed play (`right_play.py`)

A match that was played again has the official result of one play; the video may show the other. The bar then differs from the official count from auto on,
and the results screen in the video fits the bar. The rule: auto fuel more than 10 off, or the total more than 60. `check_event.py` names such matches for
a look (as does `experiments/pc_rematch/right_play.py` before an event runs). The ones looked at are in `replayed_plays.json` with the video concerned; the
export marks them `"video_of_replayed_play": true` until another video is used. The official count is only ever used for this note, never for our numbers.

### Stitching solve (`FRC_MILP_FAST`)

Step 3 first solves the integer program's LP relaxation, with robots of one alliance that have no read and the same
appearance costs merged into one. When that LP answer is already 0/1 and a lower bound computed from its duals
proves it optimal, it is the answer. Otherwise the original program is solved exactly as before, with the same
HiGHS settings and the full time limit. Experiment 79 (`data/work/exp79_matching_round2_20261220/RESULTS.md`)
checked this on every solve it measured.

| `FRC_MILP_FAST` | What runs |
|---|---|
| unset, empty, `1`, `on` | the default: the proven LP answer when there is one, else the original program |
| `core` | also a reduced-cost "core" solve when the LP is fractional. Its answers are proven optima, so where HiGHS stops within its 1e-4 gap the tracks can differ from the original program's. Opt-in only; not the default because its quality bars were mixed in experiment 79 |
| `0`, `off`, `no`, `false` | the original program only (main before experiment 79) |

Any other value stops the tracker with an error. `track_report.json` records the method (`lp_exact`, `rc_core_exact`
or `legacy`) and the certificate under `pipeline_log.milp_fast`.

**Prices instead of the solver (Blood, since 23 Dec 2026).** Nearly all of the up to one million columns are links that never
win. `native.stitch` puts a price on every piece that more than one robot wants; then each robot's cheapest path through the
pieces is quick to find on its own, and those paths' cost less the prices is a lower bound on any solution (Lagrange). The
prices go up until the paths no longer take the same pieces. Then they are the optimum, and HiGHS does not run. Where some conflict
stays (about one match in 15), the bound leaves only a few thousand columns for the core solve. The certificate is the same as before: the bound is computed
again from all columns, and the answer must meet it. Not used for robots without any name (`track_noreads`: 0.25 s a match),
with `FRC_NATIVE=off`, or after an error; then HiGHS solves the whole LP.

On 21 matches of 17 events (72 solves) every answer was the same as with HiGHS alone: 390 s of processor time became 11.5 s,
and no solve took longer. The largest took 23 s and now takes 0.5 s.

Team numbers enter only through reads: `bumper_reads.json` (manual reads) and, with automatic identity on,
`auto_reads.json`. Without either, slots have no team (labels show `R1`..`B3`). See [identity.md](identity.md).

### Reads as evidence, overlapping pieces, a softer jump limit (`FRC_TRACK_RELAX`, on by default since 22 Dec 2026)

Three rules of the stitching threw away robots the detector sees plainly (experiment 100,
`data/work/exp100_all_views_20261222/`). They are replaced in every layout; `FRC_TRACK_RELAX=0` brings the old ones back
(byte for byte).

1. **A bumper read is strong evidence, not a ban.** A piece with a read of team T could only be used by T's robot. A
   number on a shirt at the rail, read on the robot in front of it, made that robot's whole piece unusable, because T was
   seen elsewhere at that moment. Now another robot of the alliance may take the piece at a cost (`track_milp.Relax`).
   Reads count by weight (`track_joint.weigh_reads`): a clear read 1, a doubted one 0.25, a label that rests on doubted
   reads alone 0.05 however often the shirt was read. The matcher's label (1) stays until a team has at least that weight in
   reads. A read that is overruled stays evidence against the name, so the
   grade falls to unknown there until something else supports the name.
   One case stays a ban: a team read three or more times on one piece at places over 80 px apart in the picture. That
   number moves along with the robot, so it is the robot's own; a shirt at the rail stays where it is. Without this,
   `2026nccab_qm9` swapped two robots with plainly readable numbers for 71 s.
2. **Pieces of one robot may share up to 12 frames.** While two boxes part, the detector often boxes one robot twice. A
   chain could not hold two pieces with a common frame, so one was dropped (`2026oncmp2_qm9`: 223 frames lost for one).
3. **The jump limit is 0.7 m (2.3 ft) wider**, at a steep cost.
4. **Unclear bumper crops count a little** (`track_joint.weak_cost`). Crops too unclear for a read (margin 3 to 10) are a
   small cost against the teams they do not name. Of two ways to join pieces that fit the motion about equally well, the
   one the crops agree with wins. This also works at events without a photo store.
5. **A piece is cut where its number changes for good** (`track.split_at_reads`). When a robot drives behind the hub and a
   partner comes out, the box goes over to the partner: one piece of `2026chcmp_qm27` was read as 888 and later as 1908, and
   all of it was 888. Both teams need two clear reads on their side of the cut, and at most a tenth of the reads may be on
   the wrong side. The cut is where the box jumps most in place and size between the last read of the one and the first of
   the other. 8 of 64 matches had such a piece. `track_report.json` lists the cuts (`tracklets_split_at_reads`).
6. **One robot, one bonus** (`track_views.known`). An alliance view may place a robot 1 to 2 m (3 to 7 ft) off, and its piece
   is then not tied to the field camera's. Read as the same team, both earned the bonus, and two short view pieces pushed
   out a long field piece (`2026chcmp_qm32`, 1262 for 146 frames). Within 3 m (10 ft) of a field piece of its team with at
   least as much read weight, a view piece earns none.
7. **A robot may end on a view piece with its own number.** A chain had to end on a field piece, so a robot that stood out of
   the field camera's sight until the end took a partner's last piece (`2026chcmp_qm12`: 122 was 5549 for 1.7 s). It still
   has to begin on one.

### Position offset correction (`FRC_POSITION_OFFSET_M`)

The detector's bumper point sits on the side of the robot that faces the camera, not at the robot's centre, so an
uncorrected track is placed too near the camera. The tracker therefore moves every detection's floor position a
fixed distance along the floor, on the line from the point under the camera through the robot, before anything else
uses it. Pixels, boxes and `detections.csv` are not touched; only positions in `tracks.csv` and what is built on
them (zones, distance, launch points, the fuel split) change.

| `FRC_POSITION_OFFSET_M` | What runs |
|---|---|
| unset or empty | the default, `track.POSITION_OFFSET_M` = 0.15 m (0.49 ft) |
| `0`, `off`, `no` or `false` | no correction: outputs are the same bytes as before the correction existed |
| a number from 0 to 1 | that many metres (anything else stops the tracker with an error) |

`track_report.json` records the size under `position_offset_m` when it is not zero, and the size is part of the
tracker's cache fingerprint, so changing it re-runs the tracker.

Why this form and size (experiment 38, 14 Dec 2026; numbers in `data/work/exp38_position_offset_20261214/`):

- Simulated matches with exact truth put the offset at 0.24 to 0.30 m (0.8 to 1.0 ft). Fitted on two renders and
  tested on a third and on simulated match 5, a fixed floor shift, a fixed shift in the picture, a shift scaled by
  box width or distance, and a lower projection height all gave the same error within 0.05 ft, so the simplest form
  was kept.
- Real video has no position truth. Two indirect measures (where robots pass through the near trench opening, and
  where the end cameras see a robot across their own line of sight) put it at about 0.19 m (0.62 ft; 21 measures
  at 11 venues, middle half 0.59 to 0.81 ft), about two thirds of the simulated size. Across 9 venues the offset
  varies less in floor feet than in pixels, which is why the shift is on the floor and not in the picture.
- The default is set a little under the real figure so that it does not push robots past their true place. On 11
  real matches re-tracked with 0.15 m the two measures still show 0.14 ft (trench, 62 passages) and 0.19 ft (end
  cameras, 5,605 pairs) toward the camera; with 0.20 m they show -0.12 and 0.02 ft.
- Effect: median position error on four simulated matches falls from 1.03-1.21 ft to 0.68-0.84 ft (detected frames
  0.91-1.08 ft to 0.60-0.69 ft; estimated frames hardly change). On 11 real matches every detected position moves
  0.49 ft, no team name, identity method, no-show or doubt flag changes, and per-robot fuel estimates change by a
  median of 1 ball (largest 14). Launch attribution and per-robot fuel error on simulated match 5 do not improve.

Not corrected: the end-camera points used by the bumper reader, and the detector's training labels (the cleaner
fix is to label the point at the true centre of the bumper ring and retrain).

### Robots that no camera sees (`FRC_TRACK_GAPS`, off by default)

The smoother fills a gap with the smoothest drive between two sightings, also across carpet that is in plain view, where a robot would have been
found. `FRC_TRACK_GAPS=1` (`track_gaps.py`) looks for a better place in gaps of over a second. It counts per match where robots get seen and where
they get lost, and runs a grid filter over place and motion through the gap from both ends. A step makes places less likely where the camera would have
seen the robot, in walls and hubs, and where another robot stands. Up to 3 s only the change this evidence makes is added to the smoother's path; from 6 s
the filter's path counts alone.

- **One route.** The path is the mean place of each moment. Where that mean is a place the robot can hardly be, because there are two ways round a hub or two
  hiding places, the filter takes the likelier one. Nothing forbids a path through a hub outright: in the 674 gaps measured below no frame of a
  final path lay in one (the smoother alone: 27 frames), and `frames_in_hub` in the tracker's report counts them per match. Places are kept inside the field's walls.
- **Pictures without the field camera** (another camera, or five or more in a row without a single box) say nothing about a robot and are left out of the evidence.
- **A file of its own.** `tracks.csv` is the same with the setting on or off. The new places are in `hidden_places.csv` (frame, slot, and the eight columns they
  replace). The replay, paths, heat maps, zones and distance read them (`track_gaps.shown`, `dashboard_export.places_shown`). Names, robot angles, attempts and fuel
  do not, so nothing about a robot in sight depends on a guess. The file names the `tracks.csv` it belongs to by its hash; beside any other tracks it is ignored. Only rows in
  which no camera saw the robot take a place from it.
- **The setting counts when a match is tracked, and only then.** A run that starts later (`--from fuel`, a recount, an export) keeps the match as it was made, whatever the
  setting says: the places are used if their file is there, and no match is tracked again because of it. That holds in the batch, with combined naming and
  on the command line. So with the setting off, the file of an earlier run with it on is still shown; tracking the match again with the setting off deletes it. To change a whole
  event, track it again (`--from track`).
- **One event, one way.** The setting is in `status.json`, in the tracker's fingerprint and, as `hidden_places`, in `meta.json`. `check_event.py` reports an event that
  mixes the two.

Measured on 2 January 2027, share of the time in gaps of over a second that is over 3.3 ft off:

| | Gaps | Off | On |
|---|---|---|---|
| 30 real matches of 5 events that had no part in the work, looked at once, at the end | 235 | 30.9% | 13.2% |
| 36 real matches of 5 other events than the settings were chosen on, looked at several times | 439 | 41.6% | 26.5% |

What this measures: robots that an alliance view saw and the field camera did not, with those views taken from the tracker. Their place in the view, good to about 1.5 ft,
stands for the truth, and every frame counts the same, so long gaps weigh most; the first row has 30 gaps of over 6 s. It does not measure robots that no camera saw at all, for which there is no truth, nor how good
the distance driven is. In the first
row gaps of up to 3 s are as good as before (1.0% and 1.1%), and the gain is in the longer ones: 19% to 9% from 3 to 6 s, 52% to 35% from 6 to 10 s (16 gaps), 74% to 22% over
10 s (14 gaps). All five events got better. The 17 simulated matches, tracked from the field camera alone, decide nothing: 37.5% to 33.5% on
nine of them, 13.7% to 15.2% on the other eight, both within chance, with only three gaps of over 6 s. A route instead of a mean costs a little on average, because the wrong one of two places is further off than the middle.

With the setting on, 17 simulated matches gave the same `tracks.csv`, `identities.json`, `headings.csv`, `launches.csv`, `shots_summary.csv` and `robot_fuel.csv`, byte for byte. Tried and
worse or no better: keeping a robot parked when it was lost at low speed, a few hundred guessed drives weighed by the same evidence (good to 3 s, too few good
guesses in longer gaps), and recent sightings of other robots at the same spot.

### Placing the alliance-view cameras (`FRC_VIEWS_TAGS`, `auto` by default)

Two places fit the cameras of the alliance views: `identity_endview.detect_and_pose` (which bumper crop belongs to which
robot) and `views.ViewPass.finish` (the tracker, next section). Both read AprilTags on 24 frames and used to need three
tags with three reads each on the normal picture. Since experiment 92 (`view_tags.py`,
`data/work/exp92_alliance_tags_20261222/`) both go through `view_tags.place`:

1. **Darkened copy.** The same frames are read again after a gamma curve of 2, which pulls glare back from the black
   squares. A frame that read a tag in the normal picture is not counted again for its copy: a tag counts when the old
   rule holds for it (its corners then stay exactly as they were), or when three different frames read it.
2. **Lens of the other events.** At every Ontario event the well-measured fits (6-7 tags) give the same camera: focal
   661-692 px, k1 about -0.38, k2 about 0.10. Focal and lens are held softly near those values
   (`view_camera_library.json`; a match never uses its own event's entry), the camera's place is free.
3. **Location**, only with one or two readable tags: the rough camera predicts where the large near hub and trench tags
   must be, and unread dark squares found there in three frames are taken as those tags. With no readable tag the view
   is refused: the field looks the same from both ends.
4. **Overexposed views** (`scan_glare`, 24 Dec 2026), only when that gave no camera. At Chesapeake the white of the tags has run over their black squares in the
   blue view, least so in the red colour channel. That channel is read, darkened more.
5. **The event's own camera places** (`held_fit`, 24 Dec 2026), when fewer than three tags are left. Some events never move the cameras, only turn them. The places, the
   middle of the matches with four tags or more, go into `match.json` as `view_places`, and one or two tags then give the direction. On 20 Chesapeake matches with four
   tags or more, points on the floor move by 0.02 to 0.18 m (0.1 to 0.6 ft, median of a match) with two tags and by 0.07 to 0.28 m (0.2 to 0.9 ft) with one.

A new fit is refused when its tags are more than 1.5 px (rms) or 3.5 px (worst corner) off, its camera is over 1 m
(3.3 ft) from where these cameras stand, or its focal is over 12% off. `view_tags.settle` then compares it with the
robots the field camera saw in the match. Without an old fit it must pass the check for borrowed fits (60% paired
within 2 m, median at most 0.65 m, 2.1 ft; a location fit also needs enough robots to compare). With one, the old fit
is kept when the new one agrees worse by more than 5 cm or 5 points. `end_pose.json` and `view_cameras.json` record
`method` (`normal`, `tags`, `darkened`, `location`), `tags_normal`, `tags_darkened`, `tags_located`, `agreement` and,
for what was refused, `tried` or `why`.

This section is about the split layout. The Houston and California layout has its own rules, see
[below](#side-views-of-the-houston-and-california-layout-frc_side_views-on-by-default).
`FRC_VIEWS_TAGS=normal` gives the old fit everywhere (the same numbers as the stored ones on 16 real views).

Measured on 312 views of 156 real matches: 61 of the 72 views the old rule could not place are placed, all in line
with the carpet edges by eye; of the 240 it could place, the distance from the event's median camera falls from 0.13 m
to 0.02 m (0.4 ft to 0.05 ft) and 38 views more than 0.5 m (1.6 ft) off become 2. On 20 simulated views the median
floor error against the true camera is 0.08 m (0.3 ft), worst 0.17 m (0.6 ft). Views aimed away from the hub stay
without a fit. On eight real matches run both ways, unknown names fall from 2,442 to 2,189 robot-seconds and no confirmed
name moves to another robot; on ten simulated ones right names rise from 80.5% to 92.2% of shown time.

### Side views of the Houston and California layout (`FRC_SIDE_VIEWS`, on by default)

Layout `cmp2026` shows two side views under the field camera (`side_views.py`, experiment 97,
`data/work/exp97_side_views_20261222/`). They are the same cameras, with the same lens, as Ontario's alliance cameras, cut
to 328 of the picture's 540 rows, so a robot close to the camera has its bumper below the edge. The bumper reader and the
view pass use them with these rules:

1. **Picture.** `layout.normalise(..., side_views=True)` leaves rows 704-1079 as broadcast: the canonical frame pastes
   score-bar pieces over them. The box with the event's name is measured in each match (`layout.side_views_banner`),
   because every event draws it in another size.
2. **Cameras.** The side cameras are moved between matches and often during one. Tags are read every 1.5 s through the
   match, and every stretch in which they stand still (2.5 px) gets a camera of its own, named `blue`, `blue2`, ... in
   `end_pose.json` and `view_cameras.json` with its first and last frame. The lens is held near the known one. No match
   borrows another match's camera.
3. **Nothing without a camera.** Outside a placed stretch, for example while the camera is being moved, the view gives no
   reads and no positions.
4. **No crowd.** The stands are right behind the wall and the detector boxes them. A box counts only when its bumper
   point is on the field and its width is 0.55 to 1.75 times that of a robot at that distance.
5. **Check against the field camera** (`view_tags.settle`). A camera from three tags or more is refused only when the
   robots both cameras see are more than 0.35 m (1.1 ft) apart sideways in the median. Along its line of sight a low
   camera is a metre off for a few pixels, and robots only this view sees are no argument against it. Cameras from two
   tags or from the tolerant reading below must pass the stricter check for borrowed cameras.
6. **Reads that do not count** (`identity_endview.side_checks`, column `left_out` in `end_scored.csv.gz`): `partner`, a
   quarter or more of the window that read the number lies under another robot of the alliance; `graphic`, 30% or more
   lies under the sponsor's mark; `lone`, it contradicts the name the field camera gave and no second read of that number
   follows on the robot within 2 s. A crop marked `partner` or `graphic` does not count as a weak vote in the certainty
   grades either; those two are looked for from the votes' margin (4) up, `lone` from 5.
   A crop marked `lone` stays a weak vote: it is the robot's own crop as far as anyone can tell, and to leave it out because it
   disagrees would make the name look surer than it is.
   The other check of lone reads (`FRC_IDENTITY_LONE`, [identity.md](identity.md#weak-reads-that-agree-experiment-111-24-dec-2026)) takes back a read of
   any camera. A read of an alliance or side view says so with `"view"` in `auto_reads.json`; in files from before 27 Dec 2026, which do not
   have it, the read is found by its frame, number and gap.
   A number that the field camera and a side view read on one robot in the same frame is two reads: two pictures, each read by itself. Tried on
   26 Dec 2026 as one read: in four events 28 of 2,112 robots fell from confirmed to probable for a few seconds; Claude looked at 20 of
   them, and the name was right in all 20. With the alliance views in the tracker it is one (`identity_certainty.attach_reads`): there the
   same crop comes twice, once through the identify stage and once through the tracker's view piece.
7. A view that would have no camera at all is read again more tolerantly (blurred tags, `read_tags_tolerant`).

8. **Distance.** A crop ties to a tracked robot only when that robot is 0.75 to 1.3 times as far from the side camera as the
   crop's bumper point (`identity_endview.assign`). A robot hidden from the field camera beside a hub otherwise gives its
   number to one on the hub's far side, which lies on almost the same line of sight.
9. **Every box kept is read**, also the ones that tie to no tracked robot. Only tied ones can become reads; the others tell
   the tracker's team check whose robot a view shows.

Everything else is as in the split layout, the tracker's strict checks included. The detector is the layout's own
(`robot_pose_cmp2026.pt`).

Measured on 17 matches not used while building it, the run without the side views against the run with them:

| | Matches | Name confirmed | Name unknown | Not seen |
|---|---|---|---|---|
| Half Moon Bay | 4 | 2,832 to 2,934 s | 390 to 327 s | 583 to 519 s |
| Pinnacles | 4 | 2,539 to 2,640 s | 227 to 212 s | 384 to 374 s |
| Central Valley | 4 | 2,034 to 2,264 s | 820 to 567 s | 345 to 335 s |
| Houston (reader alone) | 5 | 2,117 to 2,867 s | 1,723 to 1,040 s | 611 to 506 s |
| All | 17 | +12.4% | -32.1% | -9.8% |

Bumper reads rise from 4,691 to 7,631; those on a track of another number stay at 10. Every robot whose name changed for more
than 5 s was looked at by a Claude agent, and the new name was right each time. In one match used while building it, a robot
the old run showed under a wrong confirmed name for 25 s lost that name. Where the views look at the player stations
(Central Valley, qualifications 1 to 13; two tested) they changed no name. On the two simulated Houston matches only one of four side views
passes the camera check, so they say little: right names 94.5 to 94.9%, none wrong in either run.

It costs about 30 s a match in the identify stage (47 to 78 s on one match, same hour): 17 s for the tracker pass that ties
the crops, 12 s for reading them. Reading only one crop per robot and second loses the whole gain in names.

`FRC_SIDE_VIEWS=off` ignores the views, as before the experiment. `cmp2026_full`, the same broadcast without side views,
is not touched.

#### Side views elsewhere (`broadcast.side_place` in `match.json`)

Other events draw the same two cameras at other rows, with red on the left, or cut another part out of their pictures. The
lens is the same everywhere it was measured. `match.json` can say where they are:

    "broadcast": {..., "side_views": true,
                  "side_place": {"rows": [752, 1080], "centre": 840, "swap": false, "name_box": true}}

`rows` are the views' rows in the frame, `centre` is the frame row of the cameras' picture centre (one number, or `{"blue": 920, "red": 840}`: at Daly the two views are cut differently), `swap` puts red on the left
and `name_box` says whether the event's name is drawn over them. Without `side_place` nothing changes: `cmp2026` is read as
above, every other layout's side views are ignored. Nothing sets it automatically: measure an event first with
`experiments/pc_rematch/side_row.py` (no graphics card). It measures in two ways that do not share an error: `tags` before the first
match (which row lets the known lens fit the tags in 24 videos best) and `field` after the first ten (which row puts the
views' robots where the field camera itself saw them). The event takes the middle of the two, per side. If they are more than 40 rows apart, or only one
way can measure a side, the event runs without side views (`FRC_SIDE_VIEWS=off`) and the first ten matches are run again.
Single views scatter by 20 to 40 rows, so never go by one match. 40 rows move a robot by about half a foot, 100 by 1 to 2.

The centre row differs from event to event, also on the usual screen, because each production cuts the cameras' pictures in its
own way. 1002 was measured at Central Valley. Measured since (27 Dec 2026): Houston 820 to 940, Half Moon Bay and Pinnacles
about 1060, New England about 840 (Hartford, UNH, Waterbury, Granite State, Greater Boston). Blue and red can differ: over 30 matches each at
Daly, Archimedes and Johnson blue lies 20 to 40 rows higher than red by the tags and 80 by the field camera.
Read with 1002, New England's views put robots 1 to 2 ft off in
the median, over 4 ft far from the camera, and a quarter of the cameras is refused (4 of 16 looked at). So measure every event
with side views before its run; the season queue does not start one that has no answer
([season-queue.md](season-queue.md#a-new-venue)). The published runs of Houston and California used 1002.

The sponsor's mark that hides numbers (`layout.SIDE_VIEW_MARK`) was looked at in 18 events on 27 Dec 2026, one match each: at 13 it lies
at the same place over the right-hand view, whichever alliance that is and whatever the centre row; the four New England events have the name box but no mark, so
a few reads under that spot are left out there for nothing; `2026ausc` (views higher up) has neither.
An event that draws the mark elsewhere would need a field of its own.

The same screen with red on the left (`cmp2026_red_left`) never uses Houston's place unasked: Turkey's side views come from raised cameras, for which nothing here was measured. They are left
alone, and the field camera's picture still ends above them. St. Louis names its own place with `"swap": true`.

On the usual screen `side_place` changes only the side cameras (`layout.is_cmp2026`, `layout.is_composite`): detector weights, the count of
attempts and the limits and rules for the field camera's fit stay those of `cmp2026`. In a layout with another bar or field window, side views help the names and the tracker;
attempts are not counted.

### Alliance views in the tracker (`FRC_VIEWS_TRACKER`, on by default)

The broadcast's two alliance views (the low corner cameras shown under the field view) often show a robot that the
field camera cannot: behind its hub, behind people at the near guardrail, under the near trench. The
tracker uses them while it builds and joins track pieces, by default since 22 Dec 2026 (`FRC_VIEWS_TRACKER=0` = off;
`track_views.py`; experiment 76,
`data/work/exp76_alliance_views_tracker_20261219/`):

1. A GPU view pass per match, before the tracker: `python -m frc_vision_scout.views --match <m>[,<m>...]` writes
   `view_detections.csv` and `view_cameras.json` (a camera fit per view from its AprilTags; about 13-19 s a match on
   the home PC's Radeon RX 9070 XT, a second decode of the video). The season queue does this itself; `batch run` does
   not, and without it the tracker says so and uses the field camera alone. With the setting on, a lens fit of the normal
   picture that folds inside the view is refitted with the layout's lens prior.
2. View detections that a field detection already explains are dropped; the rest become view track pieces with an
   honest uncertainty (poor along the camera's line of sight). Boxes cut by the bottom of the view or by the score bar
   are kept as a bearing along the camera ray (`FRC_VIEWS_TRACKER_BEARING`, on with the setting; `0` drops them).
   A view whose own fit failed or was refused (since experiment 92 mostly views aimed away from the hub) borrows the
   event's usual fit for that view from the other matches' `view_cameras.json` (`FRC_VIEWS_TRACKER_BORROW`, on with
   the setting; `FRC_VIEWS_CAMERA_POOL` names another folder to borrow from). So run the view pass for the whole event
   before the tracker. A fixed object that the detector keeps finding at one spot of a view (low confidence, never
   explained by the field camera) is dropped.
3. The stitching program may join field piece -> view piece -> field piece; view pieces never start or end a chain,
   and two pieces on the same spot cannot both be used. The smoother uses the view positions as measurements.
4. `FRC_VIEWS_TRACKER_READS=1` (off by default) adds the reader's end-view crops that sit on a view piece as
   automatic reads (after the combined naming rule, as bumper evidence).

Strict mode (experiment 76 part 3; on with the setting, `FRC_VIEWS_TRACKER_STRICT=0` gives part 2's looser rules).
When view evidence is doubtful the robot stays "not seen":

- Borrowed fits: of all the event's fits for that view, the one that agrees best with this match's own field
  detections is taken, and only if it passes a check against them: each whole-box view detection is paired with the
  nearest field detection of its frame (within 2 m, 6.6 ft); at least 200 pairs, at least 60% of detections paired,
  median distance at most 0.65 m (2.1 ft). Otherwise that view gives nothing in the match (`borrowed_fit_refused` in
  the report).
- Boxes cut by the bottom of the view are not used at all (the bearing setting is off unless asked for).
- Team: the identify stage's end-view reads (`identity/end_scored.csv.gz`, margin at least 5) on a view piece must not
  name another team of the slot's alliance at least as often as the slot's own team. A contradicted piece is dropped;
  in a match with no end-view reads every view piece is dropped (it cannot be checked).
- Joins: a view piece whose chain joins two field detections further apart than 5.5 m/s (18 ft/s) x the time between
  them + 0.5 m is dropped; so is one whose neighbourhood (+-15 frames) makes the robot faster than its own top speed
  without views + 0.3 m/s (1 ft/s), or than 5.5 m/s (up to 3 rounds).
- Seen twice (part 4): a view observation may not place a robot when it is another robot that the field camera sees
  at that moment. Another robot's field detection (any slot, either alliance, within 2 frames) explains the
  observation when, projected into the view, it lies within 0.7 box widths across of the box's bumper point and its
  range from the view camera matches the range implied by the box's width (a 0.87 m, 2.9 ft robot; ratio 0.6-1.7).
  An observation whose bumper colour is the other alliance's is refused by that alone. A view piece with half or more
  of its observations explained is dropped; otherwise only those observations. The report's `views_tracker` log has
  `seen_twice` (counts, dropped pieces, and `partners_elsewhere_tracklets`: kept pieces during which both alliance
  partners are seen by the field camera at least 2 m away, as a note only), and the first views-on pass's measures
  are written to `work/<match>/track/seen_twice_pass1.csv`.
- Passes: the match is tracked with the views on and once with the views off, which gives each robot's top speed without views
  (not needed when the views showed nothing: then both are the same). Each views-on pass then leaves out what the checks refused in earlier passes and, for every robot whose top speed is more
  than 0.3 m/s (1 ft/s) above its top speed without views, all of its view observations (if it has none left, all of
  its alliance's: views can re-route joins far from any view frame). The stitching runs again without them, so no
  chain is joined through a refused piece. A pass that refuses nothing is the result; when a robot is still faster
  with nothing left to refuse, or after 4 views-on passes, the match is tracked with no view observation at all
  (`pos_state` then only `d` and `c`). The report's `views_tracker` log has `passes` and
  `top_speed_without_views_mps`. A match takes 2-6 trackings instead of one (about 43 s instead of 15 s of CPU on
  the home PC, three at a time).

Output with the setting on: `tracks.csv` keeps `status` exactly as before (a frame placed from a view is `coasted`,
with no box) and gets a new last column `pos_state`: `d` a field detection was used, `v` seen in an alliance view
only, `c` estimated, empty when absent. `view_positions.csv` lists every view observation used. With the setting off,
`tracks.csv` and the naming files are the same bytes as before (checked on 14 matches).

Readers that need to know `pos_state`: anything that treats coasted frames as "not seen" must count `v` frames as
seen. The review video (`render.py`: `pos_coasted`, `not_seen_mask`), the site's match page, its 3D view and the overlay
videos all do; the last three read the exported fields below, and `status` alone where a match does not have them. The paths
in `meta.json` (team heat maps) and the auto page have one code for both cameras: `path.status` is `d` for seen, `c` for estimated. The
statistics (distance, zones, season totals) still go by the tracked position, seen or not.

### All views as equal witnesses (`FRC_VIEWS_JOINT`, on with `FRC_VIEWS_TRACKER` since 22 Dec 2026)

`track_joint.py`, experiment 100. Before, a view box that a field detection explained was thrown away, and so was every
box cut at the bottom, which means every robot close to an alliance camera. Now every view box is a measurement:

1. **Real error.** Against exact truth a view box is good to about 0.1 m (0.3 ft) across the camera's line of sight and
   0.3 to 0.5 m (1 to 1.6 ft) along it; the tracker assumed 0.4 m across. The bumper point of a box cut at the bottom is
   almost as good as a whole one's. Where the box's width says the robot is much nearer, the ground point is trusted less.
2. **Ties.** A view piece (one robot followed in one view) and a field piece are one robot when they stay together over
   at least three looks and no other piece fits nearly as well. On simulated matches 11 of 1,529 ties were wrong; on eight
   real ones the bumper reads on both sides named the same team 253 times and another twice.
3. **Held joins.** Field pieces that follow each other along one view piece were kept in sight by that view. The stitching
   gets a bonus for joining them, and the grades do not count the join as risky. Not where a partner is about and the view
   does not show both robots side by side.
4. **Places.** Tied view boxes give the place where the field camera has none, and sharpen it where the two agree.
5. **Reads.** The reader's alliance-view crops count for the view piece they were cut from. That works for a robot the
   field camera cannot see and beside a partner, where the old tie by projection gave up. The identify stage also reads up
   to 250 such crops a match that it could not tie to a robot.
6. **Second look at half size** (`FRC_VIEWS_HALF`, on with this setting). The detector learnt robots 60 to 150 px wide; one
   beside an alliance camera is 200 to 400 px wide there and was found in 17% of the looks, 45% with the second look.
   Boxes found only there have `half` = 1 in `view_detections.csv`.

View pieces that no field detection explains go to the stitching as described above, with the same strict checks. The
match is tracked without views, for comparison, only when a robot got faster than a robot can be (18 ft/s).
`FRC_VIEWS_JOINT=0` is the behaviour of the section above. A match without alliance views is not touched by any of this,
nor is the Houston and California layout (`track_joint.LAYOUTS`): it was not measured there.

#### Alliance views in the site data (for the match page, the 3D view and the simulated-video tools)

Written by `dashboard_export` only when `tracks.csv` has `pos_state` (the tracker ran with `FRC_VIEWS_TRACKER` on).
Without it nothing below exists and the files are byte for byte as before. Every older field, `status` included, is
unchanged: a frame placed from a view is still `c` in `status`.

`frames.json`, per slot in `tracks[slot]`:

| Field | Type | Indexing | Meaning |
|---|---|---|---|
| `pos_state` | string | one character per frame, index = frame - `tracks_f0` (exactly as `status`) | `d` field detection, `v` seen in an alliance view only, `c` estimated, `-` no row. `d` and `-` are where `status` has them; `v` only where `status` has `c` |
| `pos_view` | string | one character per `v` of `pos_state`, in frame order | `r` red alliance view, `b` blue alliance view |
| `pos_vbox` | list of `[x0, y0, x1, y1]` | one entry per `v` of `pos_state`, in frame order | the robot's box in that view, integer video pixels of the 1920x1080 frame (the whole broadcast frame, not the field window). Exports of Chesapeake from before 28 Dec 2026 have it 540 rows too low |

So the box of frame `f` is `pos_vbox[k]` (view `pos_view[k]`), where `k` is the number of `v` characters in
`pos_state` before index `f - tracks_f0`; the trim to the match window keeps the three in step
(`match_window.slice_track`). Boxes come from the view detections the tracker used (`view_positions.csv`); the frames
between two of them (at most 3 frames apart) take the box interpolated between them (`track_views.view_boxes`).
`pos_view` / `pos_vbox` are left out, with a warning, when `view_positions.csv` is missing.

`meta.json` gains `alliance_views`: `setting` ("on"), `fits` (per view: `own` its own camera fit, `borrowed` another
match's fit (in strict mode the one that passed the check against this match), `refused` a borrowed fit that failed
that check, so the view gave nothing, `none` no fit), `borrowed_from` (view -> match the fit came from, also for a
refused one), `view_seen_s` (per slot: seconds of `v` in the match window) and `vbox_frame` ([1920, 1080]). In strict
mode also `used` (per view: true when any observation of that view is in the final tracks) and `all_views_left_out`
(true when the match ended up tracked with no view observation).

The rule for every display: **`v` counts as seen.** A `v` frame breaks a run of `c` frames, so the not-seen rule
(every frame of an unbroken run of `c` longer than round(1.0 x fps) frames is not seen) runs over `pos_state` in place
of `status` when `pos_state` is present. "Not seen N s" counts from the last `d` or `v` frame, and the last seen
position is the position at that frame. Draw a `v` robot at its tracked position (`x`, `y`) as seen, with a mark saying
it comes from an alliance view; on the video, draw its box from `pos_vbox` in that alliance view, not at its projected
spot (`u`, `v`) on the field picture.

Size (the 222 matches of the Ontario provincials): the three fields add a median 38 KB to a frames.json of about
1.7 MB (31 to 96 KB, mostly `pos_state`); compressed, about 2.5 KB on 390 KB. `alliance_views` in meta.json is
about 170 bytes.

Measured (experiment 76, 42 Ontario provincials matches): robot time not seen by the displays' rule falls 14.8%
(12.4% -> 10.6% of robot time; 17.8% on the 14 development matches, 13.2% on 28 others), time more than 1 s into a
gap 18.3%; the hub/bump/trench zones' not-seen time 15.4%. Names and certainty grades barely change (confirmed +
probable -0.03 points), no owner-judged stretch gets worse, the tracker takes no longer, the view pass adds about
15 s a match. It was off by default then: on the simulated matches the gain on view-seen frames was 20% (with the right
cameras), short of the bar set beforehand. See the experiment's RESULTS.md.

Whole event with the setting on (experiment 76 part 2, 222 matches, not installed): not-seen robot time falls 13.1%
(12.4% -> 10.7%; lower in 221 of 222 matches and for all 99 teams), 3,150 robot-seconds come from the views. In a
re-sample of 64 moments where the new and installed positions differ by more than 3.3 ft, judged on stills by a
Claude agent, the new position was right in 3 and the installed one in 2 (52 undecidable); with a borrowed camera
fit the new position was never the one shown right, and 2 moments put a robot at another robot's spot (one bottom-cut
view box, one borrowed fit on a differently framed view), the most the second bar allowed. The first bar set
beforehand (new right at least twice as often as installed) was not met, so the setting stayed off by default until 22 Dec 2026. See
RESULTS.md part 2.

### When a robot does not show up (no-show rule)

The schedule always names three teams per alliance, but sometimes only two robots play. Before this rule the
tracker still built a third chain from scraps (duplicate boxes, false positives) and gave it the missing team's
number. `track_noshow.py` now checks each alliance after the first stitching:

```mermaid
flowchart TD
  A[First stitching: six chains] --> L{Team listed as absent in<br/>no_show_checks.json?}
  L -- yes --> C[That team is absent: drop its chain,<br/>stitch the alliance again with two chains]
  L -- no --> D{Three robots of this colour seen together in under 4.5% of match frames<br/>and a chain without a bumper read detected under 35%?}
  D -- yes --> E[Keep six chains as before,<br/>flag the alliance: possible_no_show;<br/>teams without a read: may not have played,<br/>unless the list says all three played;<br/>robots the list calls doubtful are flagged too]
  D -- no --> F[Nothing changes]
  E --> G[Someone looks at the pictures<br/>and enters the answer in the list]
  G --> L
```

- **The rule alone never makes a robot absent** (since 25 Dec 2026). Before, it emptied the slot of a robot that was never
  seen (basis `rule`), and with weaker signs that of a disqualified one (`rule_dq`). A robot that stands behind the hub
  all match looks the same to the software as one that is not there: 3176 in 2026incmp qm21 and 3309 in 2026cascmp qm25
  were on the field. A robot on the field can be disqualified as well, so that is a hint in the note, not an answer. The
  standing picture of the alliance's side view (the median over the match, compared with a neighbouring match) shows a
  hidden robot. After the look it is entered as `"absent"`, or as `"doubtful"` with `"hidden": true`. Since 26 Dec 2026 a robot
  entered as hidden gets no track either (basis `checked_hidden`): what the tracker had was a guess wandering over the
  field, with other robots' fuel. Its alliance is stitched with the other two. The export still calls it doubtful and
  hidden, never absent, so it is no no-show and enters no average. The two exported
  matches where the rule alone decided (2026cur qm68, 11304; 2026joh qm40, 6652) were looked at this way by one Claude
  agent on 25 Dec 2026, and both robots stay absent.
- An alliance where nothing of one team was seen while its partners were (three together in under 1.0% of frames, two in
  at least 30%, one team without a read, its chain under 30%) gets the basis `unseen`: look at those first.
- "Seen" counts detections with confidence 0.30 or more, split by colour (`p_red`).
- With two teams without reads the rule cannot tell which of them is missing, so both are doubtful. The checked list
  settles it (below).
- A flagged alliance (`possible_no_show`) is not left with bad numbers (since 14 Dec 2026). Every team of it without
  a bumper read "may not have played": with one such team, that team; with two or more, all of them, because the
  rule cannot tell which is missing and the chain that is a real robot carries a number that was not read. The
  tracker marks those slots `"doubtful": true` with `doubt_note` and `doubt_reason` in `identities.json`, names
  them in `identity.json` (`alliances.<colour>.no_show.doubtful_teams`) and adds a `doubtful` column to
  `robot_summary.csv` and `scouting_summary.csv` (only in such matches). Tracks, launches and the fuel split are
  unchanged: the robot may have played, so its share is not handed to the others (that would overstate them if
  it did play). The export keeps the track and leaves its numbers out (below), so they reach no match table, team
  average or ranking. A wrongly hidden robot costs one match of numbers; a phantom robot with numbers is wrong data.
- Official record: the cached match list from The Blue Alliance (`data/tba/event__<event>__matches.json`,
  `dq_team_keys`) says which teams were disqualified. `match.json` can override it with `"disqualified":
  {"red": [...], "blue": [...]}`. A disqualification is no proof: in the 2026 Ontario
  events one disqualified robot was on the field, and a whole disqualified playoff alliance played. So a single
  disqualified team of a flagged alliance is only named in the note and the reason.
- Checked list: `data/out/<match>/no_show_checks.json` (next to the hand reads) names a team that did not play,
  with who checked it, when and from what. The tracker empties that slot whatever the rule says, and the reason
  also records what the rule alone would have decided. Format: `{"absent": [{"team", "alliance", "checked_by",
  "date", "method", "confirmation", "page_note", "note"}]}`; only `team` is required. Unless `confirmation` says
  otherwise, the page and `identity.json` say the entry is not confirmed by a person.
  The list may name two robots of one alliance (2026cahal qm14: one red robot played); both slots are emptied and
  `identity.json` gets `absent_teams` with a reason for each.
- The checked list can also clear a flag: `"played": [{"alliance", "checked_by", "date", "method", "confirmation",
  "note"}]` says that someone looked at the video and saw all three robots of that colour. The alliance then gets
  no flag and no doubtful robot (a team listed as absent wins).
- And it can keep a case open: `"doubtful": [{"team", "alliance", ...}]` (same fields as `"absent"`, since 24 Dec 2026) is
  for a look that could not settle whether a robot played, or that found it standing hidden all match. Exactly the
  named robots are doubtful, whatever the rule says: their numbers stay out, those of their partners stay in. An
  absence wins over it, and it wins over `"played"`. First used at Asheville (2026ncash), where a robot can stand
  unseen on the far side of its own hub (qm21: a bumper corner in the same place all match).
- A robot that stood out of sight for most of the match but drove in sight for a part of it is entered as `"doubtful"` with
  `"hidden": true` and `"drove": true`: its track stays and the fuel is split as without the entry, only its own numbers are
  left out. With `"hidden"` alone the track goes, and what the robot scored itself went to its partners (2026nhdur qm22:
  1922's 27 fuel, 19 of them in auto, made 2523's 43 into 68). A word in the file that the tracker does not know is an error.
- Each emptied slot carries a basis: `checked_list`, or in exports before 25 Dec 2026 also `rule` (detector only) and
  `rule_dq` (detector plus the official record), a short note for the page and the long reason with the shares and percentages.
- An absent slot keeps its team number and six rows per frame in `tracks.csv`, with status `absent` and no
  position, speed, box or zone. Every team keeps the slot the first stitching gave it (or the one `match.json`
  `slot_teams` pins), so slot-keyed inputs and analyses stay with the right team. The other alliance keeps its
  first-stitching chains unchanged.
- `identities.json` marks it `"method": "absent"`, `"absent": true` with the reason, `absent_basis` and
  `absent_note`. `identity.json` names it in `alliances.<colour>.no_show` (team, basis, note, reason, evidence); a
  flagged alliance gets the reason `possible_no_show` and `needs_check`.
- `robot_summary.csv` and `scouting_summary.csv` get an `absent` column only in matches with a no-show; the
  absent row has no numbers.
- Shots: an absent slot is not a launch source. Fuel: its share is zero, so the alliance's counted fuel goes to
  the robots that played (and the human player). The launch finder must be re-run, because launches are attributed
  by fitting every flight against each robot's track and those fits are not stored.
- Matches where the rule changes nothing keep `tracks.csv`, `identities.json` and `robot_summary.csv` byte for
  byte, with or without a disqualification in the official record. A flagged match keeps `tracks.csv` byte for
  byte; its identity files and summaries gain the doubtful marks.
- Export and site: a doubtful robot has `robots[slot].doubtful`, `doubt_note` and `doubt_reason` in `meta.json`;
  its rows in the match tables keep only slot, team, alliance (and period) plus `"withheld": true`; its Auto facts
  and per-frame fuel are left out; `alliance_fuel` gets `robots_in_doubt` (balls the estimate credits to it, still
  inside `robots_est` so the counter adds up). `season.json` leaves it out of `n`, the averages and the rankings and
  counts it as `doubt`; `season_matches.json` lists it under `"doubt"`. The page says "may not have played", draws
  its track dashed and fainter, and shows a short card with the reason. Older outputs whose `identity.json` flags
  an alliance without per-slot marks are treated the same way by the export.

### Checking a possible no-show on stills

A routine for a Claude agent (or a person) to settle a flagged alliance. Agents work one at a time.

1. Find the flagged alliances: `identity.json` `alliances.<colour>.no_show.possible` (reason `possible_no_show`).
2. Cut the stills where processor time is free (the GPU PC or a rented machine; a handful of alliances is fine on
   any machine, since each frame is one seek):
   `uv run python -m frc_vision_scout.noshow_stills <match> <colour> [--out DIR]`. It writes about seven full-size
   frames (start, the frames with the most detections of that colour, three spread through the match, the end),
   with that colour's detections circled and numbered and the alliance's three tracks boxed and labelled with
   slot, team and whether the number was read, plus `<match>_<colour>_stills.json`.
3. Look at every still at full size. For each, write down how many robots of that colour are on the field (count a
   robot partly hidden by a hub, a person or another robot only if its own bumper is visible) and which bumper
   numbers can be read, using the hub views below for robots near a hub. Some broadcasts show the field full
   screen for part of the match (often the first seconds of auto): on those stills the drawn boxes and circles,
   which are placed for the usual layout (field view in the top half), do not line up; count robots from the
   picture itself and ignore the drawings there.
4. Decide, strictly:
   - **played**: one still shows three distinct robots of that colour at once, or three robots that are clearly
     different (bumper numbers or designs) appear across the stills.
   - **absent `<team>`**: at least three stills, including the start, clearly show exactly two robots of that
     colour, with nothing big enough to hide a third (people, the hub, the edge of the picture), and the two that
     played are identified (numbers read on the stills, or software reads on boxes the stills show on those
     robots), so the missing team is the third.
   - **unclear** otherwise: write nothing if the alliance is only flagged; its doubtful robots stay withheld. If the
     rule doubts a partner whose number was read, list the robot under `"doubtful"`. A robot
     standing on the far side of its own hub can be completely hidden, so two robots followed all match do not prove
     that the third is missing: look for a drive through that place, or a bumper corner that never moves
     (`experiments/pc_rematch/hub_look.py` makes the pictures).
5. Record it in `data/out/<match>/no_show_checks.json` (create the file if needed; keep other entries):
   `{"absent": [{"team", "alliance", "checked_by": "a Claude agent (<which run>)", "date", "method": "<n>
   full-size video stills with the tracked boxes drawn (noshow_stills.py)", "confirmation": "not confirmed by a
   person", "note": "what was seen: times, counts, numbers read"}]}` or the same fields under `"played"` with
   `alliance` instead of `team`. Never record an agent's check as a person's.
6. Re-run from the tracker for that match: an absent entry changes the tracks (track, shots, fuel, export); a
   played entry changes only the identity files and summaries (track, fuel, export; check that `tracks.csv` is
   byte for byte the same).
- Thresholds were set on the 2026 Ontario events against eye checks of 66 candidate alliances (made by a Claude
  agent, not a person): no robot seen on the field was emptied. Dark-bumpered robots that the detector rarely sees
  are the main risk, so the rule is strict and leaves borderline alliances flagged. Emptying by the detector alone
  needs the chain under 30% of frames; flagging uses 35%. A robot partly hidden by a referee in every frame had a
  chain at 32%, which is why the two limits differ.
- Experiment 34 (2026-12-14; all checks by Claude agents, none by a person): re-running the tracker on the 727 site
  matches flags 24 alliances (26 robots "may not have played": two alliances have two unread teams); `tracks.csv` is byte for byte the same as on main
  for all 727, and only the 24 flagged matches' identity files and summaries change. Stills of the 24 flagged
  alliances: 6 absences were recorded in `no_show_checks.json` only where two independent agent checks agreed and
  no earlier check said the robot played; 18 stay flagged. Stills of the 40 unflagged alliances closest to the
  thresholds and 40 random unflagged ones found no missed no-show (0 of 80). Recording rule used there: an absence
  needs two agreeing agent checks; any check that saw the robot play keeps the alliance flagged.

## Shots and fuel: method in brief

- **Shots** (`shots.py` docstring): moving yellow pixels are linked into image tracks, and each track is fitted in
  3D as a ballistic flight launched from one of the six tracked robots, a human player behind the alliance wall at
  the outpost, or the hub itself (balls falling out); a flight whose descent passes the robot's own hub opening is
  `own_hub`. A launch is attributed only when one robot explains it clearly better than the others; otherwise
  `candidates` lists the robots that fit about equally well.
  The launch finder measures the colour of fuel resting on the field floor in each match.
  Where a quarter of its pixels have a saturation under 70, the lower limit falls by 2.5 for every point below 70,
  down to 20: fuel in the air is smeared by the picture and loses more colour than fuel at rest.
  With too few samples it keeps 70.
- **Own-zone rule** (`shots.own_zone_rule`, since 15 Dec 2026, experiment 51): a launch that starts with its
  launcher on its own side of the neutral zone is a shot at its own hub (it may miss), never a pass. Own side means
  the robot's tracked centre at the launch frame is in its own alliance zone or its own hub/bump/trench band, up to
  and including the neutral-side face of its hub (x <= 5.222 m for blue, x >= 11.319 m for red;
  `field_geometry.zone_bounds`), or at most `shots.OWN_SIDE_TOL_M` = 0.40 m past that line into the neutral zone
  (blue x <= 5.622 m, red x >= 10.919 m). The tolerance is about half a robot with bumpers, so a robot with any part
  of itself still on its own side counts, and it covers the tracked centre's error of a few tenths of a metre. The
  season evidence agrees (experiment 51, 752 matches, `tables_v2/evidence_bins.csv`): fit "passes" from a centre
  0-0.4 m past the line look like those from just inside it (about half land in the neutral zone, a third are in
  auto), while from 0.5 m out they look like passes from far out in the neutral zone (more than half land in the own
  alliance zone, about a tenth in auto); 0.4-0.5 m is mixed. A fit-based `pass` there becomes `own_hub`; an
  unattributed robot launch changes
  only when every candidate robot is on its own side; human-player and hub-exit launches never change.
  **From outside** (owner's rule of 22 Dec 2026: passes also come from the middle zone, scores only from the alliance
  zone) a launch is never a shot: `own_hub` becomes a pass, and an `unknown` launch too when it comes down at least
  10 ft (`shots.PASS_GAIN_M` = 3.048 m) nearer the robot's own wall, the site's line. Those rows say `outside_zone` in
  `target_rule`. This half acts only for a named launcher that the tracker found in that very frame; where its position
  is carried on, or several robots could have launched, the label stays as it was. `launches.csv` keeps the fit's label in `target_fit`, and `target_rule` is `own_zone` on every changed row;
  `land_zone` is cleared like any `own_hub` row (`land_x`/`land_y` keep the fitted landing point), `conf` and
  `extrap_s` keep the fit's values. The rule comes from the project owner, watching `2026oncmp2_qm75`: a robot
  launching in its own zone is shooting at its own goal. The shots stage keeps no fits on disk, so already processed
  matches get the rule from their stored tables with `python -m frc_vision_scout.shots_relabel --match M --fuel`
  (launch table, `shooting.csv`, `shots_summary.csv`, `shots_report.json`, then the fuel stage; then export); the
  rule is applied to the final launch table in both paths, so the result equals a full re-run. Because fuel is
  shared out from `own_hub` launches, relabelled launches now count as evidence for their robot's fuel.
- **Fuel** (`fuel.py` docstring has the exact model): each unit increase of an alliance's fuel counter is shared
  among the alliance's robots and its human player in proportion to their detected own-hub launches in the
  plausible launch window, weighted by the lag distribution between a launch and the counter increase. The lag is
  a gamma distribution fitted per match (on `qm31`: median 2.73 s, 5-95% 1.5-4.6 s, window 1.1-5.7 s; about 1 s of
  flight plus the hub's own counting delay). Balls with no evidence in their window are `unattributed`. Balls are
  handed out as integers so every frame and period sums exactly. Balls the counter already shows at match start
  count as an increase at that frame (since 2026-12-05).
- **Start limit** (`fuel.start_limits`, since 28 Dec 2026): a robot may hold 8 fuel at the start (`START_FUEL`) and
  cannot score more than that until it could first have got more. That moment is the first of these: it comes within 1.2
  m (`SUPPLY_M`) of the neutral zone, its depot or its outpost; it reaches the place where a partner's pass has landed;
  it is unseen for long enough to have driven to a supply and back (at 5.5 m/s with 16 m/s² of acceleration, around the
  hub); its track jumps or ends; the recording has a gap. Fuel above 8 before that moment is shared among its partners
  by the evidence for them, or stays `unattributed`. Robots whose name is in doubt are not limited.
  **A robot that stands where it was gets nothing new** (since 29 Dec 2026). The limit used to end for robots that never moved: one that begins the
  match at the starting line beside the hub is within 1.2 m of the neutral zone, a partner's attempt that comes down beside it was taken for a pass to it,
  and partners at the hub hide it for longer than a trip takes. The neutral zone and landed passes now count once it has moved 0.5 m (`STAND_M`) from
  there. A gap in its track counts as a trip unless it was at rest in the same place before and after it, for up to 15 s (`STAND_GAP_S`), and gaps under 1 s
  (`LOAD_S`) hide no loading. The depot and the outpost still end the limit at once, because a robot is loaded there where it stands.
  Measured on 4,484 finished matches: 274 change, 1,585 fuel go to partners and 300 to nobody, no alliance total changes. An AI reviewer looked at 24
  of these robots in pictures without knowing the rule: 22 had not scored more than 8. Of those the rule limits 19, and nearly all their fuel goes to the
  partner named in the pictures. The two that had really refuelled, on a short trip to the outpost, are left alone. On 12 simulated matches the summed error
  over 72 robots fell from 358 to 340 fuel (autonomous 126 to 108); on the 9 kept back nothing changed.
  The first version of the same day looked at autonomous only: a robot seen for at least 80% of it that moves less than
  1.5 m (`STILL_M`) away from any supply. That limit is kept, unless a partner's pass could have reached it.
  Measured on 1,469 finished matches against the first version, 657 of 8,814 robot results change, in 293 matches: 1,226
  fuel moved to partners and 308 to nobody. On 21 simulated matches with exact counts the average error did not really
  change (whole match 5.01 to 4.97 fuel a robot on the 12 used to choose the rule, 3.65 to 3.67 on the 9 kept back, both
  measured with an earlier form of the longer rule). The rule removes results that cannot be right; it does not make the
  average robot more accurate, and a supply that was not seen can make it wrong.
- **Human player's limit** (`fuel._human_streams`, `_split_human`, `_limit_throws`, since 28 Dec 2026): when a robot's
  track is lost, its attempts can look like throws. At least three such attempts close together (1.2 m, 1.5 s) that
  start 0.8 m or more inside the wall are not the human player's. They go to the one robot of the alliance that fits the
  place, or to nobody when none or several fit. And one seen throw explains at most two fuel, so a single throw no
  longer takes a whole jump of the score bar.
  On 1,749 matches of 21 events the human players' fuel falls from 8.67% to 8.31%: of 2,294 fuel, 150 go to robots and
  2,144 to nobody. No robot loses any. On the 21 simulated matches no robot's number changes; the human players' average
  error goes from 1.79 to 1.75 on the first 12 and from 4.72 to 4.61 on the other 9.
- **Range** (`fuel_low`, `fuel_high`; method `odds_unseen_v1` since 14 Dec 2026, named in `range_method` of
  `robot_fuel.csv`, `fuel_range_method` of `scouting_summary.csv` and `range` of `fuel_report.json`): how far the
  split could move given what was seen. The software does not see every launch, and it sees some robots' launches
  better than others'. For each counted ball, the low is the robot's share if every seen launch of the others
  (partners, human player) stood for twice as many counted balls as one of its own (`RANGE_ODDS` 2) and if
  launches nobody saw were a partner's; the high is the reverse. The allowance for unseen launches is up to one
  launch per robot (`RANGE_UNSEEN` 1) in each 3 s window, in proportion to the counted balls that seen launches do
  not account for, and only for robots within 18 ft (5.5 m, `RANGE_REACH_M`) of their own hub at the launch time.
  A ball with no seen launch in its window is in the high of every robot in reach and in nobody's low. Sums are
  rounded outward and kept within low <= estimate <= high <= the alliance's counted balls, per period, in total
  and at every frame of the timeline. The range is therefore narrow for a robot that shoots alone with about as
  many seen launches as counted balls, and wide where partners shoot together, where few launches were seen for
  the balls counted, where launches carry no robot, or where balls have no launch at all. The estimate itself is
  not changed by any of this.
- **How the range was set** (experiment 40, `data/work/exp40_fuel_ranges_20261214/RESULTS.md`): on the one match
  with exact per-robot truth (simulated match 5) the true count is inside the range for 6 of 6 robots and 22 of 27
  robot-periods (28 of 33 points); the range is 62 balls wide on average for a mean estimate of 89. Before, 0 of 6
  and 12 of 27 at 16 balls wide. A plain plus or minus 30% of the estimate gives 5 of 6 and 23 of 27 at 54 balls
  on that match, so there the rule is no better than a flat percentage; it is preferred because it uses what each
  match shows. On 35 site matches (209 robots, no per-robot truth) the median width is 32 balls (12 before); it
  is 25 balls on average where the alliance has more than one seen launch per counted ball and 139 where it has
  under 0.4. This is an allowance calibrated on one simulated match, not a confidence interval; `RANGE_UNSEEN`
  could not be calibrated there (launches were seen for most balls) and is a judgement.
- **Grade** (`confidence`, `confidence_reason`; method `range_width_v1` since 14 Dec 2026, named in `grade_method`
  of `robot_fuel.csv`, `fuel_grade_method` of `scouting_summary.csv` and `grade` of `fuel_report.json`): the grade
  follows the published range, so the two cannot disagree. The width of the range (high minus low) is compared
  with the estimate, or with a tenth of the alliance's counted balls where the estimate is smaller than that
  (`GRADE_SMALL` 0.10; never with less than 5 balls), so a robot that scored next to nothing is not marked down
  for a range of 0 to 8. A: width at most 30% of that yardstick; B: at most 60%; C: at most 100% (no wider than
  the estimate itself); D: wider (`GRADE_WIDTH`). A becomes B where 30% or more of the robot's launches have an
  estimated launcher position (`GRADE_COAST`), which the range does not know about; D always where its launches
  failed the hand-label check; `-` where no hub shooting was detected for it under any assumption. Shooting alone
  or with a partner no longer sets the grade directly, because it already widens the range, but is still named in
  the reason. The reason text ends with the range it was graded on ("range 132-298 is 166 balls wide, 72% of the
  estimate"), and `notes` in `scouting_summary.csv` repeats it where there is nothing else to say. The grade
  says how wide the range is, not how likely the estimate is to be right; the thresholds are a judgement (with
  `FRC_FUEL_FROM_VIEWS` see also what it means there, below)
  (experiment 42, `data/work/exp42_fuel_grade_site_20261214/tables/grades_before_after.csv`): on 209 robots of 35 site matches the
  grades are A 18, B 59, C 57, D 74 and one `-` (with the old rule on the old spread: A 14, B 52, C 112, D 30, one
  `-`); on simulated match 5, whose six robots mostly shoot together, B 1, C 4, D 1. Until 14 Dec 2026 the grade
  came from the spread below (over 20% of the estimate B, over 40% C, over 80% D, with limits for shared shooting).
- **Spread over alternative assumptions** (the range until 14 Dec 2026): each named alternative is still computed
  in full: raw detected rates; per-robot or per-stream-density efficiency; launches of robots with unreliable hub
  shooting kept; unassigned launches ignored; lag -/+0.5 s; teleop human-player launches given to the robot
  nearest the outpost. It is reported in `fuel_report.json` (`scenario_totals`, `sensitivity`) and as the low and
  high of the human player and unattributed balls in `alliance_fuel.csv` (`human_player_low` / `_high`,
  `unattributed_low` / `_high`). Those four columns are left as they were: they are the spread over the
  alternatives, not the kind of range the robots have, and the site does not show them beside the new robot
  ranges. The spread no longer sets the grade. It was too narrow as a range because the
  alternatives are variations of one attribution of the launches that were seen. The best estimate uses one
  efficiency per alliance, treats launches of robots that failed the hand-label precision check as false
  (`LOWPREC`, only when `shots/truth.json` labels exist), splits candidates, and uses the fitted lag.
- The delay between a launch and the score bar is fitted per match. Its spread (standard deviation) is at least 0.4 s
  (`MIN_SPREAD_S`): a narrower fit is a spike on noise and is made again with that limit, noted as `refitted_from_spread_s` in
  `fuel_report.json` `kernel.fit`. Without it 2026onwin_qm9 had 79 of 405 fuel without a source, with it 11. Of 66 real matches
  with many launches and a clear fit no other had less than 0.43 s; the median is 0.75 s.
- Periods in `robot_fuel.csv` are by estimated launch time (auto includes the disabled transition), except that auto ends with the score bar, as in the
  official auto fuel (see "Autonomous ends with the bar"); `fuel_timeline.csv` is cumulative in counter time.
- "Wasted" hub launches: own-hub launches whose expected counting time falls when the hub cannot count (arrow off
  for more than the 2.8 s counting tail measured on the counter). Launches whose balls would be counted after the
  buzzer are listed separately (`after_buzzer_hub_launches`).

Passes and dead time on the site are not computed by these stages: they come from separate analyses over the
launch and track files (`dashboard_extras.py` joins them; definitions in [architecture.md](architecture.md)). A match with
`tables.robot_launches` takes neither from there: its passes are that table's (null while they are not counted), and the season build
works its dead time out from the exported match by the same rule (`dead_time.py`).

### Launches per robot from the alliance views (`FRC_VIEW_LAUNCHES`, off by default)

The field camera's launch finder misses many balls of a fast stream (experiment 94: 49% of simulated launches found and
given to the right robot). The two low alliance views show nearly the whole flight from a shooter to its hub, with larger
balls. With `FRC_VIEW_LAUNCHES=1` the batch runs `view_launches.py` after the fuel stage; alone it is
`python -m frc_vision_scout.view_launches --match <match>`. It counts **launches** at the robot's own hub, misses
included. It does not say which balls went in. With this switch alone nothing reads its files: `launches.csv`, the fuel split,
the export and the site stay as they are, and a failure is printed and the match goes on. To use the counts for the fuel
split and in the export is the default, without this switch (next section).

It needs `tracks.csv`, `launches.csv`, `overlay_summary.json` and a fitted view in `view_cameras.json`, so the view pass
must have run, and the split layout (Ontario). It decodes the video once more. In two processes
(`FRC_VIEW_LAUNCHES_WORKERS`, default 2; 1 = one process, same numbers) it takes about 45 to 65 seconds a match, longer with the passes, on two
cores of the batch PC. The older counter's throws by people are added on the large bar's screen with the field from row 256 (`FRC_THROWS_BOTH`: unset = there only, `1` = wherever the field camera is counted, `0` = nowhere; see below).

1. Balls (`view_balls.py`): moving yellow in both views, touching balls split. A pixel that is always yellow is dropped
   unless it differs from its own average colour, because the lit wall at provincials is yellowish.
2. Arcs, then flights: each arc is fitted as a flight under gravity from one of the six robots, a human player or the
   hub's outflow, with a soft prior toward the own hub. The ball's size through the lens helps to tell near from far.
   Where the tracker only carried a robot on, its launch point may lie further off, the more so the longer ago the robot
   was seen (up to 1.5 m, 5 ft). A flight that comes down in this end's hub never goes to the other alliance.
   A robot the tracker found for less than one second of the whole match has no place at all and launches nothing
   (`leave_out_unseen`, Jan 2027): its path is a guess, and it took launches from the robots that did play. In
   qualification 22 at the University of Waterloo that cost 15 to 28 of 334 attempts, depending on where the guess ran.
   On six simulated matches with a robot hidden that launched nothing (three cases), the other robots' counts were off
   by 171 in all without it and by 202 to 219 with its guessed path. The limit stays at one second because a robot that
   does launch or pass while nobody sees it would hand its launches to its partners.
3. Choice: best flights first, and each must explain yellow that no counted flight explains. Then each robot's own
   flights propose more launches between them, and launches the field camera or the other view saw are tried in the
   shooter's own picture. A field-camera launch counts alone only where that picture could not have shown it.
4. Some flights are hidden at the same places every time: high lobs from the wall behind the tower start behind it, and pale fuel
   cannot be told from a lamp. The match's own well-fitted flights show where such places are (`Picture.learn_blind`), and a missing
   ball there is no evidence against a flight that is strong otherwise and comes down in the robot's own hub (experiment 102, Dec 2026).
   On 12 simulated matches this changed nothing (378 launches counted that were none, before 379). On 404 re-matched ones it added 1.4% to
   the count (Durham 10%), and after an added launch the score bar rises as after the others.
5. A launch from the own side is a shot, any other a pass (the own-zone rule). Match time only.
6. Two balls fired side by side may never separate in the picture. A flight's yellow area against one ball's, and how
   often this robot's flights are that large, give the chance that it stands for one ball more. Per robot as many flights
   count twice (`maybe_two`) as these chances add up to.

Frames become seconds at the match's own analysis rate (`view_launches.fps`, also for the Blood kernels). Until 27 Dec 2026 it was 30 for
every match, which bends flights wrongly in videos of 25 to 29 frames a second. Rates within 1.5% of 30 (29.55 to 30.45) still count as 30:
the limits were measured that way, and the matches counted before keep their counts.

| File | Content |
|---|---|
| `view_launches.csv` | one row per flight: launch frame, robot, `target` (`own_hub`, `pass`, `human_player`), evidence, `seen_by`, `maybe_two` |
| `view_robot_launches.csv` | per robot: `launches` (= `flights` + `maybe_pairs`), `low`, `high`, `view_fitted`, and `passes`: a few clear ones from the alliance views, no count; with `FRC_VIEW_PASSES=1` those of `view_passes.py`, with `passes_low`, `passes_high`, `passes_open` |
| `view_launches_report.json` | frames, views used, totals, seconds |

How good it is (experiment 94, part 3; version 2, frozen before the tests of 22 Dec 2026):

| Held-back test | | Version 1 | Version 2 |
|---|---|---|---|
| Eight real matches, one fast shooter each, 2,725 shots counted by AI models (themselves 2 to 5% low) | total | -10.1% | -3.9% |
| | robots within 20% / 10% | 4 / 3 of 8 | 8 / 6 of 8 |
| Four simulated matches in the realistic look, 2,682 shots, exact truth | total | -10.3% | -5.4% |
| | found and given to the right robot | 83% | 89% |
| | launches counted that were none | 128 | 121 |
| | mean / median error per robot | 16.8 / 4.5 balls | 10.8 / 5.5 |
| | robots within 20% (or 5 balls under 25) | 75% | 96% |

The simulated ones are new pictures of matches whose movement and launches the method was developed on. The older
field-camera launch finder finds and names 49% of simulated launches.

**Shots, version 2 or 3** (`FRC_VIEW_SHOTS`). `2` is the default. `3` expects robots outside their own side to throw toward their own
wall. On eight held-back simulated renders (6,302 shots) it found and named 89.6% instead of 88.5%, but counted 342 instead of 305
launches that were none, and 89% instead of 91% of the robots came within 20%. Ontario only; Houston and California never use it.

**Passes** (`view_passes.py`, `FRC_VIEW_PASSES=1`; off by default and to stay off: see the last test below). The split layout with a field
calibration. A pass starts anywhere outside the own side, so no single camera shows them all. The counter also runs on the field
camera's picture, searched in the same pass over the video. The event's title banner covers the top of that picture: it is found
as a steady dark grey box and counts as hidden. What can be a pass follows the owner's rule and physics: launched outside the own
side, down at least 10 ft (3.05 m) nearer the own wall (5 ft for a flight the field camera saw clearly), on the field
(up to 2.5 m past its own wall, which stops long passes; 1.5 m elsewhere), and not at the opponents' hub. Then the lists of the field camera and the two views are joined ball by ball.

Two rules since version 3.1 (experiment 94, part 6):

- **Hops.** A ball that hops on the floor or in a robot, or bounces after somebody's pass, rises little. A flight that rises less than
  1.8 m (5.9 ft) counts only in a burst: at least two other passes of the same robot within 1 s, launched within 2 m/s (6.6 ft/s) of it.
  Some robots do pass that low, but in streams; a plain height line would lose those.
- **Partners side by side.** Where another robot of the alliance explains the ball nearly as well (chi2 less than 12 worse) and the named
  one has no sure pass in the alliance's unbroken stream (no pause over 2 s), the ball goes to the partner with the most sure passes in that
  stream, two at least. Hops are taken out first: they would make a passer of a robot that never passes.

Since version 3.2 (part 7) a robot's own passes vouch for its weaker ones. A flight launched within 1 s and 1.5 m/s (4.9 ft/s) of two of
them counts when one alliance view saw it with evidence 0.5 (0.9 otherwise), or when the field camera saw 50% of the stretch it should
(70% otherwise), mostly on balls no counted flight has. Tried without gain on real matches: counting balls side by side by their yellow
(it works in the simulated ones), and a lower homeward line inside a burst.

A pass only one view saw must also start within 1.5 m (4.9 ft) of its robot's track: a robot the tracker had lost was given a partner's
scoring attempts, seen from the far side.

Since version 3.3 (part 8), made after the misses of the second sealed test were traced one by one:

- **A bar over the field picture** counts as hidden, as the title banner does (`layout.window_covered`, from the layout). Before, a ball behind it was
  "looked for and not there", and the flight was refused. Of the 2026 layouts whose passes can be counted this is `large_top` (Durham's last
  qualification matches and playoffs); in `large_low_views` (Chesapeake) the field picture has fewer rows than the window, which is treated the same way.
  The other layouts with a bar or other pictures inside the window (`large_top_short`, `large_top_stone`, Texas) have no alliance views to count in.
- **Low throws of a busy passer.** A flight the hop rule refuses counts when it goes 10 ft homeward and the robot has 8 other passes within 5 s.
- **A second reading of an interlaced, enlarged field camera** (`half_pictures.py`). Durham's field camera is a 486-line interlaced picture stretched to 1080
  rows, which `interlace.py` cannot see. The stripes are measured on 30 pairs of frames; where they are there, the balls are searched in both half pictures too,
  and a flight counts when it is no ball of another reading (over 20 px apart in the picture all along). It needs the video
  (kept sightings hold no half pictures; without a video this is said and the camera read once) and about 85 s a match on a Mac mini. In the two Durham
  playoffs it was built on, 134 to 151 of 194 passes, 2 more that never happened.
  McMaster, Waterloo and Niagara are woven row by row; there it brought as many wrong passes as right ones and stays off.

Since version 3.4 (part 9), made after the misses of the third sealed test were traced one by one. At North Bay the field camera stands low on the near side:
of a throw along the far wall it shows 8 to 20 of 40 frames, because the title banner and the picture's upper edge cover the rest (the hubs hide about 2).
The alliance views show 16 to 40 of them, but the counter refused most of those flights.

- **What only an alliance view could show.** A flight counts when an alliance view saw at least 15 balls of it, within 2 px of the fitted path, although its
  start or a long stretch was hidden, if it begins at a robot within 31 ft (9.5 m) of that view's wall, on balls no other flight has, and if the field camera
  could show at most 25 frames of it. The last condition is what tells real ones from false ones: where the field camera should have shown a throw and did
  not find it, it was a partner's scoring attempt or nothing. It takes the place of version 3.3's rule for hidden starts.
- **Every robot may have thrown it.** The alliance views used to look only for robots within 31 ft (9.5 m) of their wall. A pass from farther away was then
  given to an opponent standing nearer and dropped. Now every robot is considered, for the passes only; the scoring attempts are counted as before.
  A flight of such a far robot that only one view saw still counts only if the field camera could show at most 25 frames of it.

Since version 3.5 (part 10), made after the 165 misses of the fourth sealed test were traced one by one: most lie in series the counter knows already.

- **Counted passes vouch for refused flights.** A refused flight counts when three counted passes of the same robot within 5 s were launched within 2 m/s
  (6.6 ft/s) of it, if at least 8 balls of it were seen, it begins at the robot, on balls of its own, and 3 frames or more from the robot's other passes.
  This is for an alliance view's flights with a hidden start or stretch, where the field camera could show at most 25 frames, and for flights that come down
  more than 1.5 m (4.9 ft) past a side wall, in every camera (there within 3 m/s = 9.8 ft/s).
- **Over the opponents' hub in series.** A flight may come within 2.5 m (8.2 ft) of that hub (4 m otherwise) when two others of the robot within 5 s do so too, alike.
- The open share (below) is worked out after passes in stretches shown twice, and balls already counted as scoring attempts, are dropped.

Since version 3.6 (part 11), made after the fifth sealed test, where one robot had 11 false passes.

- **A pass rises, whichever camera saw it.** A robot parked at the exit of the opponents' hub gets the scored fuel over it, and the fuel bounces off homeward, ball after
  ball, as alike as a series of passes. Those flights start at the floor and rise 0.4 to 0.5 m (1.2 to 1.8 ft), no higher than the robot. The field camera's flights always had to
  rise 1.3 m (4.3 ft) to be a pass; now an alliance view's have to as well. A lower one vouches for nothing. Robots that do pass from beside that hub keep their passes:
  those rise 1.4 m (4.8 ft) or more.

Tried and left out in version 3.5: the same vouching for field-camera flights with a hidden start or few balls (one match left out: 16 right for 7 wrong), and for flights of
the alliance views that the field camera should have shown (most of the simulated false ones came from there).

Tried and left out before: short field-camera flights like the robot's own passes (one match left out: 3 right for 2 wrong), and balls side by side. In the simulated
matches the found spot's size and shape tell a pair from a single ball; in real pictures they do not, and a second flight on the left-over spots appears beside
single balls as often as beside pairs.

The range is `passes_low` = the smaller of 0.95 n - 3 and 0.9 n - 2, and `passes_high` = (1.15 + 1.5 hidden share) n + 3; 0 to 1 for a robot with nothing counted.

With the switch off nothing of this runs and the passes in the export are null. With it, the shots stay the same row for row, and
`tables.robot_launches` gets per robot and period `passes`, `passes_low`, `passes_high`, and per robot `passes_open`: the share of an
expected pass the field camera could show from where the robot passed. Where the banner hides much (0.4 to 0.8 at provincials
Technology, 0.85 to 1 elsewhere) many passes are missed, and the count is a lower bound; the site decides what to say. A robot without a
counted pass has the median of the match, a match without any has null. An alliance whose own view could not be placed has null passes.

**Afterwards, without the video:** `FRC_KEEP_SIGHTINGS=1 python -m frc_vision_scout.view_passes --match <match>` adds the passes to a
match counted before, from the kept sightings (`view_ball_sightings.npz`, `field_ball_sightings.npz`). Every other row stays as it is.
Then export the match again with `FRC_VIEW_PASSES=1`. On `2026onnob_sf7m1` this gave the same rows as counting from the video.

**Houston and California: null.** Their one field camera shows whole flights, so the method might work there, but it was never
tested on passes and there is no second camera to join.

| Test | Reference | Counted |
|---|---|---|
| Eight simulated renders held back (new pictures, launches known from development), 1,191 passes | exact | total 0.0%, 92% found and given to the right robot, 53 that never happened |
| Sealed clips of three robots, all at provincials Technology (banner) | 312 by an AI model | 154, of which 146 match |
| 5885 in `2026onbar_qm18`, free view, own number written down first | 105 by an AI model | 100 |
| Every counted pass of `2026onnob_sf7m1` looked at by a Claude agent | none | 95: about a quarter are no passes, 8 stand under the wrong partner |

Those tests are of version 3. Version 3.1 was built on the simulated matches, the clips of development and `2026onnob_sf7m1`, so these are no
test of it: that match 75 counted, all 75 passes of the right robot (before: 86, of which 67); simulated 86.3% named right (before 88.8%), 62
under a partner (68), 42 that never happened (52).

Then came a sealed test of version 3.1 on six whole matches it had never seen (27 Dec 2026; reference by an AI model, 219 passes): 72.6% found
and given to the right robot (bar 75%, missed), 0.31 false ones a robot and match (bar 1), the range held for 83% of the robots (bar 85%, missed).
39 of those 219 do not go 10 ft homeward, so they are no passes by the rule above. On the 180 others, version 3 and 3.1 both find 87.2%, with 20
and 11 false. Version 3.2 was built on these matches (89.4%, 11 false), so they are no test of it.

The sealed test of version 3.2, on eight other whole matches (27 Dec 2026, 617 passes 10 ft homeward): 74.7% found and given to the right robot (bar 75%,
missed by two passes), 13 false, the range held for 90% of all robots, but only for 10 of the 15 robots with three passes or more.
Four of the 617 (5406 in `2026onham_qm29`) lie in ten seconds that the video shows twice (`stalls.py`) and are counted twice in the reference; the counter leaves such stretches out.
Version 3.3 was built on all fourteen matches of these two tests (691 of 797 = 86.7%, 27 false, 19 under a partner), so again they are no test of it.

The sealed test of version 3.3, on eight other whole matches (27 Dec 2026, 419 passes 10 ft homeward by an AI model, a blind second count of 42
clips 192 against 188): 77.1% found and given to the right robot (bar 75%, held), one under a partner, the range held for 88% of all robots. Missed: 16 false
ones for one robot (bar 5), the count within 20% for 6 of 13 passers (bar 75%), the range for 7 of 13 (bar 80%), and three passers under half
counted. North Bay 57 of 103 (55%), the other three events 266 of 316 (84%). At least 8 of the 35 false ones are real passes the model missed.

Version 3.4 was built on all 22 whole matches opened so far, so these are no test of it. Against the sealed counts it finds 1,043 of 1,216 passes (85.8%;
version 3.3: 1,014) with 77 false ones (62). Looking at the clips where counter and count differ most showed errors in the counts themselves: throws at the
robot's own hub taken for passes, streams nobody had noted, seconds shown twice. Against a corrected list, which a Claude agent made while looking at the
counter's flights too, it is 1,080 of 1,250 (86.4%; before 82.9%) with 42 false ones (40). On the twelve simulated matches 90.1% are found and given to the
right robot (88.0%), 42 are under a partner (55) and 29 never happened (33).

The sealed test of version 3.4, on eight other whole matches (28 Dec 2026, 617 passes): 452 found and given to the right robot = 73.3% (bar 75%, missed),
18 false ones.

Version 3.5 was built on all 30 whole matches opened so far, so these are development figures and no test of it. Against the corrected lists it finds 1,585 of
1,867 passes (84.9%; version 3.4: 1,532 = 82.1%), 27 under a partner (31), 61 false (60), 41 counted twice (32), no robot over 5 false. On the eight matches
of the last sealed test alone 498 of 617 (80.7%, before 73.3%). With constants chosen on the other 29 matches each time, the gain is 44 right (not 53), with 2
more false, 8 more counted twice and 3 fewer under a partner. Of the 53, 43 come from three matches with long series. The twelve simulated matches change little: 90.2% (90.0%), 31 that
never happened (29). A range refitted with one match left out was worse, so it stays.

The sealed test of version 3.5, on eight other whole matches (28 Dec 2026, 400 passes): 353 found and given to the right robot = 88.2% (bar 75%, held), 0.44 false ones a
robot and match (bar 1, held), 6 under a partner, the range held for 96% of the robots. Eight of the nine bars held. Missed: no robot over 5 false. One had 11, ten of them
fuel that fell out of the opponents' hub onto it.

Version 3.6 was built on all 38 whole matches opened so far, so again these are development figures. Against 3.5 on the same input (the older Durham matches without their
second reading) it counts 67 false ones (78) and finds 1,910 of 2,267 passes (1,911); no robot is over 5 false. Simulated: 25 that never happened (31), the rest the same.
Lines anywhere from 0.6 to 1.5 m differ by one pass, so the height was not fitted.

**Do not show `passes`.** The clips were chosen stretches, mostly of passing robots. In the one real match checked from start to end, balls
hopping on the floor or in a robot were counted as low, short passes (20 of the 21 flights that rise less than 1.7 m), and one robot
got its firing partner's passes. Later versions are made against both, but none has passed a test on whole matches it had never seen yet.

Other known limits: balls fired side by side stay one lump, seen from the far corner above all; there, balls that cross a
bright arena screen wash out; where the tracker has a robot in the wrong place its shots go missing or to a partner; human
throws are unreliable. The range holds the truth for 67 of 72 simulated and 46 of 47 real development robots.

#### Houston and California: the same counter in the field camera

In that layout (`cmp2026`) the two [side views](#side-views-of-the-houston-and-california-layout-frc_side_views-on-by-default)
end just above the hub: the top of every flight and nearly every fall into the hub are cut off. Counting there finds no more than
the old launch finder (54% against 60% on the simulated Daly match, 11% on Einstein). But the field camera stands much closer
than in Ontario: a ball is 6 to 13 px in radius and in the picture for its whole flight. So the same method runs on that one
picture (experiment 102), with the same switches, files and columns. It needs `calibration.json`, `tracks.csv`,
`launches.csv` and `overlay_summary.json`, and no side views. Differences:

- The search covers rows 0-703 of the frame as broadcast (`view_balls.field_area`), without the score bar.
  What counts as score bar depends on the kind of match (`layout.bar_boxes`, 26 Dec 2026). Under the bar of a qualification lies open
  picture from row 128 on; only the shift box in the middle reaches down to row 165. In a playoff the team rows cover it to row 163 at both sides.
  Before, rows 128-170 were hidden in every match. A robot right behind its hub throws nearly straight up, so its fuel rose and came down in just
  these rows: about ten pictures of every throw were missing and no flight was found (`2026arc_qm38`, `2026arc_qm12` and `2026arc_qm41`, looked at by eye).
  Einstein, whose bar has the divisions' logos outside, keeps the wide mask. The bar itself makes no false fuel: in eight matches no spot of
  4 px in these rows is yellow in 1% of the pictures. `FRC_BAR_MASK=wide` = as before. The other layouts' bars were compared with their masks too; those fit.
- A launch must rise over 1.7 m (5.6 ft, `OVER`). This removes balls bouncing on the floor and in robots: false launches on
  the simulated Daly match fell from 597 to 19.
- A flight from outside the own side into the own hub is not believed (scores come from the alliance zone). Except from a robot the tracker had lost, see "A robot the tracker lost".
- Balls fired side by side count by the yellow they show, up to three to a lump (`LUMP`).
- **Interlaced videos** (`view_balls.woven`; since 23 Dec 2026 the frames arrive with the stripes undone, [see above](#interlaced-pictures-frc_deinterlace-on-by-default-since-23-dec-2026), and the even rows used here are the same): in the Curie Division of the 2026 Championship (all 14 videos looked at, none of 53
  others) every frame is woven from two instants and a fast ball is two striped ghosts. There one instant of every frame is used. Without it the counter found
  56 launches in `2026cur_qm101` for 586 fuel, with it 634.
- `view_launches_report.json` and `tables.robot_launches` have the `source` `field_camera_v3`; the high of the range is wider.

How good it is (experiment 102). Final test in simulation, scored once: the two Houston matches in the realistic look, with full
stands behind the field, against today's launch finder on the same tracks. The pictures were new, but their movement and launches
repeat matches the method was developed on, so this shows that it survives a new look, not how it does on new play:

| | Daly (high camera), 806 shots | Einstein (low camera, 13 shots a second), 1,358 shots |
|---|---|---|
| Found and given to the right robot | 60% -> 90% | 32% -> 77% |
| Total | -30% -> +1% | -64% -> -19% |
| Robots within 20% | 2 -> 6 of 6 | 2 -> 4 of 6 |
| Launches counted that were none | 46 -> 53 | 29 -> 9 |
| Mean error per robot | 40 -> 8 shots | 145 -> 43 |
| True shots inside the range | 6 of 6 | 6 of 6 |
| Fuel per robot, split from these counts, mean error | 9.0 -> 3.7 balls | 26.0 -> 7.3 |

On 51 real matches held back (102 alliances) there is only the score bar. A counter that sees every launch cannot be below the
balls scored:

| Launches (robots and human throws) below the fuel on the bar | Before | Now |
|---|---|---|
| Curie (interlaced) | 13 of 14 alliances | 2 |
| Houston, other divisions | 26 of 38 | 5 |
| Half Moon Bay | 21 of 22 | 4 |
| Central Valley | 1 of 14 | 0 |
| Pinnacles | 6 of 14 | 0 |

Together 11 of 102 alliances against 67 before. The last 19 of these matches were the real test, with two rules written beforehand,
and **both failed**: 5 of 38 alliances (13%) were below the bar, allowed were 10%, and one alliance with 100 or more fuel
(`2026caclv_qm25` blue) had 2.6 times as many launches as fuel, allowed was 2.0. In Ontario the count from the alliance views falls
below the bar in 7 of 60 alliances (12%). The simulated total (-11.5% over both matches, allowed was 10%) failed as well. The count
is used all the same, under its own source name: the alternative for these matches is one that finds less than half of the shots.

A Claude agent looked at fifteen drawn robots on video for a few seconds each: of ten with a high count nine are the robot that
shoots, one is doubtful (`2026cur_qm80`, 3847 or its partner 10254); the five with a low count shoot little or not at all there.

Known limits:

- **A shooter right behind its hub**, seen from the field camera, is undercounted, sometimes by most of a burst: the hub or its own
  first small balls hide the rise and the score bar the top. This is behind the worst cases found (`2026joh_qm33` red: 381
  launches for 582 fuel).
- Very fast shooters under the low camera come out up to a fifth short. The high of the range allows for it: 40% above the
  flights, 20% in Ontario (chosen on the older pictures of the same two matches). On the 102 real alliances the fuel on the bar is
  above the sum of the robots' highs in 6, in 4 when the human throws are added.
- At Central Valley the robots' launches are 1.5 times the fuel, elsewhere 1.0 to 1.2. In the pictures looked at nearly every
  counted flight has a ball, and the flights come down farther from the hub's middle there (30 to 40% within 0.75 m, 2.5 ft, at
  other events up to 60%): shots that miss. Where an alliance with 100 or more fuel has more than twice as many launches (robots
  and human throws), the low ends of its robots are taken down until they add up to no more than the bar
  (`fuel_views.doubtful`); 2 of the 102 alliances.
- **Fuel on the floor** (24 Dec 2026, experiment 109). Utah's camera is high and near: robots push hundreds of balls over the floor there, and
  short straight pieces of 8 or 9 frames passed as flights. The event had 3.4 attempts a fuel, elsewhere 1.1 to 1.6; the worst robot had
  775 for 8 fuel (`2026utwv_qm40`, 4175). Two rules, for the field camera only: `ROLL`, a ball rolling straight over the floor at up to 5 m/s
  (16 ft/s) explains the sightings as well as the flight does; `TUMBLE`, the piece is as slow, fits badly and hardly moves (fuel tumbling
  in a hopper or a heap). On five Utah matches the attempts a fuel
  fell from between 3.3 and 8.8 to between 1.3 and 2.5; at Sacramento, San Francisco and Daly 0 to 2% of the flights went. A Claude agent
  looked at 24 rejected pieces of Utah, Daly and Sacramento in the video: none was a launch.
- **A count that cannot be** is not used: more than twice the fuel on the bar plus 100 attempts (`fuel_views.MANY`, `too_many`). The alliance is split
  from the field camera's launches as before the counter, shows no attempts and gets grade B at best; `fuel_report.json` and `meta.json` hold
  `attempts_impossible`: `{alliance: [attempts, fuel]}`. Not for Ontario's alliance views.
- **Fuel that no attempt explains** (24 Dec 2026, experiment 109). At Tallahassee, a near camera 7 m up, 13.9% of the first ten matches' fuel had no
  source, elsewhere 0.5 to 4%. Eighty such moments were looked at blind in the video:
  - **The counter had seen a flight that fits no robot in the time before** (55% of the moments): a person threw it, by share 77%, in a third look at 24 fresh moments
    92%. Such fuel now goes to the human player (`fuel_views.throws_seen`, `fuel._thrown`). It touches only fuel without a source: no robot gains or loses any. These flights are no
    evidence beside counted attempts, because that picture shows only pieces of the throws.
  - **No flight at all before it:** mostly a robot on the far side of its own hub, where the ball rises behind the hub and into the score bar. Giving it to the robots that
    stand there was tried and dropped: in a fresh look only half of it was a robot's, a third the right robot's. It stays without a source.
- **Too few attempts, and the older source knows still less.** Where the counter finds less than 0.8 attempts a fuel, the split falls back to the field camera's older launches. It now
  keeps the counter if those leave more of the bar's fuel without a launch 1.7 to 3.7 s before (`fuel_views.still_better`; only for the field camera's counts).
  `2026flta_qm1` blue: the older source left 120 of 161 fuel without a source and gave the main scorer 9%; seen in the video it has 78%, with the counter 73%. The attempts stay marked
  `attempts_low`, the grade is B at best.
  - Checked against the video in seven alliances, the counter's split is nearer in **six of seven**. Besides `2026flta_qm1`, readers who knew none of our numbers looked at 20 moments
    of each when the bar goes up (`bar_moments.py`, 24 Dec 2026). Distance = half the sum of the differences between the shares of the three robots, people and nobody, in points:

    | Alliance | Older source | Counter |
    |---|---|---|
    | `2026utwv_qm21` blue | 40.7 | **17.5** |
    | `2026utwv_qm28` blue | 41.0 | **23.5** |
    | `2026utwv_qm38` red | 70.9 | **11.2** |
    | `2026utwv_sf11m1` blue | 40.1 | **16.2** |
    | `2026flta_qm61` blue (25 fuel) | 85.8 | **41.8** |
    | `2026flta_sf11m1` red | **23.4** | 32.5 |

  - What stays wrong: in four of the six the strongest scorer gets 16 to 27 points too little. In `2026flta_sf11m1` that is 2992, which scores from the far side of the field beside
    the red tower, in a high arc. The counter finds few of those flights, and where 6647 scores in front of it at the same time, it finds 6647's.
  - No simulated match shows this case: with
  nearly half of the attempts taken out the older source was the better one there, and the rule fell back in 42 of 42 cases as before.
- What the two rules change elsewhere: in 44 matches of Sacramento, San Francisco, Pinnacles, Half Moon Bay, Daly, North Bay and Humber no robot's fuel, range or grade; at the
  field camera's events 1 to 2% of the fuel goes from nobody to the human players, in Ontario nothing. At Tallahassee's first ten matches nobody's share falls from 13.9 to 6.8%.
- `cmp2026_full` and `cmp2026_red_left_full`, the same broadcast without side views, are counted in the field camera since 2 Jan 2027 when the field's picture begins at row 160 and has at least 455 rows (see the blind test below).
- `cmp2026_red_left`, the same screen with red on the left, is counted in the field camera too. Compared with the score bar on the first ten matches of `2026tuak2` (29 Dec 2026):
  1.32 attempts a fuel, and by alliance and period attempts and fuel go together at 0.97 (140 pairs). Of 56 periods with 10 fuel or more one has fewer than 0.8 attempts a fuel
  (`2026tuak2_qm3`, blue, autonomous: 2 for 11). Against the same matches without the count the fuel graded C or D falls from 67 to 13% and the fuel with nobody from 8.7 to 1.4%;
  17 of 60 robots change by 15 fuel or more. No person has looked at those robots.
- The large score bar at the top of the frame (`large_full_top`) with the field window from row 256 on is counted since 29 Dec 2026 when the field's picture has at least 415 rows.
  It failed the blind test of 2 Jan 2027 and is kept by decision (second round, below)
  (`view_launches.COUNTED_SCREENS`). Each screen gets its row in that table only after a test of its own: ten matches from the fuel step on, once without and once with the count. By
  alliance and period:

  | Screen (event, matches) | Attempts a fuel | Attempts and fuel go together at | Periods of 10 fuel or more under 0.8 | Fuel graded C or D | Fuel with nobody | Counted |
  |---|---|---|---|---|---|---|
  | large bar on top, 415 rows (`2026txcmp1`, 5) | 1.37 | 0.969 | 1 of 47 | 6 to 3% | 1.5 to 1.2% | yes |
  | large bar on top, 447 rows (`2026vtbur`, 5) | 1.28 | 0.973 | 0 of 42 | 41 to 10% | 0.6 to 0.5% | yes |
  | large bar on top, 453 rows (`2026txhou`, 10) | 1.48 | 0.967 | 0 of 38 | 32 to 24% | 2.2 to 1.0% | yes |
  | large bar at the bottom, 540 rows (`2026ncelo`, 5) | 1.48 | 0.950 | 0 of 37 | 89 to 15% | 7.9 to 0.4% | no |
  | large bar at the bottom, 420 rows under a stone strip (`2026wilax`, 5) | 1.60 | 0.933 | 0 of 40 | 48 to 19% | 0.2 to 1.5% | no |

  Claude looked at eight robots whose fuel changes by 15 or more, four on each kind of screen: the counted split was the right one in all eight. No person has looked at them. The bar at
  the bottom stays uncounted all the same, because its attempts follow the score bar less closely. Not tested at that time: lower pictures (`2026txcmp`, `2026txmca`, still open), other first rows and the
  small bar on other screens (both in the next two points).
- **Blind test of more screens (2 Jan 2027).** Limits were written down first, then six events a screen were drawn at random, one match each, both alliances. At ten random moments an alliance when the score
  bar went up, an AI agent that did not see the count said from the picture which robot, or people, launched most; on 32 moments of simulated matches it named the right one in all 28 it called clear. No person has looked.

  | Screen | Attempts a fuel (1.0 to 2.5 in 11 of 12 alliances wanted) | New count names the same source (85% wanted) | Old one | Largest error in a robot's share | False flights | Counted |
  |---|---|---|---|---|---|---|
  | small bar at the top, field from row 160, no side views in use | 0.92 to 1.89, 11 of 12 | 99 of 113 (88%) | 68% | 18 points | 0 of 48 | yes, from 455 rows, where the picture begins at row 160 |
  | large bar on top, field from rows 400 to 540 | 0.50 to 2.35, 10 of 12 | 106 of 115 (92%) | 85% | 16 points | 2 of 48 | no |
  | large bar at the bottom, field from row 285 | 0.71 to 1.90, 9 of 12 | 91 of 116 (78%) | 82% | 55 points | 1 of 48 | no |
  | for comparison: large bar on top, field from row 256 (two matches) | 1.17 to 2.09, 4 of 4 | 30 of 37 (81%) | 73% | 8 points | 1 of 16 | since 29 Dec |

  The second screen failed on one match alone, `2026necmp_f1m1`: the alliances score 381 and 451 fuel in dense streams, and the count has only 0.50 and 0.67 attempts a fuel. On the third the count misses many
  throws by people and, with three robots packed in front of the hub (`2026vabla_qm42`, blue), disagrees with the picture about the robot. Of the small bar's test matches one (`2026mosl`) has side views and was allowed before; without it
  the count agrees in 83 of 94. Pictures of this screen that begin at row 210 or 225 (`2026ctwat`, `2026caasv`, `2026cacac`) were not in this draw; they were looked at in the second round and are not counted.
- **Second round (2 Jan 2027).** Fresh matches, the same limits written down first, the same way of looking. The large bar on top with the field from rows 400 to 540 got a second and last try without row 430, on
  six events of which nothing had been looked at; the field from row 256, counted since 29 Dec, sat the same exam with twelve events.

  | Screen | Attempts a fuel within 1.0 to 2.5 | New count names the same source | Old one | Shares off by over 20 points | False flights | Result |
  |---|---|---|---|---|---|---|
  | large bar on top, field from rows 400, 420, 440, 500 (6 matches) | 11 of 12 (11 wanted) | 106 of 114 (93%) | 86% | 1 of 12 (20.1; 1 allowed) | 4 of 47 | passes, counted |
  | large bar on top, field from row 256 (12 matches) | 19 of 24 (22 wanted) | 192 of 216 (89%) | 80% | 2 of 24 | 4 of 95 | **failed** (first limit); kept by decision, see below |

  **Row 256 did not pass.** It is still counted for new matches, by a decision taken on 2 Jan 2027 against the rule set beforehand, because the older counter does worse on the same twelve matches:

  | Same 12 matches, 24 alliances | Newer count | Older counter |
  |---|---|---|
  | Attempts a fuel within 1.0 to 2.5 (22 wanted) | 19 | 5 (9 with its launches that have no robot's name) |
  | Middle value of attempts a fuel | 1.40 | 0.83 |
  | Names the same source as the picture | 192 of 216 (89%) | 173 (80%) |
  | ... where people launched most | 42 of 55 | 49 of 55 |
  | ... where a robot did | 150 of 161 | 124 of 161 |
  | Shares off by over 20 points / largest error in a share, mean | 2 / 8 points | 3 / 14 points |

  At row 256 four of the five alliances outside have 0.84 to 0.96 attempts a fuel, three of them 1.1 to 1.3 with the people's throws counted in; the fifth has 3.5 (`2026mitry_qm7`, red). Where people launched most the count is right in 42 of 55
  moments, the old one in 49. Fuel that people threw and the split gives to robots: about 4% of the alliance's fuel, 2.7 a robot and match, at worst 10 (the old count: 2%). The looker
  named the right source in 27 of 32 simulated moments; in three of the other five the letters had been drawn on swapped robots, so 30 of 32 once that was set right, after the blind score. Where the tracker itself has swapped two
  robots, neither count nor this test sees it. The shares in both tables are robots' only. The people's own share is off by 37 points at `2026mibat_qm65` red (rows 400 to 500, passed) and by 58 at `2026mimas_qm63` red (row 256). The screens
  from rows 400 to 500 passed without room to spare: one alliance more outside, or one more share, and they would have failed.
  One match each of four pictures of the small bar that were not in the first draw: `2026brsp` (rows 160 to 666) is as good as the tested ones (18 of 19). The three that begin at row 210 or 225 are worse: `2026ctwat` 10 of 14 and 0.51 attempts
  a fuel for red, `2026cacac` 8 of 13 with two shares off by 24 and 42 points, `2026caasv` 7 of 15 because throws by people are missed. With the small bar the picture must therefore begin at the window's first row
  (`view_launches.FROM_FIRST_ROW`).
- **People's throws of both counters** (2 Jan 2027; on by default on the one screen it was tested on, the large bar at the top with the field from row 256, and off on every other: `view_launches.BOTH_SCREENS`. `FRC_THROWS_BOTH=1` or `0` says it for all screens counted in the field camera). The newer counter misses throws that begin past the edge of the picture, and it gives some of them to robots; the older
  one (`launches.csv`) finds more of them. Where it is on the two lists are joined (`view_launches.both_counters`): a throw of the older counter is added unless the newer one already has that ball (the two paths within 15 px at the older throw's first or last frame; the frames between are not compared) or a throw by
  the same alliance's people at most 4 frames away (the nearest first, each of them once; an older throw left over may share one and is then not added). A ball the newer counter gave to a robot or to the hub's outflow is not added. Every throw and who saw it is in
  `view_human_throws.csv`, and the fuel split uses this list. Only `view_robot_launches.csv` and the robots' rows of `view_launches.csv` stay byte for byte the same. The exported attempts can change a little: `shots_added` raises them to the fuel, and `attempts_low` counts people's throws too.
  Where the newer count is not believed (`too_many`, `too_few`) the older launches split the fuel, with the older counter's own throws, as without the switch. A count made with the other setting of the switch is made again before a fuel stage run alone (`fuel_views.counts_current`), and
  `check_event.py --data` calls an event with both kinds on one screen a fault. A setting of the switch must stand in the queue's `env`: the rematch tools drop it from the shell.

  Twelve fresh row-256 matches from twelve events not used before, limits set beforehand, each against the count without the switch. An AI agent named the sources from pictures without seeing any count; no person has looked. **All limits held, the first one narrowly.**

  | Same 12 matches, 24 alliances | Without | With the switch | Older counter | Limit |
  |---|---|---|---|---|
  | Names the same source where people launched most | 62 of 75 | 67 of 75 (5 won, 0 lost) | 68 of 75 | at least 4.3 more: held |
  | ... where a robot did | 124 of 150 | 124 of 150 | 106 of 150 | at most 1 fewer: held |
  | Shares off by over 20 points | 5 | 5 | 5 | not more: held |
  | Attempts a fuel within 1.0 to 2.5 | 21 | 21 | 4 | not fewer: held, as it must |
  | People's fuel the split gives to robots, net | 5.4% | 2.4% | 6.9% | not a limit |

  One moment fewer and it would have failed. The rule was changed once after the development round: the first plan also wanted 22 of 24 alliances within 1.0 to 2.5, which the switch cannot change. Of 40 added throws shown to the agent, 26 were a hand's, 1 was nothing and
  13 could not be told (only the two ends of such a path are known); of the newer counter's own 66 it called 55 a hand's and 8 nothing. The agent named the right source in 26 of 30 simulated moments. The largest change for one robot was 8 fuel.

  **The rule was changed after this test.** A reading of the code found that the joined throws also steered the split where the newer count is not believed, and that two throws 3 frames apart could count as three. Both are cured; the table above is the test as it was sealed. The same
  sealed labels scored again, no new pictures:

  | People's moments | Wrong without | Won | Lost | Needed | |
  |---|---|---|---|---|---|
  | As sealed | 13 | 5 | 0 | 4.3 | held |
  | Cured rule, same scoring | 13 | 5 | 0 | 4.3 | held |
  | Cured rule, the older counter in both columns where it splits the fuel (`2026inmis_sf9m1`) | 9 | 3 | 0 | 3 | held, margin nil |

  The last two lines are no second test: they score the same twelve matches and the same labels again.

  The other limits hold in both ways. On the twelve matches the cures change 6 of 72 robots by 1 fuel each, and people's fuel given to robots goes from 2.4% to 2.5%; the first fault had changed no fuel in any of the 30 matches looked at, the second had counted 11 throws twice.
- **Pale balls are not seen** (2 Jan 2027). In `2026inmis_sf9m1`, one of the twelve, the camera shows the balls almost white. The newer counter found 1 attempt for 417 fuel, because it takes only yellow of a saturation of 70 or more (`view_balls.LOW`): in this match 76% of the moving balls' yellow is below that, in the other eleven 1 to 13%.
  Such a match is caught (`fuel_views.too_few`): the fuel is split by the older counter, the attempts are raised to the fuel the bar proves and marked `attempts_low`, the match page says "at least" and no average uses them.
- Chezy Champs (`2026cc`, the bar `chezy`) has alliance views, but they end about 1 m above the hub and the counter found only 22 to 62 % of the fuel in them, so all six alliances fell back
  to the field camera's old launch finder. It is counted in the field camera (`view_launches.COUNTED_ABOVE_VIEWS`), in the field window alone: with the
  105 rows above it too the count was no better (1.17 attempts a fuel, 26 % C or D). The views still serve the names. Three matches, 1 Jan 2027: 1.18 attempts a fuel, together at 0.966, 3 of 34 periods of 10 fuel or more under 0.8, fuel graded
  C or D 54 to 19 %. On 14 stretches of video a Claude agent found the new count nearer in 13; no person has looked. Left for the next version, because it changes the kept sightings: the score
  bar over the field window (rows 105 to 181) is not masked in this search (`view_balls.field_area`).
- 25 live events with the large bar on top were made without the count: the Indiana championship, Columbus and Lafayette, Cabarrus, Granite State and UNH, Farmersville, Manor, Waco and the
  Mercury division in Texas, Lakeland in Wisconsin, and ten events and the four championship divisions in Michigan. Do not run only their fuel step again with this code: such an event would be made with two
  versions. They wait for a whole new run.
- Four live events have the screen with red on the left but were made before the count, so they have no counted attempts: St. Louis (`2026mosl`), Haliç (`2026tuhc`), Ankara (`2026tuak`) and
  Avrasya (`2026tuis5`). All 295 matches are counted with today's code. They are redone as whole events from the scoring
  counter and the fuel step on, not from the robot finder: they were found with `robot_pose.pt`, because this screen got Houston's finder only afterwards, and eight of them run with both finders (2 Jan 2027)
  changed no name, moved robots by 0.2 ft and lost sight of them a little longer with Houston's. `check_event.py` lists them as accepted (`ACCEPTED_FINDERS`).

It takes 1 to 1.5 minutes a match in two processes on the batch PC.

`view_launches.find_balls(match)` does the search of the video ahead of time (it needs the score bar's events and the layout, no tracks);
with `FRC_KEEP_SIGHTINGS=1` the counter later finds its results (10 s on `2026onbar_qm18`). The files are the same either way. In the season queue the
detector's pass [does it](#one-pass-over-the-video-and-other-time-savers-experiment-105-23-dec-2026).

### Fuel from the alliance views (`FRC_FUEL_FROM_VIEWS`, on by default)

Since 22 Dec 2026 the batch runs the launch counter above before the fuel stage (`FRC_VIEW_LAUNCHES` is not
needed), and the fuel split rests on its counts (`fuel_views.py`, experiment 103). `FRC_FUEL_FROM_VIEWS=0` gives the split from the
field camera's launches. For a single match `frc-vision-scout fuel <match> --force` does the same; it counts only when the
counter's files are missing or older than the tracks.

- For every alliance whose own alliance camera was placed, its robots' launches come from `view_launches.csv` instead of
  `launches.csv`; a flight marked `maybe_two` counts as two balls. Human throws still come from the field camera, which is the
  better of the two there (2.3 against 4.1 balls off per alliance in simulation).
- In Houston and California the counts come from the field camera (above).
- An alliance without a usable view, another screen layout, or a match where the counter failed is split as before.
- The rest of the model is the same: the delay from launch to count is fitted per match and partners share a counted ball by their
  launches in that window. Partners are given the same hit rate. A rate per robot fitted on the score bar was tried: no better in
  simulation (6.0 to 7.4 balls off against 6.0), not even with perfect counts.
- **The same fuel in both tables** (`alliance_views_v2`): each counted piece of fuel goes to a robot and the period of the launches that explain
  it, so a robot's fuel in auto and its scoring attempts in auto are the same fuel. Both add up to the match.
- **Autonomous ends with the bar** (`fuel.period_of_ball`, 2 Jan 2027; also in the split from the field camera). Fuel launched in the last moment of auto but
  counted from the start of teleop on is teleop's fuel, as in the official count, and the scoring attempt goes with it. Before, the launch alone decided.
  On 124 matches of 20 events the official auto count was met exactly for 230 of 246 alliances instead of 159 and within 2 for 244 instead of 232 (most
  too high: 24, now none; most too low: 3). 73 of 744 robots have another auto count, nearly all by 1 or 2; no robot's and no alliance's total or range for the match
  changed. Where nobody knows when the bar counted (it could not be read for over 0.2 s around the start of teleop: 10 of 5,582 matches; it stood still since
  auto and no results screen helps; a gap in the recording) the launch decides as before. Official numbers are only the check. A second agent's 69 other matches: exact for 128 of 138 instead of 72; where the bar stood still or could not be read around the start of
  teleop an alliance can still be far too high (2026pncmp_qm54: 152 for 96).
- A robot gets fuel up to its counted launches first, then up to their high, by period and over the match. Where the bar still has
  more fuel near its launches, the counter missed some: the robot's launches of that period go up to its fuel, and the high by as
  many (`shots_added` says how many). Fuel with no launch near it stays unattributed. Robots + human player + unattributed = the
  score bar, as before.
- **A side picture that stands still** (`view_launches.still`, 26 Dec 2026). At `2026chcmp_qm5` red's side camera is frozen for the first
  43 s while the match goes on. The counter finds no throw in it, and that fuel went to nobody or to the human player. Where hardly any fuel moves in a side
  picture (under 3 sightings a frame, usually 30 to 60) in six of ten seconds, the robots' throws are taken from the field camera. It misses more of
  them, so their range is wider. The stretches stand in `view_launches_report.json` (`still`) and `fuel_report.json` (`alliance_view_still`). A picture
  frozen for more than 80% of the match (`2026chcmp_qm1` to `qm4`) is handled by the next rule, as before.
- **Far too few attempts counted.** An alliance cannot score more than it sent. With fewer than 0.8 counted attempts (robots and
  human player) per piece of fuel on the bar over the match, that alliance is split by the field camera, as without a usable view, and no robot
  of it gets grade A. Its rows in `robot_launches` keep their source and get `attempts_low: true` and a high of at least the
  alliance's fuel (a robot that did not play has 0, 0 and 0 there, as everywhere). Over the match only: by period the ratio is noise, and the limit by period above covers it.
- In Ontario launches weigh more where the counter finds fewer of them: within 1.5 m (5 ft) of the alliance camera (79% found under
  the right robot) and where the tracker did not see the robot (80%), against 92% elsewhere (13 simulated matches). Their high goes
  up by half their number.
- `launches` and `shooting` in `frames.json` come from the same counter for these alliances, in the form they had, so the
  scoring bars, "scoring at 8 to 12 s", the shot map and the 3D replay show it. A counted launch has no stored path: it is drawn
  from the robot's place to the middle of its hub. Passes and human throws stay the field camera's; fuel that only the bar proves is not
  in there.
- **Range** (`shared_v1`, `fuel_range.py`): for alliances counted in their own alliance view the low and high are the estimate minus
  and plus a half width. It rests on the fuel the robot really shared with a partner, and a few pieces for any robot near the hub.
  Whole match and teleop: 6 + 0.5 + 0.7 x the shared fuel, errors of different periods taken as independent. One period:
  4 + 0.5 + 0.5 x the shared fuel + the fuel the bar proves beyond the counted attempts. The first part goes to zero for a robot
  that had nothing to share. A high never goes above what the bar and the other robots' lows leave, nor above the high of the
  robot's scoring attempts, in every period, in teleop and in the match; a low of the attempts is never below the low of the fuel.
  `range_method` of `robot_fuel.csv` names the method per robot; `meta.json` names the first one of the match.
- **Fuel scored while hardly any attempt was counted** (experiment 102, Dec 2026). A robot behind the tower or a graphic over the
  picture can hide attempts: the bar rises, the counter shows less than a third. The split then gives that fuel to whoever was seen. When
  such stretches hold 15% or more of an alliance's fuel, all fuel without enough attempts (under 1.05 each) can be any partner's that
  was within 5.5 m (18 ft) of the hub then: it raises that robot's high, of fuel and of attempts, and lowers the low of the robot the
  split gave it to. The estimate stays. `confidence_reason` and `fuel_report.json` `range.alliance_views.uncounted` say so. A bar that
  stood still and then jumps is spread over the standstill first. On nine simulated alliances with a shooter hidden that long the range
  held the true value for 93% of the robots at a width of 74, before 41% at 24. At the nine events with this layout 9 of 1,236 real alliances have it. With less
  than 15% (118 alliances) a rating from official counts was inside the range as often as with none, so those keep theirs.
- **How the range was set** (experiment 103): the narrowest that holds the true value for 92% of robots over the match and 91% in one
  period, over all and in every size group, on 21 simulated matches with one match left out at a time, 10% of the weight on
  alliances where one shooter loses half its counted attempts for a minute. The aim is 90%; the rest is a margin, because names on
  real video are less clean than in simulation. Tested once on three simulated matches with new movement (18 robots, real delay of
  the bar): 94% inside at a mean width of 38, before 94% at 50; one shift 94% at 15, before 88% at 11. Alliances disturbed as above
  hold only 79% over the match. On 32 real matches the match range went from 48 to 36 wide, for robots over 100 from 79 to 53; auto
  and a shift got wider (15 to 19, 11 to 14). `odds_unseen_v1` was too wide for robots that score much and too narrow for the
  others. It stays for alliances split by the field camera and for the field-camera counter, where this was not measured.
- **What giving fuel to a robot and a period together costs and brings** (`alliance_views_v2` against v1, mean error per robot, real delay
  of the bar): 6.2 to 6.0 over the match and 2.8 to 2.4 in one shift on the 11 simulated matches it was not tuned on. On the three of
  them with new movement alone the match got worse, 4.2 to 5.2, mostly McMaster (4.5 to 6.8, two robots of one alliance). It was
  kept because fuel and attempts then never contradict each other inside a match.
- **Grade** (`range_width_v1`, rule unchanged, no longer shown on the match page): it says how wide the range is compared with the estimate, nothing
  else. Read it for the whole match only. In one period a D is normal: a range of 14 around 12 pieces of fuel is a D though the number
  is as good as it gets (real matches: 64 of 170 autos, 113 of 606 shifts). An A does not say that all attempts were seen: 610 in
  2026onnob_sf7m1 has an A with a fifth of its attempts missed. `shots_added` and `attempts_low` say that.

| Output | Content |
|---|---|
| `robot_fuel.csv` | one more column, `launch_source`: `alliance_view`, `field_camera_v3` or `field_camera`. `hub_launches_detected` and the wasted and after-buzzer launches are the new counts |
| `fuel_report.json` | `launch_source`, `robot_launches` and `launch_frames` (the periods, for the export) |
| `meta.json` `launch_source` | `{"method": "alliance_views_v2", "alliances": {"red": "alliance_view", "blue": "field_camera"}}` |
| `meta.json` `tables.robot_launches` | one row per robot and period (`auto`, `shift1`.., `teleop`, `total`): `slot`, `team`, `alliance`, `period`, `source` (`alliance_view`, in Houston and California `field_camera_v3`, or `none`), `shots`, `shots_low`, `shots_high`, `shots_added`, `attempts_low`, `shots_unsure`, and `passes`, `passes_low`, `passes_high`, `passes_open` |

`shots` are launches at the own hub up to the buzzer, misses included. With `source` `none` the numbers are null: not counted,
not zero. `shots_unsure` are the shots among them that were fired while the robot's name was unknown (`id_state` `U`,
[identity.md](identity.md)): they were fired, but a partner may have fired them. Null without name grades
(`FRC_IDENTITY_CERTAINTY=0`) or with a fuel report from before 22 Dec 2026. The range does not use them: on six simulated matches
it held the truth for 32 of 34 robots; a low end without these shots was 27% wider and held no more, and higher high ends for
the partners caught the other two at one and a half times the width.

**The four pass fields are null** unless `FRC_VIEW_PASSES=1` is set for the count and for the export; it is off because the passes are
not good enough to show yet (previous section). The site's passes stay the field camera's detection in `launches.csv`, and the fuel
split never uses the counter's passes.
A robot that may not have played has `withheld` and no numbers. With the switch off no file changes by a byte.

How good it is (experiment 103; fuel per robot against exact truth, both methods on the same tracks and score bar):

| | Before, 13 development matches | Now | Before, 7 matches held back | Now |
|---|---|---|---|---|
| Mean error per robot | 16.8 balls | 6.0 | 15.0 | 5.9 |
| Robots within 20% (or 5 balls under 25) | 63% | 92% | 64% | 88% |
| Robots over 5 shots a second, total | -7.6% | -1.9% | -7.4% | -3.4% |
| True value inside the range | 68% | 90% | 60% | 88% |
| Mean width of the range | 55 balls | 33 | 45 | 29 |

The simulated bar counts a ball about a second after its launch, the real one after 1.5 to 4.6 s. With the counts delayed as on
real video the results are the same (mean error 15.8 against 6.2 on the held-back matches, true value inside for 90%). The
held-back matches are new pictures of movement and launches the counter had seen in older pictures. Known limits: the true
values outside the range are mostly small scorers (under 25 balls), who come out a few balls too high; a robot whose track is
wrong gets the wrong robot's launches; a launch count can lie below the fuel estimate, mostly for small scorers (their
ranges overlap).

On 32 real matches (26 provincials, 6 Niagara; no true counts) every alliance adds up to the bar, team averages rank as before
(agreement 0.93 over 68 teams), and grade D falls from 91 to 5 of 180 robots. Large moves go to the partner with more counted
shots. In 7 of 60 alliances the counted shots are fewer than the balls scored, so shots are still missed there; with the field
camera it was 59 of 60. 
**Very high lobs are missed.** In `2026onwel_qm17` the counter saw 9 shots of 9263 where the field camera saw 38, and its fuel
fell from 41 to 13. A Claude agent looked at the video: the shots are real and the name is right, but the balls go almost straight up
and leave the top of the picture. They rise at 8 m/s (26 ft/s); the counter expects about 5.8, and the fastest in the simulated
matches rise at 7.3. Over 7.5 m/s are 33 of 2,829 stored robot-matches (1.2%), mostly 9263, 9562 and 9569.

**Where it cannot count** (matches on the site, 23 Dec 2026): 102 of 2,061 have no count for either alliance, so
their fuel is split as before and their `source` is `none`: all of Cabarrus (71), whose broadcast has no alliance views, 23 of 61 at Durham (added after the re-match), 7 of 70 at Humber (qm5, qm6, qm8,
qm10 and the three finals) and `2026cahal_qm40`. In ten more one of the two alliances has no count: seven at Niagara, two at Technology, one at Windsor.
Of the events added since, the nine with one field camera have no count (UNC Asheville, Mid-Atlantic, Indiana, Apollo and Michigan's five), nor have three more matches at Humber and
`2026cancmp_qm74`; in seven matches one alliance has none (four at Chesapeake, three in South Florida).

### The same counter for every layout with one field camera (tried, off)

Asheville, Cabarrus and most events outside Ontario show one field camera and no alliance views. `view_launches.py` can count in such a picture (it takes camera
and window from the match's own fit and layout since 24 Dec 2026), but `one_camera()` let only the layout of Houston, California and Utah through.
Experiment 109 tried to open it for all the others at once. **That stays off: the test on the real event missed the condition set beforehand.** Since 29 Dec 2026 single screens are let in
(`view_launches.COUNTED_SCREENS`), each after a test of its own.

**Ten simulated Ontario matches, counted in the field camera only** (error of the fuel per robot, names left free):

| | Without the counter | With it |
|---|---|---|
| Mean of the ten matches | 14.6 | 9.7 |
| Alliances better / a little worse (5 fuel at most) / bad | | 15 / 4 / 1 |

The bad one is blue in `2026simcmp_f1m1` (16.3 without, 44.7 with): 107 launches of one robot were missed.

**Cabarrus, all 71 matches** (54 qualification matches in the measure, 28 teams; the measure and the limits were written down first):

| | Today's split | With the counter |
|---|---|---|
| Error of a team's mean fuel against its rating from official counts | 7.43 | 8.03 (difference +0.60, 95% -0.44 to +1.31) |
| Correlation with the rating | 0.937 | 0.936 |
| Off from what is seen in the video, ten alliances with the largest difference (points of share) | 10.9 | 7.2, nearer in 7 of 10 |

The condition was that the error against the rating falls; it did not. The last row was a blind look: agents that knew neither split said who launches in 200 pictures
taken when the bar went up. In those ten alliances the rating itself is 11.0 points off, as far as today's split. So the rating, a team's usual share, is a weak
judge of single matches in which one robot scores nearly everything, and the counter is probably better there than the first two rows say. That is a reading after
the fact, from ten alliances chosen for their difference, and no reason to turn it on. Where the counter was wrong it missed a robot that launches slowly
and steeply right beside or behind the hub (`2026nccab_qm35` red, `2026nccab_qm21` blue: about a quarter of the fuel seen, 1 and 4% in the count).
A rule that asks for at least as many attempts as fuel does not sort the good alliances from the bad ones (10.7 to 12.3 points off the rating where it holds).

**To try it again:**

- another event, not Cabarrus (Mid-Atlantic: 147 matches, the whole field from above, 1080p60, sightings kept), and no limit chosen on it;
- the video as the judge, written down first: a blind look at 20 or more alliances drawn at random, not at the ones that differ most;
- something against the misses beside and behind the hub, for example a detector for small fuel; below about 130 px a ball the simulated matches say nothing.

### Largest blob area (`FRC_SHOTS_AREA_MAX`)

The launch finder ignores yellow blobs larger than a cap. By default each match's own camera fit picks the cap, in the batch and in the single-match
commands alike. The fit gives the median area a ball covers 2 m (6.6 ft) above the floor across the field seen in the 540-row window. The cap is
2.69 (900 / 335) times that area, never below 360 px and never above 900 px. So balls up to 134 px keep 360 px (Oshawa, Cabarrus, Hemlock, Israel,
Apollo), and from 335 px on it is the championship's low, close camera with 900 px (on the simulated Einstein match launches found went from 209 to
635 of 828, experiments 68-69). A match with no camera fit gets 360 px.

Until 24 Dec 2026 every camera below 335 px had 360 px (experiment 109 changed it). At Utah (257 px) that lost most human throws beside the camera. What the
growing cap does:

- **Twelve simulated matches:** the error of the fuel per robot falls from 11.0 to 9.6, nearly all of it at North Bay (22.2 to 8.7); no match gets worse by
  more than 1.4. Where the ball is as large but few blobs were lost (Daly) it finds nothing new.
- **Twenty real matches** (five each at Utah, Sacramento, San Francisco, North Bay): the human players' fuel rises where the cap cut throws off (Utah blue
  from 4 to 11% of the fuel, Sacramento blue 10 to 14%, North Bay red 2 to 5%) and stays elsewhere; a robot's fuel moves by 8 at most, because there the
  attempts come from their own counter (`view_launches.py`). The distance to the ratings from official counts does not change.
- **Looked at blind:** of 20 launches only the growing cap finds, 16 were real flights, 2 wrong, 2 unclear.

| `FRC_SHOTS_AREA_MAX` | Cap |
|---|---|
| unset, or `auto` | the camera fit picks: 2.69 times the ball's area, 360 to 900 px (the default; until 24 Dec 2026 only 360 or 900 px) |
| `0` / `off` | 360 px for every match, the behaviour before 19 Dec 2026 |
| a number, e.g. `700` | that many px for every match |

`shots_report.json` has `detection_stats.blob_area_auto` (the cap, the ball area in px and the threshold); when the cap is not 360 px,
`detection_stats.blob_area_max` also records it. The attribution of the low camera (`FRC_SHOTS_ATTRIB=auto`) still starts at 335 px. The
kept blobs are found again only for the cap they were searched with, so a match whose cap changed needs its video once more.

### Mac and PC do not give quite the same launches

The Mac and the home PC find slightly different yellow blobs in the same video: 0.24% more on the Mac in `2026utwv_qm1` (whether the decoder or the
blob finder makes the difference is not known). That gives 402 rows
in `launches.csv` on the Mac and 421 on the PC, with the same code (24 Dec 2026, experiment 109; one match). So repeat a step that reads the video on the
machine that made the event, or the whole event on one machine, and compare two versions only when one machine made both. Counting again from
kept sightings does not read the video and gave the same numbers on both (five Utah matches).

The score bar and the camera measurement can be read on a Mac for matches that the PC finishes. In ten matches of one event (29 Dec 2026) both gave the
same scores and the same clock in every picture. The camera fits were the same in eight; in the other two, places on the floor differ by at most
1.3 cm (0.5 in). Even so, one machine reads all the bars of an event, and the event's record says which one.

### Joining the pieces of one flight (tried, not merged)

A ball that is hidden for a moment gives two pieces, and each can become a launch. Experiment 109 joined two pieces also when they share one or two frames anywhere in the
picture (`FRC_SHOTS_SEAM_MERGE=any`), and when the second goes on as the first one's fit predicts with 2 px more room for every frame between them. On twelve simulated matches,
compared with the true paths:

| | Before | Joined |
|---|---|---|
| Balls counted a second time | 938 | 581 |
| Different balls found | 7,081 | 7,124 |
| Wrong launches a match | 139 | 114 |
| Error of the fuel per robot | 11.0 | 11.5 |

The counts get cleaner, the split does not get better (most of the loss is one match, `cmp_f1m1`, 17.3 to 21.2). On twenty real matches no robot's fuel moved by more than 2 beyond
what the larger blob area does. The code is on branch `fix/join-pieces` (654f419), for the day the launches themselves are published from this stage.

### Shots speed settings

Since 13 Dec 2026 the shots stage runs its fast paths by default, in the batch and in the single-match commands
alike. They give the same numbers as the original code: on 53 matches (51 from all 11 in-season events, plus `qm31`
and `2026onsca_qm21`) every shots and fuel output was byte-identical (experiment 25; `shots_report.json` compared
without its run time and memory). The default lives in `shots_fastfit.DEFAULT`; `FRC_SHOTS_FAST` overrides it.

| `FRC_SHOTS_FAST` | What runs |
|---|---|
| unset or empty | the default: `fit,batch,link,prefetch,cc,pipe,mpool,fitpool` |
| `0` (or `off`) | the original code: one tracklet at a time, Python loops (for checks) |
| `1` (or `all`) | every option below except `blobs` (today the same as the default) |
| a list, e.g. `fit,link` | those options only |

```mermaid
flowchart TD
  dec["Decode thread: video frames"] --> img["Image thread: yellow masks, background, blobs<br/>(mpool: several frames at once, OpenCV single-threaded)"]
  img --> lnk["Main thread: link blobs into tracks"]
  lnk --> fit["Batched flight fits after linking<br/>(fitpool: several stacked solves at once)"]
  fit --> cls["Merge, classify, attribute, write"]
```

- `fit`, `batch`: stacked least-squares fits (`shots_fastfit.py`), all tracklets fitted after linking. Same model; the
  sums are taken in a different order (relative differences about 1e-8), so a grid choice or a threshold could only
  flip on an exact near-tie. None did on the 53 matches.
- `link`: the track linker's searches use arrays; the search for a stopped track to continue is built once per frame
  instead of once per new track. Same values.
- `cc`: the blob list of each frame is filtered with arrays. Same values.
- `prefetch`: video decoding in a background thread. `pipe`: masks, background and blobs in a second background
  thread, so linking runs at the same time. Same operations in the same order.
- `mpool`: the per-frame mask and blob steps run for `FRC_SHOTS_MASK_THREADS` frames at once (default 4), each
  OpenCV call single-threaded; OpenCV splitting one 1920x540 image over every core spent about twice the CPU
  time for the same pixels. The OpenCV thread count is restored after the stage.
- `fitpool`: the stacked fits run in `FRC_SHOTS_FIT_THREADS` threads (default 4). Each solve is the same chunk of
  tracklets as without it.
- `blobs` (only when named, with `FRC_SHOTS_DEVICE`): masks on the GPU. Measured no faster than OpenCV, so not used.
- `FRC_SHOTS_DEVICE=cuda`: the batched fits on the GPU with torch (float64, byte-identical on `qm31` and
  `2026onham_qm22`). It saved only a few seconds with one match alone and would compete with detection and the
  bumper reader for the card, so the batch does not use it. `torch-cpu` runs the same code on the CPU for testing.
  `FRC_SHOTS_GPU_ROWPOINTS` and `FRC_SHOTS_GPU_BATCH` size the GPU work.
- The batch log's first line names the shots fast paths in use.

Measured on the batch PC (experiment 25), shots stage seconds per match; "three in flight" is three shots stages
at once on an otherwise idle machine, as the batch's three workers can have:

| Settings | One match alone | Three in flight |
|---|---|---|
| Original code (what the 730 site matches ran) | 104.8 (32 matches) | 114.9 (32 matches) |
| `FRC_SHOTS_FAST=1` before 13 Dec (`fit,batch,link,prefetch,cc`) | 26.6 (8 matches) | 38.5 (8 matches) |
| New default | 15.4 (32 matches) | 31.4 (32 matches) |

With three in flight the set of 32 finished in 393 s instead of 1486 s (12.3 s instead of 46.4 s of wall time per
match, shots and fuel). The site matches last ran with the original code (no batched-fit line in any of their 730
logs): median 113 s per match, 10% to 90% range 81 to 158 s.

Where the time goes now, one match alone (mean of 32): decoding runs in its own thread; masks and blobs in the
image thread take about 10 s, and linking (about 3.7 s) runs alongside them; the batched fits take about 4.7 s;
merging, classifying and writing about 1 s. The image work grows with the number of frames, linking with the
number of blobs, the fits with the number of tracklets of five or more points. Before, the original code spent
about 46% of its time on the flight fits, 30% on linking and 12% on classifying.

### Hot spots in Blood (`FRC_NATIVE`, on by default)

Since 23 Dec 2026 the slowest loops of the tracker, the shots stage and the scoring counter run in
[Blood](https://blood-lang.org) (`src/frc_vision_scout/native_src/blood/`, called through `native.py`). The Python code
stays as the reference and the fall back (experiment 106).

| `FRC_NATIVE` | What runs |
|---|---|
| unset or `blood` | the Blood kernels; any that fails goes on in Python and says so once on stderr |
| `off` | the Python code |

```sh
src/frc_vision_scout/native_src/build.sh                                  # for this machine
LLVM_BIN=<folder of llvm-ar and ld.lld> .../native_src/build.sh linux     # the x86-64 Linux library, also from a Mac
```

- The libraries for a Mac (Apple silicon) and for x86-64 Linux are in git (`native_src/lib/`), so every copy of the code has
  them; no Blood and no compiler is needed to run them. Linux needs glibc 2.34 or newer and a processor with AVX2. A missing
  library, one built from other sources, or one that does not load means Python, said once on stderr.
- After a change of a `.blood` file run both commands above and commit both libraries; a test refuses old ones.
- `build.sh` accepts exactly Blood 0.0.24, from an archive with a known checksum: the language still changes with every
  release. Blood keeps its cache in `~/.cache/blood` (a few hundred MB; `BLOOD_CACHE_DIR` moves it).
- From 0.0.20 to 0.0.24 (26 Dec 2026) no source changed. `atan2` and `sin` became more exact, so numbers from cameras with a
  wide-angle lens can differ in the last digits (up to 2e-13); every other kernel gave the same bytes. In 18,159 saved flight
  fits of two matches source and launch frame stayed the same. Whole matches and the times below were not run again.
- **Who changes the Python code of a hot spot changes the kernel too.** The spots are the calls of `native.use(...)`;
  `tests/test_native.py` runs both and compares them.
- The sums run in another order, so numbers differ from about the ninth digit on. The choices are the same: every
  compared output file was byte-identical on four matches on macOS (split layout, California, Houston) and on three on Linux.

Tracker (one run), shots, scoring counter and fuel split together, seconds, median of two runs on the home PC beside another job:

| Match | Python | Blood |
|---|---|---|
| `2026onnob_sf7m1` | 41.0 | 14.9 |
| `2026oncmp1_f1m1` | 86.3 | 49.6 |
| `2026capin_f1m1` | 60.4 | 20.0 |

**The search for balls** (`view_balls.py`, 24 Dec 2026): the moving yellow of every frame and the balls in it. OpenCV's builds differ here (the Linux one uses
Intel's library), so the kernel takes the yellow colours and the round shapes from OpenCV itself, and compares its distances and its small picture with OpenCV's
before it starts; when they differ, Python does the search. Intel's library rounds distances of 32 pixels and more otherwise, so a frame with so thick a piece
goes to Python there. On the Mac the balls and masks were equal to the byte in all layouts, and the search without the
decoding took about 5 ms a frame instead of 11 (`2026flta_qm57`). On the home PC all balls and masks of four matches
of Israel (`2026iscmp`) were equal to the byte to the season's own files; one match alone took 18 seconds instead of 31, four at once 28 to 29 instead of 46 to 47
(processor time 68 seconds a match instead of 105). `tests/test_ball_kernels.py` compares both.

**The same search, 128 pixels at once** (experiment 106, 25 Dec 2026). The counts of yellow frames are kept in bit planes, the yellow is found by three straight
lines in g - b and r - b (checked at the start against OpenCV for all 16.7 million colours; one pixel in a hundred that lies too close to a line is looked up), and
the pieces are put together from stretches of a row instead of single pixels. Balls, masks and yellow of six matches of four events (field camera and side views) are equal to the byte.
Processor time of the search without the decoding, a frame on the Mac: 6.0 -> 3.4 ms for the side views with the field picture's yellow, 5.0 -> 2.8 ms for the field camera.
The kept files are packed with less effort (`view_balls.PACK`): 5 to 12 % larger, the arrays in them the same (`yellow` once unpacked). A picture that
`interlace.py` has found to be normal is not measured a second time (2.5 s a match of the field-camera layouts).

These times are from before the prices of the [stitching solve](#stitching-solve-frc_milp_fast), which took most of what was
left. With them, the same stages on a busy Mac (one run each, wall clock, 33 of 33 files identical): `2026onnob_sf7m1` 65.9 s to
29.7 s, `2026oncmp1_f1m1` 141.1 s to 35.6 s, `2026capin_f1m1` 101.4 s to 25.3 s.

### Faster overlay

Since 13 Dec 2026 the score-bar stage (`overlay.py`) runs two speed settings by default, in the batch and in the
single-match commands alike:

- the reader reuses the previous result when a region's pixels are byte-identical to the previous crop read the same
  way (static score-bar areas repeat exactly in many frames);
- OpenCV runs one thread while the stage reads the video. Letting OpenCV split each frame over every core spent about
  three times the CPU time and was slower with three matches in flight. The previous thread count is restored when
  the stage ends.

| Variable | What runs |
|---|---|
| `FRC_OVERLAY_FAST` unset or empty | the default: reuse repeated crops |
| `FRC_OVERLAY_FAST=0` (or `off`) | the original code: every crop read afresh (for checks) |
| `FRC_OVERLAY_THREADS=N` | OpenCV threads during the stage (unset = 1; `0` leaves OpenCV's own count) |
| `FRC_BAR_VIDEO=0` | every whole frame through OpenCV, as before 24 Dec 2026 |
| `FRC_NATIVE=off` | the bar read by Python, as before (switches off [all Blood kernels](#hot-spots-in-blood-frc_native-on-by-default)) |
| `FRC_BAR_DECODE=vaapi` | decode on the graphics card's video chip (unset = processor; see below) |

`python -m frc_vision_scout.overlay --fast 0` sets the variable. The batch log's first line names the overlay
settings. The outputs are the same: on 29 matches from all 11 in-season events (14 playoff matches, and 6 Oshawa,
Toronto and Windsor videos whose broadcast layout the pipeline does not read) `overlay.csv` and
`overlay_summary.json` (without its run time) were byte-identical to the original code in every setting tried
(experiment 26).

Measured on the batch PC (experiment 26), stage seconds per match (CPU-seconds in brackets):

| Settings | One match alone (9 matches) | Three in flight (29 matches) |
|---|---|---|
| Original code | 18.7 (106) | 26.8 (126); the set took 285 s |
| Reuse only (the old `FRC_OVERLAY_FAST=1`) | 12.9 (72) | 21.2 (97); 227 s |
| New default (reuse + one OpenCV thread) | 12.1 (35) | 17.1 (50); 187 s |

**The bar's rows alone, read in Blood** (experiment 106, 24 Dec 2026; the default). `ffmpeg` decodes the video and converts only the rows of
the bar (`bar_video.py`), and one Blood kernel reads all fields of a frame (`native.read_bar`). A field where two digits, or the limit for
"unreadable", are too close to call goes back to the Python reader (about 1 in 80).

Any computer may lack `ffmpeg` or have another version (the Mac, a rented machine), so every match is checked. The first frames, at least six and on until one has
a picture in it, must equal OpenCV's to the byte; the end must come without an error and with the number of frames the file promises. Otherwise everything
read so far is thrown away, the log says "the bar's rows alone cannot be used" with the reason, and the stage reads whole frames through OpenCV as before.
That also happens without `ffmpeg`, with one older than 5.1 (it does not know `-fps_mode`) and for a video that is not stored at 1920 x 1080. Without a fitting Blood library Python
reads the bar. Used so far: ffmpeg 8.1.2 on the home PC (SteamOS) and 9.1 on the Mac; no rented machine yet.

On the home PC, 14 matches of 13 kinds of layout and video, all `overlay.csv` equal to the byte to the season's own files:

| | One match alone (3 matches) | Five in flight (14 matches) |
|---|---|---|
| Before | 12.9 to 17.3 s | 122.2 s |
| Rows alone and Blood | 6.2 to 10.9 s | 53.3 s |
| The same, decoded on the video chip | 11.0 to 19.9 s | 100.5 s |

Most of what is left is the decoding itself. The video chip gives the same files and takes the least processor time (9 s against 20 for `2026oncmp2_qm81`), but
copying the pictures back makes it slower, and it was never tried beside ROCm, that is while the models run on the same card: it stays an unused option.

## Automatic team identification

**Which reader.** The batch runner and the single-match command read with the small network when `data/work/models/small_bumper_reader.pt` is there, else with the large
text model. The settings below that speak of windows, splits, medians, the adapter, `FRC_IDENTITY_FAST` and `FRC_IDENTITY_SHORT` belong to the large model. These belong to the small one
([identity.md](identity.md#the-small-reader-experiment-106-25-dec-2026)):

| Setting | Default | Meaning |
|---|---|---|
| `FRC_IDENTITY_SMALL` | the file above, where it lies | `off`: the large model. `<file>`: other weights. Since 27 Dec 2026 the file is the look-and-read network |
| `FRC_IDENTITY_OTHER` | on | a number that fits a robot of the other alliance better is no read. `0` = off |
| `FRC_IDENTITY_LONE` | on with the small reader | a team's only read on a piece does not count when the piece's other crops speak for another team. `0` = off |
| `FRC_IDENTITY_LONE_READ` | on | `0` = off. A rule of the grades: one contrary read no longer makes a whole stretch unknown ([below](#name-certainty-grades-on-by-default-since-19-dec-2026)) |
| `FRC_PHOTO_NUMBER_GUARD` | on | no photo from a crop on which another team's number was read; works with either reader ([below](#combined-naming-the-default-with---identity-since-19-dec-2026)) |

Off by default in the code: without `FRC_IDENTITY_AUTO`, `tracks.csv`, `identities.json` and `robot_summary.csv`
are byte-identical to the manual-reads path. With it on, robots are named by the reader and the matcher together
(combined naming, the default since 19 Dec 2026; see
[below](#combined-naming-the-default-with---identity-since-19-dec-2026)). Every match on the site was run with it on; see
[identity.md](identity.md) for the method and its measured accuracy.

```sh
FRC_IDENTITY_AUTO=1 uv run frc-vision-scout run <match>         # identify runs before track; track uses the reads
uv run frc-vision-scout identify <match> [--force]              # the reading stage alone -> auto_reads.json
uv run frc-vision-scout track <match> --force --auto-identity   # same as FRC_IDENTITY_AUTO=1 for this command
```

- `identify`: crops of every detection with confidence at least 0.3 on every 10th match frame (every 20th under
  the batch and single-match defaults below), windows of the
  bumper band enlarged 3x, and for each window the recogniser's score of each of the match's six team numbers
  (closed set), minus that number's median over the match. Crops whose best team beats the second best of its
  alliance by a margin of at least 10 become automatic reads in `auto_reads.json`; every scored crop goes to
  `auto_read_scores.csv`. It never writes `bumper_reads.json`.
- `track` with the option on: automatic reads become constraints like manual reads; manual reads win where both
  exist. Slots still unnamed after elimination get a vote fill from confident crops (margin at least 4).
  `identities.json` methods: `bumper_read` (manual), `auto_read`, `elimination`, `fill`. `identity.json` lists per
  slot how it was named and per alliance whether it needs a check (`needs_check` with reasons).
  The reason `conflicting_reads` means that clear reads of one other team lie on a slot at moments at least 0.6 s apart
  with no read of its own team in between (`track_identity.longest_conflict`; `auto_conflict_longest` per slot). Until
  28 December 2026 two such reads anywhere in the match were enough. With about 250 reads for each robot, as in events
  with side views, that flagged every second match, mostly for single reads that landed on the robot beside it. On 690
  matches of eight events the new rule flags 67 slots instead of 236. Of 16 slots a Claude agent found to sit on another
  robot for about a second or more, it keeps 15. A limit on the share of conflicting reads does worse: above 2% it flags 76 slots
  and keeps 11, because a short wrong name is a small share in a match with many reads.
  The 0.6 s were chosen on those matches, so the rule was then fixed and tried on one more event, Hartford (88 matches).
  It flags 13 slots there instead of 48. A Claude agent looked at all 48 without knowing which rule had flagged them:
  2 of the 13 really sat on another robot, and so did 1 of the 35 that only the old rule flags (one more could not be
  told). So the rule misses some wrong names of a second or so, and most flagged slots are still right.
- Appearance cost with automatic identity (`FRC_IDENTITY_APP`, default `q95`): a team without reads gets a fixed
  colour distance at the 95th percentile of read tracklets' distances to their own team (it was the 75th, which let
  an unread team take another robot's track for 11 s in `2026onham_qm22`).
- Settings: `FRC_IDENTITY_WINDOWS` (`all` = band + 8 windows; `few4` = 4 windows, about 44% of the GPU work,
  the batch default), `FRC_IDENTITY_STEP` (10 in the code, 20 as the batch default), `FRC_IDENTITY_MARGIN` (10), `FRC_IDENTITY_FILL_MARGIN` (4),
  `FRC_IDENTITY_MIN_BOX_W`, `FRC_IDENTITY_MAX_OVERLAP`, `FRC_IDENTITY_DEVICE`, `FRC_IDENTITY_BATCH` (48),
  `FRC_IDENTITY_MODEL`; the same names as flags of `python -m frc_vision_scout.identity`.
- Doubted reads (`FRC_IDENTITY_DOUBT`, on by default since 21 Dec 2026, `0` = off): a main-view crop whose best window
  has almost no bumper colour and many dark pixels is marked. The tracker uses it as before; the certainty grades count
  it as a weak vote ([identity.md](identity.md#doubted-reads-experiment-87-21-dec-2026-on-by-default)).
- Splits of a number (`FRC_IDENTITY_SPLITS`, `either` by default since 22 Dec 2026): each window is scored in the
  tokenizer's own pieces and by the summed probability of all splits into up to three pieces, for numbers the recogniser
  writes in other pieces (9584). A crop is a read when either margin reaches 10. `own` = the old scoring alone, byte for
  byte as before; `all` = the summed scoring alone. About 16% more model time than `own`. `auto_read_scores.csv` gains the
  column `by_splits`, `window_scores.npz` and `end_scores.npz` the array `scores_splits`
  ([identity.md](identity.md#numbers-the-reader-cuts-in-other-pieces-experiment-93-22-dec-2026-the-default)).
- Pieces of the matcher (`FRC_MATCHER_RISKY_CUT`, on with combined naming, `0` = off) and pictures as a soft cost in the
  joins (`FRC_IDENTITY_PICTURE_COST`, 3 by default, `0` = off), since 22 Dec 2026: see [identity.md](identity.md).
- Speed: `FRC_IDENTITY_FAST=1` shares each image's encoder states among the six candidates (same reads up to FP16
  rounding; ten McMaster matches 873 s to 647 s). The batch runner turns it on by default. `FRC_IDENTITY_CASCADE`
  is faster still but loses reads exactly where robots are hard to read and is not recommended.
- Current reader ("version C", switches added 2026-12-09, off by default in the code):
  `FRC_IDENTITY_ADAPTER=<checkpoint>` loads the fine-tuned low-rank adapter on top of the pretrained recogniser, and
  `FRC_IDENTITY_ENDVIEW=1` adds reads from the two end-camera views (`identity_endview.py`), tied to tracked robots
  through a previous run's tracks (`FRC_IDENTITY_ENDVIEW_TRACKS=<out root>`, default the match's own `tracks.csv`).
  All 727 site matches were re-run from the identity stage with both on (margin 10, `few4`,
  `FRC_IDENTITY_FAST=0`); the architecture page dates the finished rerun 10 Dec 2026. The adapter checkpoint is a
  model file and is not in the repository.
- Reader speed switches (added 13 Dec 2026, experiment 23). Each is off in the code. With all of them at their old
  values the stage writes the same reads, scores and tracks as before, byte for byte (checked on two matches on
  13 Dec 2026):
  - `FRC_IDENTITY_STEP=20`: main view on every 20th match frame instead of every 10th (an existing switch).
  - `FRC_IDENTITY_MERGE_ADAPTER=1`: the adapter's low-rank updates are added into the recogniser's weights once,
    when the model loads, instead of running as extra layers. Used together with `FRC_IDENTITY_FAST=1`.
  - `FRC_IDENTITY_END_TIED=1`: end views decide the tie to a tracked robot before reading, from geometry alone, and
    read only the crops that tie. The per-number medians are then taken over the tied crops only.
    `end_crops.csv` gains a column `tied`.
  - `FRC_IDENTITY_SHORT=1`: reads a little over half of the bumper slices (the wide slice first, the others only where a
    number may be legible, and no more crops of a robot that was just read clearly). Off in the code; a default of the
    batch runner and the single-match command since 24 Dec 2026, where `FRC_IDENTITY_SHORT=0` reads every slice as before. Needs
    windows `few4` (with another window set or a cascade the default stays off). Results differ slightly from the full reading: see
    [identity.md](identity.md#the-short-reading-experiment-106-24-dec-2026).
  - `FRC_IDENTITY_WEAK=1`: a robot that no crop reads clearly gets the team that many weak crops agree on. Off in the code; a default of the
    batch runner and the single-match command since 24 Dec 2026, with windows `few4`; `FRC_IDENTITY_WEAK=0` = without it. It works on the
    reading's files at the start of the `track` stage and needs the tracker's pass without names, which combined naming makes. Such reads
    have `"source": "weak"` in `auto_reads.json`. `python -m frc_vision_scout.identity_weak --match <id>,<id>` does the same for matches read earlier
    (`--dry` only prints, `--rule 0` takes it back). See [identity.md](identity.md#weak-reads-that-agree-experiment-111-24-dec-2026).
  - `FRC_IDENTITY_END_PRETRACK`: what end views do on a match without earlier tracks. `auto` runs the tracker inside
    the stage on this run's main-view reads and ties the end-view crops to those tracks; `always` does that even
    when earlier tracks exist; empty or `0` skips end views without tracks, as before. Off in the code; `auto` is a
    default of the batch runner and the single-match command since 13 Dec 2026 (see below and
    [identity.md](identity.md#end-views-on-a-brand-new-match-13-dec-2026)).
- Defaults of the batch runner and of the single-match command: `identity.PIPELINE_DEFAULTS` in
  `src/frc_vision_scout/identity.py` holds them, and `identity.apply_pipeline_defaults()` puts each one into the
  environment only when the variable is not set at all. `batch.main` calls it for `batch run` with identity on;
  `cli.main` calls it for `frc-vision-scout identify` and for `run` and `track` with identity on. The values: windows `few4`,
  `FRC_IDENTITY_FAST=1`, `FRC_IDENTITY_THREADS=4`, `FRC_IDENTITY_MERGE_ADAPTER=1`, `FRC_IDENTITY_STEP=20`,
  `FRC_IDENTITY_END_TIED=1`, `FRC_IDENTITY_END_PRETRACK=auto`, `FRC_IDENTITY_SHORT=1`, `FRC_IDENTITY_WEAK=1`. To keep an old value, set the variable explicitly
  (for example `FRC_IDENTITY_STEP=10`); an empty value means the code default (so `FRC_IDENTITY_END_PRETRACK=`
  skips end views on a match without tracks, as before). `python -m frc_vision_scout.identity` and direct calls of
  `identity.run` use the code defaults. The adapter (`FRC_IDENTITY_ADAPTER`) and end views (`FRC_IDENTITY_ENDVIEW`)
  stay opt-in: the merge, tie and pretrack switches change nothing without them.
  Measured on 30 matches with adapter and end views on: 60.9 s per match against 164.8 s for the site run, 99.4% of
  robot-seconds within 3.3 ft (1.0 m) of the site's tracks, no truth moment changed
  ([identity.md](identity.md#measured-on-the-gpu-13-dec-2026-experiment-23)). `END_PRETRACK=auto` was checked
  through the batch runner on six matches run as brand new: end views read in all six, 99.2% of robot-seconds
  within 3.3 ft (1.0 m) of the site's tracks
  ([identity.md](identity.md#through-the-batch-runner-on-six-brand-new-matches-13-dec-2026-experiment-24)).
- Timing log (`auto_reads.json` `timing_s`): `total`, `decode_and_crop`, `model_load_s` (0 when the model was
  already loaded by an earlier match in the same process; it was called `model_load_first_match` and repeated the
  first load on every match), `score_wall_s`, `model_calls_s`, `preprocess_cpu_s` (only the CPU work of preparing
  windows; it was called `preprocess_thread_s` and also counted the waits for the GPU, so it was about equal to the
  scoring time), `end_view_s` and, with the pretrack, `pretrack_s`. End views have their own `end_view.timing_s`:
  `decode_and_detect`, `pose`, `tie_before_reading`, `model_calls_s`.
- Batch runner: `batch run ... --identity` (or `FRC_IDENTITY_AUTO=1`) adds `identify` between `detect` and `track`,
  in the same long-lived GPU process right after that match's detection. It applies the reader defaults above and
  defaults `HF_HUB_OFFLINE` to 1 (no model downloads). A failed identify stops the
  match (`failed:identify`). Verdicts: `ok_auto_identity`, or `needs_identity_check` with the alliance reasons as
  flags; `status.csv` gains `named_by` (for example `AAEAAF`: H/A/E/F = manual read / automatic read / elimination
  / fill).

## Running a whole event

`frc_vision_scout/batch.py` runs every stage over many matches, unattended and resumable, without review videos.

```sh
uv run python -m frc_vision_scout.batch prepare 2026onham --quals-only    # match.json per video (fills missing keys only)
uv run python -m frc_vision_scout.batch run 2026onham --quals-only        # all stages; re-run to resume or retry
uv run python -m frc_vision_scout.batch run 2026onham --identity          # with automatic team identification
uv run python -m frc_vision_scout.batch status 2026onham                  # verdicts and timings
uv run python -m frc_vision_scout.timing 2026onham                        # where the time went
uv run python -m frc_vision_scout.batch approve-calibration 2026onham_qm40 --by "<who checked the fit>"
```

**One event, one version.** `src/frc_vision_scout/version.py` holds the version of the results (`RESULTS`). Raise it with every change that gives a match other numbers. Every stage of the batch records it (`status.json`,
`stages.<stage>.version`), so do `track_report.json` and `fuel_report.json`, and the export puts both into `meta.json` (`made_with`: `detections` from `status.json`, `tracks`, `fuel`, and `export` for the export itself, which makes the headings). `check_event.py` calls it a fault when a step of an event was made with two versions, the event's other matches on the site
included. An event whose fuel step alone was run again, in every match, is a look: older tracks, newer fuel. So are single matches made again from
the detector or the tracks on, where fuel and export have one version in the whole event. Matches from before 2 Jan 2027 have no mark, which counts as a version of its own.

(`uv run frc-vision-scout batch ...` is the same.) Videos are read in place from the NAS archive
(`<nas>/<event_key> - <name>/<tba_match_key>.<ext>`; `--nas` or `FRC_NAS_DIR`, else
`FRC <year> Match Videos` in the share `FRC_SHARE_DIR`, default `~/nas/Backup`). The batch writes nothing
to the NAS; the [season queue](season-queue.md), which runs these stages in the background, stores a compared archive of each
finished event there.
Teams and official fuel come from the cached files in `data/tba/`; the batch makes no network requests and needs no
TBA key. Off-season events (TBA event type) are skipped by `prepare`, `run` and the export, but for the ones named in `config.OFFSEASON_EVENTS`
([below](#off-season-events-since-1-jan-2027)).

How one `batch run` is organised: CPU stages run in a pool of worker processes, and detection (plus identification
when it is on) runs in one long-lived GPU process that keeps the models loaded. Three switches change this
layout for speed ([Batch speed switches](#batch-speed-switches)); the drawing shows the default.

```mermaid
flowchart TD
  subgraph cpu1["CPU workers, before the GPU"]
    pre["precheck"] --> ov["overlay"] --> cal["calibration"]
  end
  subgraph gpu["One GPU process"]
    det["detect"] --> idf["identify, with --identity"]
  end
  subgraph cpu2["CPU workers, after the GPU"]
    trk["track"] --> sh["shots"] --> fu["fuel"] --> fig["figures"] --> ex["export"] --> tr["trim"]
  end
  cal --> det
  idf --> trk
  ex --> dash[("data/dashboard/")]
```

- Match ids are full TBA keys (`2026onham_qm22`). `--matches a b c` runs a list; `--until STAGE` stops early (for
  example `--until calibration` runs only the CPU stages up to the calibration decision); `--from STAGE` and
  `--force` re-run on purpose; `--dry-run` lists what would run. Re-running skips stages recorded ok, retries
  failed ones and re-runs everything downstream of a re-run stage, also in a later run: what was finished from its earlier results gets the
  status `outdated` as soon as the stage is done again (`--from detect --until detect`, then an ordinary run).
- `--workers N` CPU processes (default 3; tracking needs up to about 1 GB each). Use `--workers 1` on a laptop.
- Per match: `data/out/<match>/status.json` (stage status, [seconds and where they went](#where-the-time-goes), traceback tail, metrics) and
  `data/work/<match>/batch/log.txt`. Per event in `data/work/batch/events/<event>/`: `status.jsonl`, `status.csv`,
  `cameras.json` (matches sharing a camera position), `timing.json`, `videos.csv`, `batch.log`.
- Verdicts: `ok_no_identity`, `ok`, `ok_auto_identity`, `needs_identity_check`, `needs_calibration_review`,
  `needs_calibration`, `layout_unsupported`, `no_bar`, `failed:<stage>`, `interrupted:<stage>` (re-run to resume),
  `incomplete:<stage>`. `needs_calibration` means the match has no usable camera fit and nothing after it ran: no
  fit could be reused or made, or the fit was refused by one of the checks below.
- `--trim light` (default) stores `identity_sheet` as JPEG and removes tracker scratch; `appearance.npz` is kept.
- Dashboard JSON is exported per match into `data/dashboard/` of the machine running the batch (`FRC_DASH_DIR`
  redirects it; `--no-export` skips it). `FRC_OUT_DIR`, `FRC_WORK_DIR` and `FRC_VIDEO_DIR` redirect the output,
  work and local video folders.

Processing time, measured on the Linux PC on 13 Dec 2026 with `--identity`, the adapter and end views (experiment
26, 18 brand-new matches from all 11 in-season events, three workers): 1,999 s in all, about 111 s per match as
batch throughput; one match alone took 141, 147 and 167 s end to end.
This is from before the matcher, the alliance views, the speed work since 19 Dec, the small reader and the queue's second stream; the newest figures are in
[One pass over the video](#one-pass-over-the-video-and-other-time-savers-experiment-105-23-dec-2026). The target is about one match length
(roughly 160 s) per match.

| Stage | Mean s per match in the batch (min to max) |
|---|---|
| Score bar | 23.1 (16 to 31) |
| Detect | 20.9 (16 to 27) |
| Identify | 86.5 (65 to 135), of which its own tracker pass 19.7 |
| Track | 18.4 (13 to 35) |
| Shots | 17.9 (13 to 21) |
| Fuel, figures, export | 4.4 |

The single GPU process (detect, then identify, one match at a time) was busy 96.8% of the run and the CPU workers
were idle 53% of it, so it sets the pace; matches waited a mean 831 s for it after their first stages. Peak
memory of the batch was 8.4 GB. The first all-events run (4 to 6 Dec, no end-view reads, original shots code) ran
at about 80 to 90 s per match as throughput.

### Where the time goes

Every stage says where its time went, without a switch (`timing.py`, since 27 Dec 2026). One command reads it; it needs only the `status.json` files:

```sh
uv run python -m frc_vision_scout.timing 2026onham                        # an event: stages, their parts, and its real time
uv run python -m frc_vision_scout.timing 2026onham_qm5                    # a match, or several
uv run python -m frc_vision_scout.timing --root ~/some-run                # another folder: <match>/status.json in it, in out/ or in data/out/
uv run python -m frc_vision_scout.timing 2026onham --compare ~/other-run  # side by side: another folder, event, match or a saved timing .json
#   --json, --csv, --all (every small part and every setting)
```

The batch itself logs one line per match when it is done with it, and a table of its matches at the end. Each event's summary is saved as
`data/work/batch/events/<event>/timing.json`, by the season queue as `<root>/timing/<entry>.json` ([season-queue.md](season-queue.md)); it stays when the matches'
folders are packed, and the command finds it there.

An event made before the times were kept (Vermont, 26 Dec 2026, on the home PC; the smaller stages left out here):

```
2026vtbur: 85 matches, 85 finished; 2.5 h of work, 1.8 min a match
real time 5.8 h, from 2026-12-26 14:41:52 to 2026-12-26 20:27:40 UTC: 14.7 matches an hour (43.1 without the pauses over 10 minutes, 118.2 min)
a stage ran for 97.8 min of it, 1.55 at once on average, two or more for 41.6 min; none ran for 4.1 h
pauses over a minute: 5, the longest 2.4 h from 12-26 17:40, 83.5 min from 12-26 15:18, 7.3 min from 12-26 16:48, 6.1 min from 12-26 20:09

seconds a match                                   mean  median  slowest match    share  waited     cpu     MB
overlay                                           17.6    17.5     25.4 qm7        16%
    (no parts noted)
detect                                            54.0    53.0     97.7 qm53       45%
    (no parts noted)
match                                             12.5    10.0     34.2 qm5        12%
    network                                        6.6     6.8     13.1 qm11       53%
    waiting for pictures                           3.4     1.1     26.1 qm36       27%
    choosing the pictures                          1.1     0.5     11.6 qm7         9%
    loading the matcher                            0.5     0.0      5.7 sf3m1       4%
    1 smaller part                                 0.1
    other                                          0.9     0.4      6.3 qm41        7%
fuel                                               3.1     2.9      5.3 qm61        3%
    (no parts noted)
taken over from an earlier run, not counted: calibration 85
85 of 85 matches were made before the times were kept: few parts, no waiting, no processor time, starts reckoned from the ends
```

Newer files fill the empty columns and name the parts of every stage.

- **A stage's record** in `status.json` keeps `seconds` and `at` and has `timing` besides: `start` and `end` (UTC, with thousandths), `wall_s`, `cpu_s` (the processor
  seconds of its process and of the child processes that have ended, those also alone as `cpu_children_s`: ffmpeg, forked helpers), `peak_mb` (the highest memory of the process up to
  then, so in a process that does several stages it never falls), `parts`, `other_s`, and for the first stage of a task `waited_s` (it was ready, but no worker, no card or no decision was
  free) and `begin_s` (until its process had begun).
- **`parts`** are wall seconds that follow one another: together with `other_s` they are the stage's `wall_s`. What ran in another thread at the same time is
  in `beside` and never part of the sum; "processor time of its thread" there says how busy a helper was, not how long it lived. `passes` counts the same time once more, by pass of the tracker.
  The older numbers (`detect.result.seconds_split`, `match.result`, `timing_s`) are still there.
- **`timing` of the match**, beside `stages`: `earlier` (the time of every try that was replaced: failed, stopped, or done again; its parts are not kept), `tasks` (work that is no stage: the
  tracker pass between the two halves of the reading, the photo store, the robots check, the alliance views' own pass, the search for fuel ahead of its stage), `setups` (code
  version, workers, threads, the `FRC_` settings without folders and keys, a checksum of the small reader's file) and `bookkeeping_s` (the main process writing status files).
- **Two halves of one reading** (`FRC_BATCH_PRETRACK_CPU`): `wall_s` is the two together, `pieces` says when each ran; the tracker pass between them is a task.
- **In code**: `with TM.part("reading the video"):`, or `TM.mark("solver")` to rename what is open from here on. Not in a loop over frames: add up there and hand the sum to `TM.add`.
- A worker that is killed cannot say anything: its stage gets the time since it began, with a `note`. What it had finished before in the same task is done again, and is in that time.
- Nothing of this is in the site's files, and no result depends on it.

### Batch speed switches

Three environment switches change how `batch run` spends its time. All are off by default, and none changes what
is computed: with each one the same steps run on the same inputs (experiment 29 on rented NVIDIA cards: every output
byte-identical to the stock run over 18 matches, apart from run times and dates). They came from experiment 29 and
were merged and timed on the batch PC in experiment 37 (14 Dec 2026).

| Switch | What it does | Cost |
|---|---|---|
| `FRC_BATCH_PRETRACK_CPU=1` | Identify runs as three tasks: main-view reads in the GPU process, the tracker pre-pass (`FRC_IDENTITY_END_PRETRACK`) on a CPU worker, then the end views in the GPU process. The card reads another match while the tracker runs. | One more CPU task per match (about 23 s). `status.json` records `identify.split` (`main_s`, `pretrack_s`, `end_s`); the stage's `seconds` is the GPU time, main plus end. |
| `FRC_BATCH_GPU_PROCS=N` | N long-lived GPU processes instead of one (default 1). | Each process loads its own detector and reader: about 3.5 GB more system memory and 2 GB more card memory for the second. |
| `FRC_SHARE_BLOBS=1` | The score-bar stage hands every frame it decodes to the launch finder's blob step and stores the result in `data/work/<match>/shots/shared_blobs.npz` (about 13 MB, kept); the shots stage then skips its own video pass. The file is used only when the video, the broadcast layout and the blob settings match. | The score-bar stage does both jobs at once: slower, and it holds up to 64 field views in memory per worker (about 200 MB, not measured on its own). |

Two more are for rented machines ([vast-rematch.md](vast-rematch.md)), off by default, results unchanged: `FRC_GPU_SHARED=1` (several batches on one card: every GPU step, the
alliance-view pass included, gives unused memory back and waits when the card is full) and `FRC_KEEP_SIGHTINGS=1` (the shots stage keeps the field camera's ball sightings in
`data/work/<match>/shots/ball_sightings.npz`, the shot counter those of the alliance views in `view_ball_sightings.npz`; tracker, shots and fuel can then run again when the video is gone).

The switches only act in the batch runner; `python -m frc_vision_scout.identity`, `run <match>` and direct calls are
unchanged. The batch log's first line names them. A match stopped between the three identify tasks re-runs identify
from the start.

Since experiment 79 (20 Dec 2026) identify decodes each video once when end views are on: the main-view pass also
cuts the end-view frames and runs the end-view detector on them. With `FRC_BATCH_PRETRACK_CPU=1` the state file
between the tasks (`data/work/<match>/identity/split_state.pkl`, removed when the end views finish) therefore holds
those crops: 37-81 MB a match instead of about 0.2 MB. The identify process's peak memory over a run of 8-10 matches
was 0.6-0.9 GB higher (6.4 -> 7.0 GB with pretrack always, 5.8 -> 6.7 GB split), and identify took about 5 s less
a match (experiment 79).

Measured on the batch PC (AMD RX 9070 XT, 16 GB of memory, experiment 37, the 18 brand-new matches of experiment
26, three workers, seeded fresh for every arm, videos read once beforehand):

| Arm | s per match | Score bar | Identify (GPU) | Shots | Card busy | Lowest available memory |
|---|---|---|---|---|---|---|
| All off | 110.5 | 22.8 | 85.9 | 18.1 | 69% | 4.6 GB |
| `FRC_BATCH_PRETRACK_CPU=1` | 91.8 | 23.2 | 66.8 | 18.0 | 81% | 5.0 GB |
| + `FRC_SHARE_BLOBS=1` | 97.7 | 49.9 | 70.5 | 10.2 | 77% | 2.5 GB |
| `FRC_BATCH_PRETRACK_CPU=1` + `FRC_BATCH_GPU_PROCS=2` | stopped | | | | | 2.0 GB |

- **Use `FRC_BATCH_PRETRACK_CPU=1` on the PC, with one GPU process and three workers**: 17% less time per match
  (n 18, one run each), no more memory.
- **Two GPU processes do not fit in the PC's 16 GB.** The arm was stopped after about 3 minutes, with three workers
  and again with two: the batch reached 11.1 and 11.5 GB, available memory fell to 2.0 and 2.6 GB and swap use grew
  by more than 1 GB. In those minutes the two processes each took about twice as long over a main view (67 and 70 s
  against a mean 34 s alone, n 2), so the card, already 81% busy with one process, had little to give. On rented
  machines with more memory the switch cut 87 s to 78 s per match (experiment 29).
- **`FRC_SHARE_BLOBS=1` is slower on the PC** (97.7 against 91.8 s per match): the score-bar stage more than
  doubles (23 to 50 s) to save 8 s in shots, and available memory fell to 2.5 GB. On the rented machines it made no
  difference either way.
- Sameness on the PC: main's code and the code with every switch off gave the same files on 4 matches (179 files;
  only the per-match log text and the tracker's code hash differ). The AMD card does not repeat itself to the last
  digit: two stock runs of the same 18 matches differed in `detections.csv` and `tracks.csv` of all 18 (positions by
  at most 0.003 m, the same teams, verdicts, launch counts and fuel). Against that, each switched run was identical
  to one of the two stock runs in every file of all 18 matches, apart from run times, dates, logs and the files the
  switch itself adds: `FRC_BATCH_PRETRACK_CPU=1` to the second stock run, and it together with `FRC_SHARE_BLOBS=1`
  to the first. Two checks without the card: the stored blob lists equal the shots stage's own on 6 matches, and
  the tracker pass gives the same `tracks.csv` in a plain process and in one that has loaded the card and the
  detector (3 matches). Two GPU processes were not compared (stopped before any match finished).

### One pass over the video, and other time savers (experiment 105, 23 Dec 2026)

Results are unchanged by all of these; proof and timings are in `data/work/exp105_speed_20261222`.

- **One pass over the video** (`one_pass.py`, `FRC_ONE_PASS=1`; the season queue sets it, `"one_pass": false` in `queue.json` switches it off; off in
  a plain `batch run`). The detector's pass hands its frames on, so the alliance views with the headings, the tracker's colour features and, with
  `FRC_KEEP_SIGHTINGS=1`, the field camera's moving balls are done in it. `status.json` says so under `detect.result.one_pass`. A part that fails is
  left to its own stage, which reads the video as before.
- **The scoring counter's fuel from the same pass** (`one_pass.Fuel`, experiment 106, 25 Dec 2026; on wherever the pass runs with `FRC_KEEP_SIGHTINGS=1`, the counter on and
  the Blood kernels there; `FRC_ONE_PASS_FUEL=0` switches it off). `view_launches.find_balls` read the whole video again, on a worker while the
  card read the bumpers. With the small bumper reader the card is done sooner than that, and the fuel stage waited for it (28 s a match on the home PC). Now every frame
  goes to the search as it is decoded, in a helper thread at most 8 frames behind; `balls_early` then finds the files and starts nothing. Processor time a match on the
  Mac, the queue's search before and what the pass takes longer now:

  | Match | Layout | Before | Now |
  |---|---|---|---|
  | `2026micmp2_sf4m1` | field camera | 66 s | 25 s |
  | `2026micmp2_qm10` | field camera | 64 s | 22 s |
  | `2026cancmp_qm114` | field camera | 73 s | 24 s |
  | `2026cancmp_qm31` | field camera | 74 s | 20 s |
  | `2026oncmp2_qm27` | side views | 46 s | 9 s |
  | `2026onwat_qm22` | side views | 54 s | 12 s |

  (The first three with the second measuring of the stripes still in it, about 6 s.) The kept files are equal, see above. The pass on its own, decoding only, took 4 to 6 seconds
  longer a match; the detector is slower than that. The detection process
  grows by 0.5 to 0.7 GB; the two worker processes that held the same tables are no longer started.

  On the home PC (25 Dec 2026, the queue's own commands on copies: ten matches of `2026micmp1` named by two workers beside the detection of ten others, two runs each):

  | | Before | Now | Now, three naming workers |
  |---|---|---|---|
  | Naming ten matches | 338 and 336 s | 220 and 223 s | 207 s |
  | Detection of ten matches beside it | 300 and 306 s | 291 and 287 s | 302 s |
  | Processor time of the naming | 1,457 and 1,442 s | 398 and 403 s | 399 s |
  | Least free memory of the PC | 4.2 and 4.4 GB | 4.2 and 4.2 GB | 4.3 GB |

  Both streams together went from 107 to 124 matches an hour. Detection now sets the pace, so a third worker brings nothing. The kept fuel was equal to the byte on 13 matches there: ten with
  a field camera, two with side views, one interlaced (Curie; two more on the Mac). Names, robot totals and alliance fuel of the ten named matches were the same.
- **What may wait behind the detector** (`one_pass.Behind`): the colours and the matcher's pictures are worked out by a helper thread each. It gets copies of the
  cut-outs, not the frames, and at most 32 batches wait for it; after that the detector waits. Before, whole batches of 1080p frames (100 MB each) waited, without a limit.
  In a normal run nothing waits (at most 1 batch, two Tallahassee matches on the Mac), so memory and time stay the same; with a helper made 20 times slower the
  process stayed at 1.0 GB, where the old code was over 1.7 GB after 2.5 seconds and growing. Same features and pictures to the byte.
  The first job that fails ends that helper's work (27 Dec 2026): the next one given gets the error, so the part is left to its own stage at once and not after the last frame, by when
  every failed job had kept its frame. A search for tags that failed is not tried again quietly either. A pass that ends early waits until its helpers and the
  threads that read the video have ended; only then are OpenCV's settings put back.
- **What the detector's own thread no longer does** (experiment 106, 25 Dec 2026). On the PC that thread was 87 to 97 % busy while the processor as a whole
  was not, so it set the pace: 38 % of it was copying pictures, 21 % OpenCV, 15 % Python. `FRC_DETECT_OFFLOAD` (unset = all, `off` = none, or a comma list)
  names what goes to helper threads: `card` (the batch is filled into one pinned buffer by three threads, instead of into a new array that the driver
  copies again), `after` (what the parts of `one_pass.Taps` do with a batch's frames, at most two batches late), `headings` (cutting and packing the robots'
  pictures), `finish` (writing the parts' files side by side), `fuel` (the search for fuel in flight) and `tags` (the alliance cameras' tags). Always on: boxes turned into rows a batch at a time, the views' band copied once, 40
  instead of 64 frames decoded ahead. A part's `finish()` that may still run the detector has to be named in `Taps.ON_CARD`. The files are the same either
  way; on two matches (one camera; side views) with stored boxes instead of the network its own work fell from 12.6 to 2.4 and
  from 6.5 to 1.4 s a match on the Mac. On the PC, 2026cascmp, two runs each (the old code beside the naming stream: one): detection alone 41.9 -> 33.8 s a match; beside the
  naming stream 76 -> 60 s, that stream 247 -> 239 s for three matches; peak memory of the whole PC no higher; same files, but for the last digit of a few
  confidences, in which two runs of the old code differ as well.
- **Where the pass spends its time** (26 Dec 2026): `detect.result.seconds_split` in `status.json`, beside `seconds_network_and_decode`, in seconds.

  | Key | What |
  |---|---|
  | `decoder_wait` | the detector's thread waits for the next frame (without decoding ahead: the decoding itself) |
  | `network_field` | the network on the field picture, the batches looked at twice included |
  | `add` | what the parts do with each frame at once, their network calls included |
  | `network_views` | the network on the alliance views, `views`, `views_half` and `end_views`: part of `add`, their last short batches part of `finish` |
  | `hand_on` | handing a batch to the helpers |
  | `helper_wait` | who waited because a helper was behind: `after` holds up the detector (part of `hand_on`), `fuel` the decoder, `colours`, `looks`, `balls` and `views` (headings) the helper `after` |
  | `table` | writing `detections.csv` |
  | `finish` | the end of the pass: `waiting` for the helpers, then each part, and `all` together. `views` (`views_headings` in it) and `crops` follow one another, the others run beside them |

  `decoder_wait`, `network_field`, `add`, `hand_on`, `table` and `finish.all` follow one another and add up to nearly the whole.
- **OpenCV's threads during the pass** (`one_pass.cv_threads`, 26 Dec 2026). The search for moving fuel in the field picture works in threads of its own and holds
  OpenCV to one thread a call, but that setting holds for the whole process: also for the enlarging of a 720p video, which then takes about 8 ms a frame on one core.
  The pass now sets it once, before its helpers start, and puts it back at the end: one thread as before, four for a video that is enlarged.
  `FRC_PASS_CV_THREADS=N`: N threads for any video. The pictures and blobs are the same with any number.
- **The alliance cameras' tags are looked for once** (`view_tags.Search`, 26 Dec 2026). The alliance views and the reader's end views fit their cameras to the
  tags in the same 24 pictures of each view. Each looked for them itself, the normal picture twice over, all of it one after the other at the end of the
  pass while the card waited. Now they share the pictures, a helper thread searches each one as it arrives (`FRC_DETECT_OFFLOAD` part `tags`), and at the end only the
  fitting is left. On the Mac, one thread, that part of the pass fell from 12 to 13 seconds a match to 5 seconds beside the pass and 1 to 1.6 at its end. The cameras were equal to
  the byte on the 24 pictures of five split-layout videos (three real, two simulated), each also made brighter and darker so that every way of `place` was used.
- **The field picture's fuel only where it is read** (`FRC_KEEP_FIELD_SIGHTINGS=0`; the default keeps it, as before). In the split layout the search for fuel in flight goes over the
  field picture as well as the alliance views. Only the passes read that part (`FRC_VIEW_PASSES`, off by default); it is kept
  (`field_ball_sightings.npz`, about 17 MB a match) so that they can be counted later without the video. It was 2.8 of 6.4 ms a frame on the Mac. With the switch at 0 it is left out unless passes are on; every
  other file is the same and no later stage reads the video for it. Counting passes afterwards then needs the video. Houston and California are not touched: there
  the file of that name holds the fuel the counter uses.
- **Short last batches filled up** (`FRC_DETECT_FILL=1`, off by default). A match ends with up to four batches of an odd size (field picture, alliance views, those at half size,
  end views), and the card prepares its kernels anew for every size it has not met. With the switch the last picture is repeated up to the usual size and the
  answers for the repeats are dropped. It does not belong to the changes that keep every byte: a batch of another size may be computed by another kernel, the last digits
  of the numbers differ, and where two boxes of one robot are as good as equal the other one, with its own key point, can be the one that stays. So it stays off.
- **The frames' way to the detector in more threads** (experiment 106, 27 Dec 2026). With the compiled network the detector's thread waited 4.8 of 24.6 s a match for frames.
  The thread that decodes also put each picture in place and stood still while the search for fuel was more than 8 frames behind. Now the decoder has a thread of its own
  (`FRC_DETECT_OFFLOAD` part `place`; `video.PLACE_AHEAD`, 8 pictures ahead of the next step), the search for fuel may be 40 frames behind (`one_pass.Fuel.WAIT`; 8 when
  less than 4 GB of memory is free as a match begins), and in the split layout its two searches, alliance views and field picture, have a helper each (part `finders`). Same
  pictures in the same order, same files. At most 250 MB more memory a match. `seconds_split.helper_wait.fuel` is time of the thread that places the pictures, not of the detector's.
- **The network as a compiled program** (`detect_compiled.py`, `FRC_DETECT_COMPILED=<folder>`, AMD cards; used by the season queue since 27 Dec 2026, off where no folder is named; experiment 106, 26 Dec 2026). PyTorch sends the network to the
  card kernel by kernel. MIGraphX compiles the same weights, FP16, into one program: on the RX 9070 XT the whole step fell from 3.84 to 1.57 ms a picture at 448 rows (1.38
  with `--mode balanced`). On 128 real pictures all 541 boxes of confidence 0.3 and more were found again, half of them within 0.02 px and 99 % within 0.5 px; a few
  move by more, where two cells give nearly the same confidence for one robot and the other one wins. The box decoding stays in PyTorch, FP32, and so do both guards
  against wrong numbers of the card. A program holds for one weights file, picture size, card (with its features) and MIGraphX version (in full). Each is a folder of its own:
  `program.mxr`, and `build.json` with what it was made from and the program's checksum. Both are compared before it is loaded, with the weights the detector has in memory, not
  those that lie on the disk by then; after loading, its steps (no hipBLASLt, no rocBLAS), sizes and types are looked at before it gets any memory. A program that does not pass
  is refused: one line in the log, `compiled_refused` in `status.json`, and PyTorch does that size. Programs made before 27 Dec 2026 (single `.mxr` files) are not looked at any
  more and have to be made again. Two builders at once do not meet: each works in a folder of its own, which is renamed at the end. It is made beforehand, one to one and a
  half minutes each on the home PC (`--mode balanced` tries many kernels on the card: 9 minutes):

      pip install --no-deps --target <folder>/lib --index-url https://stable.repo.amd.com/rocm/migraphx/whl-next/ migraphx==2.17.0+rocm10.0.0 migraphx-libs==2.17.0+rocm10.0.0
      pip install --no-deps --target <folder>/lib onnx onnxscript onnx-ir ml-dtypes protobuf
      python -m frc_vision_scout.detect_compiled --folder <folder> --weights data/work/models/robot_pose.pt

  The MIGraphX version must fit the ROCm that PyTorch brings: the lines above are for ROCm 10.0. The home PC has had PyTorch 2.16 for ROCm 10.2 since 27 Dec 2026 and takes
  `migraphx==2.19.0+rocm10.2.0`; its programs have to be made anew, the old ones are refused. Whatever is missing takes the PyTorch network and is said once in the log; `status.json` lists the sizes
  that ran compiled (`compiled_sizes`). `FRC_DETECT_HEAD_HALF=1` is the smaller step without MIGraphX: the pose head's convolutions in FP16 as well, 3.17 ms.
  Neither switch keeps every byte (other last digits, and now and then the other one of two equal boxes or its key point): both need to be asked for.
- **The bumper reader's crops from the same pass** (`kept_crops.py`, `FRC_KEEP_CROPS=1` with `FRC_ONE_PASS=1`; experiment 106, off by default;
  the home PC's queue switches it on). The detector's pass keeps the crops of the field view and does the end views' boxes, crops and cameras, so the
  reader need not go through the video again while the card waits. They lie in `data/work/<match>/identity/kept_crops.pkl` (about 100 to 130 MB) and are
  removed when the reader takes them. If they are missing or were made for another period, video, layout, detector or setting, the reader
  takes everything from the video as before. Pictures, boxes and cameras were equal to the byte on real matches of three layouts.
  On the home PC (four matches) detection and reading together took 87.1 seconds a match instead of 91.8: reading 5.8 less, detection 1.1 more on
  average, 4.1 more at Ontario's Technology division with its alliance views. All 581 accepted reads were the same, and with two streams the
  lowest free memory was no lower (5,722 MB against 5,490). As the files wait on the disk until the match is read, detection should not run far ahead:
  the queue there keeps it to 60 matches.
- **The matcher's pictures from the same pass** (`kept_crops.Looks`, same switch, 24 Dec 2026). The matcher needs a picture of every tracked robot
  twice a second and read the whole video for them. Its boxes are the detector's own and it takes each picture through a JPEG anyway, so the detector's pass
  keeps those JPEGs (`data/work/<match>/matcher/kept_looks.pkl`, about 20 MB, removed when used; anything that does not fit: from the video as before).
  On two matches of Tallahassee every batch the model gets was equal to the byte; the step without the models took 5.0 and 4.1 seconds instead of 11.5
  and 14.9 on the Mac, and detection about one second more. On the home PC (two matches of Israel, 720p) the numbers of the model were
  equal to the byte to the season's; with nothing else running the step took 5.0 seconds instead of 5.8, and 12 instead of 21 seconds of processor time.
- **The check sheet from key frames** (`video.read_key_frames`, `track_appearance.sheet_pictures`, the default). `identity_sheet` shows ten pictures of each
  robot for a person to look at, and drawing it decoded the match once more. It now takes frames that the video can show without the ones
  before them (with at least 25 of them in the match), so the sheet shows other moments than before. `FRC_SHEET_FRAMES=all`: any frame, as before; also
  when the key frames cannot be used.
- **Passes of one tracking run share their first steps** (`track._once`): detections, tracklets and the matcher's scores are made once, not in every pass with
  and without the alliance views. With the sheet the final tracking took 5.7 and 10.0 seconds instead of 16.8 and 21.3 on the Mac; on the home PC 3.3 to 3.4
  instead of 5.4 to 5.6 (four matches of Israel; 3.8 instead of 9.5 seconds of processor time), with tracks, identities and robot summary equal to the byte.
- **Only the resulting pass gets names and files** (`track.Draft`, 25 Dec 2026). Which pass is the result is known only after it, so a pass now stops
  after the paths, and names, checks and files are made once. The pass without views is left out when the views showed nothing. Counting the
  reader's votes, the ties between views and field and the export's name grades use arrays instead of a small table per row. All stage files of
  seven matches of six events were equal to the byte (Mac), with one difference: `work/<match>/track/view_tracklets.csv` is no longer left over from
  an earlier pass when the result uses no view. Nothing reads that file. On the PC (three matches of 2026cascmp, both streams, two runs
  each) every result file was equal as well; first tracking 5.2 -> 3.7 s, final tracking 8.7 -> 6.1 s, export 3.5 -> 2.4 s a match.
- **The detector looks at the match and 10 s around it** (`detect.frames_to_read`), in whole batches counted from the start of the video, so every
  row it keeps is the one a pass over the whole video gives. `detections.csv` is shorter for it; nothing uses the frames left out
  (Houston and California videos have about a fifth of them). `FRC_DETECT_WHOLE_VIDEO=1`: all frames.
- **A video that gives out during the match fails the stage** (`detect.check_read`, 26 Dec 2026). To OpenCV a damaged or cut-off file, or a disk that went away, is just the
  end of the video, and the rest of the match counted as empty. The stage now fails when more than 30 frames are missing up to the buzzer (without a score bar: up to the
  end the file itself gives, 30 frames or 1 %). The length the file gives counts for nothing against the score bar (27 Dec 2026; a damaged file can say 0), and a pass without a
  single picture always fails. A buzzer that was only reckoned, because the bar left the picture first, counts up to the bar's last reading. Frames missing after the buzzer are only said in the log. Of 390 finished matches none had a single frame missing.
- **A card that miscalculates without an error is caught** (`detect.py`, 26 Dec 2026). In 2026miken_qm29 the card gave one robot no position in one
  picture; with that, no double box was removed in the whole batch of 16. Asked again it gave the right numbers, and the kernel log was empty. A batch
  with numbers that are none is now computed again (`batches_again` in status.json), and the stage fails when that does not help. Ten batches of every
  match, drawn by chance, go through the network twice (`FRC_DETECT_TWICE=N`, on the card only); other numbers for the same pictures make the
  stage fail, so that the match is detected anew. In one process the same pictures give the same numbers to the last digit. Between two processes
  they do not have to: about 1 row in 500 differs by 0.0001 in its confidence. All 3,793 matches on the site were searched for this kind of fault
  afterwards (boxes without a position, doubles left in): none.
- **A fault in ROCm 10.0** on the RX 9070 XT (gfx1201): its library for products of matrices, hipBLASLt, can read past the end of a matrix, and the card faults with an
  error in the kernel log (ROCm/rocm-libraries PR 8909, repaired in ROCm 10.1). It hit training runs. So do not train in `bf16` on this card with ROCm 10.0. A compiled program that would
  call hipBLASLt or rocBLAS is refused (`detect_compiled.blas_steps`). This is not the fault above, which leaves no error at all.
- **Four threads for the video decoder** (`video.open_video`, `FRC_DECODE_THREADS=N`, 0 = as before). OpenCV used one per processor thread: about
  40 % more processor time for the same pictures.
- **The shot counter's balls are looked for early**, on a processor worker while the card reads the match (`batch.task_balls`). Needs
  `FRC_KEEP_SIGHTINGS=1` and two workers; `FRC_BALLS_EARLY=0` switches it off.
- **What a finder needs of the machine's memory** (27 Dec 2026, home PC, a broadcast with two alliance cameras): its worker process 3.4 to 3.6 GB of its own at the
  peak. About 1 GB of that comes with the first convolution in PyTorch (MIOpen), and 0.5 GB are whole frames on their way. `FRC_DETECT_AHEAD=N` says how many frames the
  decoder may keep ready (40; the boxes do not depend on it). `FRC_FUEL_AHEAD=N` does the same for the frames that
  wait for the search for fuel in flight (40 for each of its pictures, 8 with less than 4 GB of memory free). The batch's main process no longer loads torch, which was another 0.4 GB for each finder.
- **The bumper reader** scores a number and all its token splits side by side, on the same keys and values, and looks at the vocabulary in slices:
  5 % less card time, 1.8 instead of 3.6 GB of the card.
- **NVIDIA cards** (`gpu_share.prepare`): the processor sleeps while it waits for the card (`FRC_GPU_WAIT=spin`: as before), and PyTorch's memory
  grows in segments.

### Combined naming, the default with `--identity` (since 19 Dec 2026)

With `--identity` (or `FRC_IDENTITY_AUTO=1`) robots are named by the bumper-number reader and the same-robot
matcher together. Nothing needs to be set for this: `FRC_IDENTITY_MODE` unset or empty means `combined`. The rule
and its evidence are in [identity.md](identity.md#combined-naming-reader-and-matcher-together-experiment-71-the-default-since-19-dec-2026).
In short: a piece of track with a confident bumper read keeps the reader's team; a piece the reader did not read
takes the matcher's team when the matcher names that one team over the whole piece with slot margin 0.25 or more;
everything else is named as with the reader alone.

```sh
uv run python -m frc_vision_scout.batch run <event> --identity                          # combined (the default)
uv run python -m frc_vision_scout.batch run <event> --identity --identity-mode reader   # the reader alone, as before
```

Stages of a match, after `detect`: `track_noreads` (the tracker with no automatic reads, where the matcher looks),
`match` (GPU: the matcher on those tracks), `match_decide` (each stretch against the event's photo library, in
schedule order), then `identify` (the reader, on every match) and `track` (the final tracker pass with both sets of
answers). `track_matched` is recorded as `skipped`. After the final track the match's own photos go into the event's
library. A crop on whose box the number reader itself clearly read another team of the match, in the nearest frame it scored (within 10 frames, boxes at
least half over each other, 3 points before the next team), becomes no photo (`FRC_PHOTO_NUMBER_GUARD`, on by default since Dec 2026); it is left out before the ten a
team and match are chosen, so another crop takes its place. A team that would stay below five photos keeps such crops, marked `reads_as`. The match's record in the store says how many. The added work costs about 36 s of process time per match at low load and about 48 s when the PC is shared.

**The matcher's files.** The batch finds them in these places when the settings below are not given:

| File | Default place |
|---|---|
| The trained matcher (`config.json`, `ckpt_step001000_raw.pt`, `gate_model.npz`) | `data/work/models/matcher/v2_a/` |
| Earlier events' photos embedded with it (`library.csv`, `library.npz`) | `data/work/models/matcher/base_library/` |
| The event photo store (written by the batch) | `data/work/library_match/` |

**A Mac needs the same files as a PC and no setting to find them**, all in the project's data folder but the last: `data/work/models/robot_pose.pt` (and `robot_pose_cmp2026.pt` for the
Houston layout), `small_bumper_reader.pt`, `headings/headings_r102.pt` and `headings/team_fronts.json`, the two matcher folders of the table (263 MB with a library of 28,103 photos of
25 events), and DINOv2-base (330 MB) at `~/.cache/huggingface/hub/models--facebook--dinov2-base/`. That folder may be a link, for example to another disk. The packages come
with `uv sync --extra identity`; the Core ML programs are built from these files at the first match and kept in `data/work/neural_engine/`. Without a matcher file a run that names robots stops at the start and says which one.

These are model files outside the repository, [on Hugging Face](models.md) with an empty library. `FRC_MATCHER_MODEL`, `FRC_MATCHER_CKPT`, `FRC_MATCHER_GATE`,
`FRC_MATCHER_BASE_LIBRARY` and `FRC_MATCHER_LIBRARY` point elsewhere. The DINOv2 base weights must be in the
local Hugging Face cache (`HF_HOME`); nothing is downloaded.

**The photo matcher on a Mac** uses Core ML by default since 2 Jan 2027 (with `FRC_MATCHER_DEVICE=mps` or `auto`; `FRC_NEURAL_MATCHER=0` or `off` is the way
back to PyTorch on MPS, and `FRC_NEURAL_ENGINE=0` turns this and the finder's program off). On a Mac with MPS,
the 196 px matcher and the gate's frozen DINOv2 each get a separate Core ML program. Each takes one picture at a time
in half precision with all compute units allowed. Normalisation, averaging the picture with its mirror and the gate's
classifier stay in full precision. The finder's cache directory and file checks apply here too. The key includes the
network, size, export format, software versions and all loaded weights, including frozen layers absent from the checkpoint.

At the start of each match, each program must agree with a separate FP32 PyTorch copy on the processor on three
nonblank crops and their mirrors (cosine at least 0.9995 on each). Until enough crops arrive, MPS handles the batches.
The check repeats every 1,000th picture, counting mirrors and continuing across matches. A failure disables just that
network's program for this worker and redoes its whole batch on MPS. If Core ML had already done pictures of this match, the match is matched again
without it. Matches done before it since the last good comparison (fewer than 1,000 pictures back) are kept; `check_event.py` calls an event made both ways
a fault. In `status.json`, `stages.match.result.neural_matcher`
counts pictures by backend for each network and records checks and any refusal. Core ML chooses the hardware.

**Can the matcher use earlier photos?** The event store takes selected rows directly from the match's `emb.npz`
(unit vectors after mirror averaging, stored as float16). `make_base.py` also takes its rows from these stores.
`library-embed` embeds approved photos with PyTorch and the same mirror averaging. The cache identifies the matcher
by checkpoint. The score is a dot product with the normalised sum of a team's photos.
Before using Core ML results, the matcher embeds the sample on MPS too and measures the largest change in these
scores after float16 storage, against available team references and the sample photos themselves. The sample stands
in for future event photos even with an empty library. Above one tenth of the smaller naming margin (0.010 at
the default 0.10 and 0.25 margins) it falls back to MPS. This is a sample check. A close decision can still change.

Measured on a base M4 Mac mini, 2 Jan 2027, three whole matches, finder on the Neural Engine both times:

| Match | Matcher step | Whole match |
|---|---|---|
| `2026micmp2_qm10` (one field camera) | 102 -> 54 s | 286 -> 245 s |
| `2026cancmp_qm31` (side views) | 98 -> 52 s | 325 -> 278 s |
| `2026onwat_qm22` (end views) | 85 -> 47 s | 275 -> 240 s |

Names, tracks, attempts and fuel of all 18 robots were the same. The smallest cosine in the matches' checks was 0.9998, the largest change of a score 0.004.

**When the matcher's files are missing, the batch stops before any work** and says which one (since 23 Dec 2026). Before, it went on with the bumper
reader alone and ended with `ok`: a finished match repeated "from the tracker on", on a machine without the DINOv2 files, lost the matcher's names. Two ways to go on on purpose:
`FRC_MATCHER_OPTIONAL=1` (as before: the reader alone, reason recorded) and `--identity-mode reader`. A run that names nobody (`--until detect`, `--from fuel`) needs no matcher and starts.

**When the matcher cannot be used for a match, it is named by the reader alone.** The run does not fail and the names are
the reader's, as with `--identity-mode reader`. The reason is written in three places, so a report can count matches
that fell back and why:

- `data/out/<match>/track_report.json` `pipeline_log.auto_reads.combine` (`fallback`, `fallback_code`);
- `data/out/<match>/identity.json` `combined` (same fields);
- `status.json` `stages.track.result.identity_fallback` (`code`, `reason`) after a batch run.

| Code | When | What happens |
|---|---|---|
| `setup` | Only with `FRC_MATCHER_OPTIONAL=1`, else the batch does not start. At the start of a batch: no matcher model or base library set or found in the default places, a missing checkpoint or gate, DINOv2 not in the cache, or torch not installed (a laptop without the identity extras, a machine without the model files) | The batch prints the reason once and runs no matcher step; every match goes to the reader |
| `no_gpu` | The `match` step finds no graphics card | That step fails without loading the model; the match goes to the reader. `FRC_MATCHER_DEVICE=cpu` runs the matcher on the processor instead (slow) |
| `step_failed` | `track_noreads`, `match` or `match_decide` failed for the match | The match goes to the reader; a note in `data/work/<match>/matcher/combine_fallback.json` keeps an older matcher table from being used. The next run retries the step and removes the note when it succeeds |
| `not_run` | No matcher table for the match: a single-match run outside the batch (`FRC_IDENTITY_AUTO=1 frc-vision-scout run <match>`), or a batch stopped before the matcher steps | The final track uses the reader's reads |
| `stale` | `detections.csv` is newer than the matcher's table: detection was re-run after the matcher steps (for example `frc-vision-scout detect <match> --force`) | The old matcher answers are not used. A batch run re-runs the matcher steps |
| `no_reference` | Only with `FRC_MATCHER_MISSING=0`, or when no alliance has a photo of any team. A team of the match had no reference photo at all (no base photo and none from the event yet) when the match was decided | The matcher could only name that team by elimination, so none of its answers for the match are used |

On the 222 Ontario provincials matches of experiment 71 only `no_reference` would have applied, once
(`2026oncmp1_qm9`, team 1360). That match is named by the reader alone now.

`matcher_first` and `matcher_only` are unchanged: they still stop at the start when the matcher's files are
missing.

#### Open question: more photos can lower the confirmed share (23 Dec 2026)

Durham's 24 further matches (22 with one camera all match, all after the event's twelfth match) were named a second time with the photos of the whole event
(`FRC_MATCHER_WHOLE_EVENT=1`). The confirmed share of the 22 fell from 80.1 to 77.0 %; qm26 from 88 to 62 %, qm42 from 77 to 51 %. In the ten matches compared
robot by robot, every robot whose alliance was not in doubt kept its name and its places: only "confirmed" turned into "probable". Over the 24, 1,240 s of robot
time lost "confirmed" and 440 s won it, by team: 781, 188, 7480, 9569 and 2708 lost, 7603 won. The first version was put back.

**Were the lost ones wrong names, or right names no longer confirmed?** Right ones, as far as looked at: a Claude agent (not a person) looked at enlarged pictures
from the lost stretches of the 15 robots that lost 15 s or more. In 6 of them the number can be read there, and it is the name given (781 in qm26, qm29 and qm42,
7480 in qm26 and qm42, 2708 in qm27). In the other 9 it cannot be read; none shows another team's number, and 188 has the same slanted light bar in all four
matches. Not shown: that every second of these stretches is right, or that nothing wrong was among the names lost for less than 15 s.

**Still open: why.** Small pictures alone do not explain it, since the same pictures were confirmed with fewer photos. The photos added are nearly all of other
matches of the event that came later. One guess, not tested: with more photos of every team, the best photo of a wrong team comes closer, and the margin shrinks.
Until this is settled there is no second pass over one-camera matches. For the first twelve matches of an event with alliance views it stays: it helped there.
The pass keeps only the export before (`first/before`), not `data/out` and `data/work`.

### Name certainty grades (on by default since 19 Dec 2026)

The tracker writes `data/out/<match>/identity_joins.json` (where each robot's track joins two pieces), and the
export adds a grade for each robot and frame: `id_cert` (the evidence class), `id_state` (`C` confirmed, `P`
probable, `U` unknown) and `id_ok` (1 confirmed). It also adds `meta.identity_certainty`. Positions, status, slot and
team keep their meaning. The classes and the bar are in [identity.md](identity.md#name-certainty-grades). A match
that fell back to the reader is graded on bumper reads alone.

| Setting | Default | Meaning |
|---|---|---|
| `FRC_IDENTITY_CERTAINTY` | on | `0`, `off`, `false` or `no` turn it off: no joins file and no added export fields |
| `FRC_IDENTITY_CERTAINTY_RULES` | `3` | `2` grades as before experiment 100 (22 Dec 2026; [identity.md](identity.md), "Rules 3"). `1` grades as before experiment 87 (21 Dec 2026): weaker bumper crops do not count, and unsupported vote-fill and carried names are probable |
| `FRC_IDENTITY_LONE_READ` | on (since 27 Dec 2026) | `0` = off. One read of another team no longer makes a whole stretch unknown where the matcher's pictures show the named team before and after it ([identity.md](identity.md), "Lone reads of another team"); rules 3 only |
| `FRC_NAMES_AGAIN` | on (since 29 Dec 2026) | `0` = off. A robot that carries a partner's number for 4 s or more, as photos and bumper reads say, is tracked again with those as labels ([identity.md](identity.md), "A stretch under a partner's name") |
| `FRC_IDENTITY_CERTAINTY_BAR` | `abcn` (`abc` with rules 1) | the classes that count as confirmed |
| `FRC_IDENTITY_CERTAINTY_VARIANT` | `segment` | `forward` is the experiment's other variant |

The exact output from before 19 Dec 2026 is `FRC_IDENTITY_MODE=reader FRC_IDENTITY_CERTAINTY=0 FRC_IDENTITY_DOUBT=0
FRC_IDENTITY_SPLITS=own`. (The two settings of experiment 99 only act in combined naming.)

Rules 2 need no new run of the tracker or the reader: they read `auto_read_scores.csv` and the end views' stored
scores, so exporting a match again is enough.

### Matcher first, reader as fallback (`--identity-mode matcher_first`)

`--identity-mode
matcher_first` (or `FRC_IDENTITY_MODE=matcher_first`) names robots with the matcher alone and calls the
reader only when a fixed rule says the matcher's answer is not good enough ([identity.md](identity.md#matcher-first-in-the-package-experiment-44-14-dec-2026)).
The mode does nothing without `--identity`. Most of what follows also holds for combined naming (the stages, the
order, the files); the rule does not.

```sh
export FRC_MATCHER_MODEL=<folder of a trained matcher run>          # config.json + checkpoint
export FRC_MATCHER_BASE_LIBRARY=<folder with library.csv + library.npz>   # earlier events' photos, embedded with it
uv run python -m frc_vision_scout.batch run 2026onbar --identity --identity-mode matcher_first
```

Stages of a match with matcher first, after `detect`:

| Stage | Where | What |
|---|---|---|
| `track_noreads` | CPU worker | The tracker with no automatic reads (hand reads still count). Its tracks are where the matcher looks. |
| `match` | GPU process | Crops twice a second on those tracks, the matcher's embedding, the "robot clearly in the box" gate, track stretches. |
| `match_decide` | main process, in schedule order | Each stretch against the event's photo library as it stood after every earlier match of the event; confident answers (slot margin at least 0.10) become matcher reads in `data/out/<match>/match_reads.json`. Also decided here: the reasons known before the next pass (seed, failed step, short-handed alliance seen by the detector). |
| `track_matched` | CPU worker | The tracker with the matcher reads as constraints and no vote fill; slots get `named_by: matcher`. Skipped when a reason above already calls the reader. |
| `identify` | GPU process | Only when the rule fires (status `skipped` otherwise): the reader as with `--identity`, its end views tied to its own tracker pre-pass. |
| `track` | CPU worker | Rule fired: the tracker with the reader's reads, as today. Rule not fired: the `track_matched` pass is the final track (its files are the published ones). |

Then the match's own photos go into the event's library (main process, `data/work/library_match/<event>/<model>/`)
and `shots`, `fuel`, `figures`, `export`, `trim` run as usual.

- **The rule** (frozen in experiment 28, unchanged): the reader runs when the match is among the event's first 10
  qualification matches (counted from the library store, not the command line), a slot has no team after the
  matcher pass, a slot's team is backed by confident matcher answers for under half its time, confident answers
  name another team for at least 5 robot-seconds and 10% of the slot's answers, the detector sees a short-handed
  alliance (or the no-show rule emptied or flagged one), or a matcher step failed. `data/work/<match>/matcher/rule.json`
  records the decision, per slot cover and disagreement.
- **Order.** `match_decide` of a match waits until every earlier match of its event in the same run has added its
  photos (or stopped). Matches not in the run are not waited for: their photos count only if they are already in the
  store. A re-run of an early match does not re-run later ones; each decision records the library version it used
  (`decision.json` `library.hash`). One event should be run by one machine at a time.
- **Failures.** A failed `track_noreads`, `match`, `match_decide` or `track_matched` sends the match to the reader
  (reason `failed`); it is never a `failed:` verdict by itself. The next run retries the step.
- **Files.** Matcher answers stay apart from the reader's: `match_reads.json` (matcher) and `auto_reads.json` (reader
  only). Everything else is under `data/work/<match>/matcher/`: the no-reads pass (`track_noreads/`), crops and
  embeddings, `decide.csv.gz`, `decision.json`, `stretch_labels.json`, the matcher-named pass (`track_matched/`) and
  `rule.json`. When the rule did not fire, `identity.json` carries the rule's result (no alliance flagged by it; the
  number-read flag rule's reasons are kept as `reasons_number_read_rule`) and a `matcher_first` block.
- **Verdicts.** `ok_matcher_identity` (rule not fired; flags give the lowest slot cover per alliance, e.g.
  `matcher: lowest cover 0.71 (B2)`), else `ok_auto_identity` / `needs_identity_check` with `reader called: <why>`
  as a flag. `batch status` adds "reader called on K of N matches (after the seed matches: k of n)". `status.csv`
  gains `reader_called`, `reader_reasons`, `seed_index`, `matcher_reads`, `library_hash`; `named_by` letter `M`.
- **Back to the reader** for a match: `batch run ... --identity --identity-mode reader --from identify` (the matcher
  records are set aside under `info.matcher_first_before`). The mode has to be given every time now, because the
  default is `combined`.
- **GPU queue**: identify (and its end views) first, then `match`, then detection, first come first served within
  a kind. `FRC_BATCH_PRETRACK_CPU=1` splits identify on fallback matches as usual.

Settings (environment):

| Setting | Default | Meaning |
|---|---|---|
| `FRC_IDENTITY_MODE` / `--identity-mode` | `combined` | `reader` (the reader alone), `matcher_first`, `matcher_only` |
| `FRC_MATCHER_OPTIONAL` | off: a missing matcher file stops a run that names robots | `1`: go on with the reader alone, reason recorded |
| `FRC_MATCHER_MODEL` | `data/work/models/matcher/v2_a` when it exists | folder of a trained matcher run (`config.json` + checkpoint) |
| `FRC_MATCHER_CKPT` | `config.json` `ckpt`, else the step experiment 28 chose | checkpoint file in that folder |
| `FRC_MATCHER_GATE` | `<model folder>/gate_model.npz` | the gate |
| `FRC_MATCHER_BASE_LIBRARY` | `data/work/models/matcher/base_library` when it exists | other events' photos embedded with this model (`experiments/vast_rematch/make_base.py`) |
| `FRC_MATCHER_EARLIER_EVENTS` | `season` (since 24 Dec 2026): every other event of the same year with dates in the TBA cache, before or after this one, the nearest in time first, 24 photos a team at most | which base photos count. `earlier`: events that ended before this one began (the rule before). Or a comma list |
| `FRC_MATCHER_OWN_FIRST` | on with `season`, else off | a team's photos of other events stop counting once it has one of this event. `1` / `0` sets it |
| `FRC_MATCHER_MISSING` | `partners` (since 24 Dec 2026) | a team without any photo: `partners`, `alliance` or `0` (the rule before); see [identity.md](identity.md#a-team-without-a-photo-24-dec-2026) |
| `FRC_MATCHER_LIBRARY` | `data/work/library_match` | the event photo store |
| `FRC_MATCHER_SEED` / `--seed-matches` | 10 | qualification matches always read per event |
| `FRC_MATCHER_TAU` | 0.10 | confident slot margin (also for the library's own photos) |
| `FRC_MATCHER_COVER_MIN`, `_DISAGREE_S`, `_DISAGREE_SHARE` | 0.50, 5, 0.10 | rule thresholds |
| `FRC_MATCHER_RATE` | 2 | crops per second |
| `FRC_MATCHER_PER_MATCH`, `_SELF_MAX` | 10, 40 | own photos per team per match, newest used per team |
| `FRC_MATCHER_DEVICE` | `auto` | the graphics card if there is one, else a Mac's own (MPS, with Core ML as below), else the processor; in combined mode no card means the reader alone (`no_gpu`), unless this is `cpu` |
| `FRC_NEURAL_MATCHER` | on, on a Mac with MPS, unless `FRC_NEURAL_ENGINE` is `0` or `off` | `0` or `off`: PyTorch on MPS. `1`: on whatever `FRC_NEURAL_ENGINE` says. With `auto`, CUDA still takes precedence |

Model and library: no shared matcher has been checked on events it did not train on. The runs so far used one of
experiment 19's two trained runs (`r4d_base_onwin`, which left Windsor out of training, or `r4d_base_onbar`, which
left Barrie out) with the base library experiment 22 embedded with the same run. **A new event today** would use
one of those two runs and its library, limited to earlier events by date; how well that works on robots the
matcher never saw is not measured. The weights are model files outside the repository.

### Calibration in the batch

- A calibrated match of the same event is reused when its check passes (hub tags within 2 px, image shift under
  1 px). Trusted roots (hand fits and approved automatic fits) are tried first, then unapproved automatic fits, up
  to `--max-reuse-candidates`. A hub tag seen in fewer than 3 of the sampled frames is ignored.
- The image shift is the phase correlation of a median of up to 40 match-time frames against the source's
  `reference_field.png`. (Until 2026-12-05 it used the first seconds of the video, which refused matches whose
  broadcast opens on the stands.)
- Otherwise a fresh automatic fit is made. When the event has a trusted fit, the new fit is pinned to it: camera
  centre, lens distortion, aspect and principal point are held and only aim and zoom are fitted
  (`landmarks.json` `pin`, `calibration.json` `pinned_to`). Without one (the first fit of an event),
  `field_landmarks.build_auto` searches camera distance and height and keeps the camera that explains the most
  traced field-line samples.
- Lines that the trusted fit only compared (`check_only` in its `landmarks.json`, named again under `checks_not_in_fit` in its
  `calibration.json`) stay out of every later fit pinned to it, also when the pinned try is refused and a free one follows. At some
  events a guardrail bows and lies on no camera that fits the tags; fitted, it bends the lens and puts the camera in a wrong place.
- Every new fit goes through `field.check_camera` (plausible height, distance, focal length, residual, at least half
  the field in view, a one-to-one field-to-image mapping). A refused fit writes `calibration_refused.json` and no
  `calibration.json`; if every try is refused the verdict is `needs_calibration`.
- The alliance walls are checked at every new fit (`field.check_walls`, `wall_plates.py`): the tags 13 to 16 and 29 to
  32 are the only fixed points at the edge of the picture, where a wrong lens shows first, while the middle and the
  residual still look good. Every wall tag that was read counts, also one the fit threw out; tags too small to read are
  measured by their white plates in `reference_field.png`. A miss is judged on the floor at the foot of the wall: a pair
  of tags more than 6 in off (`WALL_MISS_MAX_IN`, the limit used for a camera that was hit) refuses the fit like a
  `check_camera` failure. If a look at the picture shows that the tag was misread, name it in `landmarks.json`
  (`"wall_tags_misread": [29]`) and fit again. `camera_check.walls` in `calibration.json` keeps the numbers.
  Not called fine, but named for a look (`walls_to_look_at`, a flag in the match's status and a line of
  `check_event.py`): a pair 4 to 6 in off (`WALL_MISS_LOOK_IN`), a wall where a tag should be seen and neither tag nor
  plate was found, and one with plates only far from their place.
  A refusal means: look at the tower feet. They stand on the floor and so show directly whether it is right there. At
  one event (Texas, Apollo) the tags read 6 to 14 in off while all four feet sat within about 3 in, from the match on at which the
  camera's zoom changed: the fit is right on the floor and a little off higher up. At South Florida two red wall tags read 5 to 6 in
  off, with the feet right in the three matches looked at.
  Tried on 1,075 fits of the 2026 Championship whose error is known from lenses fitted over many matches. The 6 in were
  settled on the even match numbers, the 4 in with both halves in view. On the odd numbers, of 334 fits that put the
  floor near a wall more than 6 in off, 212 are refused, 117 named and 5 pass; of 197 within 4 in, 5 are refused and
  46 named. What passes is mostly a wall whose tags are all outside the picture: it is not named.
- A new fit that is not pinned must also put the camera where the event's other fits do
  (`field.check_event_camera`): its camera centre within the larger of 3 m and 15% of the camera distance of the
  nearest trusted fit of the event, or of any other own fit when none is trusted yet. A broadcast camera stays on
  its mount, so a fit that moves it is wrong or the others are. It is refused like a `check_camera` failure
  (`calibration_refused.json`, verdict `needs_calibration`). `--allow-camera-move` switches the rule off for an
  event whose camera really was moved.
- New automatic fits are flagged `needs_calibration_review` until someone looks at `calibration_overlay.png` and
  runs `approve-calibration`. `--by "<text>"` records who looked (`approved_by`, default `"person"`), carried into
  `cameras.json` and each reusing match's `status.json`, so a report can tell who checked a fit. Many fits on the
  site were checked by a Claude agent and are recorded that way.
- **Every fit beside its neighbours** (`fit_neighbours.py`). A fit can be 30 to 40 px wrong and still have a small error of its own, when its tags
  were taken for others. So at the end of a run, and again at every approval, the floor is drawn with the camera of each match and of the
  matches played before and after it. A fit nobody has approved yet that lies more than 4 px (median) from both sides, while these agree with each other, gets the
  reason into its `calibration_batch.json` (`neighbours`) and among the match's flags, and a list of approvals leaves it out. After a look
  at its picture beside a neighbour's: fit it again, or `approve-calibration <match> --accept-alone --by "<who>"` when the camera
  really was turned for that one match. A camera that was turned and stays turned is not named. It cannot find an event whose fits
  are all wrong in the same way.
- `--max-auto-calibrations N` (default 6) caps fresh fits per event; an event whose camera is re-aimed often needs
  more. `--no-auto-calibration` stops such matches instead; `--redo-calibration` re-decides reused and automatic
  fits.

### The first fit of a new layout or camera position: check the walls (rule since 23 Dec 2026)

Before the first fit of a new layout or a new camera position is approved, run `experiments/pc_rematch/fit_check.py data/out/<match>` and look at the two pictures it writes: `check.jpg` (floor, tops of walls and guardrails,
wall tags) and `corners.jpg` (the four corners enlarged).

- **A small error does not prove the walls.** The error only counts the points a fit was given, and those are mostly at the hubs. Indiana's first fit had 0.92 px and put the wall tags 40-70 px off; Wisconsin's had 0.60 px and
  put them 3-4 px off, up to 15 cm on the floor at the ends.
- **The lines must lie on the picture where the fit had no point,** at both ends: corner posts, tops of the walls, floor edge, tags 13-16 and 29-32.
- **When a wall is off:** the centres of the white tag panels go into `landmark_picks.json`, then fit again. An anchor is carried to the other matches of its event, so its fault would be in all of them.
- **A tag that hangs somewhere else:** at a few events a tag on a tower is not where the rules put it. When the lines lie on the tower's feet and base in the picture and only that tag is off, name it with the reason in the
  anchor's `landmark_picks.json`: `"wall_tags_elsewhere": {"event": "2026xxxx", "tags": {"31": "hangs one place farther out, seen in qm10 and qm5"}}`. The name alone passes nothing. The tag is left out only if three points at
  that wall (other tags and feet of the tower, at least one of each) and three tags off the walls in each half of the field were read and none of them is more than 4 px off, and only if the named tag is at least three times as far off as the worst of the points at its wall; else the fit stays refused. Fits pinned to that anchor
  take the name over and are checked in the same way (there two points at the wall will do, and the feet may be hidden). Names, reasons and the evidence are in `calibration.json` under `camera_check.walls.tags_elsewhere` and in the match's status.
- **A traced line can be wrong while the picture looks right.** The program traces the floor edges and the guardrails by itself, and a line has many more samples than there are tags, so one badly traced line bends the whole fit. Two kinds were
  seen in December 2026:
  - *The far floor line on the wrong edge.* At two events (2026schar, 2026gacol) the trace followed the dark gap under the far guardrail, about 4.3 px above the edge of the field. The white centre tape ends at the real edge, which shows it. The fit
    gave way by squeezing the picture: pixel aspect 0.945 to 0.950 where a camera has about 1.00, and all hub tags 5 to 8 in off in the same direction.
  - *A bowed guardrail on the camera's side.* It pulls the lens at the ends of the field.
- **When to suspect it:** the pixel aspect (`fy / fx`) is more than about 0.02 from 1, tags are off in one common direction, or the check error stays over 1 px although every point was read well. These are reasons to test, not proof.
- **The test: tags the fit has not seen.** When a line leaves a fit, its error falls because the line's samples no longer count, and the tags that are fitted come closer because nothing pulls against them. Neither proves anything. So leave out one group
  of tags at a time (the two of a hub face, of a tower or of an outpost together, a trench tag alone), fit once with and once without the line, and measure how far the tags that were left out lie from their places. Take the line out only if they come
  closer on the whole. A guardrail can be a little wrong and still hold the lens at an end of the field where few tags are: then the test says to leave it in.
- **How to take it out:** set `"check_only": true` at that line in the first fit's `landmarks.json` and fit again. The line is then compared but not fitted, stands under `checks_not_in_fit` in `calibration.json`, and stays out of every fit pinned to this one.
  Then look at the drawn fit.

  Five first fits, tested this way on 29 Dec 2026. "Left-out tags" is the root mean square, and in brackets the worst, of the distance of every tag while it was left out, measured level at the tag's own height:

  | First fit | Line | Left-out tags with the line (in) | without it (in) | Closer without | Line taken out? |
  |---|---|---|---|---|---|
  | 2026schar qm40 | far floor line | 5.4 (8.0) | 1.5 (2.1) | 11 of 11 | yes |
  | 2026gacol qm40 | far floor line | 7.7 (10.8) | 1.9 (2.9) | 12 of 12 | yes |
  | 2026necmp2 qm20 | camera-side guardrail | 4.7 (10.1) | 2.5 (5.2) | 8 of 11 | yes |
  | 2026necmp2 qm50 | camera-side guardrail | 2.5 (5.5) | 2.7 (6.1) | 4 of 10 | no |
  | 2026njski qm40 | camera-side guardrail | 2.0 (3.4) | 2.7 (6.8) | 8 of 13 | no |

  The last two show why the test is needed: judged by the tags they had fitted, both looked better without the guardrail (worst tag 2.2 to 1.0 in, and 3.3 to 1.9 in). At 2026njski the guardrail holds the lens at the blue outpost, whose left-out tags went
  from 2.5 and 1.3 to 6.8 and 4.7 in.
- **A few px are fine.** Humber's fit (whole event) has no wall tag and is right at the blue wall; at the red wall two tags are 4-6 px off, 4-10 cm on the field. That was left as it is.

The tool also prints the camera's height and the share of the floor in the picture, for the rating of a new event ([the PC's queue](../experiments/pc_rematch/README.md)).

### Automatic fit acceptance for composite layouts (`--fit-rule cmp_consensus_v1`, off by default)

At the Championship the camera is re-aimed and re-zoomed often, so an event gets many new automatic fits, each
`needs_calibration_review`. `fit_rule.py` (experiment 50) can accept them without a look, for **composite layouts
only** (`layout.COMPOSITES`); every other match is handled as above whether it is on or not. Switch it on with
`batch run ... --fit-rule cmp_consensus_v1` (or `FRC_FIT_RULE=cmp_consensus_v1`), or apply it to fits already made
with `batch fit-rule <event> [--matches ...] [--dry-run] [--no-refit]`.

- In `batch run` the rule waits until every match of the event in the run has had its calibration decided, then
  judges the event's own automatic fits in one CPU task (`<event>/fit_rule.log`).
- Group: one event and one local day (TBA schedule time). Within a group a camera stands in one place; only aim and
  zoom change. The group's camera positions are clusters of good free fits (check_camera passed, not pinned,
  residual RMS at most `max_res_rms_px`): at least `min_members` fits within `cluster_m` (`fit_rule.PARAMS`). One
  day can have two (2026cmptx Saturday: two cameras 0.8 m apart in height).
- A free fit within `accept_m` of a position, with a low residual, is accepted as fitted. A pinned fit is never
  accepted as fitted. Any other fit within `refit_max_m` of a position is fitted again with its camera centre held
  there (everything else free; the free fit is kept as `calibration_free.json` / `landmarks_free.json`) and the
  re-fit is accepted when check_camera passes it with a residual RMS of at most `max_refit_res_rms_px`. A fit is
  re-fitted only before detection has run on it or on a match reusing it.
- Everything else stays `needs_calibration_review`, with the reasons in `calibration_batch.json` `fit_rule` and in
  `status.json`. A group with fewer good fits than `min_members` (a day of only a few matches) gets no camera
  position, so nothing in it is accepted.
- An accepted fit is recorded as `approved_by: "auto rule cmp_consensus_v1"`, `approved_by_rule: true`: never as
  checked by a person. It is not used as a pin source. When somebody approves it afterwards (`batch approve-calibration`), the rule's mark goes and it counts
  like any other approved fit. The robots check below still judges every fit after
  detection.

### The robots check

`check_camera` judges the camera's numbers, not where it puts the floor. A fit that settles in the wrong part of
the distance, height and zoom valley has plausible numbers and a small residual and still puts the floor several
feet off; looking at the overlay does not always settle it either. So every camera fit, reused, pinned, automatic
or hand-made, is judged once more by the match's own robots, right after detection
(`field.check_robots_on_field`, called by the batch; result in `data/out/<match>/calibration_robot_check.json`).
It needs no truth:

- Detections of match time with confidence 0.7 or more are reduced to the 16 px image cells that at least 12 of
  them fell in: where robots have been, not for how long. A cart or sign beside the field that is detected all
  match is then one cell among a few hundred. With fewer than 100 cells the match is not judged.
- The cells are mapped to the floor at bumper height with the camera. At most 2% of them may land where no robot
  centre can be: within 0.35 m (1.1 ft) of an end wall or the far guardrail, beyond them, or more than 0.1 m
  beyond the near guardrail.
- The robots' extent (2nd to 98th percentile of the cells) must be 10.0 to 15.45 m along the 16.54 m field and 4.6
  to 7.4 m across the 8.07 m field.
- In the first 3 seconds the red robots must not sit in the blue half while the blue robots sit in the red half
  (both by more than 1 m): that is a field turned end for end.

A fit that fails stops the match there: nothing is tracked or exported, the verdict is `needs_calibration`, and the
flags give the reasons. Then either fit the camera position again (hand-picked landmarks, or delete the automatic
fit's `calibration.json` and `landmarks.json` and re-run), or, after looking,
`batch approve-calibration <match> --accept-robot-check --by "<who>"` and re-run the batch; the acceptance is per
match and lapses when the match's camera changes. Matches processed before 14 Dec 2026 are judged the next time the
batch passes their detect stage; their exported files stay as they are until then.

Measured on 14 Dec 2026 (experiment 39, `data/work/exp39_camera_check_20261214/RESULTS.md`; the limits were set on
the same 752 matches, so the first line is a fit, not an independent test):

| Set | Refused by the robots check |
|---|---|
| The 752 matches on the site with the camera fits they use (11 events) | 0 of 752 |
| 31 more matches calibrated but not on the site (28 Mary Ward, 3 McMaster; not used for the limits) | 0 of 31 |
| Nine old Waterloo automatic fits (camera 15 to 18 m away instead of 26 m; 1.0 to 1.8 ft off on the floor at the median, 5 to 31 ft at worst) | 9 of 9 |
| The old Windsor fit on the Mac (camera 23.5 m away instead of 34 m; 2.0 ft median, 4.8 ft worst) | 1 of 1 |
| The old Mary Ward automatic fit (1.3 ft median, 4.7 ft worst), on 28 matches | 8 of 28 |
| Good camera moved 1, 2, 3, 10, 30 ft, nothing refitted (66 each: 11 events, 6 directions) | 13, 32, 52, 66, 66 |
| Good camera turned 0.25, 0.5, 1, 3, 10 degrees (66 each) | 1, 8, 18, 63, 66 |
| Focal length times 0.67, 0.8, 0.9, 0.95, 1.05, 1.1, 1.25, 1.5 (11 each) | 11, 11, 10, 2, 0, 0, 5, 11 |
| Field turned end for end (11) | 10 of 11 (the event check: 11 of 11) |

By size of error over the 870 synthetic wrong cameras: 96% refused when the worst floor error is 7 to 10 ft and 99%
above 10 ft (94% and up when the median error is 5 ft or more); 70% at 4 to 7 ft worst, 39 to 46% at 2 to 4 ft,
under 10% below 2 ft. The same ten real wrong fits were also all refused by the event check, and only one of them by
`check_camera`; none of the 190 own fits on the site is refused by the event check.

What it misses: most fits that are wrong by less than about 4 ft at their worst point, in particular a floor drawn
too large (zoom too long, camera too low: the robots then stay inside the walls), a match whose robots never come
near the walls, and anything about a camera when few robots are detected. It does not replace looking at the
overlay of a first fit.

Score-bar timing without the transition graphic: when the timer goes from the auto countdown straight into the
teleop countdown, teleop start comes from the median of the first 10 teleop countdown changes, and
`overlay_summary.json` gets `teleop_start_note`. In those matches the auto and teleop fuel split is unreliable.

## Running a match or event at a new venue

The code runs on any video with the same broadcast layout, but several inputs were tuned on the development
matches:

- **Score bar**: region rectangles and digit templates (`overlay.py`, `overlay_templates.py`) come from one
  broadcast. A different graphic or resolution needs new rectangles and templates; check against a few hand-read
  frames (`overlay_eval.py`). The `teams` cross-check in `match.json` reports misread team numbers.
- **Detector**: version 4 was trained on real frames from nine venues, all in Ontario, and on simulated matches; Houston's
  layout has weights of its own. Check a new one with `detect_eval.py` on labelled frames not used
  for training, and add frames if it falls short ("Adding a match's frames to training").
- **Calibration**: per camera position; the batch reuses, pins or fits automatically, and a first fit at a new
  venue needs a check. After detection the robots check ("The robots check" above) stops a match whose fit puts
  the robots where robots cannot be.
- **Team identities**: automatic reads (above), with `identity.json` saying which alliances need a check.
  Manual reads can be added to `data/out/<match>/bumper_reads.json` (crops:
  `uv run python -m frc_vision_scout.track_identity --match <id> --crops`), then re-run `track` and later stages with
  `--force`.
- **Shots**: colour thresholds, the human-player and hub-exit hypotheses and outpost positions were tuned on
  `qm31`. Labelled one-second clips in `data/work/<match>/shots/truth.json` let `shots_report.json` measure
  precision per robot; without them the fuel stage cannot tell which robots' launches are unreliable and keeps all
  of them.
- **Fuel**: the lag kernel, efficiencies and counting tail are refitted per match from the counter.

## `data/` layout

`data/` is git-ignored and not in the repository.

```
data/videos/<match>.<ext>        local match videos (the batch reads the NAS archive instead)
data/out/<match>/                stage outputs (table above) and per-match inputs:
                                 match.json, landmarks.json, bumper_reads.json, status.json
data/work/<match>/overlay/       ground truth and debug crops for the score-bar reader
data/work/<match>/field/         calibration crops
data/work/<match>/detect/        hand labels (train_labels*, eval_labels*), YOLO dataset, training run
data/work/<match>/identity/      raw window scores of the bumper reader
data/work/<match>/track/         caches (appearance features), debug sheets
data/work/<match>/shots/         shot-detector labels (truth.json), evaluation and debug images
data/work/<match>/fuel/          eye checks of two-shooter windows (eye_checks.json)
data/work/batch/events/<event>/  batch status, cameras.json, logs
data/work/models/                detector weights (robot_pose.pt is the one detect.py loads)
data/tba/                        cached Blue Alliance API answers (teams, schedule, results, videos)
data/epa_results/<year>/         official results of the season and the four before, for the EPA ratings (`epa fetch`)
data/statbotics/                 cached Statbotics answers (used only for a season without our own ratings)
data/youtube/oembed.json         cached YouTube titles for the "Full Field" video choice
data/analysis/                   per robot-match passes and dead time (robot_match_extras_v1.csv); caches of the season build
                                 (defence_cache.json, dead_time_cache.json)
data/dashboard/                  exported site data (meta.json, frames.json per match, index, season files)
```

## Measured accuracy on the development matches

These measurements are from `qm31` (and `qm27` where named), with the v2 detector and manual bumper reads: one
venue, one camera. Larger checks over the site's matches are on the [architecture page](architecture.md) and in
[identity.md](identity.md).

- **Score bar**: 36 hand-read frames; all 12 fields correct in 36 of 36. No unreadable frames in auto, transition
  or teleop.
- **Tracking** (`track_report.json`): position against 214 hand-labelled robots, median 10.7 px / 0.9 ft (0.27 m),
  90th percentile 23.0 px / 2.5 ft (0.76 m). Detected share per robot 0.675 to 0.908; longest coasted gaps 9.6 s
  and 5.0 s. Maximum speed 14.7 ft/s (4.49 m/s); no frames outside the field. `tracks.csv` is byte-identical between
  runs with the same code and inputs.
- **Identity with manual reads**: splitting the reads into two halves and stitching with one half put the other
  half's reads on the right robot 56 of 57 and 46 of 47 (none on a wrong robot).
- **Shots** (42 one-second clips labelled by eye): robot-clip "shooting" precision 0.548, recall 0.773 overall.
  R2 and B3 mostly push balls and defend next to a hub; their detected launches are mostly balls bouncing off or
  falling out of the hub. Every clip labelled and detected as hub shooting was called `own_hub` (33 of 33); the 4
  labelled pass clips were not detected as passing. Balls detected per ball counted by hand (8 clips): 1.0 to 1.2
  for three robots at their hubs, 0.39 for one dense stream.
- **Against the score bar**: detected hub launches red 445 against a counter of 463, blue 398 against 547; best
  lag 2.6 to 2.7 s, correlation 0.78 (red) and 0.84 (blue).
- **Fuel**: alliance totals are exact by construction. Solo-shooter windows: 6 windows, 51 counted balls, share
  given to the true shooter 0.984 pooled (lowest window 0.83). Two-shooter windows judged by eye from long-exposure
  composites: mean absolute difference 0.054 in share, largest 0.11.

## Known limits: human players' throws that the camera does not show (23 Dec 2026)

A ball goes to a human player when its flight in the field camera fits a release behind the alliance wall at the outpost opening, about 1.9 m up (`shots.py`, `HP_XY`). A rise of the bar that no launch explains goes to
nobody. Where the picture ends just above the far guardrail, most of a throw's flight lies outside it, and the throws are not found. `experiments/pc_rematch/human_throws.py` measures it without a video: 240 typical throws
(from Sacramento, where they are seen) are put into every match's camera. A throw needs at least 8 frames in the picture to be fitted.

| Event | Flight in the picture, quals, red / blue % | Playoffs | Fuel a match to human players / nobody, quals | Playoffs |
|---|---|---|---|---|
| Curie | 7 / 4 | 3 / 2 | 9 / 24 | 1 / 39 |
| Hopper | 5 / 3 | 2 / 2 | 16 / 14 | 2 / 18 |
| Half Moon Bay | 5 / 3 | 52 / 33 | 2 / 23 | 19 / 11 |
| Milstein | 5 / 4 | 5 / 4 | 20 / 13 | 1 / 18 |
| Archimedes | 16 / 30 | 6 / 5 | 15 / 13 | 3 / 15 |
| Johnson | 9 / 5 | 9 / 6 | 12 / 14 | 6 / 13 |
| Newton | 16 / 17 | 6 / 6 | 10 / 13 | 4 / 20 |
| Einstein | – | 9 / 8 | – | 7 / 24 |
| Galileo | 17 / 16 | 9 / 8 | 12 / 12 | 15 / 12 |
| Daly | 49 / 57 | 18 / 9 | 21 / 9 | 14 / 4 |
| Durham, 37 | 100 / 100 | 90 / 16 | 29 / 7 | 24 / 13 |
| North Bay | 98 / 26 | 98 / 26 | 12 / 14 | 15 / 10 |
| Sacramento | 66 / 33 | 64 / 33 | 32 / 4 | 41 / 2 |
| Provincials, Technology | 61 / 34 | 60 / 34 | 2 / 11 | 4 / 7 |
| Pinnacles | 81 / 37 | 86 / 41 | 39 / 4 | 30 / 3 |
| San Francisco | 99 / 67 | 99 / 68 | – | – |
| Niagara | 93 / 70 | 93 / 70 | 40 / 3 | 38 / 2 |
| Windsor | 99 / 100 | 98 / 77 | 33 / 9 | 18 / 11 |
| Humber | 79 / 99 | 79 / 99 | 28 / 7 | 30 / 3 |
| Humber, 3 further | 79 / 99 | – | – | – |
| Georgian | 84 / 100 | 83 / 100 | 37 / 2 | 44 / 1 |
| McMaster | 96 / 87 | – | 26 / 6 | – |
| Provincials, finals | – | 91 / 90 | – | 25 / 1 |
| Provincials, Science | 91 / 90 | 91 / 90 | 26 / 3 | 25 / 2 |
| Waterloo | 96 / 100 | 99 / 100 | 37 / 4 | 37 / 1 |
| Central Valley | 99 / 98 | 100 / 97 | – | – |
| UNC Asheville | 98 / 100 | 98 / 100 | – | – |
| Cabarrus | 98 / 100 | 98 / 100 | 31 / 5 | 44 / 3 |
| Israel, 3 matches | 99 / 100 | – | – | – |
| Durham, 24 further | 100 / 100 | – | 39 / 7 | – |

Medians over the matches; the camera was re-aimed during some events (Half Moon Bay: 36 of 52 qualification matches show less than a fifth, Daly 56 of 118), so a single match can differ.

- **Real throws, at Sacramento:** looked at in three matches (a Claude agent, not a person). Human players get 16 to 18 per alliance whether it scores 53 or 366, so robots' fuel does not leak to them. Most of it is in autonomous.
- **Hardly shown:** Half Moon Bay's qualifications, Einstein, and most matches of the Houston divisions. The same counter ran everywhere, so newer code does not change this.
- **What it does to the figures (an estimate, not measured):** at Half Moon Bay some 5 to 15 fuel a match may be credited to robots although human players threw it, mostly in autonomous; the rest is with nobody. The Houston
  divisions have the same gap in kind. No figure has been changed for it.
- **Technology (provincials), although 60 / 34 % of the flight is shown:** the picture ends just above the hubs, so the middle of the arc is missing (17 / 0 % of the middle third) and the flight falls apart. The longest
  unbroken piece is about 10 frames for red and 6 for blue, against 29 at Science. The field camera finds 2.7 throws a match there, against 35 at Science; it finds only half of the robots' flights too. Human players
  and nobody together get 15.6 fuel a match less than at Science, 10.3 of it in autonomous (3 % of the match's fuel, 9 % of autonomous). If people scored as much there as at Science, that fuel is with robots. That is an
  assumption, not a measurement: nobody has seen or counted the throws at Technology's hubs. The side cameras' counter is no evidence for it, although it names about 20 human throws a match at both
  (experiment 109): at Science only 24 % of its throws lie within 0.2 s of a human throw at the hub in the field camera, it finds about 2 a match in autonomous and the pause after it against the field camera's 25,
  and it does not say whether a throw goes at the hub. Never add its `human_throws` to the fuel of human players. On stills of a Science match (2026oncmp1_qm12) the side cameras do show some fuel near the hub in
  autonomous, small and dark. **Since 24 Dec 2026 blue's throws there come from
  its side camera** (next point); red's are shown by no camera. The framing is the likely cause, not a proven one. For red it does not explain everything: Sacramento's red also has only
  about 11 unbroken frames and still finds 34 throws a match (its fuel is larger in the picture; whether that is the reason was not tested). North Bay's blue has 6 frames as well and gets 16 throws a match, but on weak evidence
  (median margin over a robot 1.4, against 23 at Science), so some of those may be robots' fuel.
- **Throws from an alliance view** (`view_launches.human_throws`, experiment 109): arcs of the view's kept sightings that fit a throw from the human player's place into the own hub, and better than a launch by any
  robot. After autonomous only with no launch of the alliance's robots around it: a robot that fires from beside the outpost looks the same. They count only for an alliance whose typical throw the field camera shows for fewer
  than 12 frames in a row and the view for 15 or more (`throws_from`), and then replace the field camera's, never added. In Ontario 2026 that is blue at Technology (6 against 22 frames) and at North Bay (6 against 21); red's
  views show 5 to 10 frames, Georgian's 28. At Science, where the field camera knows the throws, 77 % of blue's in autonomous are found. Looked at by a Claude agent, partly blind: 37 of 40 finds of autonomous there were throws
  by a person, 1 was not, 2 could not be told; 19 of 20 at Technology and North Bay; later in the match all 14.

  | Fuel a match, autonomous | Robots | Human players | Nobody |
  |---|---|---|---|
  | Technology blue, before > after | 50.6 > 46.3 | 0.1 > 7.2 | 3.6 > 0.9 |
  | Technology red (not shown) | 53.6 | 1.8 | 2.5 |
  | North Bay blue, before > after | 34.2 > 28.9 | 2.8 > 9.9 | 2.5 > 0.7 |
  | Science blue / red (unchanged) | 47.6 / 53.4 | 10.1 / 7.4 | 0.3 / 0.6 |

  So robots of a red alliance at Technology probably keep about 3 fuel too many in autonomous, 1 a robot, if people threw there as much as at Science. Files: `view_human_throws.csv`, `throws` in `view_launches_report.json`,
  `human_throws_from_view` in `fuel_report.json`.

  A throw is one ball: people get no more fuel than throws were seen, plus the share the search misses (`fuel_views.THROWS_FOUND`); what nobody explains goes to nobody. Where neither camera shows an alliance's throws,
  `meta.json` says so with a sentence for the page: `human_throws_not_shown` (Ontario 2026: red at Technology). Matches exported before that have it from a table, `throws_not_shown.json` (each match's own camera fit; most of Houston, 2026cahal, red at 2026utwv): `index.json` lists the
  alliances per match and the sentence once, under `notes`. Where the
  counter saw some of the throws and people got fuel for them (2026flta), the field is `human_throws_partly_shown` with a sentence that says so; the index does not list those. **What it costs**, from Houston's eight divisions, whose camera is framed differently from match to match (auto, per alliance and match): where 16 frames or more of a throw are
  shown (355 alliances) people get 11.2 fuel and nobody 0.5; where 8 or fewer are (1,132), 1.0 and 4.2, and much the same among alliances with 70 to 110 fuel on the bar. So the three robots together keep about 7 fuel too many there, 2 to 3 each. The same teams
  say it, too: the framing changed after the first day (up to about qm62), and of 893 alliances whose teams played under both, the later ones score 4.9 more on the bar, but their robots get 12.3 more, people 10.9 less and nobody 3.5
  more: 7.4 too many for the robots (95 % range of the people's part: 10.0 to 11.5). It takes for granted that people threw as well on the later days.
  it added to the three robots, blue's share error at Technology falls from 11.8 to 11.2 points; left out, it seems to rise from 11.8 to 12.0.
- **Look at the last column of the tool, too:** a camera can show much of a flight and still miss its middle (`human_throws.py` prints the middle third).

### A robot the tracker lost (experiment 109, 24 Dec 2026)

A launch from outside the own side is a pass (the owner's rule). Where the tracker sees the robot, the score bar agrees: 251 streams of passes from outside, up to 4 m, brought no fuel beyond what the counted attempts explain. Where the
position was only carried on, whole streams from inside were taken for passes, and in Houston's and California's one camera they were not believed at all (610 in 2026onnob_qm48: 16 attempts within 2 s, the bar +17).

- **Rule** (`view_launches.Sources.scoring`): not seen for more than 5 frames, and the carried position no farther outside the line than twice its spread: then the flight decides. Down in the own hub it is an attempt, else a pass. Not
  if it starts within 1.8 m (6 ft, two robots) of a partner the tracker does see at home (`PARTNER`): a lost robot fits nearly every flight around it. The bar has no part in the choice.
- **What it changes:** 195 robots in 138 of the 2,194 matches with attempts, 60 of them by 3 attempts or more, 7 by 10 or more.
- **Bar as the check** (unexplained fuel per attempt, hub active; the bar's rise after a stream less what the counted attempts explain): 43 changed streams with 292 attempts 1.28 > 0.73, so part of the fuel around a lost robot stays
  unseen. Streams the rule leaves alone, 33,027 attempts: -0.04, give or take 0.02: where the tracker sees the robots, the counter explains the bar.
- **Looked at blind:** the first version, 19 streams: all into the hub, 3 at the wrong robot of 10 that could be named; that led to the 1.8 m. Then 18 new streams, read by an agent that knew nothing of the rule: 16 into the hub, one looked
  like a pass, one could not be told; 12 of the 13 robots that could be named were right (2026hop_qm35: 3015 fired, 1287 got it).
- **Range and grade** (`fuel_lost.py`): a lost robot's stream may be a partner's, all of it at once. So the robot's low is at most its estimate less the balls that rest on such attempts, from 3 such balls on the grade is at most B and
  the reason says it, and a partner's high goes up by them if it may have been the one: it stood within 3 m (10 ft) of the lost robot's carried position (then their names may have been swapped) or was lost itself. The estimates stay.
- **Known cases, not corrected by hand:** 2026hop_qm35, 3015 fired and 1287 got the credit (93 > 110; before the rule 2486 had most of it); 2026dal_qm5, 3 attempts of 999 that it did not make. In both the tracker had the robot
  seen elsewhere under a partner's name. 2026mil_qm38, 7890 (12 > 24): it could not be settled in the video whether that stream went at the hub.
- **Broadcast stalls** (`stalls.py`): nobody is lost during a cut, and launches in a cut do not enter the counter's tables. The fuel had left them out before, too; only the export's list of launches held them.

## Known limits

- Robots near the near guardrail are often hidden behind people at the field edge; their positions are then
  coasted. Coasted positions are estimates across detection gaps, not observations; the review video and the site
  draw them hollow or dashed.
- When robots touch, the detector often draws one box around two robots, and launches there can be left ambiguous.
- Very low-confidence detections on people at the field edge can capture a coasting track (in `qm31` a robot's
  track was put on the red human player for about 2.5 s, and some of the human player's throws were credited to
  that robot).
- Identity is the main weakness: a robot that is never read is named by elimination or a vote, and two alliance
  partners can exchange tracks where their paths cross. See [identity.md](identity.md).
- Per-robot fuel is an estimate with a range; alliance totals come from the results screen or the score bar. When two partners shoot
  together the split follows their detected launch counts, so a robot whose stream is undercounted can lose balls to
  a partner. Per-robot fuel away from the development matches has no labelled shots to check it against. The range
  was set on one simulated match (6 robots); on real video, where fewer launches are seen, how often the true
  count is inside it has not been measured.
- The software does not see every launch or every pass. On ten truth-set matches labelled by a Claude agent
  (7 Dec 2026) it saw 31 of 49 labelled launches; `pass` rows in `launches.csv` are unreliable in existence, launcher and landing zone.
- Robots defending or pushing next to a hub get false launches (balls bouncing off or falling out of the hub).
- Human-player launches are inferred from where a flight starts; near the outpost some human-player balls may be
  robot fuel and the reverse.
- The score bar stops counting at the buzzer, so official totals are higher than the bar. Where the video shows the
  [results screen](#the-results-screen-frc_results_screen-on-by-default-since-dec-2026) that fuel is shared out too; without the screen it
  is not attributed to anyone.
- Score-bar points other than fuel are not split per robot.
- Frozen or repeated video (the broadcast clock stops) looks like stopped robots; dead time leaves those stretches
  out, other per-robot numbers do not.
- Tracks start at match start; the pre-roll of the video shows no robots.
