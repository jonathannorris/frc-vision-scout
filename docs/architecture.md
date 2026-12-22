# Architecture

How the system works end to end: the stages a match video goes through, the machines that run them, the website
and its hosting, the 3D replay, and what was learned along the way.

The living, illustrated version of this page is the
[architecture explainer](https://claude.ai/artifact/UjrL9TJNk6RH7gGhd6r3hW), updated after every run; its source is
[`docs/architecture/index.html`](architecture/index.html). This Markdown page is the in-repo summary, written from
that page and the code as of 12 Dec 2026. Commands and file formats are in [pipeline.md](pipeline.md); robot
identity has its own page, [identity.md](identity.md).

## The game, briefly

FRC 2026 "REBUILT" is played by two alliances (red and blue) of three robots each. Robots collect foam balls
("fuel") and launch them into their alliance's hub; the hub counts each ball a moment after it goes in. A match
starts with a short autonomous period (robots run pre-written routines, no drivers), then a transition and a
driver-controlled teleop period split into shifts, in some of which only one alliance's hub is counting, and an
endgame. Human players can also throw fuel from the outpost at each end. The broadcast's score bar shows each
alliance's fuel counter, which is the one ground truth per alliance the project has for every match.

## The broadcast frame

Everything is read from the "Full Field" broadcast video. Its layout is fixed (rectangles in
`src/frc_vision_scout/config.py`):

```mermaid
flowchart TB
  top["Top half, rows 0-539: one wide camera on the whole field, red end on the left"]
  subgraph bottom["Bottom half, rows 545-1079"]
    direction LR
    red["Red end camera: red hub close-up"]
    blue["Blue end camera: blue hub close-up"]
  end
  bar["Score bar over the bottom half: clock, scores, fuel counters, shift, team numbers"]
  top --- bottom
  bottom --- bar
```

The wide camera is used for robot positions and ball flights. The two end cameras show bumpers closer and are used
for team-number reads. Videos without this split layout or without a score bar are set aside.

## The per-match pipeline

Each match goes through the same stages. Calibration runs before detection, because the calibration decides which
rows of the picture the detector scans.

```mermaid
flowchart TD
  vid["Match video"] --> ov["Score bar: overlay.py"]
  vid --> cal["Calibration: field.py"]
  tba[("TBA cache: teams, official fuel")] --> ov
  cal -- "band rows" --> det["Detection: detect.py"]
  det -- "boxes, bumper points" --> idf["Identity: identity.py"]
  tba -- "six scheduled teams" --> idf
  det --> trk["Tracking: track.py"]
  idf -- "auto_reads.json" --> trk
  cal -- "pixel to field map" --> trk
  ov -- "match start and end" --> trk
  trk -- "six tracks" --> sh["Shots: shots.py"]
  sh -- "launches" --> fu["Fuel: fuel.py"]
  ov -- "fuel counter" --> fu
  fu --> ex["Export: dashboard_export.py"]
```

What each stage does, what it uses, and how well it measures (all figures as recorded on the architecture page; the
truth labels behind several of them were made by Claude agents from video frames, not by a person):

| Stage | In, out | Method or model | How well it measures |
|---|---|---|---|
| Score bar | video, `overlay.csv` | Hand-built: each character matched to templates cut from the broadcast's own frames; no OCR library. An unmatched character blanks the value. | 36 of 36 hand-read frames fully right on a development match. Score-bar fuel within 5 of the official total for 86 of 114 alliances at McMaster and 117 of 156 at Waterloo; the bar stops at the buzzer. |
| Calibration | video and landmarks, `calibration.json` | Fisheye camera model fitted to hub AprilTags, carpet edges, centre line, guardrails, or hand-picked points. Reused across matches when tags and picture have not moved. | Hand fits 0.7 to 0.8 px residual. Pinned automatic fits reproduce the hand fit to 0.3 px (about 0.02 ft on the floor); first fits with no anchor within 0.1 ft at three venues. |
| Detection | video, `detections.csv` | YOLO11s pose model, version 3, trained here: two classes (red, blue) and a bumper-centre keypoint. | Recall 0.832, precision 0.856 at confidence 0.3 on three venues never trained on (143 frames, 664 robots). Of 178 moments where a robot's position was estimated, Claude agents judged 27% clearly visible, 38% partly visible and 35% hidden; corrected for the judges' errors, roughly half are truly hidden (14 Dec 2026). A detector retrained on simulated plus hard real frames found 6 points more robots at unseen venues but drew more false boxes; it is kept as a candidate, not used. |
| Identity | crops, `auto_reads.json` | TrOCR large (published) with a small adapter trained here, scoring only the six scheduled team numbers, on field and end-camera crops. | See [identity.md](identity.md): 243 of 249 readable moments right on a nine-match truth set. |
| Tracking | detections and reads, `tracks.csv` | Hand-built: short tracklets stitched into six chains by one integer program; reads are hard constraints; Kalman smoothing; gaps marked as estimated. | Position against 214 hand-marked robots: median 0.9 ft (0.27 m). On three renders of a simulated match with exact truth (14 Dec 2026): median 1.05 to 1.21 ft (0.32 to 0.37 m) over all frames, about 1.0 ft where detected and 1.8 to 2.2 ft where estimated; most of it is the detector's bumper point sitting about 1 ft too near the camera in simulation and about 0.6 ft on real video. Since 14 Dec 2026 the tracker moves every detection 0.49 ft (0.15 m) away from the camera (`FRC_POSITION_OFFSET_M`, experiment 38): the simulated median falls to 0.68 to 0.84 ft over all frames and 0.60 to 0.69 ft where detected; matches processed earlier do not have it. Distance travelled reads about 10% low. Partner swaps where paths cross are the main error. |
| Shots | video and tracks, `launches.csv` | Physics fit: moving yellow pixels linked into tracks, each fitted as a ballistic flight from a robot, a human player or a hub exit. | Sees 31 of 49 labelled launches (63%) on ten truth-set matches; 84 of 99 reported hub launches (85%) are real. The software does not see every launch. Against the score bar's exact counter over 727 matches (14 Dec 2026), detected hub launches are 76% of counted balls overall, and 53% where one robot shoots alone (29% at 5 or more balls a second): dense streams are undercounted most. |
| Fuel | counter and launches, `robot_fuel.csv` | Statistical split fitted per match: each counter increase shared by launch evidence in a fitted lag window. The low-high range allows for launches that were not seen and for one robot's launches being seen less often than a partner's (experiment 40, 14 Dec 2026); the grade A to D says how wide that range is beside the estimate. | Alliance totals equal the score bar. Team fuel per match agrees with Statbotics fuel ratings at 0.94 over 334 team-events (0.61 at the far-camera event). It squeezes teams together: weak teams get about 5 to 11 balls too many, strong teams 7 to 12 too few. |
| Passes, dead time | tracks and launches | Fixed rules with thresholds set by eye checks (below). | Pass rule: 35 of 40 right in a Claude eye check. Dead time: 21 of 28 reported stretches real on the truth set. |

Only two learned models are in the live pipeline: the robot detector and the bumper-number reader. Everything else
is geometry, physics or rules, so most of what the tracker gets right or wrong comes from those two models and from
how well the camera is fitted.

### Derived measures on the site

- **Pass**: a launch not aimed at a hub, by a robot outside its own alliance zone, starting within 4.1 ft of the
  robot and travelling at least 10 ft toward its own alliance wall. 13,321 such launches across 711 matches (as of
  6 Dec 2026). The 10 ft cut-off is a judgement. These are launches the software saw; it does not see every pass.
- **Dead time**: a robot counts as still when it stays within 0.5 ft for a second; dead time is still stretches of
  at least 3 s that are not while launching and not at its tower in the endgame, with the auto-teleop pause and
  frozen-video stretches left out (`dashboard_extras.py`). Mean 10.6 s per robot per match.
- **Close defence** (computed, not on the site's table): within 5 ft of an opponent on the opponent's side. In the
  same match and while the hub is active, alliances scored no differently when defended (-0.5%, range -3.6% to
  +2.7%); the defended robot launched about 6% less often.

## Machines and data flow

Four places share the work. The Mac directs it, a Linux PC with an AMD Radeon RX 9070 XT does the heavy computing and the GPU training, a NAS holds the
videos and bulky files, and Cloudflare serves the public site.

```mermaid
flowchart TD
  subgraph mac["Mac"]
    code["Code, TBA key, TBA cache"]
    dash[("data/dashboard")]
  end
  subgraph pc["Linux PC, Radeon RX 9070 XT"]
    batch["Batch runner"]
    pcdash[("Full outputs and exports")]
  end
  nas[("NAS: match videos, archives")]
  subgraph cf["Cloudflare"]
    site["Worker and static site"]
    r2[("Private bucket")]
  end
  code -- "code, weights, TBA cache over SSH" --> batch
  nas -- "read-only mount" --> batch
  batch --> pcdash
  pcdash -- "add_event.py copies meta and frames" --> dash
  dash -- "sync.py" --> r2
  code -- "wrangler deploy" --> site
```

- **Mac**: the source of truth for the code; holds The Blue Alliance key (in the git-ignored `.tba_key`), the TBA
  and Statbotics caches, the published copy of every match's site data, and the deploy tools. Detector version 3
  was trained here.
- **Linux PC with an AMD Radeon RX 9070 XT (16 GB)**: runs the batch (`frc_vision_scout.batch`): detection and bumper reading in one GPU
  process, the CPU stages in a pool of workers. It never needs the TBA key: it works from a copy of the cache. Full
  per-match outputs stay there; experiments that train models (bumper-reader adapter, scored-fuel detector,
  same-robot matcher) also run there.
- **NAS**: about 844 match videos in event folders named by Blue Alliance match key (65 GB, as of 4 Dec 2026),
  plus datasets, archives and finished working files. The batch only reads from it.
- **Cloudflare**: the static site and a Worker in front of a private R2 bucket (below).

Development is done with Claude Code: a main session plans and checks, and sub-agents build, run and deploy. That is
why many checks in these docs are described as made by a Claude agent.

Processing time, measured on the PC on 13 Dec 2026 with bumper reading and end views on (experiment 26): about
111 s per match as batch throughput (18 brand-new matches from all 11 events, three workers, 1,999 s in all) and
141 to 167 s for one match alone (n 3). The target is about one match length (roughly 160 s) per match. Mean stage
times in that batch: score bar 23 s, detection 21 s, bumper reading 87 s (of which its own tracker pass 20 s),
tracker 18 s, launch finder 18 s, fuel split, figures and export about 4 s. The single GPU process, which runs
detection and then bumper reading for one match at a time, was busy 97% of the run while the three CPU workers
were idle 53% of it, so it is the limit now. Against the site's stored tracks for the same 18 matches, 99.50% of
17,746 robot-seconds were within 3.3 ft (1.0 m) and no team moved. Earlier figures: the first all-events run
(4 to 6 Dec, no end-view reads) took about 80 to 90 s per match as throughput; the 9 to 10 Dec identity reruns,
with end-view reads and slower settings, took a median 356 s of stages per match ([identity.md](identity.md)).
The speed-ups since are the bumper reader (about 165 s to 61 s, n 30), the launch finder (about 115 s to 31 s with
three in flight, n 32, outputs byte-identical) and the score bar (26.8 s to 17.1 s with three in flight, n 29,
outputs byte-identical); see [pipeline.md](pipeline.md#shots-speed-settings). The batch layout is drawn in [pipeline.md](pipeline.md#running-a-whole-event).

## The website

The dashboard ([dashboard/README.md](../dashboard/README.md)) is static HTML, CSS and JavaScript with no build step,
reading the exported JSON. It is laid out the way scouting sites usually are: a list of events; an event page with
every official match, alliances, scores and a replay link (untracked matches greyed); a match page with playback;
team pages with each team's matches across the season; and a season ranking table that puts the tracker's
per-match averages (fuel with range, auto and teleop fuel, hub launches, passes, dead time, distance, top speed,
zone time) beside official ranks and Statbotics EPA ratings. A team needs at least three tracked matches to be
ranked. Team numbers named by software carry a small grey "A".

The match page plays the broadcast's YouTube "Full Field" upload beside a field view. A one-line score strip under
the video comes from the score bar read at the frame shown. The field view is the 3D replay by default, with a
switch back to the 2D map.

Data files are versioned in their URLs (`?v=<export time>` or a content hash from `index.json`), so the hosted
copies can be cached for a year and a re-export is a new address. List pages load only `index.json`, the event
files and two season files (`season.json`, `season_matches.json`), never a match's full data.

A low-key "Training data: robot photos" page (linked from the footer) shows the robot photo library used by the
identity experiments. Visitors can mark photos as right, wrong or unclear; the marks stay in their browser.

## Hosting

The site is live at <https://frcscout.app> (first deployed 4 Dec 2026 at frc.jonathannorris.ca, which now redirects there). Details, deploy and rollback steps
are in [hosting/README.md](../hosting/README.md).

```mermaid
flowchart TD
  b["Browser"] -- "page, scripts" --> assets["Static assets"]
  b -- "/data/*" --> w["Worker: worker.js"]
  w -- "request from another site" --> deny["403"]
  w --> cache{"In Cloudflare cache?"}
  cache -- "yes" --> b
  cache -- "no" --> r2[("Private R2 bucket")]
  r2 --> w
  b -.->|video| yt["YouTube embed"]
  b -.->|3D library| cdn["jsDelivr: one pinned three.js file"]
```

- **Page, styles and scripts** are static assets copied from `dashboard/` by `hosting/build.py`. The security
  headers, including the Content-Security-Policy, are taken from `dashboard/server.py`, so the local server and the
  hosted site send the same policy. It allows the page's own files, YouTube's player, and exactly one outside script
  file: three.js 0.170.0 from jsDelivr.
- **Match data** lives in a private R2 bucket with no public address. Only the Worker reads it, through a binding.
  The Worker refuses requests whose `Sec-Fetch-Site`, `Origin` or `Referer` says they come from another site, and
  keeps answers in Cloudflare's cache. This stops other sites reading or embedding the data; it does not stop
  someone fetching a data file directly, because the site itself is public.
- **Video** is never stored on Cloudflare: it is YouTube's embedded player.
- **Publishing** (`hosting/sync.py`) runs a privacy check on every file first (the TBA key, email addresses, private
  network addresses, local paths; one hit stops the run), uploads photos and match files before `index.json`, keeps
  the replaced index in a history folder, and deletes nothing unless asked. `--verify` fetches every file back
  through the site and compares.
- Size as of 14 Dec 2026: 752 matches, about 1.5 GB, inside Cloudflare's free allowances.

## The 3D replay

The match page's 3D field ([explainer](https://claude.ai/artifact/AghFgbcMYTcJBcuiqyyt3w)) is developed in
[`experiments/replay3d/`](../experiments/replay3d/) and copied unchanged into `dashboard/js/replay3d/` by
`python3 dashboard/copy_replay3d.py`. It takes no new measurements: it is built in the browser from the same
`frames.json` and `meta.json` the page already loads (converted by `sitedata.js`), plus one season file of robot
types (`team_types.json`, tall or low, inferred from trench passes).

![The 3D replay seen from a red driver station, Waterloo qualification 27](../experiments/replay3d/screenshots/52_station_red2_1280x720_qm27.png)

*The replay from a red driver station in a Waterloo qualification match. Robot positions and launches are measured;
headings and robot types are inferred; every ball is simulated. Team numbers in this match were read by the software
and not checked by hand.*

It keeps three kinds of fact apart, and its About panel says so:

- **Measured** from the video: robot positions, detected launches with their fitted launch and landing points, the
  score bar, the per-robot fuel estimate.
- **Inferred** by rules: heading (robots face the way they drive), shot or pass, misses (a detected hub shot with no
  matching count), tall or low robot.
  The heading is a guess, not a measurement. A first study (13 Dec 2026, experiment 27) found that at 74,537
  detected launches made while moving faster than 1.6 ft/s (0.5 m/s), the travel direction was within 45 degrees of
  the launch direction only 22% of the time, which is what chance gives. A geometric estimate of the chassis angle
  from the bumper outline, good to within a quarter turn, had a median error of 4 degrees on simulated video
  (n 5,934); on real video it has only been compared with 68 coarse labels made by a Claude agent. Which side of a
  robot is its front could not be found from the video. It is not in the pipeline.
  A follow-up (14 Dec 2026, experiment 30) trained the detector to mark the four bumper corners, using simulated
  matches as truth. On held-out simulated frames the corner model had a median heading error of 1.4 to 1.8 degrees
  and 89 to 92% within 10 degrees (about 8,000 robots), against 5.1 degrees and 65% for the geometric estimate on
  the same robots. On real video it is unproven: on the 68 coarse Claude-agent labels it picked the labelled option
  41% of the time, no better than assuming every robot sits square to the field (43%). The front side was
  learnable in simulation but did not carry over to a camera the model had not trained on. Real corner labels are
  what is missing. It is not in the pipeline.
- **Simulated**: all 504 balls from the official starting layout, pick-ups, hoppers, bounces and rolls. The balls
  are not tracked, so ball motion is an illustration. The software does not see every launch; counted fuel with no
  detected launch is drawn from a likely robot.

How the page and the replay stay in step: the page's player is the only clock, and the replay's own controls only
ask the page to act.

```mermaid
sequenceDiagram
  participant V as Video player
  participant P as Playback page
  participant R as 3D replay
  V->>P: current time, every frame
  P->>R: seek(seconds from match start)
  P->>R: play, pause, setRate when they change
  Note over R: draws the stored state for that time
  R->>P: onRequestPlay, onRequestSeek, onRequestRate
  P->>V: play, seek, set speed
  R->>P: onSelect(robot)
  P->>R: select(robot)
```

The replay is mounted with `clock: "host"` and its own score bar, timeline and team chips hidden until full screen.
All simulation work happens once at mount (about 0.7 s on a desktop browser), so playing, jumping or scrubbing back
all show the same state. The view falls back to the 2D map when WebGL or the three.js file is unavailable, or when a
match has no robot positions.

## Lessons learned

The architecture page keeps the full list. The ones that shaped the design:

- **An automatic camera fit can look right and be wrong.** At Waterloo, half of 18 automatic fits put the camera
  49 to 59 ft (15 to 18 m) away instead of about 85 ft (26 m), with residuals barely higher than a correct fit. Hub tags at one height
  cannot separate zoom, distance and height. Fits are now pinned to the event's trusted camera when there is one,
  checked for plausibility, and every first fit is flagged for review.
- **A broadcast that opens on the stands looked like a moved camera.** The reuse check now compares match-time
  frames.
- **The GPU is not where the remaining time is.** Detection gained most (81 s to 15.3 s per match after tuning).
  Ball tracking was slow because of one-at-a-time trajectory fits, fixed on the CPU (about three times faster with
  byte-identical output).
- **Without team identities, tracks swap robots,** and a robot with no reads was the cheap choice for another
  robot's track. Identity is the project's main open problem ([identity.md](identity.md)).
- **The close end-camera views read bumpers better than the field view** (about 24% of crops against under 10%),
  and at a far-camera venue they are the only source of reads.
- **Without the score bar, fuel can be estimated only roughly.** Launches seen going into a hub track the official
  count, but the ratio changes from 0.9 to 2.7 between events, so the score bar stays the source of alliance totals.
- **Frozen video looks like stopped robots.** In 230 matches the broadcast clock stops for more than 1.3 s at some
  point; those stretches are left out of dead time.
- **Two runs on the GPU are not identical to the last digit**, so run-to-run comparisons start from the same
  detections.

## Where things stand

As of 13 Dec 2026:

- 752 matches from 11 official in-season Ontario events are on the site, with 120 teams. 25 of them, from Durham
  and Humber, were added on 14 Dec 2026 after the software learned three more broadcast layouts (`layout.py`: a
  full-frame field camera, a large score bar, a bar squeezed along the top); each frame is redrawn into the standard
  layout before any stage reads it. 27 more are processed but held back, 26 of them because that layout gives
  almost no bumper reads. Offseason events were
  removed from the data, the site and the season totals.
- Every published match has a team number in all six slots, read by software; 325 matches are flagged for an
  identity check. No published identity has been confirmed by a person.
- In 30 matches one team is marked as did not play: it was scheduled but not on the field, so it has no track,
  launches, fuel share or stats and the match does not count in its averages. In 18 more alliances that look
  short-handed, the 20 robots without a bumper read are marked as "may not have played": the track is shown dashed
  and the numbers are left out of tables, averages and rankings until the video is checked
  ([pipeline.md](pipeline.md#when-a-robot-does-not-show-up-no-show-rule)). The checks were made by Claude agents on
  video stills (experiment 34, 14 Dec 2026).
- 11 matches of the Humber event have no tracked robot positions and are not on the site. At the Durham event 52 of 71 videos use broadcast
  layouts the software does not read, so 19 are on the site.
- Experiments not in the live pipeline: the same-robot matcher and photo library ([identity.md](identity.md)), a
  scored-fuel detector watching the hub, and changes to launch attribution and the fuel split.
- Per-robot fuel away from the development matches has no labelled shots to check it against.
