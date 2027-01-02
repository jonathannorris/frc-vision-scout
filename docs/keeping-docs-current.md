# Keeping the docs current

Update the docs in the same piece of work as the change, not later. History goes into the `RUNS` list of
[`architecture/index.html`](architecture/index.html) and is not rewritten; everywhere else, replace what is out of date.

## The counts are written by a script

```sh
python3 hosting/site_counts.py            # print them: about 10 seconds, read only
python3 hosting/site_counts.py --write    # also put them into the docs: about 80 seconds
```

`--write` fills three marked parts: the table and list in [status.md](status.md), and the facts line and four "Where
things stand" entries of the architecture page. Do not edit between the markers, and do not type a count of the site
anywhere else: point to the table in status.md. It counts the exported data on the Mac, so run it when that data is live.

Which detector and bumper scoring made an event cannot be counted. That is one row per event in
[`site_versions.json`](site_versions.json), changed by hand; the script stops when an event has no row.

## Where each fact lives

| Fact | First home | Repeated in |
|---|---|---|
| What was done, tested and decided, by date | `RUNS` in `architecture/index.html` | nowhere |
| Commands, settings, defaults, output files | [pipeline.md](pipeline.md) | skills `process-match`, `add-event` |
| How robots are named | [identity.md](identity.md) | nowhere |
| Which version made which events, and every count of the site | `site_versions.json` and the exported data | status.md and architecture page, by the script |
| How well each stage measures | table in [architecture.md](architecture.md) | page `MODELS`; [status.md](status.md), "Honest limits" |
| Where the models can be downloaded, and their licences | [models.md](models.md) | README; the Hugging Face page |
| Background queue, new venues | [season-queue.md](season-queue.md) | skills `add-event`, `process-match` |
| Runs on rented machines, quality check | [vast-rematch.md](vast-rematch.md) | nowhere |
| How an agent checks, decides and releases, with the limits | the [skills](README.md#skills-for-agents) | the scripts that hold the same limits |
| The website's pages and data files | [dashboard/README.md](../dashboard/README.md) | skill `dashboard-dev` |
| Address, deploy, sync, cost | [hosting/README.md](../hosting/README.md) | README; skills `deploy` (pages), `publish-site` (data) |

## What to change when

| Change | Update |
|---|---|
| **A default** | pipeline.md, with the setting that brings the old behaviour back; the switch table in `process-match`; identity.md if it is about names; a `RUNS` entry |
| **Anything that gives a match other numbers** | raise `RESULTS` in `src/frc_vision_scout/version.py`, in the same commit |
| **A model** | pipeline.md ("Detector", or identity.md for the reader and matcher); page: `MODELS`, the pipeline diagram ("YOLO pose, v4") and the stage cards; the table in architecture.md; README, "How it works"; [models.md](models.md) and the Hugging Face page. Say what the site's matches were made with: they stay old until they are run again |
| **A check, a limit or a release step** | the skill of that step (`check-event/limits.md` for the event check), the script with the same number, and the table in [README.md](README.md#skills-for-agents) when a skill is new or renamed |
| **A screen layout** | pipeline.md, "The broadcast frame"; the layout table in architecture.md; `teach-screen-layout`; the page's score-bar card |
| **An event published or run again** | the steps below |
| **The site's look** | the note under the README's pictures (or new pictures); dashboard/README.md |
| **The site address** | hosting/README.md, README, architecture.md, dashboard/README.md, `deploy`, `publish-site`. Find the rest with `git grep -n frcscout.app`. The public architecture page names no address |
| **Something the owner marked or judged** | "Who checked what" in identity.md, the last paragraph of "Honest limits" in status.md, `report-results` |

### An event

1. Change or add its row in `site_versions.json`.
2. Its notes, if it has any: "Notes on single events" in [status.md](status.md), not the README. Then `python3 hosting/site_counts.py --write`, and read what it changed with `git diff`.
3. Add a `RUNS` entry in `architecture/index.html` and set `META.updated`.
4. The homepage: `python3 dashboard/landing_bake.py`, commit, and have the site code deployed (after a new run of
   `2026onnob_sf7m1` run `dashboard/landing_clip.py` first).
5. The 3D replay's robot sizes must cover the new teams (`add-event`, step 7). The replay page's "Robot type" section keeps
   the date and counts of its own run: change them when you publish that page. Run from `main`,
   `python -m frc_vision_scout.dashboard_replay3d` also rebuilds `season.json` and `season_matches.json` with rules that are not live
   yet: until the main session says otherwise, take only `team_types.json` and its version in `index.json` from it
   (`--no-index` leaves the index and season files alone).
6. The comparison "What the re-match brought" and "Where things stand", both in architecture.md, stand for the re-match of
   23 Dec 2026 (2,037 matches). They are measured, not generated: leave them dated, or measure again
   (`experiments/split_check/`) after a change of the fuel stage.
7. Look for limits the new run has lifted: `git grep -n <event name> -- README.md docs dashboard/README.md`, leaving `RUNS` alone.
   Known ones: no attempts at Cabarrus, no robot passes anywhere, the lower share of names at Curie until its second version is
   live, time defended without a check against video.

## The public pages

| Page | Source | Who keeps it current |
|---|---|---|
| [Architecture](https://claude.ai/artifact/UjrL9TJNk6RH7gGhd6r3hW) | `docs/architecture/index.html` | the main session, after every run or decision |
| [3D replay](https://claude.ai/artifact/AghFgbcMYTcJBcuiqyyt3w) | `docs/index.html` in [frc-match-3d-replay](https://github.com/jonathannorris/frc-match-3d-replay) | whoever changes the replay; the main session publishes |
| [Tracker overlay videos](https://claude.ai/artifact/Fa1xqieDjpE6CW8d6sepD9) | `experiments/synthetic/overlay_page.html` (its table comes from `videos_html.py`) | the session that makes the videos |
| [Simulated matches](https://claude.ai/artifact/74RF6hZog1WG9kdNo87tiM) | `experiments/synthetic/explainer.html` | the simulation session |

Committing a source does not publish it: republish the same page after the merge. On public pages: no host names, addresses,
file paths or personal names, and an agent's check is never called a person's.

## Before you commit

- Words: scoring attempts, passes, fuel scored; never shots, shooting or launches, and fuel, not balls ("a piece of fuel", "8 fuel
  off per robot"), where readers see it (README, `status.md`, `architecture.md`,
  the architecture page with its older entries, the site). `node --test tests/dashboard/wording.test.mjs` checks it.
- Every number comes from its source or the script, never from memory.
- `git grep -n` the old number or name: apart from the counts, a fact can still stand in several places.
- Links resolve; the architecture page's script parses; look at it at 375 px and at desktop width, light and dark.
- "Provincials" is the Ontario event, "championship" is Houston.
