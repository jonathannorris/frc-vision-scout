---
name: publish-site
description: Release data to the public FRC scouting site - one or several new events, extra matches of an event, corrected matches, season and team figures, the ZIPs of the Data page - and verify it on the live site. Use when asked to "publish", "release the event", "sync the data", "push the data to the live site", "put event X online", "correct a live match", or "fix a match on the site".
---

# Release data to the site

**This skill:** everything under `data/dashboard/`. Page code, the Worker, the order of pages and data, and the release lock: the [`deploy`](../deploy/SKILL.md) skill; read its "Before you start" first.
Correcting or withdrawing what is already live: [corrections.md](corrections.md), together with the steps below.
Reference: `hosting/README.md` ("Publish data", "Add a finished event from the batch PC", "Caching") and `dashboard/README.md`. Live site: https://frcscout.app (the first address of the site redirects there).

## Rules

- **Only checked matches.** The **newest** verdict for the event in the check log is GO or GO WITHOUT (`check-event`, "Verdict"). An earlier NOT YET (or WAIT) needs a line that says who lifted it and why;
  without it: no release.
- **One release at a time**, under the release lock (`deploy`).
- Never prune or delete in the bucket: no `sync.py --prune`, no `wrangler r2 object delete`. If something must come off the site, ask the owner first.
- Files under `data/dashboard/` change only through the project's commands (`dashboard_export`, `dashboard_library`, `dashboard_replay3d`, `dashboard_season`, `add_event.py`, `event_zips.py`, `seasons.py`).
  Never hand-edit them.
- Never skip the privacy check (`sync.py` runs it first; any hit stops the run). `sync.py` reads the TBA key from `.tba_key` by itself: never print or copy it.
- `data/dashboard` is a link to an external disk. "index.json missing" means the disk is not there: never export again to mend that.
- `--hold-unchecked` is off by default; use it only if the owner asks.

## 1. Bring the matches in (Mac)

```sh
.venv/bin/python hosting/add_event.py <event> [<event> ...] --from-dir <staged folder> ... [--only <match_id> ...]     # several events in one call
```

- It copies the match folders, writes `data/dashboard/tba/<event>.json` and the ratings, and rebuilds `index.json`, `season.json` and `season_matches.json` **in one `write_index()` run**. They belong together; `sync.py`
  stops if their versions disagree.
- `--replace` only for matches that are corrected on purpose ([corrections.md](corrections.md)). Keep a copy of the folders it replaces.
- Then the robot sizes for the 3D replay: `add-event`, step 7.
- The calendars, after the index: `python3 dashboard/seasons.py <folder of saved TBA answers>` (`docs/seasons.md`, "Event calendars on the website"). Without them `sync.py` and `landing_bake.py` stop.
- For a match from `data/out` on this Mac: `uv run python -m frc_vision_scout.dashboard_export --match <id>`. `python -m frc_vision_scout.dashboard_season --check` prints the season summary and writes nothing.

Compare before you go on: number of matches and teams in `index.json` = before + new. No other event changed: the season files hold no change you did not expect.

## 2. Pack, look, upload

```sh
python3 dashboard/event_zips.py                   # first: the Data page's ZIP of every event that changed
python3 hosting/sync.py --dry-run                 # privacy check, and the list of what would go up
python3 hosting/sync.py --changed-only --verify   # the usual release: files that differ from the last upload, index.json last, then compared through the site
python3 hosting/sync.py --verify                  # everything again: after a change of the check itself, or when in doubt
```

- **Read the dry run.** Two files for each new or changed match with their packed copies (`br/`), one ZIP for each changed event, the lists and season files. Anything else: stop.
- `sync.py` stops if a ZIP is missing, older than its matches or holds anything else. `node` and `brotli` must be on the `PATH`.
- It warns above 8 GB; that is known and no reason to stop (`hosting/README.md`, "Cost").
- About 130 match files a minute. Interrupted: start the same command again, it skips what is recorded; then compare the earlier batches with the site as well.
- Purges: read that the publisher's purge succeeded. If not: `hosting/README.md`, "Releasing the corrected matches".

### Several events at once, and the season store

- **What a release does now.** The owner's release tools (they lie beside the data, not in this repository; `release_events.py` takes `<event>:<matches> ...`) do steps 1 and 2 for all named events in one private copy of the data folder:
  each event is brought in and compared, then the index and the season files are made once, all checks run once, and one upload follows. `--prepare` does everything before the upload and changes nothing. Without these tools, steps 1 and 2 above
  are right, one event at a time.
- **The season store.** The index, the season files, the robot sizes and the page's check of every match come from `dashboard/season_store.py` (`types`, `index`, `export`). It opens only matches whose files or whose code changed, and keeps what it
  needs of the others in one file outside the repository. The result is the same, byte for byte but for `generated_at`. After a release of new season code the first run opens every match again (about 10 to 20 minutes); `season_store.py fill` does
  that beforehand.
- **Once a day, when no release runs: `season_store.py check`.** It reads every file, rebuilds everything with the plain code and compares. 0: all well. 1: the store is wrong, and every release that uses it stops. 2: a release came in between, run it
  again. 3: the store is right, but the season files of the data folder are older than its matches; the next release makes them again.
- **After a 1: `season_store.py rebuild`.** It makes the store and the caches of dead time and defence new from the files alone and checks them; only when that passes do releases go on. Find out what was wrong before you trust the site's numbers:
  compare the files named in the message with the live ones.
- **Without the store:** `switch_off.sh` beside the release tools puts the old steps back, and nothing else has to change; `add_event.py` and `write_index()` never used it. Do not edit or copy the store by hand.
- **Off-season events** (`config.OFFSEASON_EVENTS`) go out in the same way, with `FRC_INCLUDE_OFFSEASON` unset or 0: the names in the list let them in, nothing else. Compare afterwards: season averages, rankings, robot sizes and the homepage's two
  counts are the same as before; the sitemap has the new pages.

## 3. Check the live data

1. `curl -sI https://frcscout.app/data/index.json | grep -i -E "x-data-source|cross-origin-resource-policy"`, and the counts in the live index are the new ones (`python3 hosting/site_counts.py` prints them from the local data).
2. At 375 px first, then once at desktop width: the events page, the new or changed event, one match of it (names, fuel, path, 3D view), one team that played there, the rankings, the event's ZIP on the Data page.
3. A match file fetched by hand needs its `?v=` from `index.json`; without it you can see the version before for up to 5 minutes.

## 4. The homepage and the docs

1. `python3 dashboard/landing_bake.py` reads the local data, so it can run any time after step 1; its result goes online only **after** the data is live. Only `dashboard/index.html` (counts), `dashboard/img/landing/teams.json` and `dashboard/sitemap.xml` may change; anything else: stop.
2. Commit, then `deploy` the pages.
3. The event's row in `docs/site_versions.json`, `python3 hosting/site_counts.py --write`, and the rest of `docs/keeping-docs-current.md`, "An event".

## Undo

Each sync keeps the index it replaced in the private bucket's history folder; `hosting/README.md`, "Roll back", has the two commands. Match files are replaced in place, so the way back for them is the copy you kept in step 1:
put it back with `add_event.py --replace`, give it a **new** export time, and sync again. New files stay in the bucket; without the index nobody is led to them.

## Watch for

- **Two releases at once** (1 January 2027): both had to be undone.
- **Season files from another run than the index:** the pages then show no season numbers.
- **An event that is live, brought in again from an older copy,** loses its corrections. `add_event.py` stops at a match folder that differs; find out why before `--replace`.

## Report

Events and matches released, matches held back with the reason, totals before and after, what `--verify` said, what was looked at at phone and desktop width, whether pages were deployed too, and what is open. The check log gets a line: `<date> RELEASED <event>, <matches>, on the GO of <date> by <who>`.
