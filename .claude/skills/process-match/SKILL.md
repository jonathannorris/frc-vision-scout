---
name: process-match
description: Run the FRC tracking pipeline on one match video or a whole event (score bar, calibration, detection, bumper reading, tracking, shots, fuel, export) and check the results. Use when asked to "process a match", "run the pipeline", "run the batch", "re-run tracking", or "process an event".
---

# Process a match or an event

Reference: `docs/pipeline.md` (commands, inputs, outputs, switches) and `docs/architecture.md` (what each stage
does). Commands below were checked against `src/frc_vision_scout/cli.py` and `src/frc_vision_scout/batch.py`.

## Before you start

- Heavy work (detection, bumper reading, whole events) runs on the GPU PC, not on a 16 GB laptop. On the laptop do
  not decode whole videos or load models; use `--until calibration` or single stages that read existing outputs.
- The GPU PC is shared. Check the GPU is idle (no other job using it) and ask before long or heavy jobs.
- Never delete outputs to force a re-run: use `--force` or `--from STAGE`. If something must go, move it into a
  dated backup folder (for example `data/work/archive_<what>_<yyyymmdd>/`) and ask first.
- Official in-season events only. Offseason events are skipped automatically (`config.event_excluded`); do not set
  `FRC_INCLUDE_OFFSEASON=1` unless the owner asks.

## One match

Per-match inputs in `data/out/<match>/`:

- the video at `data/videos/<match>.webm|.mp4|.mkv|.mov`, or, for a full TBA key like `2026onwat_qm27`, in the
  archive named by `FRC_NAS_DIR`;
- `match.json`: `uv run python -m frc_vision_scout.tba match-input <event_key> <short key> [--match-id <folder>]`
  (needs the TBA key in `.tba_key`; never print or copy it), plus `calibration_from` by hand;
- `calibration.json`, or `calibration_from` naming a match with the same camera; a new camera needs
  `landmarks.json` and `uv run python -m frc_vision_scout.field --match <id>`;
- detector weights at `data/work/models/robot_pose.pt` (version 4 since 22 Dec 2026), and `robot_pose_cmp2026.pt` beside it
  for broadcasts with the Houston championship's layout.

```sh
uv run frc-vision-scout run <match>                       # overlay, detect, track, shots, fuel, render; skips done stages
FRC_IDENTITY_AUTO=1 uv run frc-vision-scout run <match>   # adds identify before track (needs `uv sync --extra identity`);
                                                          # names from the reader alone: the matcher runs only in the batch
uv run frc-vision-scout <stage> <match> --force           # one stage: overlay|detect|identify|track|shots|fuel|render
uv run frc-vision-scout run <match> --no-video            # figures but no review.mp4
```

Skipping looks only at whether outputs exist: after forcing one stage, force the later stages too.

## A whole event (on the GPU PC)

Whole events normally go through the **season queue** (`docs/season-queue.md`): it runs them in the background, waits for games
and other jobs, uses the alliance views and stages the results without installing them. Look at `ctl status` there before
starting any batch by hand. Use the commands below for a few matches, for the camera fits of a new venue, or for a trial.

```sh
uv run python -m frc_vision_scout.batch prepare <event> [--quals-only]       # match.json from data/tba cache + NAS list
uv run python -m frc_vision_scout.batch run <event> --until calibration      # CPU only: score bar and camera decisions
uv run python -m frc_vision_scout.batch status <event> --long                # verdicts, flags, timings
uv run python -m frc_vision_scout.timing <event>                             # where the time went, by stage and part (--compare another run)
uv run python -m frc_vision_scout.batch approve-calibration <match> --by "Claude agent (delegated)"   # after looking
uv run python -m frc_vision_scout.batch run <event> --identity               # the rest; re-run to resume (combined naming)
uv run python -m frc_vision_scout.batch run <event> --dry-run                # what would run
```

- Look at every new camera fit's `data/out/<match>/calibration_overlay.png` before approving it. Record who
  looked with `--by`; never record an agent's check as the owner's.
- Re-runs: `--from STAGE` or `--force`, `--matches a b c` for a list, `--redo-calibration` to re-decide fits.
- Workers: `--workers 3` (default) on the PC, `--workers 1` on a laptop.

## Environment switches that matter

| Switch | Effect |
|---|---|
| `FRC_NAS_DIR` | Read-only video archive (`<event_key> - <name>/<match_key>.<ext>`); nothing is written there |
| `FRC_IDENTITY_AUTO=1` | Automatic team reads (same as `run --identity` / `--auto-identity`) |
| `FRC_IDENTITY_MODE` | Unset: `combined`, the reader and the matcher together (default since 19 Dec 2026). `reader` is the reader alone, as before. A match the matcher cannot serve is named by the reader alone with the reason recorded (see below) |
| `FRC_IDENTITY_CERTAINTY` | Name certainty grades, on by default since 19 Dec 2026; `0` turns them off. The output from before that date is `FRC_IDENTITY_MODE=reader FRC_IDENTITY_CERTAINTY=0 FRC_IDENTITY_DOUBT=0 FRC_IDENTITY_SPLITS=own` |
| `FRC_MATCHER_MODEL`, `FRC_MATCHER_BASE_LIBRARY` | The matcher's files. Default places: `data/work/models/matcher/v2_a/` and `data/work/models/matcher/base_library/` |
| `FRC_IDENTITY_SPLITS` | Unset: `either`, a bumper number is scored two ways and a read counts when either is sure (default since 22 Dec 2026). `own` is the old scoring |
| `FRC_IDENTITY_CERTAINTY_RULES`, `FRC_IDENTITY_DOUBT` | Grading rules `3` (default since 22 Dec 2026; `2` and `1` are the earlier ones) and doubted reads (on by default since 21 Dec 2026, `0` = off) |
| `FRC_MATCHER_RISKY_CUT`, `FRC_IDENTITY_PICTURE_COST` | Fewer swapped names when partners cross: on by default with combined naming since 22 Dec 2026 (`3` for the cost); `0` turns each off |
| `FRC_TRACK_RELAX`, `FRC_VIEWS_JOINT`, `FRC_VIEWS_HALF` | All cameras as equal witnesses, on by default since 22 Dec 2026; the last two act only with `FRC_VIEWS_TRACKER` on, in the Ontario layout. `0` = the earlier tracker |
| `FRC_SIDE_VIEWS` | The side views of the Houston and California layout are read by default since 22 Dec 2026 (about 30 s a match); `off` = as before |
| `FRC_HEADINGS` | Robot headings, on by default since 22 Dec 2026 (`docs/headings.md`); without the weights file a message and no angle. `0` = off |
| `FRC_KEEP_SIGHTINGS=1` | Keep the ball sightings, so that scoring can be counted again without the video |
| `FRC_VIEWS_TRACKER` | Robots are placed from the two alliance views as well, on by default since 22 Dec 2026; `0` = off. The batch does not make the view pass itself (the season queue does), and without it the tracker says so and uses the field camera alone. Run `python -m frc_vision_scout.views` for the whole event first, with `FRC_DETECT_DEVICE` set, or it runs on the CPU |
| `FRC_VIEWS_TAGS` | Unset: `auto`, alliance cameras are placed from few readable tags too (22 Dec 2026). `normal` is the old fit |
| `FRC_VIEW_LAUNCHES=1` | Count launches per robot in the alliance views (off by default; with this switch alone nothing reads its files) |
| `FRC_FUEL_FROM_VIEWS` | That counter runs before the fuel stage, the fuel is split by its counts, and the export has the scoring attempts per robot with a range (`tables.robot_launches`). On by default since 22 Dec 2026; `0` = the split from the field camera's launches. In Houston and California it counts in the field camera; without a usable camera the old split stays |
| `FRC_STALL_CUT` | Broadcast freezes and replays are cut out of match time, on by default since 21 Dec 2026; `0` turns it off |
| `FRC_DETECT_LAYOUT_WEIGHTS` | Unset: weights per broadcast layout, with a printed note if the file is missing. `require` makes that an error |
| `FRC_IDENTITY_ADAPTER=<checkpoint>` | Fine-tuned reader adapter (the site's reader; a model file outside the repo) |
| `FRC_IDENTITY_ENDVIEW=1` | Also read the two end-camera views (the site's setting) |
| `FRC_IDENTITY_SHORT` | Batch default 1 since 24 Dec 2026: the bumper reader looks at about 60 % of the slices. `0` reads all of them, as before |
| `FRC_IDENTITY_WEAK` | Batch default 1 since 24 Dec 2026: many weak bumper crops that agree name a robot no crop reads clearly. `0` = without it |
| `FRC_IDENTITY_FAST` | Batch default 1; the site rerun used 0 |
| `FRC_SHOTS_FAST` | Fast shots paths, on by default since 13 Dec 2026 (byte-identical outputs); `0` runs the original code |
| `FRC_SHOTS_AREA_MAX` | Largest blob area for the launch finder: unset / `auto` (default since 19 Dec 2026) lets the camera fit pick (900 px on Houston's low camera, else 360 px); `0` / `off` is 360 px everywhere (before); a number is used as given. See `docs/pipeline.md#largest-blob-area-frc_shots_area_max` |
| `FRC_NATIVE` | unset = the hot spots of tracker, shots and scoring counter run in Blood (byte-identical outputs so far; docs/pipeline.md, "Hot spots in Blood"); `off` = Python |
| `FRC_OVERLAY_FAST` | Fast score-bar reading, on by default since 13 Dec 2026 (identical outputs); `0` runs the original code |
| `FRC_OUT_DIR`, `FRC_WORK_DIR`, `FRC_DASH_DIR` | Stage a trial without touching `data/out` or `data/dashboard` |

The site's identity settings ("version C") are listed in `docs/pipeline.md#automatic-team-identification`.

## Where outputs land

- Per match: `data/out/<match>/` (stage files, `status.json`), scratch in `data/work/<match>/`.
- Per event: `data/work/batch/events/<event>/` (`status.csv`, `status.jsonl`, `cameras.json`, `batch.log`).
- Site data: `data/dashboard/<match>/meta.json` and `frames.json` on the machine that ran the batch.

## Checks afterwards

1. `batch status <event> --long`: count verdicts. Anything `failed:<stage>` or `interrupted:<stage>`: read
   `data/work/<match>/batch/log.txt`, then re-run (GPU errors after the PC slept mid-run clear in a fresh process).
2. `needs_calibration_review`: look at the overlay before approving; `needs_calibration`: needs landmarks.
3. Combined naming: at the start the batch prints whether the matcher can run. Count the matches that fell back to
   the reader alone, and why: `status.json` `stages.track.result.identity_fallback` (codes `setup`, `no_gpu`,
   `step_failed`, `not_run`, `stale`, `no_reference`; `docs/pipeline.md`, "Combined naming"). A whole event on
   `setup` means the matcher's files are not in place. Many `no_reference` matches at the start of a new event are
   expected: those teams have no photos yet.
4. Name grades: the shares of confirmed, probable and unknown time (`meta.json` `identity_certainty`), beside other events
   (the table in `README.md`, "Status and limits").
5. `needs_identity_check`: read the reasons in `data/out/<match>/identity.json`; count them per event. A reason
   `possible_no_show` means a team may not have played: its numbers are withheld from the site until the alliance
   is checked on stills (`docs/pipeline.md`, "Checking a possible no-show on stills").
6. Fuel: `fuel_report.json` must show robots + human player + unattributed = counter; compare score-bar fuel
   with the official fuel in `match.json`.
7. Tracks: detected share per robot in `robot_summary.csv`. Implausible top speeds or positions off the field point
   at a bad camera fit (wrong fits at Waterloo gave false top speeds near 29 ft/s).

## Time budget

Target: about one match length (roughly 160 s) per match. Measured on the PC: about 2.5 minutes per match for Niagara in
the background queue, with alliance views and combined naming (22 Dec 2026); one match alone 152 to 162 s with combined
naming (19 Dec, before two rounds of speed work). The two-way bumper scoring adds 4 to 9 s. Report stage timings from
`status.csv`, and say when a run is far off this budget.
