# frc-vision-scout

> [!WARNING]
> This project is very much a work in progress: results, data formats and code change often, and nothing here is
> stable. So far it has only been built and measured on the 2026 game (REBUILT), and it will probably be tested
> against other seasons' games.
>
> All of the code in this repository is 100% AI generated.

Scouting data from FIRST Robotics Competition broadcast video. The software watches the "Full Field" match videos of
the 2026 game, REBUILT, and works out where each of the six robots went, which team each robot is, when it launched
fuel, and roughly how much fuel each robot scored. It publishes the results to a static website with a match player,
a field view synced to the video, a 3D replay and season-wide team rankings.

**See it:** the live site, [frcscout.app](https://frcscout.app), then the
[architecture explainer](https://claude.ai/artifact/UjrL9TJNk6RH7gGhd6r3hW) and the other pages under
[Where to see it](#where-to-see-it). The explainer is the living, illustrated version, updated after each run; the
Markdown in [`docs/`](docs/) is the in-repo summary.

<p align="center">
  <img src="docs/images/replay.gif" width="640" alt="Animation: six seconds of teleop in the 3D replay, broadcast view, with robots driving and balls flying into the blue hub while the score bar counts up">
</p>
<p align="center">
  <img src="docs/images/site-match-phone.jpg" width="240" alt="The match page on a phone: header, final score, the broadcast video paused mid-match and the 3D field view under it">
  <img src="docs/images/site-auto-phone.jpg" width="240" alt="The Auto tab on a phone: each robot's autonomous path on the 2D field map, with start points, shooting marks and a key">
  <img src="docs/images/site-robot-610-phone.jpg" width="240" alt="Team 610's card on the Robots tab: estimated fuel scored with its range, distance, speed, estimated fuel by period, time by zone and a heat map of where the robot spent the match">
</p>
<p align="center">
  <img src="docs/images/3d-red2-station-teleop.jpg" width="32%" alt="3D replay from the Red 2 driver station during teleop, balls arcing into the red hub">
  <img src="docs/images/3d-broadcast-robot-selected.jpg" width="32%" alt="3D replay from the broadcast angle with one blue robot selected and its card showing model, speed and estimated fuel scored">
  <img src="docs/images/3d-topdown-auto.jpg" width="32%" alt="3D replay seen top-down during autonomous, robots collecting balls from the neutral zone">
</p>

*Qualification 75, Ontario provincials (Technology division): the 3D replay during teleop; the match page, the Auto tab
and one robot's card (team 610) on a phone; the 3D view from a driver station, from the broadcast angle with a robot
selected, and top-down during autonomous. Robot positions, launches and the score bar are measured from the video;
headings and robot types are inferred; the balls are simulated. Team numbers here were read by the software and not
checked by hand.*

*All seven pictures are from 12 Dec 2026 and show an older look. Since then the 3D field and robots were redrawn (22 Dec),
names carry a certainty mark and a robot the cameras have lost is no longer drawn as if it were known (both 19 Dec). This
match was processed again too, so the numbers on the card differ from the site's.*

## Why

FRC event broadcasts are archived, and their "Full Field" layout includes one fixed wide camera on the whole field.
Much of what scouts record (where a robot drives, when it shoots, how long it sits still) is therefore in the video.
This project tests how much of that can be measured automatically, and states how well each measurement holds up.
The longer-term aim is to process matches as they arrive from an event, which means identifying robots the
software has never seen.

## What it produces

Per match:

- the score bar read for every frame: clock, period, scores, fuel counters, which hub is counting;
- six robot tracks on the field in feet (metres in the data files), with estimated stretches marked and longer gaps
  shown as "not seen";
- a team number for each track, graded confirmed, probable or unknown moment by moment on the matches processed since
  19 Dec 2026, with a flag where the match needs a check;
- detected ball launches, with launcher, target (own hub, pass, unknown), launch and landing points;
- per-robot fuel scored, as an estimate with a low-high range; alliance totals match the score bar;
- distance, speed in ft/s, zone time, passes toward the robot's own zone and dead time.

Records cover the match only, from the start of autonomous to the final buzzer.

Per event and season: team rankings from per-match averages, shown beside official ranks from The Blue Alliance and
Statbotics EPA ratings.

## Where to see it

- **Live site:** [frcscout.app](https://frcscout.app) (the older address `frc.jonathannorris.ca` redirects there).
  Events, match tables, team pages, rankings, and a match page that plays the broadcast's YouTube video beside a 3D or
  2D field view of the tracked robots. Team numbers named by software carry a small grey "A".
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
  trk --> sh["Launch finder"]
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
  and the position of some robots the field camera has lost. The season queue uses them for positions; in the plain batch
  that part is an option.
- **Bumper reader**: a published text-recognition model (TrOCR) with a small adapter trained here. It only chooses
  among the six teams the schedule lists for the match.
- **Visual matcher**: an image model fine-tuned here that names a robot by its looks, from photos of it in other matches.
  The two are combined; where a team has no photo yet, the reader works alone.
- **Tracker**: joins detections into six tracks, or fewer when a team did not show up, with the names as constraints on
  which track is which team.
- **Launch finder**: fits moving yellow blobs as ballistic flights from a robot, a human player or a hub.
- **Fuel split**: shares each counter increase among the alliance's robots by their launches in the window before
  it.

More: [docs/architecture.md](docs/architecture.md) for the system end to end, [docs/identity.md](docs/identity.md)
for the identity work, [docs/season-queue.md](docs/season-queue.md) for running whole events in the background.

## Status and limits

As of 22 Dec 2026 the site has 1,967 matches, 745 teams and 22 official in-season events:

| Events | On the site | Made with |
|---|---|---|
| Niagara | 69 of 69 matches | Detector version 3, combined naming, alliance views, name grades |
| Half Moon Bay (California), Cabarrus (North Carolina) | 66 of 67, 71 of 71 | Houston weights at Half Moon Bay, version 3 at Cabarrus; combined naming, name grades; no usable alliance views |
| Ontario provincials, North Bay, Waterloo | 222 of 231, 61 of 65, 78 of 78 | Version 3; combined naming where it was possible, alliance views, name grades (6 Waterloo and, for the views, 4 provincials matches are older) |
| Durham, Georgian, Humber, McMaster, Windsor | 322 of 384 | Version 3; the bumper reader alone, no alliance-view positions, no name grades |
| Houston championship, nine fields | 1,078 of 1,135 | Houston weights; the bumper reader alone, no name grades |

**Most of the site is therefore older than the code.** No match on it was made with detector version 4 or the newest
bumper scoring, both of 22 Dec 2026. The Ontario events are being run again in the background.

- Every robot has a team number, given by software; no person has confirmed them. 721 matches are flagged for a check
  of the names. Robots that did not play (69, in 66 matches) have no track or stats. Another 33 robots in 31 matches "may
  not have played": their numbers are left out of tables, averages and rankings.
- One match takes about 2.5 minutes in the background queue on a Linux PC with an AMD Radeon RX 9070 XT (Niagara,
  22 Dec 2026). The target is about one match length, roughly 160 s.

Honest limits:

- **Identity** is the weakest part. Over the 561 matches with grades, 68% of named time is confirmed, 20% probable and
  12% unknown; the site shows no number while a name is unknown. "Confirmed" means by the software's own evidence. On
  stretches the owner judged at the provincials, the combined names were right on 43 of 49, the reader alone on 25. On ten
  simulated matches the current code names robots rightly 92.9% of the time, but it was partly built on those matches. A
  new event starts weak, until its photo library has grown.
- **Seeing robots**: a robot goes unseen for 9.4% of the time at Niagara, 14.6% at Half Moon Bay and 7.7% at Cabarrus,
  mostly behind people at the near rail, a hub or another robot. In checked real frames most undetected robots could not
  be seen at all.
- **Launches**: the software does not see every launch or every pass. On ten labelled matches it saw 31 of 49 launches;
  84 of 99 hub launches it reported were real. A second counter in the alliance views finds far more, but fast shooters
  still come out about a fifth short on real video, so it is switched off.
- **Per-robot fuel** is an estimate with a range; alliance totals come from the score bar. It agrees with Statbotics fuel
  ratings at 0.94 over 334 team-events, but squeezes teams together (weak teams credited a few balls too many, strong teams
  a few too few). No real match has a true count per robot to check it against; the range was set on one simulated match.
- **Heading** is not measured on the site: the 3D replay turns robots the way they drive and shoot. A study read the angle
  of the chassis from single pictures (two cameras agree within 15 degrees 89% of the time on 16 real matches). It is not in
  the pipeline, and which side is the front is not reliable.
- **Coverage**: 133 of the 2,100 official matches at these events are missing: 75 in Ontario (34 of them at Durham, where
  many videos give almost no bumper reads or have no score bar), 57 in Houston, mostly for camera fits that could not be
  trusted, and one at Half Moon Bay. Passes and dead time cover 727 Ontario matches only.
- **Game-specific parts**: the detector, the field model and camera fit, the score-bar reader, and the launch and
  fuel logic are all built for REBUILT. These are the parts that would need redoing for another season's game.

Labels, eye checks, photo approvals and judge verdicts made by Claude agents are reported as such in these docs; they
are not person-checked. The owner's own marks are: 60 blind detector cases, 38 labelled robots, and naming differences on
review videos.

## Repository map

| Path | What it holds |
|---|---|
| [`src/frc_vision_scout/`](src/frc_vision_scout/) | The pipeline package: `overlay*` score bar, `field*` calibration, `detect*` detector, `identity*` team names (reader, matcher, grades), `view*` alliance views, `track*` tracker, `stalls` broadcast freezes, `shots*` launches, `fuel*` fuel split, `render` review outputs, `dashboard_*` export, `batch` event runner, `season_queue` background queue, `tba` and `statbotics` clients, `cli` |
| [`dashboard/`](dashboard/) | The static website (HTML, CSS, JavaScript, no build step) and a local server, `server.py` |
| [`hosting/`](hosting/) | Cloudflare Worker, site build, data sync with its privacy check, and the script that brings an event in from the batch machine |
| [`experiments/replay3d/`](experiments/replay3d/) | The three.js 3D replay, developed here and copied into `dashboard/js/replay3d/` |
| [`experiments/synthetic/`](experiments/synthetic/) | Simulated matches with exact truth, and the overlay videos |
| [`experiments/sim_truth_eval/`](experiments/sim_truth_eval/) | Scores each stage against the simulated matches |
| [`experiments/orientation/`](experiments/orientation/) | The robot heading study |
| [`experiments/robot_types/`](experiments/robot_types/) | What kind of shooter each robot has, read from match video, for the 3D replay |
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

Related work: Team 2102's Parallax is an open-source vision scouting project in the same space.

## License

MIT. See [LICENSE](LICENSE). The robot detector depends on the Ultralytics library, which is licensed under
AGPL-3.0, so running or redistributing the pipeline with it carries that library's terms.
