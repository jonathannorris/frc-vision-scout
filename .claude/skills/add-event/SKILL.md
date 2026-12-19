---
name: add-event
description: Bring a new official FRC event into the project end to end, from Blue Alliance schedule and results through the batch run on the GPU PC to the site's event files. Use when asked to "add an event", "process a new event", "bring in <event key>", or "put an event on the site".
---

# Add an event

References: `docs/pipeline.md` ("Running a whole event", "Running a match or event at a new venue"),
`hosting/README.md` ("Add a finished event from the batch PC"), and the `process-match` and `publish-site` skills.
Commands were checked against `src/frc_vision_scout/tba.py`, `src/frc_vision_scout/batch.py` and `hosting/add_event.py`.

## Rules

- Official in-season events only. Check the event type in The Blue Alliance before starting; offseason events are
  skipped by the batch, the export and the season totals (`config.event_excluded`). Do not override that.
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

   Confirm the event key, that it is an official in-season event, and how many matches TBA lists.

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
   Early qualifiers of a new event often fall back with `no_reference`: some teams have no photos yet.

6. **Bring it to the Mac.**

   ```sh
   .venv/bin/python hosting/add_event.py <event>                   # copies meta.json and frames.json, writes
                                                                   # data/dashboard/tba/<event>.json, fetches
                                                                   # Statbotics, rebuilds the index
   .venv/bin/python hosting/add_event.py <event> --skip <match_id> # leave a match held for review uncopied
   ```

   It copies only from the ssh host set in `hosting/add_event.py`, read-only, and wakes the PC if needed.
   `--no-copy` rebuilds event files and index from folders already on the Mac; `--no-statbotics` skips ratings.

7. **Passes and dead time.** The site's pass and dead-time columns come from analyses kept outside the repository
   (`dashboard_extras.py` reads their outputs from `data/work/`). Until they are re-run for the new event and
   `uv run python -m frc_vision_scout.dashboard_extras build --force` is run, the event's teams show a dash there. Say
   so in the report rather than filling the gap.

8. **Publish** with the `publish-site` skill (dry run first).

## Report

Matches on TBA, videos found, verdict counts, matches set aside and why, how many camera fits were approved and by
whom (an agent's approval is recorded as an agent's), identity flags, per-match timings against the budget of about
one match length per match, and anything not yet on the site.
