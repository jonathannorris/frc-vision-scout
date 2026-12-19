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

**See it:** the live site, [frc.jonathannorris.ca](https://frc.jonathannorris.ca), then the
[architecture explainer](https://claude.ai/artifact/UjrL9TJNk6RH7gGhd6r3hW) and the
[3D replay explainer](https://claude.ai/artifact/AghFgbcMYTcJBcuiqyyt3w). The two explainer pages are the living,
illustrated versions, updated after each run; the Markdown in [`docs/`](docs/) is the in-repo summary.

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

*Qualification 75, Ontario Provincial Championship (Technology division): the 3D replay during teleop; the match page,
the Auto tab and one robot's card (team 610: estimated fuel by period and a position heat map) on a phone; the 3D view from a driver station, from the broadcast angle with a robot selected, and
top-down during autonomous. Robot positions, launches and the score bar are measured from the video; headings and robot
types are inferred; the balls are simulated. Team numbers here were read by the software and not checked by hand.*

## Why

FRC event broadcasts are archived, and their "Full Field" layout includes one fixed wide camera on the whole field.
Much of what scouts record (where a robot drives, when it shoots, how long it sits still) is therefore in the video.
This project tests how much of that can be measured automatically, and states how well each measurement holds up.
The longer-term aim is to process matches as they arrive from an event, which means identifying robots the
software has never seen.

## What it produces

Per match:

- the score bar read for every frame: clock, period, scores, fuel counters, which hub is counting;
- six robot tracks on the field in feet (metres in the data files), with estimated stretches marked as estimates;
- a team number for each track, with a flag where the software is unsure;
- detected ball launches, with launcher, target (own hub, pass, unknown), launch and landing points;
- per-robot fuel scored, as an estimate with a low-high range; alliance totals match the score bar;
- distance, speed, zone time, passes toward the robot's own zone and dead time.

Per event and season: team rankings from per-match averages, shown beside official ranks from The Blue Alliance and
Statbotics EPA ratings.

## Where to see it

- **Live site:** [frc.jonathannorris.ca](https://frc.jonathannorris.ca). Events, match tables, team pages,
  rankings, and a match page that plays the broadcast's YouTube video beside a 3D or 2D field view of the tracked
  robots. Team numbers named by software carry a small grey "A".
- **Architecture explainer:** [claude.ai/artifact/UjrL9TJNk6RH7gGhd6r3hW](https://claude.ai/artifact/UjrL9TJNk6RH7gGhd6r3hW),
  with the run-by-run history and lessons learned. Its source is [`docs/architecture/index.html`](docs/architecture/index.html).
- **3D replay explainer:** [claude.ai/artifact/AghFgbcMYTcJBcuiqyyt3w](https://claude.ai/artifact/AghFgbcMYTcJBcuiqyyt3w).
  Its source is [`experiments/replay3d/docs/index.html`](experiments/replay3d/docs/index.html).

## How it works

Each match video goes through the same stages; a batch runner takes a whole event through them unattended.

```mermaid
flowchart TD
  v["Broadcast video"] --> sb["Score bar"]
  v --> cal["Camera fit"]
  cal --> det["Robot detector"]
  det --> rd["Bumper number reader"]
  det --> trk["Tracker"]
  rd --> trk
  trk --> sh["Launch finder"]
  sh --> fu["Fuel split"]
  sb --> fu
  fu --> ex["Export JSON"]
  ex --> site["Static site on Cloudflare"]
```

- **Score bar**: template matching of each character against templates cut from the broadcast itself.
- **Camera fit**: a fisheye camera model fitted to the hub's printed tags and the field lines, so pixels map to
  field positions.
- **Robot detector**: a YOLO11s pose model trained here on hand-labelled frames from nine venues. It finds each
  robot, its alliance colour and the centre of its bumper.
- **Bumper number reader**: a published text-recognition model (TrOCR) with a small adapter trained here. It only
  chooses among the six teams the schedule lists for the match.
- **Tracker**: joins detections into six tracks, or five when a team did not show up, with reads as constraints on
  which track is which team.
- **Launch finder**: fits moving yellow blobs as ballistic flights from a robot, a human player or a hub.
- **Fuel split**: shares each counter increase among the alliance's robots by their launches in the window before
  it.

More: [docs/architecture.md](docs/architecture.md) for the system end to end, [docs/identity.md](docs/identity.md)
for the identity work.

## Status and limits

As of 14 Dec 2026:

- It has been run on every match of 11 official in-season Ontario events: 752 matches and 120 teams on the site.
  Offseason events were removed from the data and the site.
- Every published match has a team in all six slots, read by software. In 30 matches one team is marked as did
  not play and has no track or stats. In 18 more, 20 robots are marked as "may not have played": the track is
  shown but the numbers are left out of tables, averages and rankings until the video is checked. 325 matches are
  flagged for an identity check. No published identity has been confirmed by a person.
- Processing on a Linux PC with an AMD Radeon RX 9070 XT, with bumper reading and end views on, takes about 111 s
  per match as batch throughput (18 brand-new matches, three workers, 13 Dec 2026) and 141 to 167 s for one match
  alone (n 3). The target is about one match length (roughly 160 s). The single GPU process (detection, then
  bumper reading) is now the limit. The matches on the site were processed earlier with slower settings: a median
  356 s of stages per match in the 9 to 10 Dec identity reruns. On rented NVIDIA cards, moving the tracker's
  first pass off the GPU process and running two GPU processes cut 109 s per match to 78 s with byte-identical
  outputs (18 matches, 14 Dec 2026); those switches are an experiment and are not merged.
- Training runs on that same single GPU (16 GB): the bumper reader's adapter and the same-robot matcher experiments.
  The robot detector was trained on a Mac.

Honest limits:

- **Identity** is the weakest part. Robots that are never read are named by elimination, and alliance partners can
  swap tracks where their paths cross. On a nine-match truth set labelled by a Claude agent, 243 of 249 readable
  moments were right. A same-robot appearance matcher was tested in four rounds, finished 12 Dec 2026. Used first,
  with the reader as a fallback, it matched the site's names 98.2% of the time over 158 matches while calling the
  reader on 28 of them (14 Dec 2026). Since 19 Dec 2026 `batch run --identity` names robots with the reader and the
  matcher together by default (combined naming; `--identity-mode reader` gives the reader alone), and falls back to
  the reader alone, with the reason recorded, where the matcher cannot be used (settings in
  [docs/pipeline.md](docs/pipeline.md#combined-naming-the-default-with---identity-since-19-dec-2026)). The Ontario
  championship matches on the site are named this way; the other events are still named by the reader
  ([docs/identity.md](docs/identity.md)).
- **Launches**: the software does not see every launch or every pass. On ten labelled matches it saw 31 of 49
  launches; 84 of 99 hub launches it reported were real.
- **Per-robot fuel** is an estimate with a range. It agrees with Statbotics fuel ratings at 0.94 over 334
  team-events, but squeezes teams together (weak teams credited a few balls too many, strong teams a few too few).
  There are no labelled shots away from the development matches to check it against.
  The range allows for launches the software did not see (since 14 Dec 2026): on the one simulated match with
  exact answers the true count is inside it for 6 of 6 robots, and that match was also used to set the rule.
  The matches on the site still carry the older, narrower ranges until they are processed again.
- **Coverage**: 75 of the 827 official matches at these events are not on the site. Among them, 27 Durham and
  Humber matches are processed but held back (26 use a full-frame broadcast layout that gives almost no bumper
  reads, one has a likely no-show), and 11 more from those events cannot be read at all (no score bar, or a feed
  that cuts between cameras).
- **Game-specific parts**: the detector, the field model and camera fit, the score-bar reader, and the launch and
  fuel logic are all built for REBUILT. These are the parts that would need redoing for another season's game.

Labels, eye checks, photo approvals and judge verdicts made by Claude agents are reported as such in these docs; they
are not person-checked.

## Repository map

| Path | What it holds |
|---|---|
| [`src/frc_vision_scout/`](src/frc_vision_scout/) | The pipeline package: `overlay*` score bar, `field*` calibration, `detect*` detector, `identity*` bumper reader, `track*` tracker, `shots*` launches, `fuel*` fuel split, `render` review outputs, `dashboard_*` export, `batch` event runner, `tba` and `statbotics` clients, `cli` |
| [`dashboard/`](dashboard/) | The static website (HTML, CSS, JavaScript, no build step) and a local server, `server.py` |
| [`hosting/`](hosting/) | Cloudflare Worker, site build, data sync with its privacy check, and the script that brings an event in from the batch machine |
| [`experiments/replay3d/`](experiments/replay3d/) | The three.js 3D replay, developed here and copied into `dashboard/js/replay3d/` |
| [`docs/`](docs/) | These docs, and the architecture explainer's source page |
| `.claude/` | `launch.json` (local preview servers) and `skills/` (project routines for Claude Code) |
| `pyproject.toml`, `uv.lock`, `.python-version` | Python 3.12 project managed with uv |

## Running it

```sh
uv sync                                               # install the frc-vision-scout command
uv run frc-vision-scout run <match>                   # every stage for one match
uv run python -m frc_vision_scout.batch run <event>   # a whole event, resumable
uv run python -m frc_vision_scout.dashboard_export    # export site data
python3 dashboard/server.py                           # site at http://127.0.0.1:8765/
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
| Model weights | Large binary files | Detector weights at `data/work/models/robot_pose.pt` (trainable with `detect_train.py` from your own labelled frames); for bumper reading, the `microsoft/trocr-large-str` model in the Hugging Face cache and optionally an adapter checkpoint |
| Python environment | Machine-specific | `uv sync` (add `--extra identity` for bumper reading); `ffmpeg` for review videos |
| API keys | Secrets | A Blue Alliance read key in a git-ignored `.tba_key` file in the project root; the Cloudflare login for publishing comes from `wrangler login` |

Without detector weights nothing from detection onward runs. Without the TBA key, the batch can still run from an
existing TBA cache, but schedules and results cannot be fetched.

## Documentation

- [docs/README.md](docs/README.md): index of the docs.
- [docs/architecture.md](docs/architecture.md): stages, models, machines, site, hosting, 3D replay, lessons.
- [docs/pipeline.md](docs/pipeline.md): running reference.
- [docs/identity.md](docs/identity.md): robot identity, what is live and what is experiment.

Related work: Team 2102's Parallax is an open-source vision scouting project in the same space.

## License

MIT. See [LICENSE](LICENSE). The robot detector depends on the Ultralytics library, which is licensed under
AGPL-3.0, so running or redistributing the pipeline with it carries that library's terms.
