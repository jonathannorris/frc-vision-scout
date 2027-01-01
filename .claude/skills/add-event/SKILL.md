---
name: add-event
description: Bring a new official FRC event into the project end to end, from Blue Alliance schedule and results through the batch run on the GPU PC to the site's event files. Use when asked to "add an event", "process a new event", "bring in <event key>", or "put an event on the site".
---

# Add an event

References: `docs/pipeline.md` ("Running a whole event", "Running a match or event at a new venue"),
`docs/season-queue.md`, `hosting/README.md` ("Add a finished event from the batch PC"), and the `process-match` and `publish-site` skills.
Commands were checked against `src/frc_vision_scout/tba.py`, `src/frc_vision_scout/batch.py` and `hosting/add_event.py`.

**Which way.** A whole event goes through the season queue: do steps 1 to 4 here, then add it to the queue
(`docs/season-queue.md`, "A new venue") in place of step 5. The plain batch in step 5 is for a small event or a trial.

## Rules

- Official in-season events, and the off-season events the owner has named (`config.OFFSEASON_EVENTS`). Check the event type in
  The Blue Alliance before starting; every other off-season event is skipped by the batch, the export and the season totals. Do not
  override that with `FRC_INCLUDE_OFFSEASON`; a further event goes into the list, on the owner's word. What is different at such an
  event: `docs/pipeline.md`, "Off-season events". It needs the small bumper reader.
- The TBA key lives only in the git-ignored `.tba_key` on the Mac and is read by `frc_vision_scout.tba.Client`. Never
  print it, copy it to the PC, or put it in a file, message or command line.
- The GPU PC is shared: check its GPU is idle and ask before starting the batch (an event of 60 to 110 matches
  runs for hours).
- Ask before deleting anything; move superseded files into a dated backup folder instead.

## Steps

1. **Schedule and results (Mac).**

   ```sh
   uv run python -m frc_vision_scout.tba fetch <event>     # fills data/tba/ (5 requests per event)
   ```

   Confirm the event key, that it is an official in-season event or a named off-season one, and how many matches TBA lists.

2. **Videos.** The repository has no downloader. The batch expects each match's "Full Field" video in the NAS
   archive as `<event_key> - <name>/<tba_match_key>.<ext>`, read through `FRC_NAS_DIR`. Check the files are there
   and the count matches TBA; report missing or short videos instead of guessing.

3. **Give the PC the TBA cache.** The PC has no TBA key and works from a copy of `data/tba/`: the event's
   `event__<event>.json` (its event type, used by the offseason filter) and `event__<event>__*.json` files. There
   is no script for this step; copy those files to the PC's checkout over ssh, and never the key.

4. **Camera decisions (PC, CPU only).**

   ```sh
   uv run python -m frc_vision_scout.batch prepare <event>
   uv run python -m frc_vision_scout.batch run <event> --until calibration
   uv run python -m frc_vision_scout.batch status <event> --long
   ```

   For each `needs_calibration_review`, look at `data/out/<match>/calibration_overlay.png` and approve with
   `approve-calibration <match> --by "<who looked>"`. A first fit at a venue with no trusted fit can look right and
   be wrong: compare it with other fits of the same event. `needs_calibration` means hand-picked landmarks
   (`landmarks.json`, then `uv run python -m frc_vision_scout.field --match <id>`). `layout_unsupported` and `no_bar`
   videos are set aside; count and report them.

   An event outside Ontario may use another screen layout: Houston's (Half Moon Bay, Pinnacles) and a one-camera layout with a tall
   score bar (Cabarrus) are known (`docs/pipeline.md`, "The broadcast frame"). A new layout needs work in `layout.py` first.
   Houston's layout needs its own detector weights file.

5. **Full run (PC, GPU).** With the site's identity settings (see the `process-match` skill):

   ```sh
   uv run python -m frc_vision_scout.batch run <event> --identity
   uv run python -m frc_vision_scout.batch status <event> --long
   ```

   `--identity` names robots with the reader and the matcher together (combined, the default since 19 Dec 2026).
   It needs the matcher's files in their default places (`docs/pipeline.md`, "Combined naming"). If the batch prints
   that the matcher cannot run, every match is named by the reader alone; say so in the report.
   Re-run once to clear `failed:` or `interrupted:` matches. Count verdicts, identity flags and timings, and the
   matches that fell back to the reader with their reasons (`status.json` `stages.track.result.identity_fallback`).
   Early qualifiers of a new event often fall back with `no_reference`: some teams have no photos yet, and their names
   are the weakest of the event (Cabarrus: 43% of named time unknown in the first ten matches, 15% after qualification 30).

   **Absent robots.** The no-show rule does not find them all (6 of 14 at Half Moon Bay, 13 of 22 at Cabarrus). Count how
   often three robots of a colour are seen apart, look at the doubtful alliances on stills, and record the absent teams
   (`docs/pipeline.md`, "Checking a possible no-show on stills"). Up to two of one alliance can be recorded.

6. **Bring it to the Mac.**

   ```sh
   .venv/bin/python hosting/add_event.py <event>                   # copies meta.json and frames.json, writes
                                                                   # data/dashboard/tba/<event>.json, fetches
                                                                   # Statbotics, rebuilds the index
   .venv/bin/python hosting/add_event.py <event> --skip <match_id> # leave a match held for review uncopied
   ```

   For an event from the queue, take the staged folders: `--from-dir <folder>`, with `--only <match_id>...` for part of them
   and `--replace` when the event is already on the Mac. Back up the folders it replaces first.
   Without `--from-dir` it copies only from the ssh host named by `FVS_PC`, read-only, and wakes the PC with the script `FVS_PC_WAKE` if needed.
   `--no-copy` rebuilds event files and index from folders already on the Mac; `--no-statbotics` skips ratings.

   **Before the release, see how well the fuel is split between the robots.** The totals can be right while the split is not. Take two numbers over the
   whole event: the scoring attempts found and given to a robot for each fuel scored, and the share of the robots' fuel with grade C or D. Below 0.6
   attempts, or above 50%, look at pictures of two matches before the event goes on the site (29 Dec 2026; it held back an event whose totals were all right).

7. **Robot sizes for the 3D replay.** A team without an entry is drawn tall, so work the sizes out again after every added
   event, once its folders are in `data/dashboard`:

   ```sh
   python3 src/frc_vision_scout/robot_sizes.py                    # all matches, 2 minutes for 4,375
   .venv/bin/python -m frc_vision_scout.dashboard_replay3d         # writes replay3d/team_types.json, rebuilds the index
   ```

   The number of teams it prints must be the number on the site (`python3 hosting/site_counts.py`).

   **Until the main session says otherwise (28 Dec 2026), take only `replay3d/team_types.json` and its version in `index.json`
   from that run.** Run from `main`, the second command also rebuilds `season.json` and `season_matches.json`, with dead-time and
   defence rules that are not live yet; `add_event.py` rebuilds them the same way. The season index is built with the code of `14131d0`
   until those rules go live together. So add `--no-index` here, then build the index with that code: it picks up the new
   sizes. Before publishing, the season files must hold no change you did not expect.

8. **Passes and dead time.** The site's pass and dead-time columns come from analyses kept outside the repository
   (`dashboard_extras.py` reads their outputs from `data/work/`). Until they are re-run for the new event and
   `uv run python -m frc_vision_scout.dashboard_extras build --force` is run, the event's teams show a dash there. Say
   so in the report rather than filling the gap.

9. **Publish** with the `publish-site` skill (dry run first).

10. **Docs.** Change or add the event's row in `docs/site_versions.json`, run `python3 hosting/site_counts.py --write`, add a run
   entry (the `report-results` skill), and refresh the homepage (`docs/keeping-docs-current.md`, "An event"). In the queue, set the event to `"new"` under `site` in
   `queue_page.json`.

## Report

Matches on TBA, videos found, verdict counts, matches set aside and why, how many camera fits were approved and by
whom (an agent's approval is recorded as an agent's), identity flags, per-match timings against the budget of about
one match length per match, and anything not yet on the site.
