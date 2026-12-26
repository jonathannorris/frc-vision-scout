# Architecture

How the system works end to end: the stages a match video goes through, the machines that run them, the website
and its hosting, the 3D replay, and what was learned along the way.

The living, illustrated version of this page is the
[architecture explainer](https://claude.ai/artifact/UjrL9TJNk6RH7gGhd6r3hW), updated after every run; its source is
[`docs/architecture/index.html`](architecture/index.html). This Markdown page is the in-repo summary, written from
that page and the code as of 23 Dec 2026. Commands and file formats are in [pipeline.md](pipeline.md); robot
identity has its own page, [identity.md](identity.md); whole events in the background are in
[season-queue.md](season-queue.md).

## The game, briefly

FRC 2026 "REBUILT" is played by two alliances (red and blue) of three robots each. Robots collect yellow foam pieces
("fuel") and send them into their alliance's hub; the hub counts each piece a moment after it goes in. A match
starts with a short autonomous period (robots run pre-written routines, no drivers), then a transition and a
driver-controlled teleop period split into shifts, in some of which only one alliance's hub is counting, and an
endgame. Human players can also throw fuel from the outpost at each end. The broadcast's score bar shows each
alliance's fuel counter, which is the one ground truth per alliance the project has for every match.

## The broadcast frame

Everything is read from the "Full Field" broadcast video. In Ontario its layout is fixed (rectangles in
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

The wide camera gives robot positions and fuel flights. The two end cameras, called the alliance views, show bumpers
closer. They are used for team names and, when switched on, to place robots the field camera has lost.

Other layouts are recognised and redrawn into this one before any stage reads a frame (`layout.py`):

| Layout | Where | What is different |
|---|---|---|
| Bar along the top of the frame | Durham's last qualification matches and playoffs | Nothing is drawn over the two alliance views, so all of them is used |
| Large score bar at the bottom, full-frame field camera | Some Durham and Humber matches | No alliance views on the full-frame ones, so few or no bumper reads |
| Houston championship composite | Houston, and the California events | Field camera on the other side of the field, blue on the left, detector weights of its own; its two side views are Ontario's alliance cameras, but cut lower down and moved during matches, so each steady stretch gets a camera of its own |
| One camera under a tall score bar | Cabarrus | No alliance views |

Videos with none of these layouts or without a score bar are set aside.

## The per-match pipeline

Each match goes through the same stages. Calibration runs before detection, because the calibration decides which
rows of the picture the detector scans. The drawing shows a run with team names on (`--identity`).

```mermaid
flowchart TD
  vid["Match video"] --> ov["Score bar: overlay.py"]
  vid --> cal["Calibration: field.py"]
  tba[("TBA cache: teams, official fuel")] --> ov
  cal -- "band rows" --> det["Detection: detect.py"]
  vid --> vw["Alliance views: views.py, identity_endview.py"]
  det -- "boxes, bumper points" --> rd["Bumper reader: identity.py"]
  vw -- "bumper close-ups" --> rd
  det --> mt["Visual matcher: identity_match.py"]
  lib[("Photo library")] --> mt
  tba -- "six scheduled teams" --> rd
  rd --> cmb["Combined naming: identity_combine.py"]
  mt --> cmb
  det --> trk["Tracking: track.py"]
  cmb -- "names as constraints" --> trk
  vw -- "positions" --> trk
  cal -- "pixel to field map" --> trk
  ov -- "match start and end, stalls" --> trk
  trk -- "six tracks" --> sh["Scoring and passes: shots.py, or view_launches.py"]
  sh -- "attempts per robot" --> fu["Fuel: fuel.py"]
  ov -- "fuel counter" --> fu
  fu --> ex["Grades and export: identity_certainty.py, dashboard_export.py"]
```

What each stage does, what it uses, and how well it measures (all figures as recorded on the architecture page; the
truth labels behind several of them were made by Claude agents from video frames, not by a person):

| Stage | In, out | Method or model | How well it measures |
|---|---|---|---|
| Score bar | video, `overlay.csv` | Hand-built: each character matched to templates cut from the broadcast's own frames; no OCR library. An unmatched character blanks the value. | 36 of 36 hand-read frames fully right on a development match. Score-bar fuel within 5 of the official total for 86 of 114 alliances at McMaster and 117 of 156 at Waterloo; the bar stops at the buzzer. |
| Calibration | video and landmarks, `calibration.json` | Fisheye camera model fitted to hub AprilTags, carpet edges, centre line, guardrails, or hand-picked points. Reused across matches when tags and picture have not moved. | Hand fits 0.7 to 0.8 px residual. Pinned automatic fits reproduce the hand fit to 0.3 px (about 0.02 ft on the floor); first fits with no anchor within 0.1 ft at three venues. |
| Detection | video, `detections.csv` | YOLO11s pose model, version 4 since 22 Dec 2026, trained here: two classes (red, blue) and a bumper-centre keypoint. Houston's layout has weights of its own. | On 372 mostly hard real frames, labelled by Claude agents: partly hidden robots found 83.3% of the time (version 3: 65.3%), clear ones 99.6 to 99.7%; 59 false boxes against 27. Over ten whole matches robots went unseen for 562 s against 777 s. It failed the false-box limit set beforehand and was adopted on the owner's 60 blind marks. Of robots without a detection in those frames, 98 were visible and 387 hidden or mostly hidden (counted with version 3). |
| Alliance views | video, `view_cameras.json`, `view_detections.csv` | Each view's camera is placed from its AprilTags, since 22 Dec 2026 also from a darkened copy and with the lens known from other events. In the Houston and California layout the two side views are placed anew for every stretch in which they stand still. Since 22 Dec every robot box in an Ontario view counts as a measurement of place and name, not only those of hidden robots. | 61 of 72 real views without a camera now get one. On 20 simulated views the floor error is 0.3 ft at the median. All cameras together, 12 real matches: robots unseen 974 to 749 s. Side views, 17 matches: confirmed names +12.4%, unknown -32.1%, about 30 s a match. |
| Bumper reader | crops, `auto_reads.json` | Where its file lies: a small network trained here (2.5 million parameters), which reads the whole bumper at once ([identity.md](identity.md#the-small-reader-experiment-106-25-dec-2026)). Otherwise TrOCR large (published) with a small adapter trained here, each number scored two ways. Both choose among the scheduled team numbers. | 243 of 249 readable moments right on a nine-match truth set (10 Dec, old scoring). The second scoring gave 5.6% more confirmed names and 19% less unknown time on 18 fresh real matches, with no wrong name confirmed. |
| Visual matcher | crops and photo library, `matcher/decision.json` | DINOv2 fine-tuned here on 83,038 images of 497 teams: which of the alliance's three robots does this one look like? | Bumper digits painted out, teams never seen in training: 97.9% per tracked robot in Ontario, 98.1% on a small Houston set. |
| Combined naming and grades | both, `identity.json`, `id_state` in the export | Rules: a confident read wins; else a clear matcher answer over the whole piece; else elimination or a vote. Every moment is graded confirmed, probable or unknown. | On 49 stretches the owner judged: 43 right, against 25 for the reader alone. On ten simulated matches the name shown is right 92.9% of the time. Shares per event: [README](../README.md#status-and-limits). |
| Tracking | detections and names, `tracks.csv` | Hand-built: short tracklets stitched into six chains by one integer program, fewer for an absent team; bumper reads weigh as evidence, and a number that moves with its robot is binding; the alliance views count as equal witnesses of place and name (`track_joint.py`); Kalman smoothing; gaps marked as estimated. Every position is moved 0.49 ft (0.15 m) away from the camera, because the detector marks the near side of a robot. | Position on twelve simulated matches: median 0.56 ft (0.17 m) off. Robots unseen for more than a second: per event in the [README](../README.md#status-and-limits). Distance travelled read about 10% low in the one test made (14 Dec). With the alliance views as witnesses (22 Dec, 12 Ontario matches not used for tuning) robots go unseen for 23% less time; on a simulated match with new movement 0.5% of the robot time is lost and no name is wrong. |
| Scoring and passes | video and tracks, `launches.csv` | Physics fit: moving yellow pixels linked into tracks, each fitted as the flight of a piece of fuel sent by a robot, thrown by a human player or leaving a hub. A scoring attempt is a piece of fuel sent at the own hub, in or not. | Sees 31 of 49 labelled pieces of fuel (63%) on ten truth-set matches; 84 of 99 reported scoring attempts (85%) are real. Against the score bar's exact counter over 727 matches (14 Dec 2026), detected attempts are 76% of counted fuel overall, and 53% where one robot scores alone (29% at 5 or more fuel a second): dense streams are undercounted most. |
| Scoring counter (on by default, `FRC_FUEL_FROM_VIEWS=0` = off) | alliance views, or the field picture in Houston and California; `view_launches.csv` | The same fit in a closer picture, where every piece may be explained only once. Version 2. | On eight real matches, one high scorer each: 3.9% below an AI count of 2,725 attempts, 8 of 8 robots within 20%. On four simulated ones 89% of attempts go to the right robot (older finder on simulated matches: 49%). In Houston and California 77 and 90% on two simulated matches; on the last 19 real ones 13% of alliances have fewer attempts than fuel scored, 10% were allowed. It missed one of its own rules in each layout. The fuel range that rests on its counts holds the true value for 94% of robots on three simulated matches kept for testing, a quarter narrower than before (docs/pipeline.md, Range). Its passes are not used. |
| Fuel | counter and scoring attempts, `robot_fuel.csv` | Statistical split fitted per match: each counter increase shared by the attempts seen in a fitted lag window. The low-high range allows for attempts that were not seen and for one robot's being seen less often than a partner's (experiment 40, 14 Dec 2026); the grade A to D says how wide that range is beside the estimate. The delay from attempt to count is fitted per match, with a spread of at least 0.4 s. | Alliance totals equal the score bar. Team fuel per match in Ontario agrees with Statbotics fuel ratings at 0.98 over 336 team-events (23 Dec 2026; the site before it 0.97). How even or spread the split is: "Where things stand". With the scoring counter's attempts, on eight simulated matches held back: 6.9 fuel off per robot, before 14.0, and the truth inside the range for 88% of robots, before 65%; on one of the eight it was worse (14.2 against 6.7). A score bar that stands still and then jumps is mended first: on 21 simulated matches with two such stops of 14 s the error per robot falls from 12.4 to 6.5 (5.8 without a stop). |
| Passes, dead time | tracks and fuel flights | Fixed rules with thresholds set by eye checks (below). | Pass rule: 35 of 40 right in a Claude eye check; robot passes are not counted at present. Dead time: 21 of 28 reported stretches real on the ten labelled matches (7 Dec, a Claude agent's look). |

Three learned models are in the pipeline: the robot detector, the bumper reader and the visual matcher. Everything else
is geometry, physics or rules, so most of what the tracker gets right or wrong comes from those three and from how well
the cameras are placed.

Records cover the match only: from the start of autonomous to the final buzzer. Where a broadcast froze and replayed, the
repeated stretch is cut out (`stalls.py`); a survey of 1,830 matches found this in 169.

### Derived measures on the site

- **Pass**: a piece of fuel not going to a hub, sent by a robot outside its own alliance zone (from its own side it is
  always a scoring attempt), starting within 4.1 ft of the robot and travelling at least 10 ft toward its own alliance wall. The 10 ft
  cut-off is a judgement. **The site shows no passes since the re-match:** the old way missed most of them (on 41 clips of the
  provincials' Technology division 13 where an AI count has 312), and the new counter is not good enough yet.
- **Dead time**: a robot counts as still when it stays within 0.5 ft for a second; dead time is still stretches of
  at least 3 s that are not while scoring or passing and not at its tower in the endgame, with the auto-teleop pause and
  frozen-video stretches left out. The season build works it out from each match's own data (`dead_time.py`), since the re-match for
  every match on the site: mean 9.5 s per robot per match (23 Dec 2026, 2,037 matches).
- **Close defence** (`defence.py`, on the site since Dec 2026): seconds of teleop a robot spends within 5 ft of an opponent on
  that opponent's side of the field, both past the neutral zone. Not counted: blocking in the neutral zone, frozen video, and a
  robot that has stayed within 1 ft for 15 seconds. A robot seen for less than 60 % of teleop has no number (1.0 % of
  robots). 10 seconds or more is "played defence". Checked blind against video by a Claude agent, no person, on 24 random
  stretches: 22 were defence (7 with doubt), 1 collecting fuel, 1 a stopped robot (such robots are left out since, by a rule set on 11 cases); of 6 robots without any,
  5 rightly, and one had blocked opponents in the neutral zone. An earlier study (6 Dec 2026, Ontario) found that in the same
  match and while the hub is active, alliances scored no differently when defended (-0.5%, range -3.6% to +2.7%); the defended
  robot sent about 6% less fuel.
- **Time defended** (`defd_s` in the season data, since 23 Dec 2026): the same seconds seen from the other robot. Two defenders at once count
  once. It has had no check against video of its own.

## Machines and data flow

Four places share the work. The Mac directs it, a Linux PC with an AMD Radeon RX 9070 XT does the heavy computing and the
GPU training, a NAS holds the videos and bulky files, and Cloudflare serves the public site. Season-wide reruns (15, 16 and
23 Dec 2026) also used rented graphics cards.

```mermaid
flowchart TD
  subgraph mac["Mac"]
    code["Code, TBA key, TBA cache"]
    dash[("data/dashboard")]
  end
  subgraph pc["Linux PC, Radeon RX 9070 XT"]
    batch["Batch runner and season queue"]
    pcdash[("Full outputs and exports")]
  end
  nas[("NAS: match videos, archives")]
  subgraph cf["Cloudflare"]
    site["Worker and static site"]
    r2[("Private bucket")]
  end
  code -- "code, weights, TBA cache over SSH" --> batch
  nas -- "videos" --> batch
  batch -- "packed events" --> nas
  batch --> pcdash
  pcdash -- "add_event.py copies meta and frames" --> dash
  dash -- "sync.py" --> r2
  code -- "wrangler deploy" --> site
```

- **Mac**: the source of truth for the code; holds The Blue Alliance key (in the git-ignored `.tba_key`), the TBA
  cache and the official results behind the EPA ratings, the published copy of every match's site data, and the deploy tools. Detector version 3
  was trained here, version 4 on the PC.
- **Linux PC with an AMD Radeon RX 9070 XT (16 GB)**: runs the batch (`frc_vision_scout.batch`): the models in one GPU
  process, the CPU stages in a pool of workers. It never needs the TBA key: it works from a copy of the cache. The
  [season queue](season-queue.md) runs whole events there in the background and steps aside for anything else.
- **NAS**: match videos in event folders named by Blue Alliance match key, datasets, archives and finished working files.
  The batch only reads the videos; the queue stores a compared archive of each finished event there.
- **Cloudflare**: the static site and a Worker in front of a private R2 bucket (below).

Development is done with Claude Code: a main session plans and checks, and sub-agents build, run and deploy. That is
why many checks in these docs are described as made by a Claude agent.

Processing time (23 Dec 2026, everything read afresh: score bar, side views, scoring attempts, robot angles):

| | Time a match |
|---|---|
| 32 mixed matches, four side by side on a rented RTX 5070 Ti | 107 s, about $0.008 |
| One match alone on that machine, Ontario | 238 s, before the speed work 307 s |
| Houston | 257 s, before 383 s |
| California | 216 s, before 320 s |
| Durham with the large bar | 216 s, before 181 s without its alliance views and scoring attempts |
| One camera (Cabarrus) | 111 s, before 130 s |

These times are from before the slowest loops of the tracker, the flight finder and the scoring counter were rewritten in Blood (23 Dec 2026,
`FRC_NATIVE`, on by default; every compared output file is the same to the byte). Those stages with the fuel split took on the home PC 41.0,
86.3 and 60.4 s on three matches and now take 14.9, 49.6 and 20.0 s. For a whole match alone that is an estimate, not a measurement: Ontario
238 to about 205 s, Houston 257 to 200 to 215 s. With four side by side the graphics card sets the pace, so it saves a few seconds at most.
Most of the re-match ran before it ([pipeline.md](pipeline.md#hot-spots-in-blood-frc_native-on-by-default)).

The target is about one match length, roughly 160 s: met with several matches side by side, not by one match alone. The largest
saving is that one pass over the video now serves the detector, the side cameras, the robots' colours and the fuel in flight; it
used to be read again for each. Tracks, names, counts and exports came out the same. The bumper reader takes most of the graphics
card's time and sets the pace. What was changed, and older timings by stage: [pipeline.md](pipeline.md#one-pass-over-the-video-and-other-time-savers-experiment-105-23-dec-2026)
and [vast-rematch.md](vast-rematch.md#time-and-cost).

## The website

The dashboard ([dashboard/README.md](../dashboard/README.md)) is static HTML, CSS and JavaScript with no build step,
reading the exported JSON. It is laid out the way scouting sites usually are: a list of events; an event page with
three tabs, one source of numbers each (every official match with its score and a replay link, untracked matches greyed;
what the video tracking saw of each robot; official ranks beside EPA ratings); a match page with playback;
team pages with each team's matches across the season; and a season ranking table that puts the tracker's
per-match averages (fuel with range, auto and teleop fuel, scoring attempts, passes, dead time, distance, top speed,
zone time) beside official ranks and EPA ratings (Statbotics' method, worked out here from the official results by `frc_vision_scout.epa`; on 11 Ontario events within about 0.01 points of Statbotics' own). A team needs at least three tracked matches to be
ranked. Team numbers named by software carry a small grey "A".

On matches with name grades a confirmed name is a filled label, a probable one an outlined label, and an unknown one shows
only the slot (R1 to B3). A robot undetected for more than a second is not drawn as if its place were known. These rules
are display only: team statistics still count a robot's whole track under one name, estimated stretches included.

The match page plays the broadcast's YouTube "Full Field" upload beside a field view. A one-line score strip under
the video comes from the score bar read at the frame shown. The field view is the 3D replay by default, with a
switch back to the 2D map.

Data files are versioned in their URLs (`?v=<export time>` or a content hash from `index.json`), so the hosted
copies can be cached for a year and a re-export is a new address. List pages load only `index.json`, the event
files and two season files (`season.json`, `season_matches.json`), never a match's full data.

A low-key "Training data: robot photos" page (linked from the footer) shows the robot photo library used by the
identity experiments. Visitors can mark photos as right, wrong or unclear; the marks stay in their browser.

## Hosting

The site is live at <https://frcscout.app>, the main address since 22 Dec 2026; the first one, `frc.jonathannorris.ca`
(4 Dec), redirects there. Details, deploy and rollback steps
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
- Size: about 2.6 GB per 1,000 matches with the downloads for each event; 5.3 GB in all on 23 Dec 2026. R2's free allowance is 10 GB; the account's match videos are far above it, so it does not limit new events.

## The 3D replay

The match page's 3D field ([explainer](https://claude.ai/artifact/AghFgbcMYTcJBcuiqyyt3w)) is developed in
[`experiments/replay3d/`](../experiments/replay3d/) and copied unchanged into `dashboard/js/replay3d/` by
`python3 dashboard/copy_replay3d.py`. It takes no new measurements: it is built in the browser from the same
`frames.json` and `meta.json` the page already loads (converted by `sitedata.js`), plus one season file of robot
types (`team_types.json`, tall or low, inferred from trench passes; 698 teams). 67 teams
are drawn from a description of their robot. Since 22 Dec 2026 others get one of six generic robots, by a kind of scoring
mechanism that a Claude agent read from match video ([`experiments/robot_types/`](../experiments/robot_types/)); no person confirmed
those readings, and uncertain robots stay plain. On 25 Dec 2026 the look was redone with the colours our Blender
simulation was fitted to (fuel, carpet, paint), shading between pieces of fuel, motion streaks and a slight lean of
the robots, and the fuel simulation was made about three times faster in Chrome with the same result to the last bit.
An experiment with the simulation in Blood (WebAssembly) was a little faster still, but most of the gain was in
the data layout, so the replay stays plain JavaScript. The self-test passes in Chrome, Firefox and Safari's engine on a
Mac; no real phone was tested. The page sends the replay whole video frames, 30 a second; since 25 Dec 2026 the replay
runs its own time on between them and draws the robots on a lightly smoothed path (positions are saved to the
centimetre), because a followed robot shook: it stood still in every other picture. The picture below is older.

![The 3D replay seen from a red driver station, Waterloo qualification 27](../experiments/replay3d/screenshots/52_station_red2_1280x720_qm27.png)

*The replay from a red driver station in a Waterloo qualification match. Robot positions and fuel flights are measured;
headings and robot types are inferred; all fuel is simulated. Older look, before 22 Dec 2026. Team numbers in this match were read by the software
and not checked by hand.*

It keeps three kinds of fact apart, and its About panel says so:

- **Measured** from the video: robot positions, detected fuel flights with their fitted start and landing points, the
  score bar, the per-robot fuel estimate.
- **Inferred** by rules: heading where no angle was measured (robots face the way they drive), scoring attempt or pass, misses (a detected scoring attempt with no
  matching count), tall or low robot.
  The direction of travel is a poor guess: at 74,537 fuel flights made while moving, the travel direction was within
  45 degrees of the direction the fuel left in only 22% of the time, which is chance (experiment 27).
  A third study (22 Dec 2026, experiment 95, [`experiments/orientation/`](../experiments/orientation/)) can measure the
  angle of the chassis from single pictures. A small network trained only on simulated matches was tested on 16 real ones:
  the field camera and an alliance camera, measured separately, are 5.3 degrees apart at the median and within 15 degrees
  89% of the time (mixed-up pairs: 37%). A square robot looks the same every quarter turn, and the front it names is not
  reliable: 57% of the fuel leaves on the described side, where chance is 25%. It has since been trained
  on pictures of 102 real teams too: 94% within 15 degrees on 12 real matches kept out. A front is shown only for 54 teams
  whose intake side Claude agents have read; in a blind test it was right in 52 of 52 pictures on which two readers agreed. That is
  about 8% of robot time. The step is on by default since 22 Dec 2026 ([headings.md](headings.md)); since 23 Dec
  2026 every match on the site has measured angles: known for 92% of tracked time, sure for 74%, with a sure front for 15% in Houston and 8 to 11% elsewhere.
- **Simulated**: all 504 pieces from the official starting layout, pick-ups, hoppers, bounces and rolls. The fuel
  is not tracked, so its motion is an illustration. The software does not see all fuel sent; counted fuel with no
  detected flight is drawn from a likely robot.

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
  Fuel tracking was slow because of one-at-a-time trajectory fits, fixed on the CPU (about three times faster with
  byte-identical output).
- **Most robots without a detection cannot be seen at all.** A better detector reaches about a fifth of them; the rest
  needs another camera, or has to be shown as not seen.
- **Drive-team shirts carry team numbers too.** 18 of the 19 wrong confident reads on the simulated matches were shirts.
  Dropping such reads failed on real video, so they are only marked as doubted.
- **Known cases flatter a fix.** Two additions to the alliance-view tracker passed on known problems and put the wrong robot
  there in 10 of 40 fresh moments. Rules are now fixed first and scored on matches nobody has looked at.
- **Without team identities, tracks swap robots,** and a robot with no reads was the cheap choice for another
  robot's track. Identity is the project's main open problem ([identity.md](identity.md)).
- **The close end-camera views read bumpers better than the field view** (about 24% of crops against under 10%),
  and at a far-camera venue they are the only source of reads.
- **Without the score bar, fuel can be estimated only roughly.** Fuel seen going into a hub tracks the official
  count, but the ratio changes from 0.9 to 2.7 between events, so alliance totals come from the results screen and the score bar.
- **Frozen video looks like stopped robots.** In 230 matches the broadcast clock stops for more than 1.3 s at some
  point; those stretches are left out of dead time.
- **Two runs on the GPU are not identical to the last digit**, so run-to-run comparisons start from the same
  detections.

## Where things stand

As of 23 Dec 2026:

- **What is on the site,** which version made each event, the shares of confirmed names and unseen time, flagged matches,
  absent robots and missing matches: the generated table in the [README](../README.md#status-and-limits). It is the only
  place that keeps them.
- **The re-match is live:** all 2,037 matches of 23 events were computed again with one set of methods and went live on 23 Dec 2026. Only
  hand entries and checked camera fits were kept. The home PC did 299 matches (North Bay, the provincials, Einstein), rented
  machines 1,738, the eight Houston divisions one to a machine. The rented machines cost about 22 US dollars between 02:20 and
  17:20, tests and transfers included ([vast-rematch.md](vast-rematch.md#fast-or-cheap-one-division-per-machine)). The code moved on during the day, so matches differ in small things: the slowest
  loops ran in Python for most of them, with the same results.
- **Added since:** 24 more matches from Durham, live the same evening (23 of them have no counted scoring attempts), and Humber's qualifications 7, 9 and 11 (24 Dec, also without). Four new events: Sacramento (California, 91 matches), UNC Asheville (North Carolina, 75 matches, 24 Dec; like Cabarrus without counted scoring attempts), Central Valley (California, 66 matches, 24 Dec) and San Francisco (California, 90 matches, 24 Dec; the lowest share of confirmed names so far, 67%, because the broadcast cuts off the near corners and people and monitors stand in front of the near side). A fifth: Utah (84 matches, 24 Dec; its scoring attempts were counted again before it went live, because the counter had taken fuel rolling over the floor for attempts). A sixth: Hemlock, a division of Michigan's state championship (96 matches, 24 Dec; one camera, so without counted scoring attempts). A seventh: the Mid-Atlantic District Championship (147 matches, 24 Dec; also one camera). It is the first event named with the short reading, photos of the whole season and the weak reads. An eighth: Tallahassee (Florida, 81 matches, live in the night to 25 Dec). A ninth: the Israel District Championship (58 of 75 matches, 25 Dec; small videos, so weaker names). A tenth: the Chesapeake District Championship (121 of 123 matches, 25 Dec). An eleventh: the Indiana State Championship (90 of 92 matches, 25 Dec; one camera, no counted attempts). A twelfth: the Southern California State Championship (126 of 135 matches, 25 Dec; four are left out because 39 to 47 seconds are missing from the event's own recording). A thirteenth: the Northern California State Championship (132 of 136 matches, 25 Dec). A fourteenth: Consumers Energy, another division of Michigan's state championship (93 of 95 matches, 25 Dec; one camera, no counted attempts). A fifteenth: DTE Energy Foundation, a third division of Michigan's state championship (94 of 95 matches, 26 Dec; one camera, no counted attempts; the first event read with the small number reader). A sixteenth: Aptiv, the fourth division of Michigan's state championship (93 of 95 matches, 26 Dec). A seventeenth: Apollo, a division of the Texas District Championship and the first event from Texas (95 matches, 26 Dec; small, blurred numbers, so more names stay open). Both have one camera and no counted attempts. An eighteenth: South Florida (all 94 matches, 26 Dec; the best names so far, 95% confirmed, and more counted attempts for each fuel than at any other event, checked by eye on three matches only). A nineteenth: Rocket City (94 of 95 matches, 26 Dec; the first event from Alabama, 94% of the names confirmed). On 26 Dec four more matches of Apollo followed (qualifications 6, 31 and 87 and playoff 1; what happened in 6 while its camera was black is not known, and neither is the autonomous period of Rocket City's qualification 11), and 21 matches of Durham and Humber lost their starting places, because their videos begin 1.9 to 4.2 seconds into the match and nobody saw where the robots stood. A twentieth event: Kentwood (Michigan, 93 of 94 matches, 26 Dec; one camera, no counted attempts, and about half of its alliance totals are a few fuel too low, because most of its videos have no results screen we can use). The same day Houston's Archimedes division was made again with a better camera model and a narrower mask for the score bar (138 matches; 7% more scoring attempts counted, fuel per team nearer to the official ratings); the other divisions follow one by one. The site has 3,981 matches of 43 events.
- **Named twice:** the first 12 matches of an event, and nearly every match in which a team had no photo yet, were named again with the photos of
  the whole event ([vast-rematch.md](vast-rematch.md#the-start-of-an-event)). For 54 matches whose photo matcher had been dropped because
  one team had no photo, confirmed names rose from 56% to 74% on average; 53 got better, one stayed the same.
  Fourteen such matches at Curie were named with both methods in its second version (24 Dec 2026).
- **What it brought:** [the table below](#what-the-re-match-brought). Unknown names did not fall,
  robot passes are not counted at present, and attempts are not counted at Cabarrus.
- **Names:** every robot has a team number given by software, and none is confirmed by a person.
- **Curie** was recorded with every frame woven from two moments (interlaced). That blurs the numbers. Since 23 Dec 2026 the pipeline
  finds and undoes this by itself, and since 24 Dec 2026 the site has all 117 Curie matches made that way: confirmed names rose from 71% to 76% of named time.
- **Absent robots** have no track or stats; those that "may not have played" are left out of averages
  ([pipeline.md](pipeline.md#when-a-robot-does-not-show-up-no-show-rule)). Since 23 Dec 2026 a robot is entered as absent only when two
  agents who do not know each other's answer both say so from stills. Ten entries of that day whose second look was not
  independent were checked again by fresh agents, on clean pictures with control matches among them: all ten stood. About 70 older
  entries rest on one agent's look. No person has checked them.
- **Why matches are missing:** 18 at McMaster, 15 of them playoffs (the reason is not recorded here); 10 at Durham, mostly without a readable
  score bar; in Houston mostly camera
  fits that could not be trusted; in California two semifinals whose camera turns away.
- **Fuel:** no real match has a true count per robot to check the split against. Three checks stand in for it, all from official counts and none a
  count by hand. (1) Correlation of the shares with an event's own rating: higher than before at 20 of 21 events and level at
  Niagara (Houston divisions 0.49 to 0.65 before, 0.61 to 0.75 now). The average distance hardly moved: better at North Bay, Hopper and Daly, worse at
  Durham (10.7, now 12.4 points) and Niagara (9.9, now 11.1). This plain comparison has a bias of its own: chance errors in the rating
  make even a perfect split look too even. (2) The spread between partners with that chance taken out
  ([`experiments/split_check/`](../experiments/split_check/), 1 is right): Houston 1.19 (1.08 to 1.29; 355 of 2,156 alliances), Ontario 1.11 (1.07 to 1.15;
  a perfect split would show about 1.1 there), California 1.01, simulated matches 0.98; the older site 0.89, 0.88 and 0.77.
  (3) Team averages against ratings from the teams' other events: the strongest quarter 3% low, the weakest 34 fuel against 49. Of three
  of the largest cases two really scored little and one had attempts that were not seen (a Claude agent's look at stills).
- **The fuel count** comes from the results screen since 24 Dec 2026 ([pipeline.md](pipeline.md#the-results-screen-frc_results_screen-on-by-default-since-dec-2026));
  1,821 matches changed. Of 4,750 alliances 95% now have exactly the official count, before 30% (Houston 99%, California 99%, North Carolina 97%, Ontario 87%:
  most of Windsor's videos end before the screen). 6 are off by more than 30, before 138 (not counted: the 10 matches whose video shows a play that was later repeated, and 2026oncmp1_qm1, whose scoreboard broke). The checks of the split below and above were made before this change.
- **Fuel that no robot gets:** 6.0% of the official count: human players 4.5%, no source 1.4%, not read 0.1%. At Cabarrus 25%.
- **Human players' throws** (24 Dec 2026): 450 matches of 24 events were counted again with the throws an alliance view shows, where the field camera
  misses them ([pipeline.md](pipeline.md)). The totals above hardly moved; 610's average at North Bay rose from 161 to 168. In 1,107 matches, most of them in Houston, no
  camera shows the throws of one or both human players. Robots' autonomous fuel is probably too high there, often by 2 to 3 each; the site says so on those matches.
- **Built, not in use:** a pass counter (off by default: right on simulated matches, finds about half of the passes at the
  hardest real event, and about a quarter of what it counts in a whole real match are no passes) and matcher-first naming (an option).

### What the re-match brought

The same 2,037 matches, before and after the re-match of 23 Dec 2026:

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
- **The spread** is measured with those chance errors taken out ([`experiments/split_check/`](../experiments/split_check/)). The older split was too
  even. The new one is about right in Ontario and California and somewhat too spread in Houston, where only 355 of 2,156 alliances
  could be measured. On simulated matches it is 0.98.
- **Robots that score little** often come out lower than their ratings: the weakest quarter shows 34 fuel a match, the ratings from official
  scores say 49. A Claude agent looked at stills of three of the largest cases: two really scored little, one had attempts that were
  not seen. So it is a difference, not always an error. The strongest quarter is about 3% low (1 to 5%).

### What each part measured in its own test

| Part | What it measured | What did not work |
|---|---|---|
| All cameras together (on by default, Ontario layout) | Robots unseen 23% less on 12 real matches; 46 name changes repaired, 11 broken, none of those to a wrong confirmed name | One rule of nine failed, three held only in part |
| Side views of the Houston and California broadcasts (on by default) | Confirmed names +12%, unknown -32% on 17 matches | About 30 s a match, over the limit set |
| Fewer swapped names when partners cross (on by default) | 18 repaired, 1 broken on 43 matches | Wrong bumper reads still win |
| Scoring counter, version 2, and the fuel split from it (on by default) | Each robot 6.9 fuel off, before 14.0, on eight simulated matches | Worse than the old split on one of the eight; very high lobs are missed |
| The same counter for Houston and California (on by default) | 77 and 90% of attempts to the right robot, before 32 and 60% | Failed its rules narrowly; used all the same |
| Robot heading (on by default) | Two cameras within 15 degrees 94% of the time | The front is sure for 13% of robot time in Houston and less elsewhere (8% at best in the Ontario tests) |
