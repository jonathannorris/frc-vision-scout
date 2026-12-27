---
name: publish-site
description: Export the dashboard data and publish it, and deploy the site code, to the Cloudflare-hosted FRC scouting site, then verify the live site at phone width. Use when asked to "publish", "deploy the site", "sync the data", "push to the live site", or "update frcscout.app".
---

# Publish the site

Reference: `hosting/README.md` (deploy, sync, caching, rollback) and `dashboard/README.md` (export). Commands were
checked against `hosting/sync.py`, `hosting/build.py`, `hosting/wrangler.jsonc` and
`src/frc_vision_scout/dashboard_export.py`. Live site: https://frcscout.app (the first
address of the site redirects there)

## Safety rules

- Never prune or delete in the bucket: no `sync.py --prune`, no `wrangler r2 object delete`, no `wrangler delete`.
  If something must come off the site, ask the owner first.
- Files under `data/dashboard/` change only through the project's commands (`dashboard_export`,
  `dashboard_library`, `dashboard_replay3d`, `dashboard_season`, `add_event.py`, `event_zips.py`). Never hand-edit them.
- The security headers must stay as they are. The Content-Security-Policy comes from `dashboard/server.py` (`CSP`)
  and allows only the site's own files, YouTube's player, and one pinned outside script:
  `https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.min.js`. Add no new outside script hosts.
- Never skip the privacy check (`sync.py` runs it first; any hit stops the run). Never print or copy the TBA key.
- `--hold-unchecked` exists but is off by default; use it only if the owner asks.

## 1. Export (Mac)

```sh
uv run python -m frc_vision_scout.statbotics fetch                 # optional: refresh ratings first (one-day cache)
uv run python -m frc_vision_scout.dashboard_export                 # every match in data/out; or --match <id> (repeatable)
uv run python -m frc_vision_scout.dashboard_season --check         # print the season summary, write nothing
```

For an event that came from the GPU PC, `hosting/add_event.py` has already written the match folders, event files
and index (see the `add-event` skill). `index.json`, `season.json` and `season_matches.json` must come from the same
`write_index()` run; `sync.py` stops if their versions disagree.

## 2. Publish data

```sh
python3 dashboard/event_zips.py                   # first: the Data page's ZIP of every event that changed (data/dashboard/downloads/)
python3 hosting/sync.py --dry-run                 # privacy check, list what would go up, size of the bucket
python3 hosting/sync.py --verify                  # upload new and changed files, index.json last, then compare every
                                                  # file fetched through the site with data/dashboard
python3 hosting/sync.py --changed-only --verify   # small correction: only files that differ from the last upload
```

Each event's ZIP goes up in the same batch as its matches: the ZIPs after the match files, then their list, then
`index.json`. `sync.py` stops if a ZIP is missing, older than its matches, or holds anything but the match files,
`field.json` and the fixed README. It also says how much the bucket will hold: tell the owner when that passes 8 GB
(10 GB are free).

Read the dry-run list before the real run: the number of match files should match what you exported, plus one ZIP per
changed event. A full run
reads all the data (about 1.9 GB per 1,000 matches; it took about 25 minutes at 1.5 GB). After a normal update
`--changed-only --verify` is enough.

## 3. Deploy site code (only after `dashboard/` changed)

```sh
cd hosting
wrangler deploy --dry-run        # shows what would go up
wrangler deploy                  # runs build.py: copies the site's files and writes public/_headers
```

The site is two pages: `index.html` (the landing page, at `/`) and `app.html` (the app, at plain addresses such as
`/events` and `/match/<id>/play`). `build.py` writes the rewrite rules for those into `public/_redirects`; they are
static, so a page view adds no Worker requests (`hosting/README.md`, "Addresses of the app"). The
build must publish both, with `style.css`, `landing.css`, `js/**.js`, `img/landing/` and the two team icon files
in `img/teams/` (see `hosting/build.py` for what it copies today). The homepage's short clip, `img/landing/clip.mp4`, is the only video that may be published.
Never `landing_bake.py`, `landing_clip.py` or any other Python file.

Rollback: `wrangler rollback` (site code); the previous `index.json` is kept in the bucket's history folder (steps in
`hosting/README.md`).

## 4. Verify on the live site

1. Headers unchanged:

   ```sh
   python3 -c "import sys; sys.path.insert(0, 'dashboard'); from server import CSP; print(CSP)"
   curl -sI https://frcscout.app/ | grep -i -E "content-security-policy|x-content-type-options|referrer-policy|x-robots-tag"
   curl -sI https://frcscout.app/data/index.json | grep -i -E "x-data-source|cross-origin-resource-policy"
   ```

   The live policy must equal `CSP`, character for character. `curl -sI https://<old address>/` (the second
   `pattern` in `hosting/wrangler.jsonc`) must answer 308
   with `location: https://frcscout.app/`.
2. At phone width first (375 px wide; the Browser pane's mobile preset): open `/` (the landing page: its broadcast
   clip plays, the counts match the export) and an old-style link such as `/#/events` (it must land on the app's events
   page at `/events`); open one deep address directly and reload it (`/match/<id>/auto`: status 200, same address), and
   check that `/eventsx` is a 404; then the events page, the new or changed
   event, one match page (3D view loads, or falls back to the 2D map with a note), a team page and the rankings.
   No sideways page scrolling; the video, score strip and field fit the first screen; units are ft and ft/s.
3. Then once at desktop width.
4. A match file fetched by hand needs its `?v=` from `index.json`; without it the cache can show the previous export
   for up to 5 minutes.

## Report

What was exported and published (match and file counts), what `--verify` reported, whether the site code was
deployed, the header check result, and what was checked at phone and desktop width.
