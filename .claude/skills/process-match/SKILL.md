---
name: process-match
description: Run the FRC tracking pipeline on one match video or a whole event (score bar, calibration, detection, bumper reading, tracking, shots, fuel, export) and check the results. Use when asked to "process a match", "run the pipeline", "run the batch", "re-run tracking", or "process an event".
---

# Process a match or an event

Reference: `docs/pipeline.md` (commands, inputs, outputs, switches) and `docs/architecture.md` (what each stage
does). Commands below were checked against `src/frc_vision_scout/cli.py` and `src/frc_vision_scout/batch.py`.

## Before you start

- An off-season event or match: read [`add-event/off-season.md`](../add-event/off-season.md) first. Six events are approved; they need code that is not in every version yet.
- Heavy work (detection, bumper reading, whole events) runs on the GPU PC, not on a 16 GB laptop. On the laptop do
  not decode whole videos or load models; use `--until calibration` or single stages that read existing outputs.
- The GPU PC is shared. Check the GPU is idle (no other job using it) and ask before long or heavy jobs.
- Never delete outputs to force a re-run: use `--force` or `--from STAGE`. If something must go, move it into a
  dated backup folder (for example `data/work/archive_<what>_<yyyymmdd>/`) and ask first.
- Official in-season events, and the off-season events named in `config.OFFSEASON_EVENTS`. All others are skipped automatically
  (`config.event_excluded`); do not set `FRC_INCLUDE_OFFSEASON=1` unless the owner asks.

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

Defaults checked against the code on 27 Dec 2026. "On" means on when nothing is set; `0` turns such a switch off unless the row says
otherwise. All switches are in `docs/pipeline.md`.

**Folders and the game**

| Switch | Effect |
|---|---|
| `FRC_NAS_DIR` | Read-only video archive (`<event_key> - <name>/<match_key>.<ext>`); nothing is written there |
| `FRC_SHARE_DIR` | The NAS share the batch searches for `FRC <year> Match Videos` when `FRC_NAS_DIR` is unset; default `~/nas/Backup` |
| `FRC_OUT_DIR`, `FRC_WORK_DIR`, `FRC_DASH_DIR` | Stage a trial without touching `data/out` or `data/dashboard` |
| `FRC_SEASON` | Unset: 2026. `2024` and `2025` follow and name robots without scoring (`docs/seasons.md`) |

**Names**

| Switch | Effect |
|---|---|
| `FRC_IDENTITY_AUTO=1` | Automatic team reads (same as `run --identity` / `--auto-identity`) |
| `FRC_IDENTITY_MODE` | Unset: `combined`, the reader and the matcher together. `reader` is the reader alone. A match the matcher cannot serve is named by the reader alone with the reason recorded (see below) |
| `FRC_IDENTITY_SMALL` | Unset: the small bumper reader when `data/work/models/small_bumper_reader.pt` is there, else the large text model. `off` = the large model; `<file>` = other weights, the file is the look-and-read network since 27 Dec 2026. The log of each match says which one read it |
| `FRC_IDENTITY_OTHER` | On, small reader only: a number that fits a robot of the other alliance better is no read |
| `FRC_IDENTITY_LONE` | On with the small reader: a team's only read on a piece does not count when the piece's other crops speak for another team |
| `FRC_IDENTITY_LONE_READ` | On; `0` = off. One contrary read no longer makes a whole stretch unknown |
| `FRC_IDENTITY_WEAK` | On: several weak reads that agree name a robot no crop reads clearly |
| `FRC_PHOTO_NUMBER_GUARD` | On: no photo from a crop on which another team's number was read |
| `FRC_IDENTITY_ENDVIEW=1` | Also read the two end-camera views (the site's setting; off when unset) |
| `FRC_IDENTITY_ADAPTER=<checkpoint>`, `FRC_IDENTITY_SHORT`, `FRC_IDENTITY_FAST`, `FRC_IDENTITY_SPLITS` | Large model only: its adapter (a file outside the repo), fewer slices of a crop (on), the fast scoring (on), two ways of scoring a number (`either`; `own` is the old one) |
| `FRC_IDENTITY_CERTAINTY`, `FRC_IDENTITY_CERTAINTY_RULES`, `FRC_IDENTITY_DOUBT` | Name grades (on), their rules (`3`) and doubted reads (on) |
| `FRC_MATCHER_MODEL`, `FRC_MATCHER_BASE_LIBRARY` | The matcher's files. Default places: `data/work/models/matcher/v2_a/` and `data/work/models/matcher/base_library/` |
| `FRC_MATCHER_MISSING` | Unset: `partners`, a team without a photo no longer stops the matcher for the others. `alliance`, or `0` = the old rule |
| `FRC_MATCHER_EARLIER_EVENTS` | Unset: `season`, photos of the season's other events count until a team has its own |
| `FRC_MATCHER_RISKY_CUT`, `FRC_IDENTITY_PICTURE_COST` | Fewer swapped names when partners cross: on with combined naming (`3` for the cost) |

**Video, detector, cameras, tracks**

| Switch | Effect |
|---|---|
| `FRC_ONE_PASS=1` | **Off** in a plain batch run, on in the season queue: views, colours, fuel search and headings from the detector's own reading of the video |
| `FRC_KEEP_SIGHTINGS=1` | Keep what the search for fuel saw, so that scoring can be counted again without the video |
| `FRC_KEEP_CROPS=1` | **Off**; needs `FRC_ONE_PASS=1`: the pass keeps the bumper crops for the reader |
| `FRC_DEINTERLACE` | On: pictures woven from two moments are taken apart |
| `FRC_DETECT_LAYOUT_WEIGHTS` | Unset: weights per broadcast layout; a missing file is an error. `off`: `robot_pose.pt` for every match, on purpose |
| `FRC_DETECT_TWICE` | Batches a match that go through the network twice, to catch a card that miscalculates: 10 on the fast path |
| `FRC_DETECT_COMPILED=<folder>` | Off unless a folder is named, as the season queue does: the detector as a compiled program (AMD cards) |
| `FRC_STALL_CUT` | On: broadcast freezes and replays are cut out of match time |
| `FRC_VIEWS_TRACKER` | On: robots are placed from the two alliance views as well. Without `FRC_ONE_PASS` the batch does not make the view pass itself; the tracker then says so and uses the field camera alone. Run `python -m frc_vision_scout.views` for the whole event first, with `FRC_DETECT_DEVICE` set, or it runs on the CPU (on a Mac: on its graphics) |
| `FRC_TRACK_RELAX`, `FRC_VIEWS_JOINT`, `FRC_VIEWS_HALF` | On: all cameras as equal witnesses; the last two act only with `FRC_VIEWS_TRACKER` on, in the Ontario layout |
| `FRC_VIEWS_TAGS` | Unset: `auto`, alliance cameras are placed from few readable tags too. `normal` is the old fit |
| `FRC_SIDE_VIEWS` | On: the side views of Houston's layout are read. Measure their centre row for the event first (`docs/pipeline.md`, "Side views elsewhere"); `off` when it cannot be measured |
| `FRC_HEADINGS` | On: robot headings (`docs/headings.md`); without the weights file a message and no angle |

**Score bar and fuel**

| Switch | Effect |
|---|---|
| `FRC_THROWS_BOTH` | Unset: people's throws of both counters on the one screen it was tested on (large bar at the top, field from row 256). `1` = wherever the field camera is counted, `0` = nowhere. In the season queue it must stand in the queue's `env` |
| `FRC_RESULTS_SCREEN` | On: the official fuel count from the results screen after the match |
| `FRC_BAR_STANDSTILL` | On: the fuel of a score bar that hung and then jumped goes to the attempts made meanwhile |
| `FRC_CLOCK_GAP` | On: fuel scored in seconds missing from the recording goes to no robot |
| `FRC_FUEL_FROM_VIEWS` | On: the fuel is split by the scoring counter's attempts, and the export has them per robot with a range (`tables.robot_launches`). `0` = the split from the field camera's flights. In Houston's layout it counts in the field camera; without a usable camera the old split stays |
| `FRC_VIEW_LAUNCHES=1` | Off: run the scoring counter alone (nothing reads its files then) |
| `FRC_SHOTS_AREA_MAX` | Largest blob for the flight finder. Unset / `auto`: from the camera fit, 360 to 900 px; `0` / `off`: 360 px everywhere; a number is used as given |
| `FRC_NATIVE` | Unset: the slowest loops run in Blood; `off` = Python |
| `FRC_SHOTS_FAST`, `FRC_OVERLAY_FAST` | On: the fast paths, same outputs; `0` runs the original code |

The older identity settings ("version C") are explained in `docs/pipeline.md#automatic-team-identification`.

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
   `setup` means the matcher's files are not in place. `no_reference` should be rare: since 24 Dec 2026 a team without a
   photo no longer stops the matcher for the others.
4. Name grades: the shares of confirmed, probable and unknown time (`meta.json` `identity_certainty`), beside other events
   (the table in `docs/status.md`).
5. `needs_identity_check`: read the reasons in `data/out/<match>/identity.json`; count them per event. A reason
   `possible_no_show` means a team may not have played: its numbers are withheld from the site until the alliance
   is checked on stills (`docs/pipeline.md`, "Checking a possible no-show on stills").
6. Fuel: `fuel_report.json` must show robots + human player + unattributed = counter; compare score-bar fuel
   with the official fuel in `match.json`.
7. Tracks: detected share per robot in `robot_summary.csv`. Implausible top speeds or positions off the field point
   at a bad camera fit (wrong fits at Waterloo gave false top speeds near 29 ft/s).

The skills for the looks that need judgement: `fit-camera` (2), `check-robot-names` (3 to 5), `check-event` (a whole event, 4 to 7), `partial-matches` (a hidden part of the field). All stages: `add-event`.

## Time budget

Target: about one match length (roughly 160 s) per match. A whole event in the season queue is well under it: 124 matches an hour
detected and named at an event with one camera (25 Dec 2026; score bars and camera fits come on top). One match alone takes longer.
Figures and their conditions: `docs/architecture.md`, "Processing time". Report stage timings from
`status.csv`, and say when a run is far off this budget.
