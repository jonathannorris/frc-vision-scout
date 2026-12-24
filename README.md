# frc-vision-scout

> [!WARNING]
> This project is very much a work in progress: results, data formats and code change often, and nothing here is
> stable. So far it has only been built and measured on the 2026 game (REBUILT), and it will probably be tested
> against other seasons' games.
>
> All of the code in this repository is 100% AI generated.

Scouting data from FIRST Robotics Competition broadcast video. The software watches the "Full Field" match videos of
the 2026 game, REBUILT, and works out where each of the six robots went, which team each robot is, when it tried to
score or passed, and roughly how much fuel each robot scored. It publishes the results to a static website with a match
player, a field view synced to the video, a 3D replay and season-wide team rankings.

**See it:** the live site, [frcscout.app](https://frcscout.app), then the
[architecture explainer](https://claude.ai/artifact/UjrL9TJNk6RH7gGhd6r3hW) and the other pages under
[Where to see it](#where-to-see-it). The explainer is the living, illustrated version, updated after each run; the
Markdown in [`docs/`](docs/) is the in-repo summary.

<p align="center">
  <img src="docs/images/clip-and-replay.webp" width="640" alt="Animation, eight seconds of one match. Above: the broadcast, with a box and a team number around each robot. Below: the same moment as the live 3D replay, seen from where the broadcast camera stood, with the robots in the same places and simulated fuel">
</p>

*Above, the broadcast with what the software finds in it. Below, the same eight seconds as the site's live 3D replay, seen from the
spot of the broadcast camera: the robots drive where the video saw them, the fuel is simulated.*

<p align="center">
  <img src="docs/images/site-home-phone.jpg" width="240" alt="The homepage on a phone: the headline, the broadcast clip with a box around each robot, and the lines the software writes down for robot 610">
  <img src="docs/images/site-event-phone.jpg" width="240" alt="An event's Scouting tab on a phone: a row per robot with a dot for the fuel it scored in each match and its average">
  <img src="docs/images/site-teams-phone.jpg" width="240" alt="The Teams page on a phone: a hill with a dot for each of 761 teams, team 610 marked in yellow, and the top teams with their icons">
</p>
<p align="center">
  <img src="docs/images/site-match-phone.jpg" width="240" alt="A match's Playback tab on a phone: final score, the broadcast video, the score at that moment, the 3D field view and the timeline">
  <img src="docs/images/site-robots-phone.jpg" width="240" alt="A match's Robots tab on a phone: six robots compared by fuel, fuel in auto, passes, defence and distance, and team 610 in detail with its estimated fuel shift by shift">
  <img src="docs/images/site-team-phone.jpg" width="240" alt="Team 610's page on a phone: its fuel match by match at three events, with the part scored in autonomous in yellow">
</p>
<p align="center">
  <img src="docs/images/3d-red2-station-teleop.jpg" width="32%" alt="The 3D replay from the Red 2 driver station during teleop, fuel flying into the red hub">
  <img src="docs/images/3d-robot-selected.jpg" width="32%" alt="The 3D replay following one red robot, with the score bar and a card with its speed and estimated fuel">
  <img src="docs/images/3d-topdown-auto.jpg" width="32%" alt="The 3D replay seen from above during autonomous, with the fuel spread over the middle of the field">
</p>

*The homepage, an event, the Teams page; one match (Playoff 7 at North Bay) as replay and robot by robot, and a team's season; the 3D
replay of Qualification 75 at the Ontario provincials from a driver station, following a robot, and from above. Taken on 22 Dec 2026
from the site with the data of that day; all matches were processed again on 23 Dec 2026, so numbers on the site differ. Fuel per robot is
an estimate, and team numbers were read by the software, not checked by hand. In the Playback picture the video comes from a file;
on the site it is YouTube's player. To take them again: `dashboard/screenshots.mjs`.*

## Why

FRC event broadcasts are archived, and their "Full Field" layout includes one fixed wide camera on the whole field.
Much of what scouts record (where a robot drives, when it scores, how long it sits still) is therefore in the video.
This project tests how much of that can be measured automatically, and states how well each measurement holds up.
The longer-term aim is to process matches as they arrive from an event, which means identifying robots the
software has never seen.

## What it produces

Per match:

- the score bar read for every frame: clock, period, scores, fuel counters, which hub is counting;
- six robot tracks on the field in feet (metres in the data files), with estimated stretches marked and longer gaps
  shown as "not seen";
- a team number for each track, graded confirmed, probable or unknown moment by moment,
  with a flag where the match needs a check;
- the fuel it saw robots send: scoring attempts at the own hub, in or not, and passes, each with the robot, start and
  landing point;
- per-robot fuel scored, as an estimate with a low-high range; alliance totals match the results screen, or the score bar where there is none;
- distance, speed in ft/s, zone time, dead time, close defence and time defended. Robot passes are not counted at present.

Records cover the match only, from the start of autonomous to the final buzzer.

Per event and season: team rankings from per-match averages, shown beside official ranks from The Blue Alliance and
Statbotics EPA ratings.

## Where to see it

- **Live site:** [frcscout.app](https://frcscout.app) (the older address `frc.jonathannorris.ca` redirects there).
  Events, match tables, team pages, rankings, and a match page that plays the broadcast's YouTube video beside a 3D or
  2D field view of the tracked robots.
- **The data:** [frcscout.app/data](https://frcscout.app/data): spreadsheets, a ZIP of every event's match files, and a short script that fetches them.
- **[Architecture explainer](https://claude.ai/artifact/UjrL9TJNk6RH7gGhd6r3hW):** how each stage works, the run-by-run
  history and lessons learned. Its source is [`docs/architecture/index.html`](docs/architecture/index.html).
- **[3D replay explainer](https://claude.ai/artifact/AghFgbcMYTcJBcuiqyyt3w):** what the 3D view measures, infers and
  simulates. Its source is [`experiments/replay3d/docs/index.html`](experiments/replay3d/docs/index.html).
- **[Tracker overlay videos](https://claude.ai/artifact/Fa1xqieDjpE6CW8d6sepD9):** the tracker's data drawn on real
  match video.
- **[Simulated matches](https://claude.ai/artifact/74RF6hZog1WG9kdNo87tiM):** rendered matches with exact truth, used to
  score and train the pipeline.

## How it works

Each match video goes through the same stages; a batch runner takes a whole event through them unattended.

```mermaid
flowchart TD
  v["Broadcast video"] --> sb["Score bar"]
  v --> cal["Camera fit"]
  cal --> det["Robot detector"]
  v --> av["Alliance views"]
  det --> nm["Team names: bumper reader + visual matcher"]
  av --> nm
  nm --> trk["Tracker"]
  det --> trk
  av --> trk
  trk --> sh["Flight finder"]
  sh --> fu["Fuel split"]
  sb --> fu
  fu --> ex["Name grades and export"]
  ex --> site["Static site on Cloudflare"]
```

- **Score bar**: template matching of each character against templates cut from the broadcast itself.
- **Camera fit**: a fisheye camera model fitted to the hub's printed tags and the field lines, so pixels map to
  field positions.
- **Robot detector**: a YOLO11s pose model trained here on frames from nine venues, on hard moments labelled by Claude
  agents and on simulated matches (version 4, 22 Dec 2026). It finds each robot, its alliance colour and the centre of
  its bumper. Broadcasts with the Houston championship's layout use weights of their own.
- **Alliance views**: the two low corner cameras under the field view in Ontario broadcasts. They give bumper close-ups
  and, since 22 Dec 2026, count as measurements of place beside the field camera. The season queue runs the pass over
  them itself; before a plain batch run it has to be started by hand. The smaller side views of the Houston and
  California broadcasts are read for names and lost robots.
- **Bumper reader**: a published text-recognition model (TrOCR) with a small adapter trained here. It only chooses
  among the six teams the schedule lists for the match.
- **Visual matcher**: an image model fine-tuned here that names a robot by its looks, from photos of it in other matches.
  The two are combined; where a team has no photo yet, the reader works alone.
- **Tracker**: joins detections into six tracks, or fewer when a team did not show up, with the names as constraints on
  which track is which team.
- **Flight finder**: fits moving yellow blobs as fuel in flight, sent by a robot, thrown by a human player or leaving a hub. A
  scoring counter does the same in a closer picture: the alliance views in Ontario, the field camera in Houston and
  California. Its counts are what the fuel split uses.
- **Fuel split**: shares each counter increase among the alliance's robots by their scoring attempts in the window before
  it.

More: [docs/architecture.md](docs/architecture.md) for the system end to end, [docs/identity.md](docs/identity.md)
for the identity work, [docs/season-queue.md](docs/season-queue.md) for running whole events in the background.

## Status and limits

This table is the one place that says which version made which event. The part between the markers is written by
`python3 hosting/site_counts.py --write`; what each column means is below it.

<!-- site-counts:events (generated, do not edit by hand) -->
As of 24 Dec 2026 the site has 2,386 matches, 840 teams and 27 official in-season events:

| Event | Matches on the site | Detector | Bumper scoring | Named by reader and matcher together | Matches with positions from alliance views | Fuel split by counted attempts | Names confirmed / probable / unknown | Robots not seen |
|---|---|---|---|---|---|---|---|---|
| Pinnacles (California) | 70 of 71 | Houston weights | two-way | 70 | 69 | 70 | 77 / 10 / 13% | 10.0% |
| Half Moon Bay (California) | 66 of 67 | Houston weights | two-way | 66 | 65 | 65 | 78 / 8 / 14% | 11.6% |
| Central Valley (California) | 66 of 67 | Houston weights | two-way | 66 | 49 | 66 | 84 / 6 / 9% | 7.4% |
| San Francisco (California) | 90 of 91 | Houston weights | two-way | 90 | 82 | 90 | 67 / 15 / 18% | 12.6% |
| Sacramento (California) | 91 of 91 | Houston weights | two-way | 91 | 89 | 91 | 80 / 9 / 11% | 8.5% |
| UNC Asheville (North Carolina) | 75 of 75 | Version 4 | two-way | 75 | none | none | 83 / 7 / 10% | 7.9% |
| Cabarrus (North Carolina) | 71 of 71 | Version 4 | two-way | 71 | none | none | 80 / 11 / 10% | 6.3% |
| Niagara | 69 of 69 | Version 4 | two-way | 69 | 69 | 69 | 87 / 5 / 8% | 4.6% |
| Ontario provincials | 222 of 231 | Version 4 | two-way | 222 | 211 | 222 | 80 / 10 / 10% | 5.3% |
| North Bay | 61 of 65 | Version 4 | two-way | 61 | 60 | 61 | 70 / 12 / 18% | 13.7% |
| Waterloo | 78 of 78 | Version 4 | two-way | 78 | 78 | 78 | 92 / 3 / 5% | 2.9% |
| Durham | 61 of 71 | Version 4 | two-way | 61 | 37 | 38 | 86 / 7 / 7% | 4.9% |
| Georgian | 77 of 79 | Version 4 | two-way | 77 | 77 | 77 | 89 / 4 / 7% | 4.5% |
| Humber | 73 of 74 | Version 4 | two-way | 73 | 63 | 63 | 89 / 4 / 7% | 4.8% |
| McMaster | 57 of 75 | Version 4 | two-way | 57 | 56 | 57 | 94 / 2 / 4% | 2.6% |
| Windsor | 81 of 85 | Version 4 | two-way | 81 | 80 | 81 | 87 / 6 / 7% | 4.0% |
| Houston championship | 1,078 of 1,135 | Houston weights | two-way | 1077 | 1066 | 1078 | 78 / 9 / 13% | 10.3% |

- **Newest versions:** made with detector version 4: UNC Asheville, Cabarrus, Niagara, Ontario provincials, North Bay, Waterloo, Durham, Georgian, Humber, McMaster and Windsor; the weights for Houston's screen layout: Pinnacles, Half Moon Bay, Central Valley, San Francisco, Sacramento and Houston championship. Read with the two-way bumper scoring: every event.
  Fuel split by counted scoring attempts: every event but UNC Asheville and Cabarrus.
- **Names:** over the 2,386 matches with grades 80 / 8 / 11% of named time is confirmed, probable and unknown.
  367 matches are flagged for a check of the names.
- **Robots that did not play:** 158 in 145 matches have no track or stats (found by the software 2, by Claude
  agents on the video 155, by the owner 1). 30 more in 28 matches "may not have played" and are left out of averages.
- **Not on the site:** 109 of 2,495 official matches (57 in Houston, 48 in Ontario, 4 in California).
<!-- /site-counts:events -->

- **Reading the table:** matches that are not counted under "named by reader and matcher together" were named by the bumper
  reader alone, because a team had no photo yet. "Not seen" is the share of robot time in gaps longer than a second. Houston's
  screen layout has detector weights of its own.
- **San Francisco has the weakest names of all events so far**: 67% of named time is confirmed, 15% probable and 18% unknown. Its
  broadcast cuts off the near corners of the field, and people and monitors stand in front of the near side. For the same reason its
  robots are often out of sight: 12.6% of the time in gaps longer than a second, about 19% with the short gaps counted too.
- Every robot has a team number, given by software; no person has confirmed them.
- **One version for the whole site** (the re-match, live since 23 Dec 2026): all 2,037 matches that were on the site, of 23 events, were
  computed afresh with the same methods, and 24 more from Durham were added the same evening. Only what was entered by hand and the checked camera fits were kept. It ran in one day on the home PC and
  on rented machines, for about 22 US dollars ([docs/vast-rematch.md](docs/vast-rematch.md)).
- **Time:** with four matches side by side on a rented graphics card a match takes 107 s, for about one US cent. One match alone
  took 216 to 257 s, and 111 s where there is only one camera. The slowest loops of the tracker, the flight finder and the scoring
  counter have since been rewritten in [Blood](https://blood-lang.org), with the same results: these steps and the fuel split
  together take 15 to 50 s where they took 41 to 86 s. For a match alone that is an estimated 205 s in Ontario and 200 to 215 s in
  Houston; side by side it saves only a few seconds. The target is about one match length, roughly 160 s.

**What the re-match brought.** The same 2,037 matches, before and after:

| | Before | Now |
|---|---|---|
| Names confirmed / probable / unknown, the 631 matches that had grades | 69 / 19 / 11% | 81 / 9 / 11% |
| Robots not seen for over a second, all matches | 11.7% | 8.3% |
| Fuel shares against a rating, correlation: the eight Houston divisions | 0.49 to 0.65 | 0.61 to 0.75 |
| the same: ten Ontario events | 0.75 to 0.92 | 0.83 to 0.93 |
| Width of a robot's fuel range, average per event: the eight Houston divisions | 100 to 173 | 63 to 83 |
| the same: ten Ontario events | 26 to 113 | 23 to 33 |
| Spread of the fuel between partners, 1 is right: Houston | 0.89 | 1.19 (1.08 to 1.29) |
| the same: Ontario, where a perfect split would show about 1.1 | 0.88 | 1.11 (1.07 to 1.15) |
| the same: California | 0.77 | 1.01 (0.92 to 1.11) |

- **Unknown names did not fall.** A robot that no camera sees for over a second now counts as unknown, which the older version did
  not do, so part of the gain is hidden there.
- **The ratings are not a count by hand.** They are worked out from the official fuel counts of an event's qualification matches, with
  no video. They are averages, so a single match rightly differs from them, and they carry chance errors, which make a plain comparison like
  the correlations look worse, and a right split too even. The average distance of a share from the rating hardly changed: clearly better at North
  Bay, Hopper and Daly, **clearly worse at Durham (10.7, now 12.4 points) and Niagara (9.9, now 11.1)**, within chance elsewhere.
- **The spread** is measured with those chance errors taken out ([`experiments/split_check/`](experiments/split_check/)). The older split was too
  even. The new one is about right in Ontario and California and somewhat too spread in Houston, where only 355 of 2,156 alliances
  could be measured. On simulated matches it is 0.98.
- **Robots that score little** often come out lower than their ratings: the weakest quarter shows 34 fuel a match, the ratings from official
  scores say 49. A Claude agent looked at stills of three of the largest cases: two really scored little, one had attempts that were
  not seen. So it is a difference, not always an error. The strongest quarter is about 3% low (1 to 5%).

What each part measured in its own test beforehand:

| Part | What it measured | What did not work |
|---|---|---|
| All cameras together (on by default, Ontario layout) | Robots unseen 23% less on 12 real matches; 46 name changes repaired, 11 broken, none of those to a wrong confirmed name | One rule of nine failed, three held only in part |
| Side views of the Houston and California broadcasts (on by default) | Confirmed names +12%, unknown -32% on 17 matches | About 30 s a match, over the limit set |
| Fewer swapped names when partners cross (on by default) | 18 repaired, 1 broken on 43 matches | Wrong bumper reads still win |
| Scoring counter, version 2, and the fuel split from it (on by default) | Each robot 6.9 fuel off, before 14.0, on eight simulated matches | Worse than the old split on one of the eight; very high lobs are missed |
| The same counter for Houston and California (on by default) | 77 and 90% of attempts to the right robot, before 32 and 60% | Failed its rules narrowly; used all the same |
| Robot heading (on by default) | Two cameras within 15 degrees 94% of the time | The front is sure for 13% of robot time in Houston and less elsewhere (8% at best in the Ontario tests) |

Honest limits:

- **Identity** is the weakest part (shares in the table). The site shows no number while a name is unknown, and "confirmed"
  means by the software's own evidence. On stretches the owner judged at the provincials, the combined names were right on
  43 of 49, the reader alone on 25. On ten simulated matches the current code names robots rightly 92.9% of the time, but
  it was partly built on those matches. A new event starts weak, until its photo library has grown.
- **Seeing robots**: robots go unseen for part of every match (last column of the table), mostly behind people
  at the near rail, a hub or another robot. In checked real frames most undetected robots could not be seen at all.
- **Scoring attempts and passes**: the software does not see every one. On ten labelled matches the flight finder saw 31 of 49 pieces
  of fuel sent; 84 of 99 scoring attempts it reported were real. The scoring counter used since is closer: 3.9% below an AI count
  for eight high scorers. **Robot passes are not counted at present**, so the site shows none: on 41 clips of the
  hardest event the older way found 13 where an AI count has 312. A new pass counter finds about half of those, but in one whole
  match about a quarter of what it counted were no passes.
- **Where attempts are not or badly counted**: not at all at Cabarrus and UNC Asheville, whose broadcasts have no alliance views, nor in 23
  matches at Durham, ten at Humber and one at Half Moon Bay; there the fuel split is the older one. Where 15% or more of an alliance's fuel was
  scored while hardly any attempt was counted, the ranges are wider: 9 of 1,236 alliances at nine Ontario events.
- **Per-robot fuel** is an estimate with a range that was set on simulated matches. No real match has a true count per robot to check
  it against. Alliance totals come from the results screen after the match, which shows the official count, or from the score bar where the
  video has no such screen. Since 24 Dec 2026 95% of the alliance totals are exactly the official count, before 30%. 5.4% of the official
  count goes to no robot: human players get 3.6%, 1.6% has no source, and 0.1% is not read. At Cabarrus it is 25%, mostly given to human players.
  One match, Qualification 1 of the provincials' Science division, has no fuel per robot: its scoreboard broke.
- **Time defended** (new) comes from the same rule as close defence, which was checked on 24 stretches of video; the time
  defended itself has had no check against video.
- **Curie**'s recording weaves every frame from two moments. The code undoes that, and since 24 Dec 2026 the site has Curie's matches made that
  way: 76% of named time is confirmed, before 71%. Galileo now has the lowest share in Houston, 74%.
- **Heading**: the 3D replay turns robots by their measured angle where it is known; which side is the front
  is sure for 15% of the time in Houston and 8 to 11% elsewhere ([docs/headings.md](docs/headings.md)).
- **Coverage**: some official matches are missing. In Ontario the largest groups are McMaster's (18, of which 15 playoffs)
  and Durham's (10, mostly without a readable score bar); Houston's are held mostly for camera fits that could not be trusted.
- **Game-specific parts**: the detector, the field model and camera fit, the score-bar reader, and the flight
  and fuel logic are all built for REBUILT. These are the parts that would need redoing for another season's game.

Labels, eye checks, photo approvals and judge verdicts made by Claude agents are reported as such in these docs; they
are not person-checked. The owner's own marks are: 60 blind detector cases, 38 labelled robots, and naming differences on
review videos.

## Repository map

| Path | What it holds |
|---|---|
| [`src/frc_vision_scout/`](src/frc_vision_scout/) | The pipeline package: `overlay*` score bar, `field*` calibration, `detect*` detector, `identity*` team names (reader, matcher, grades), `view*` alliance views, `track*` tracker, `stalls` broadcast freezes, `shots*` fuel flights, `fuel*` fuel split, `render` review outputs, `dashboard_*` export, `batch` event runner, `season_queue` background queue, `tba` and `statbotics` clients, `cli` |
| [`dashboard/`](dashboard/) | The static website (HTML, CSS, JavaScript, no build step) and a local server, `server.py` |
| [`hosting/`](hosting/) | Cloudflare Worker, site build, data sync with its privacy check, the script that brings an event in from the batch machine, and the one that counts the site for the docs |
| [`experiments/replay3d/`](experiments/replay3d/) | The three.js 3D replay, developed here and copied into `dashboard/js/replay3d/` |
| [`experiments/synthetic/`](experiments/synthetic/) | Simulated matches with exact truth, and the overlay videos |
| [`experiments/sim_truth_eval/`](experiments/sim_truth_eval/) | Scores each stage against the simulated matches |
| [`experiments/split_check/`](experiments/split_check/) | Judges the fuel split between partners against official fuel counts, with the rating's noise taken out |
| [`experiments/orientation/`](experiments/orientation/) | The robot heading study |
| [`experiments/robot_types/`](experiments/robot_types/) | What kind of scoring mechanism each robot has, read from match video, for the 3D replay |
| [`experiments/review/`](experiments/review/) | A page on which a person marks blind picture cases |
| [`docs/`](docs/) | These docs, the [season queue](docs/season-queue.md), and the architecture explainer's source page |
| [`tests/`](tests/) | Tests for the pipeline (Python) and the site (`node --test`) |
| [`.claude/`](.claude/skills/) | `launch.json` (local preview servers) and `skills/` (routines for Claude Code: process a match, add an event, publish, work on the site, report results, overlay videos, simulated matches) |
| `pyproject.toml`, `uv.lock`, `.python-version` | Python 3.12 project managed with uv |

## Running it

```sh
uv sync                                                          # install the frc-vision-scout command
uv run frc-vision-scout run <match>                              # every stage for one match
uv run python -m frc_vision_scout.batch run <event> --identity   # a whole event with team names, resumable
uv run python -m frc_vision_scout.dashboard_export               # export site data
python3 dashboard/server.py                                      # site at http://127.0.0.1:8765/
```

Each step needs inputs that are not in the repository (next section). The full reference (per-match inputs, the
calibration steps, environment switches, output files, batch verdicts) is [docs/pipeline.md](docs/pipeline.md).
The site is described in [dashboard/README.md](dashboard/README.md), hosting in [hosting/README.md](hosting/README.md).

## What is not in the repository

Deliberately left out, and what you would need to supply:

| Left out | Why | To run, you need |
|---|---|---|
| Match videos | Large; they are the broadcasters' recordings | Full Field videos at 1920x1080 in `data/videos/`, or an archive folder named by `FRC_NAS_DIR`, filed by event and named by Blue Alliance match key |
| `data/` (outputs, labels, caches, exports) | Large and regenerated by the pipeline | Created as you run; per-match settings come from `batch prepare` or `frc_vision_scout.tba match-input` |
| Model weights | Large binary files | Detector weights at `data/work/models/robot_pose.pt` (trainable with `detect_train.py` from your own labelled frames); for bumper reading, the `microsoft/trocr-large-str` model in the Hugging Face cache and optionally an adapter checkpoint; for the visual matcher, its trained model, the DINOv2 base model and a photo library ([docs/pipeline.md](docs/pipeline.md#combined-naming-the-default-with---identity-since-19-dec-2026)) |
| Python environment | Machine-specific | `uv sync` (add `--extra identity` for bumper reading); `ffmpeg` for review videos |
| API keys | Secrets | A Blue Alliance read key in a git-ignored `.tba_key` file in the project root; the Cloudflare login for publishing comes from `wrangler login` |

Without detector weights nothing from detection onward runs. Without the TBA key, the batch can still run from an
existing TBA cache, but schedules and results cannot be fetched.

## Documentation

- [docs/README.md](docs/README.md): index of the docs.
- [docs/architecture.md](docs/architecture.md): stages, models, machines, site, hosting, 3D replay, lessons.
- [docs/pipeline.md](docs/pipeline.md): running reference.
- [docs/identity.md](docs/identity.md): robot identity, what is live and what is experiment.
- [docs/season-queue.md](docs/season-queue.md): whole events as a background job.
- [docs/seasons.md](docs/seasons.md): what belongs to one year's game, and how to add the next.

Related work: Team 2102's Parallax is an open-source vision scouting project in the same space.

## License

MIT. See [LICENSE](LICENSE). The robot detector depends on the Ultralytics library, which is licensed under
AGPL-3.0, so running or redistributing the pipeline with it carries that library's terms.
