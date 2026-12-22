# Keeping the docs current

Update the docs in the same piece of work as the change, not later. History goes into the `RUNS` list of
[`architecture/index.html`](architecture/index.html) and is not rewritten; everywhere else, replace what is out of date.

## Today's counts

```sh
python3 hosting/site_counts.py      # about 10 seconds, read only
```

It prints matches, teams, events, matches with name grades and their shares, flagged, absent, files and size, and a table
per event. It counts the exported data on the Mac, so run it after the sync. Write "as of <date>" beside every count.

## Where each fact lives

| Fact | First home | Repeated in |
|---|---|---|
| What was done, tested and decided, by date | `RUNS` in `architecture/index.html` | nowhere |
| Commands, settings, defaults, output files | [pipeline.md](pipeline.md) | skills `process-match`, `add-event` |
| How robots are named, and which events have which naming | [identity.md](identity.md) | README table, page `STATUS` |
| Which version made which events | README, "Status and limits" | page `STATUS`; architecture.md, "Where things stand" |
| Counts of the site | the command above | README; page `FACTS`, `STATUS`, `GAPS`; architecture.md; dashboard/README.md; hosting/README.md (size) |
| How well each stage measures | table in [architecture.md](architecture.md) | page `MODELS`; README, "Honest limits" |
| Background queue, new venues | [season-queue.md](season-queue.md) | skills `add-event`, `process-match` |
| The website's pages and data files | [dashboard/README.md](../dashboard/README.md) | skill `dashboard-dev` |
| Address, deploy, sync, cost | [hosting/README.md](../hosting/README.md) | README; skill `publish-site` |

## What to change when

| Change | Update |
|---|---|
| **A default** | pipeline.md, with the setting that brings the old behaviour back; the switch table in `process-match`; identity.md if it is about names; a `RUNS` entry |
| **A model** | pipeline.md ("Detector", or identity.md for the reader and matcher); page: `MODELS`, the pipeline diagram ("YOLO pose, v4") and the stage cards; the table in architecture.md; README, "How it works". Say what the site's matches were made with: they stay old until they are run again |
| **A screen layout** | pipeline.md, "The broadcast frame"; the layout table in architecture.md; `add-event`; the page's score-bar card |
| **An event published or run again** | the homepage: run `python3 dashboard/landing_bake.py`, commit, and have the site code deployed (after a new run of `2026onnob_sf7m1` run `dashboard/landing_clip.py` first); the counts; the README's version table; identity.md, "What the live pipeline does today" and its summary table; page `FACTS`, `STATUS`, `GAPS`; architecture.md, "Where things stand"; which matches have grades in dashboard/README.md; a `RUNS` entry |
| **The site's look** | the note under the README's pictures (or new pictures); dashboard/README.md |
| **The site address** | hosting/README.md, README, architecture.md, dashboard/README.md, `publish-site`. Find the rest with `git grep -n frcscout.app`. The public architecture page names no address |
| **Something the owner marked or judged** | "Who checked what" in identity.md, the README's last paragraph of limits, `report-results` |

### Sentences that the next events will make untrue

Change them when the event is on the site, not before.

```sh
git grep -nE 'two-way bumper|or the newest|old scoring of|old way until|"not yet"|none on the site yet|None has been|No match on (it|the site)|use version 3 \(|made with version 3 or' -- README.md docs dashboard/README.md
```

| When this is published | Say, once true |
|---|---|
| The first event with the two-way bumper scoring | "<event> is the first event on the site with the two-way bumper scoring; the others were read the old way." |
| The first event with detector version 4 | "<events> were made with detector version 4; the rest with version 3 or, in the Houston layout, its own weights." |
| Any event run again | Its new row in the README table, new shares and new unseen time wherever they are quoted, with the date. The old figures stay in `RUNS` |

An event with Houston's layout uses the Houston weights, so publishing one says nothing about version 4.

## The public pages

| Page | Source | Who keeps it current |
|---|---|---|
| [Architecture](https://claude.ai/artifact/UjrL9TJNk6RH7gGhd6r3hW) | `docs/architecture/index.html` | the main session, after every run or decision |
| [3D replay](https://claude.ai/artifact/AghFgbcMYTcJBcuiqyyt3w) | `experiments/replay3d/docs/index.html` | whoever changes the replay; the main session publishes |
| [Tracker overlay videos](https://claude.ai/artifact/Fa1xqieDjpE6CW8d6sepD9) | `experiments/synthetic/overlay_page.html` (its table comes from `videos_html.py`) | the session that makes the videos |
| [Simulated matches](https://claude.ai/artifact/74RF6hZog1WG9kdNo87tiM) | `experiments/synthetic/explainer.html` | the simulation session |

Committing a source does not publish it: republish the same page after the merge. On public pages: no host names, addresses,
file paths or personal names, and an agent's check is never called a person's.

## Before you commit

- Every number comes from its source or the command above, never from memory.
- `git grep -n` the old number or name: a fact usually stands in three or four places.
- Links resolve; the architecture page's script parses; look at it at 375 px and at desktop width, light and dark.
- "Provincials" is the Ontario event, "championship" is Houston.
