---
name: dashboard-dev
description: Work on the FRC scouting website in dashboard/ (pages, styles, the match player, the 2D map and the embedded 3D replay), preview it locally and check it at phone width first. Use when asked to "change the site", "fix the dashboard", "work on the match page", "update the 3D replay on the site", or "preview the site locally".
---

# Work on the dashboard

Reference: `dashboard/README.md` (pages, routes, data files, the 3D/2D switch, keys, phone layout) and
`docs/architecture.md` ("The website", "The 3D replay"). Commands were checked against `dashboard/server.py`,
`hosting/build.py` and `.claude/launch.json`.

## Start the local server

```sh
python3 dashboard/server.py              # http://127.0.0.1:8765/ (127.0.0.1 only; --port N, --verbose)
                                         # /          the landing page (dashboard/index.html)
                                         # /app.html  the app; its routes are /events, /match/<id>/play, ...
```

or the `frc-dashboard` entry in `.claude/launch.json` (same command, port 8765). It serves `dashboard/` at `/`,
`data/dashboard/` at `/data/` and local videos at `/video/`, with the same Content-Security-Policy the hosted site
sends. Restart it after changing `server.py`.

The page needs exported data in `data/dashboard/`. To refresh it from `data/out/`:
`uv run python -m frc_vision_scout.dashboard_export [--match <id>]`. Never hand-edit files under `data/dashboard/`.

## Phone width first

The match page is designed and checked at phone width before desktop.

1. Check at 375 x 812 (the Browser pane's mobile preset): no sideways page scrolling anywhere; on a match page the
   header, the video, the score strip and the field fit the first screen with the transport docked at the bottom;
   tables scroll inside their own box; touch targets at least 44 px.
2. Then a landscape phone, a tablet (up to 1100 px, one column) and desktop (over 1100 px, two columns).
3. Reset the viewport to desktop when done.

## The 3D replay

The replay has its own repository, [frc-match-3d-replay](https://github.com/jonathannorris/frc-match-3d-replay), which is the git submodule `replay3d/`
here. The site serves its `js/` folder as `/js/replay3d/` (`server.py` and `hosting/build.py`). To change it:

```sh
git submodule update --init                     # once per clone and per worktree; again after a pull that moved it
cd replay3d && git switch main && git pull      # an update leaves it on no branch
# change js/, then: node --test tests/ ; commit and push HERE first
cd .. && git add replay3d                       # this project now names the new version: commit and push it too
```

Push the replay before this project, or others cannot fetch the version named (`git config push.recurseSubmodules check`
makes git refuse). `hosting/build.py` stops when the submodule is empty, or when a script imports an outside address that
`server.py`'s `script-src` does not allow. Do not widen the policy to get past it: the only outside script is the
pinned three.js 0.170.0 file on jsDelivr. `git worktree remove` needs `--force` once the submodule is filled in.

To work on the replay alone, use the `replay3d` entry in `.claude/launch.json` (serves `replay3d/` on
port 8790). Its hostile host page, `/embed-test/`, has a self-test (`/embed-test/?run=selftest`, or its Self-test
button); it should report 0 failed.

Season robot types for the 3D view are an export, never edited by hand:
`uv run python -m frc_vision_scout.dashboard_replay3d` (`--check` to inspect).

## Rules

- Speeds in ft/s and distances in feet on the page; exported data stays in metres (convert only in `js/data.js`).
- The page never contacts The Blue Alliance or Statbotics; their data arrives through the export.
- No new outside hosts for scripts, styles or data. YouTube's player and the one three.js file are the only ones.
- Keep text honest: the 3D view's balls are simulated, the software does not see every launch or every pass, and
  team numbers named by software keep their grey "A". A name graded unknown shows the slot, never a number, and a robot
  undetected for more than a second is shown as not seen (`dashboard/README.md`, "How sure each name is", "Not seen").
- Do not store anything that must persist in `localStorage`; it is only for per-visitor conveniences, inside
  try/catch.

## Before calling a change done

- No errors in the browser console on the events page, an event page, a match page (Playback, Robots, Auto), a team
  page and the training page.
- The 3D view loads on a normal match and falls back to the 2D map with a note when it cannot start (no match
  on the site is without tracks today, so test it with the three.js file blocked); the 3D | 2D switch is remembered.
- Video, score strip, timeline, map and 3D view stay in step when playing, seeking and stepping frames.
- `node --test tests/dashboard/*.test.mjs` passes.
- Checked at 375 px first, then desktop, as above. Look at one match with name grades (for example `2026onwel_qm9`) and one
  without (`2026onham_qm22`).
- Old links still redirect (see the route table in `dashboard/README.md`).
- The front door still works: `/` shows the landing page and its clip plays with the boxes on the robots; an old link such as `/#/team/610` lands on `/team/610`; the app's name link returns to `/`.
  See "Two pages: the front door and the app" in `dashboard/README.md`. After an event is published or re-run:
  `python3 dashboard/landing_bake.py`.
- To put it live, use the `publish-site` skill (`wrangler deploy` runs `hosting/build.py`).
