---
name: overlay-video
description: Draw the pipeline's recorded data for a match (robot boxes, team numbers, speeds in ft/s, trails, and shooting or passing marks) on top of that match's own broadcast video, for one match or a list, then store, check and publish the videos. Use when asked for "an overlay video", "the data drawn on the match video", "show the tracking on the video", "overlays for every match of team X", "compare the bumper and visual names on the video", or to redraw overlays after the data changed. Also draws two namings of the same match against each other (comparison mode).
---

# Overlay video: the recorded data on a match's own video

One script, `experiments/synthetic/data_overlay.py`. It measures nothing: every mark is a number the dashboard's
export of the match already holds (`data/dashboard/<match>/frames.json` and `meta.json`), drawn where the export says
it is. It needs numpy, Pillow and ffmpeg only. Background and results are in `experiments/synthetic/README.md`
("The recorded data drawn on a real match video").

## Rules

- **The Mac does not decode whole match videos** (16 GB of memory). Single frames (`--stills`) are fine on the Mac;
  whole videos are drawn on the home PC's processor, about 40 s a match.
- **The home PC is shared.** Before starting anything there, check that no game is running and read the result before
  starting. The main session's agents take turns through the lock folder `/home/deck/frc-cmp-lock`: wait while it is
  held, never remove someone else's lock. `pc/overlay_lock_batch.sh` does the waiting, taking and releasing.
- **Videos go to the NAS, never into the repo.** Never overwrite a file already on the NAS: a redraw gets a new folder
  or tag.
- **1080p only.** The owner's choice (15 December 2026): one video a match at the broadcast's own size, no smaller
  copy. `data_overlay.py --small` still exists; do not use it unless asked.
- **Draw from the current export.** If the data was changed after the videos were made (a rule fix, a rerun), the
  videos are stale: redraw, and say which export each video used.
- The marks repeat the pipeline's labels, right or wrong. A wrong label seen in the video is a pipeline finding to
  report, not something to correct in the drawing.

## Encoder and speed (from 20 December 2026, experiment 77)

- **HEVC by default** (`--encoder auto`, the owner's choice): `libx265` superfast CRF 26 on the PC, Apple's hardware
  `hevc_videotoolbox` `-q:v 46` on a Mac; tagged `hvc1` (Safari plays HEVC in mp4 only with that tag) and
  `+faststart`. Aimed at about the broadcast's own bit rate (owner, 20 December: "mimic closer to the quality we get
  from YouTube"): qualification 96 is 75 MB from the PC (2.8 Mbit/s; the source is 2.66 Mbit/s), 94 MB from the Mac,
  where the H.264 files of before were 123-125 MB. Labels checked readable on the worst frames by a Claude agent.
  Played in Safari 27.2 and Chrome 156 on the Mac; phones, Firefox and Windows not checked.
- `--encoder libx264` writes the H.264 file of before, byte for byte. `--quality` (CRF, or `-q:v` on the Mac),
  `--preset` and `--threads` override the defaults. `h264_vaapi` uses the PC's GPU: only while holding the GPU lock.
  `hevc_vaapi` is not offered: on the PC's GPU its files decode to broken pictures.
- Painting, decoding and encoding run at the same time; every painted frame is the same as before. About 38 s a
  match on the PC (was about 70 s).
- Batch scripts: `ENCODER=`, `QUALITY=`, `PRESET=`, `JOBS=` (matches at once, default 1) and `THREADS=` in the
  environment pass through to `data_overlay.py`.
- `render.py`'s review video: `FRC_RENDER_ENCODER` (default auto: `libx265` superfast CRF 24 with 4 threads, or
  `hevc_videotoolbox`), `FRC_RENDER_QUALITY`; `libx264` gives the old file.

## What is drawn

| Option | Adds |
|---|---|
| (none) | Each robot's box in its alliance colour (solid where the detector saw it in that frame, dashed where the position was carried over a gap of a second or less; longer gaps: "not seen" below), a dot at the tracked point, team number, speed in ft/s, the last 1.5 s of its track. Box sizes are averaged over 7 frames each side |
| `--launches` | A second frame round a robot and a word while it launches: SHOOTING (yellow, at its own hub), PASSING (green), LAUNCHING (grey, no target in the export). Each detected launch as a line: solid with the team number when the export gave it to a robot, dashed when not |
| `--table` | Under the field view: fuel estimate with its range, hub launches so far and the confidence grade per robot |
| `--raw-boxes` | Boxes exactly as exported, no smoothing |
| `--corrected <folder>` | Take each launch's target and the shooting marks from a corrected `launches.csv` / `shooting.csv` of the same run; stops if a launch is not in the table |
| `--frame-step <k>` | Every k-th video frame is an export frame. Default: as the pipeline decides (1 up to 45 fps, else round(fps / 30), so 2 for the Championship's 60 fps videos). Videos up to 45 fps are drawn exactly as before |
| `--compare <folder>` | Comparison mode, below. `--data` is then the first export (the bumper reader's), this the second (the visual matcher's) |
| `--differences <csv>`, `--match <id>` | With `--compare`: the stretches table of the comparison (experiment 56's `tables/differences.csv`), its rows for this match listed while active |
| `--side-a "<letter>,<phrase>"`, `--side-b "<letter>,<phrase>"` | With `--compare`: name the two sides (`--data` first) instead of bumper (B) and visual (V): letters in the labels, phrases in the strip's first line, and extra counters (below) |
| `--legend` | With `--compare`: the old full panel under the field view (key with sample labels from this match's own teams, counts, stretches) in place of the default two-line strip |
| (name certainty, automatic) | Where the export grades each robot's name per frame (`frames.json` `tracks[slot].id_state`, all six slots: C confirmed, P probable, U unknown, - none; the Ontario championship's exports from 19 December on), every team number drawn for a robot follows it, as the main renderer does. Runs shorter than 0.5 s take a neighbour's state first (`smooth_states`, copied from `render.py`). Confirmed: filled label, as before. Probable: dark label with an alliance-colour border. Unknown: the slot (R1 ... B3) in grey, never a number. "-" or no field: as before. Applies to the box label, the launch line's number, the "no position" list and the `--table` cell ("name probable" / "name unknown" there). A key ("name: 123 confirmed, 123 probable, R1 unknown") is added top left, and labels are drawn after all boxes so no frame covers one. Exports without the field draw byte for byte as before |
| `--no-certainty` | Ignore `id_state`: every name drawn as before (checked on 19 December: same md5 as the old script on an Ontario export) |
| (not seen, automatic) | The whole-gap rule of 19 December. A gap is an unbroken run of `status` "c" (position estimated, no detection). A gap longer than round(1.0 s x fps) frames (31 or more at 30 fps) makes the robot "not seen" for the whole gap, from its first frame: no box, label, speed, SHOOTING/PASSING frame or trail (the trail starts afresh when it is seen again). A gap of 30 frames or fewer is drawn dashed as before. The top-left box gets a key line and lists "not seen: 610 4 s"; the `--table` cell says "not seen 4 s" in place of the launches line; the time counts from the last detected frame. A launch whose robot is not seen at its launch frame is drawn as given to no robot (dashed, no number). Needs only `status`, so it applies to every export |
| `--draw-unseen` | Draw every robot at its estimated spot however long the gap, as before 19 December (checked: same md5 as commit 9f7d25d on 6 stills: graded and ungraded match, with and without `--table`, both `--compare` directions) |
| (alliance cameras, automatic) | From 20 December, for exports whose tracker also used the two alliance camera pictures under the field (`frames.json` `tracks[slot].pos_state`: `d` field detection, `v` seen only in an alliance camera, `c` estimated, `-` none; `pos_view` r/b and `pos_vbox` one each per `v`; 218 Ontario championship matches; `docs/pipeline.md`, "Alliance views in the site data"). Where a slot's `pos_state` is as long as `status`, the not-seen rule runs over it: only `c` is estimated, a `v` frame ends a gap, "not seen N s" counts from the last `d` or `v` frame (same counts as `render.not_seen_mask(pos_coasted(...))`, checked on all 84 slots of 610's 14 matches). A `v` robot is drawn as seen: a solid box round `pos_vbox` in the camera picture, its usual label and speed above it, a violet "alliance cam" chip, no dot, no trail through `v` frames; a SHOOTING/PASSING frame goes round that box and its launches keep their shooter. `--table`: "N hub launches" with "alliance cam" on the right. A key line is added top left, and labels keep off the (taller) key box. Short estimated gaps next to `v` frames stay dashed on the field picture. A camera box can be on the wrong robot (qualification 96, frames 2670 to 2697: the box labelled 610 is on 854) |
| `--no-views` | Ignore `pos_state`, `pos_view` and `pos_vbox`: drawn as before 20 December (checked: same md5 as commit ee7e4cb on 7 stills of exports with the fields; exports without them draw the same as ee7e4cb without the flag, 6 stills) |

## Comparison mode: two namings of one match (`--compare`)

For two exports of the same match made from the same detections, camera fit and video but with the robots named
two ways (experiment 56: bumper reader in `out_bumper/dashboard/<match>/`, visual matcher in
`out_visual/dashboard/<match>/`). One video a match:

- Robots are paired per frame and alliance on field position (least total distance, pairs over 0.75 m dropped),
  exactly as the experiment's `score56.py`. Slots do not carry over between the exports: each side's tracker builds
  its tracks round its own names.
- Same team on both sides: the normal label. Different (or no team on one side): a magenta ring and a magenta label
  `B 4414 | V 8393  #3`, `#3` being the listed stretch. No partner within 0.75 m: a grey "B only" tag on the bumper
  side's robot, and the visual side's robot drawn light (thin dashed box, small grey "V 8789"); not counted.
- Exports that grade their names (`id_state`): a pair whose name is unknown on either side is the kind "unknown": a
  grey label `B unknown | V 8393` (or `unknown`), not counted in the robot-seconds named differently. A "same" or
  "B only" label is outlined while either side's name is only probable; a light visual-only robot reads `V unknown`.
  The panel gets a line with the name key and says which side is graded. Without the field, nothing changes.
- A robot not seen on a side (the whole-gap rule above) has no position on that side, so it is never paired: it is
  not drawn for that side, and that moment is not counted as named differently. The panel lists it as
  "610 (not seen 2 s)" with the robots that have no position.
- A panel under the field view (`meta.field_view`): legend, robot-seconds named differently so far, and each active
  stretch with "Claude check: …" (the Claude agent's judgement in `differences.csv`) and its note. Judgements are
  Claude's, never the owner's: keep that wording.
- Geometry, speeds, shot and pass marks and launch lines are the first export's (bumper side).
- Stills are JPEG `compare_<match>_<frame>.jpg`.

On the home PC the scripts take everything from the experiment's NAS folder and `tables/manifest.csv`
(`~/frc-synth/overlay_compare/`, copied from `pc/`):

```bash
# on the PC, in ~/frc-synth/overlay_compare: stills, a few seeks each
./overlay_compare_stills.sh stills 2026oncmp2_qm53:2600 2026dal_qm81:2603,5040
# from the Mac: the whole batch, after checking no game is running
ssh steammachine 'systemd-run --user --collect --unit=overlay-compare \
    ~/frc-synth/overlay_compare/overlay_compare_lock_batch.sh ./overlay_compare_batch.sh overlay_compare_20261218 compare [match ...]'
```

No match given: every match in the manifest. It waits for the lock folder, skips a video already on the NAS, stops
under about 4.3 GB free, writes `compare_<match>_1080p.mp4` to `FRC Match Tracker Data/<folder>/` with an md5 check,
and logs to `batch.log`. About a minute a match. On the bucket the name is `overlay_<match>_compare_1080p.mp4`, listed
in its own section of `VIDEOS.md`, which `videos_html.py` turns into the comparison tables of the overlay page.

## Field view only against alliance cameras (`--side-a`, `--side-b`, 20 December)

Any two exports of one match can be compared with named sides. For experiment 81: `--data` is the trial tracker that
also uses the two alliance camera pictures (`staged_looks/<match>/`, side A), `--compare` the field-view-only tracker
(`staged_field_only/<match>/`, side F):

- Labels read `A 610 | F 854`, `A only`, a light `F 854`, `A unknown | F 854`. The pairing is unchanged (per frame
  and alliance on field position, 0.75 m), so "A only" also covers one robot that the two trackers put more than
  0.75 m apart.
- Panel (every comparison mode, since the evening of 20 December, after the owner asked for "just one or two
  lines"): a slim dark strip of two lines in the lowest 62 rows of the field picture (rows 478 to 540 on the
  provincials layout: near barrier and audience, never over the alliance camera pictures; on the Championship
  layout, score bar on top, just under the field picture instead). Line 1: match, "A = with alliance cameras · F =
  field view only" (or B / V), frame, period, time. Line 2: robot-seconds so far and, in brackets, of the whole
  match: named differently, A only, F only, A named F unknown, F named A unknown (a pair unknown on both sides is
  not counted); on its right, if room is left, the active `--differences` stretch in short form, else the robots
  with no position. No key and no sample labels on the picture: the overlay page's list is the key. No label is
  put on the strip (none reached it in any frame of the 14 provincials matches).
- `--legend` brings back the old full panel and its key (sample labels from this match's teams; never a team
  that is not playing). The simulated caption (`--simulated`) is drawn either way.
- Plain overlays (no `--compare`) are unchanged (checked: same md5 on two plain stills before and after,
  `pc/overlay_plain_md5.sh` on the PC with `code_before/` and `code/`).

On the home PC, in `~/frc-synth/overlay_views/` (`code/data_overlay.py`, `exports/looks/<match>/`,
`exports/field_only/<match>/`, scripts copied from `pc/`), processor only, no lock folder:

```bash
./overlay_views_stills.sh stills 2026oncmp2_qm96:5178,3900           # a few seeks each
systemd-run --user --collect --unit=overlay-views-v2 nice -n 19 taskset -c 12-15 \
    ~/frc-synth/overlay_views/overlay_views_batch.sh overlay_views_compare_20261220 viewscompare_v2 [match ...]
```

For another event or another pair of exports (21 December, team 610's 35 district matches from experiment 80's
`staged/` and `staged_field_only/`), copy them to `<folder>/looks/<match>/` and `<folder>/field_only/<match>/` on the
PC and set `EXPORTS=<folder>`; `MODE=plain` draws the plain overlay of `looks/` with the same script. The video is
looked up in the match's own event folder on the NAS. Set `THREADS=4` with four cores, or the PC's load average
climbs past 10:

```bash
systemd-run --user --collect --unit=overlay-district --setenv=EXPORTS=exports_district --setenv=THREADS=4 \
    nice -n 19 taskset -c 12-15 bash -c "MODE=plain ~/frc-synth/overlay_views/overlay_views_batch.sh overlay_610_district_20261221 overlay; \
    MODE=compare ~/frc-synth/overlay_views/overlay_views_batch.sh overlay_views_compare_district_20261221 viewscompare_v2"
```

The batch skips a video already on the NAS, stops under about 4.3 GB free, writes `<tag>_<match>_1080p.mp4`
to `FRC Match Tracker Data/overlay_views_compare_20261220/` with an md5 check and logs to `batch.log`. The current
set is the two-line-strip redraw, tag `viewscompare_v2` (bucket: `overlay_<match>_viewscompare_v2_1080p.mp4`); the
first set (`viewscompare`, full legend) stays on the NAS and the bucket, listed in `VIDEOS.md`'s last section. The
current set is listed in `VIDEOS.md`'s section "Field view only against the
alliance-camera tracker"; `videos_html.py` writes one table an event between `viewscompare:start` /
`viewscompare:end` on the overlay page (not on the explainer page), and one table an event of the plain overlays
between `overlays:start` / `overlays:end` (tables in `VIDEOS.md` with a Match and an Event column).

## Simulated matches with truth known (`--truth-a`, `--truth-b`, `--simulated`)

For experiment 64's simulated matches (18 December), where who each robot is is known. With `--compare`:

- `--truth-a <job>__A.csv.gz` (the `--data` side, bumper reader) and `--truth-b <truth.csv.gz>` (the `--compare`
  side): per-frame tables keyed by each export's slots, checked against the export (slot team, position to 0.005 m);
  the run stops if they disagree. Each label gets green ✓ (right), red ✗ (wrong; "truth N" added when neither side
  is right) or grey ? (track on no truth robot); the panel adds each side's robot-seconds wrong so far.
- `--simulated <job>`: fixed caption "SIMULATED MATCH · <job>, a robot wearing number N is not the real team N",
  neutral legend numbers, no label below the panel's top edge, stills named `sim_compare_<job>_<frame>.jpg`.
- `--differences` takes the stretches from `sim_differences.py` (exp64's `tables/disagreements_B_reads.csv`
  converted; "by truth: B right, V wrong" instead of a Claude check; the look20 notes with A/B rewritten as
  reader/matcher, since in the video B is the reader).
- Side B_reads is two fold runs: `splice_folds.py --job-dir <hand-over>/<job> --out <work>/<job>` writes one spliced
  export plus `truth.csv.gz` and checks every table row against it (mismatches must be 0; it renames slots by team if
  the folds name them differently, as in nob_qm2).
- On the PC: `pc/overlay_sim_batch.sh` and `pc/overlay_sim_lock.sh` in `~/frc-synth/overlay_sim/` (data per job in
  `data/<job>/`: `A/<match>/`, `B_reads/<match>/`, `A.csv.gz`, `B_reads_truth.csv.gz`, `differences.csv`); `--trial
  <frames>` times a short run. About 55 s a match on 4 cores (`taskset -c 0-3`). Videos go to
  `FRC Match Tracker Data/synthetic_20261212/sim_compare_20261218/`, on the bucket as
  `sim_<match>_<render tag>_compare_1080p.mp4`, listed in VIDEOS.md's section "Simulated matches: bumper reader
  against visual matcher (truth known)", which `videos_html.py` puts between `simcompare:start` / `simcompare:end`
  on the overlay page. Notes and totals: `data/work/synth_20261212/sim_compare_20261218/NOTES.md`.
- Championship-layout simulated matches (taller field picture, bar at the top): the dashboard exports are already in
  full-video rows, so boxes are not shifted; the per-frame CSVs are in the pipeline's 540-row window (rows 160-699 of
  the frame). The panel is placed from the export's `field_view` (under the field picture) and labels stay below the
  top bar. `pc/overlay_sim_batch.sh` looks in `batch24b_renders` when a job is not in `batch24_renders`.

## 1. Stills first (Mac)

```bash
uv run python experiments/synthetic/data_overlay.py --data data/dashboard/<match> \
    --video "/Volumes/Backup/FRC 2026 Match Videos/<event folder>/<match>.mp4" \
    --launches --stills 620,2100,3560 --out data/work/synth_20261212/<folder>/stills
```

Look at them: boxes on robots, team numbers agreeing with the broadcast bar. Frame numbers are the export's.

## 2. Whole videos (home PC)

Copy to the PC, into `~/frc-synth/overlay/`: `data_overlay.py`, `pc/overlay_batch.sh`, `pc/overlay_lock_batch.sh`,
and for each match a folder `data_<match>` holding its `frames.json` and `meta.json`. Then start it as a background
unit that waits for the lock:

```bash
ssh steammachine 'systemd-run --user --collect --unit=synth-overlay ~/frc-synth/overlay/overlay_lock_batch.sh \
    "<event video folder on the NAS>" <output folder under synthetic_20261212> <file tag> <match> <match> ...'
```

For each match it writes `<tag>_<match>_1080p.mp4` (HEVC, about 75 MB; H.264 105 to 132 MB with `ENCODER=libx264`), copies it to
`FRC Match Tracker Data/synthetic_20261212/<output folder>/` on the NAS, compares md5 and removes the PC's copy. Progress is in `~/frc-synth/overlay/batch.log` and `lock.log`. One match by
hand:

```bash
nice -n 19 ~/frc-train/venv/bin/python data_overlay.py --data data_<match> --video <match video> --launches \
    --out-video out/<tag>_<match>_1080p.mp4
```

A `.webm` match video works the same way (the batch script falls back to it).

## 3. Check

- `batch.log`: every match `exit 0`, and the frame count printed for each video equals `frames` in its export.
- Every file `copied` with an md5, none `MD5 MISMATCH`.
- Pull one frame from several videos and look. Say how many were looked at and how many were not.
- When checking that a label change reached the videos, pick frames at launches whose label changed and compare old
  and new stills.

## 4. Publish and write up

1. Upload each video to the public share bucket as `overlay_<match>_<what>_1080p.mp4` and check each link answers
   with the file's size (the owner asked for overlay videos to be uploaded on 15 December 2026; the bucket is public
   and these show the real broadcast picture):
   `wrangler r2 object put frc-share-clips/<name>.mp4 --file <path> --content-type video/mp4 --remote`
   Team 610's 14 championship overlays are numbered by redraw: `overlay_2026oncmp2_<match>_v6_1080p.mp4` (20 December,
   HEVC, same pictures as `_v5`; on the NAS as `overlay_610_hevc_20261220/hevc_<match>_1080p.mp4`), `_v5` (20 December,
   alliance cameras, H.264, off the pages; on the NAS as
   `overlay_610_views_20261220/views_<match>_1080p.mp4`), earlier `_v4` (19 December,
   not-seen rule), `_v3` (name certainty), `_v2` (15 December). A redraw takes the next number; the old ones stay on
   the bucket and move to VIDEOS.md's last section. Check each new name answers 404 before uploading.
2. Add the rows to `experiments/synthetic/VIDEOS.md`, then run `uv run python experiments/synthetic/videos_html.py`.
   The overlay page shows only the latest set, with the list first on the page (the owner, 20 December: "just
   include the latest overlays and hide the rest, put the list of them at the top"). The two comparison sections stay
   in `overlay_page.html` as `<section hidden>` so their tables keep regenerating; remove `hidden` to show them again.
   It rewrites the table on the overlay page (`experiments/synthetic/overlay_page.html`, the artifact "Tracker
   overlay videos") and the list on the explainer page (`explainer.html`). Republish both artifacts, each from its
   own file as `index.html`.
3. Give the owner the links (the files are too large to send to a phone).
4. Record what was drawn, from which export, and what was not checked in `experiments/synthetic/README.md`. Commit
   the files under `experiments/synthetic/` that changed and push.
