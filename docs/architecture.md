# Architecture

How the system works end to end: the stages a match video goes through, the machines that run them, the website
and its hosting, the 3D replay, and what was learned along the way.

The living, illustrated version of this page is the
[architecture explainer](https://claude.ai/artifact/UjrL9TJNk6RH7gGhd6r3hW), updated after every run; its source is
[`docs/architecture/index.html`](architecture/index.html). This Markdown page is the in-repo summary, written from
that page and the code as of 27 Dec 2026. Commands and file formats are in [pipeline.md](pipeline.md); robot
identity has its own page, [identity.md](identity.md); whole events in the background are in
[season-queue.md](season-queue.md); what belongs to one year's game is in [seasons.md](seasons.md).

## The game, briefly

FRC 2026 "REBUILT" is played by two alliances (red and blue) of three robots each. Robots collect yellow foam pieces
("fuel") and send them into their alliance's hub; the hub counts each piece a moment after it goes in. A match
starts with a short autonomous period (robots run pre-written routines, no drivers), then a transition and a
driver-controlled teleop period split into shifts, in some of which only one alliance's hub is counting, and an
endgame. Human players can also throw fuel from the outpost at each end. The broadcast's score bar shows each
alliance's fuel counter. Together with the results screen after the match it is the one ground truth per alliance the project has.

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
closer. They are used for team names, for the count of scoring attempts, and as measurements of place beside the field camera.

Other layouts are recognised and redrawn into this one before any stage reads a frame (`layout.py`; the list with its names is in
[pipeline.md](pipeline.md#the-layouts-that-are-known)):

| Layout | Where | What is different |
|---|---|---|
| Bar along the top of the frame | Durham's last qualification matches and playoffs | Nothing is drawn over the two alliance views, so all of them is used |
| One field camera over the whole frame, small or large score bar | Some Durham and Humber matches, Kentwood | No alliance views, so fewer bumper reads and no counted scoring attempts |
| Houston championship composite | Houston, the California events, Utah, Israel, Tallahassee, South Florida, Rocket City, Green Country, New York Tech Valley, Greater Pittsburgh, Minnesota 10,000 Lakes, Midwest, Orlando, Oklahoma, Silicon Valley, Pikes Peak, Greater Boston, Finger Lakes, Smoky Mountains, Iowa, URI, Minnesota Bluff Country, Central Illinois, Hudson Valley, Northern Lights, Minnesota North Star, Minnesota Granite City, Bayou, Canadian Pacific, Orange County, San Diego, Contra Costa, Ventura County, Denver, North Shore, Heartland, WPI, East Bay, Minuteman, Idaho, Arizona North, Glendale, Las Vegas, Buckeye, Pine Tree, Greater Kansas City, New York City, Miami Valley, Long Island (from qualification 29 on) and Western NE (without its side views) | Field camera on the other side of the field, blue on the left, detector weights of its own; its two side views are Ontario's alliance cameras, but cut lower down and moved during matches, so each steady stretch gets a camera of its own. How they are cut differs from event to event, so it has to be measured for each event |
| Houston's screen from the other side, with raised side views | Haliç, Avrasya, Ankara and Başkent | Small score bar on top, red on the left, detector version 4; Houston's detector weights at Başkent. Each side view looks down on one half of the field from a corner; they are not used yet. Scoring attempts are counted in the field camera from Başkent on; the three earlier events were made before that. The results screen is in Turkish |
| Houston's screen with the red alliance on the left | St. Louis | Small score bar on top, detector version 4. The two alliance views show the bumpers at their own height; they are used for names and places, but scoring attempts are not counted |
| Field camera under a large bar, alliance views below it | UNH | Blue on the left, detector version 4. The two alliance views show the bumpers at their own height; they are used for names and places, but scoring attempts are not counted |
| Field camera with a small bar, set 32 rows lower than Houston's | Hartford | Blue on the left, detector version 4. The alliance views begin lower too and show the bumpers at their own height; they are used for names and places, but scoring attempts are not counted |
| Alliance views above the field | Chesapeake | The same two cameras as in Ontario, cut to their upper part. They are put back where Ontario has them |
| One field camera under a tall score bar | Cabarrus, UNC Asheville, Mid-Atlantic, Indiana, Apollo, Ferris State, Mt Pleasant, Wayne State, Saline, Kearsley, Columbus, Lakeland, Midland, Monterrey, SunDome, Lake City, Lafayette, Chelsea, Bethesda, Sammamish, Mount Olive, Berrien Springs, Belleville, Granite State, Glen Allen, Alexandria, Appleton, Escanaba, Hatboro-Horsham, Wake County 1, Oregon State Fair, West Michigan, Centennial, Elon University, Mercury, Seven Rivers, Wilsonville, UNC Pembroke, Blacksburg, Fenton, Mason, Woodhaven, Lakeview, Battle Creek, Jackson at Columbia, Muskegon, Milford, Livonia, Seneca, Bensalem, Farmersville, Waco, Space City 1, Manor, Wake County 2, Severn MD, Pasadena MD, Chesapeake VA, Richland, the Houston district event, FIRST North Carolina State Championship, FIM District LSSU Event, FIM District Traverse City Event, WIN District Mukwonago Event, FIRST Wisconsin State Championship, FMA District Montgomery Event and four Michigan divisions; Aerospace Valley, Brazil, Auburn, Glacier Peak, Robbinsville, NE District Waterbury Event and CA District Los Angeles Event with a small bar | No alliance views are used. Scoring attempts are counted at the Houston district event, whose large bar stands above the field ([which screens are counted](pipeline.md)); the other events have no count. Some show the field in fewer rows |

Videos with none of these layouts or without a score bar are set aside. A video of 1280 x 720 is enlarged as it is opened, and a picture
woven from two moments (interlaced) is taken apart, so every later stage sees the same kind of frame.

## The per-match pipeline

Each match goes through the same stages. The score bar and the calibration come first: the bar says when the match runs, and the
calibration decides which rows of the picture the detector scans. The drawing shows a match in the season queue, with team names on.

```mermaid
flowchart TD
  vid["Match video"] --> ov["Score bar: overlay.py"]
  vid --> cal["Calibration: field.py"]
  tba[("Blue Alliance cache: teams, results")] --> rd
  ov -- "start and end" --> det
  cal -- "rows to scan" --> det
  subgraph pass["One reading of the video: one_pass.py"]
    det["Robot detection: detect.py"]
    vw["Alliance views: views.py"]
    crops["Bumper crops, robot pictures: kept_crops.py"]
    fuelsearch["Search for moving fuel: view_balls.py"]
    look["Looks for the headings: headings.py"]
    det --> crops
    det --> look
    vw --> crops
  end
  crops --> rd["Bumper reader: identity_small.py"]
  crops --> mt["Visual matcher: identity_match.py"]
  lib[("Photo library")] --> mt
  rd --> cmb["Combined naming: identity_combine.py"]
  mt --> cmb
  cmb -- "names as evidence" --> trk["Tracking: track.py"]
  pass -- "boxes and places" --> trk
  trk -- "six tracks" --> sh["Scoring attempts: view_launches.py, shots.py"]
  fuelsearch --> sh
  sh -- "attempts per robot" --> fu["Fuel: fuel.py"]
  ov -- "fuel count" --> fu
  fu --> ex["Grades, headings, export"]
```

**One reading of the video.** The detector's pass hands its frames on, so the alliance views, the crops for the reader and the matcher,
the search for fuel, the robots' colours and the looks for the headings all come from the same decoding. Helper threads do that work a few
batches behind the detector. The season queue switches it on (`FRC_ONE_PASS`, with `FRC_KEEP_SIGHTINGS` for the fuel and
`FRC_KEEP_CROPS` for the crops); a plain `batch run` still reads the video once for each stage. A part that fails is left to its own stage, and the results are the same
either way ([pipeline.md](pipeline.md#one-pass-over-the-video-and-other-time-savers-experiment-105-23-dec-2026)). The score bar has a
pass of its own: `ffmpeg` decodes only the rows of the bar, beside the detections.

**Two streams on the card.** While the matches of one group are named, a second process detects the next ones
([season-queue.md](season-queue.md)).

**Compiled parts.** The slowest loops are written in [Blood](https://blood-lang.org) (version 0.0.24, `native_src/`): joining track pieces, fitting
flights, the search for fuel, reading the score bar. They replaced Python and NumPy loops, some OpenCV work and, for the large joining
problems, nearly always the general solver HiGHS. The Python code stays as the reference and takes over when a library is missing (`FRC_NATIVE=off` = Python only).

What each stage does, what it uses, and how well it measures (all figures as recorded on the architecture page; the
truth labels behind several of them were made by Claude agents from video frames, not by a person):

| Stage | In, out | Method or model | How well it measures |
|---|---|---|---|
| Score bar | video, `overlay.csv` | Hand-built: each character matched to templates cut from the broadcast's own frames; no OCR library. An unmatched character blanks the value. Where the bar shows no shift, it comes from the match clock. After the match the results screen gives the official fuel count (`results_screen.py`). | 36 of 36 hand-read frames fully right on a development match. Score-bar fuel within 5 of the official total for 86 of 114 alliances at McMaster and 117 of 156 at Waterloo, because the bar stops at the buzzer. With the results screen 95.6% of the site's alliance totals are exactly the official count. |
| Calibration | video and landmarks, `calibration.json` | Fisheye camera model fitted to hub AprilTags, carpet edges, centre line, guardrails, or hand-picked points. Reused across matches when tags and picture have not moved. Every new fit is checked at the alliance walls, in inches on the floor: a pair of wall tags more than 6 in off refuses it, 4 to 6 in asks for a look (`wall_plates.py`). After detection the robots are a second check: a fit that puts them where robots cannot be stops the match. | Hand fits 0.7 to 0.8 px residual. Pinned automatic fits reproduce the hand fit to 0.3 px (about 0.02 ft on the floor); first fits with no anchor within 0.1 ft at three venues. Wall check, on fits of the Houston championship not used to set it: of 334 that were more than 6 in off near a wall, 212 are refused, 117 named for a look, 5 pass. |
| Detection | video, `detections.csv` | YOLO11s pose model, version 4 since 22 Dec 2026, trained here: two classes (red, blue) and a bumper-centre keypoint. Houston's layout has weights of its own. | On 372 mostly hard real frames, labelled by Claude agents: partly hidden robots found 83.3% of the time (version 3: 65.3%), clear ones 99.6 to 99.7%; 59 false boxes against 27. Over ten whole matches robots went unseen for 562 s against 777 s. It failed the false-box limit set beforehand and was adopted on the owner's 60 blind marks. Of robots without a detection in those frames, 98 were visible and 387 hidden or mostly hidden (counted with version 3). |
| Alliance views | video, `view_cameras.json`, `view_detections.csv` | Each view's camera is placed from its AprilTags, also from a darkened copy and with the lens known from other events. Where an event's cameras stand in one place, one or two readable tags are enough. In the Houston layout the two side views are placed anew for every stretch in which they stand still; the queue does not start an event whose views have not been measured. Every robot box in an Ontario view counts as a measurement of place and name, not only those of hidden robots. | 61 of 72 real views without a camera now get one. On 20 simulated views the floor error is 0.3 ft at the median. All cameras together, 12 real matches: robots unseen 974 to 749 s. Side views, 17 matches: confirmed names +12.4%, unknown -32.1%, about 30 s a match. |
| Bumper reader | crops, `auto_reads.json` | The default where its file lies: a small network trained here (2.5 million parameters), which reads the whole bumper at once ([identity.md](identity.md#the-small-reader-experiment-106-25-dec-2026)). Otherwise TrOCR large (published) with a small adapter trained here, each number scored two ways. Both choose among the scheduled team numbers. Weak reads that agree count together; one lone read against the rest does not count (small reader). | Small reader against the large one, 120 matches drawn at random: 92.1% of robot time confirmed, before 90.1%; 2 of 1,927 confirmed moments that could be read by eye were wrong, before 2 of 1,891; its probable names are wrong more often, 4.0% against 1.9%. The large one: 243 of 249 readable moments right on a nine-match truth set (10 Dec, old scoring). The second scoring gave 5.6% more confirmed names and 19% less unknown time on 18 fresh real matches, with no wrong name confirmed. |
| Visual matcher | crops and photo library, `matcher/decision.json` | DINOv2 fine-tuned here on 83,031 images of 497 teams: which of the alliance's three robots does this one look like? A robot without a photo no longer stops it: its partners are named all the same, and photos of the season's other events help until there are own ones. | Bumper digits painted out, teams never seen in training: 97.9% per tracked robot in Ontario, 98.1% on a small Houston set. |
| Combined naming and grades | both, `identity.json`, `id_state` in the export | Rules: a confident read wins; else a clear matcher answer over the whole piece; else elimination or a vote. Every moment is graded confirmed, probable or unknown. | On 49 stretches the owner judged: 43 right, against 25 for the reader alone. On ten simulated matches the name shown is right 92.9% of the time. Shares per event: [status page](status.md). |
| Tracking | detections and names, `tracks.csv` | Hand-built: short tracklets stitched into six chains by one integer program, fewer for a team that was absent or stood hidden all match; bumper reads weigh as evidence, and a number that moves with its robot is binding; the alliance views count as equal witnesses of place and name (`track_joint.py`); Kalman smoothing; gaps marked as estimated. Every position is moved 0.49 ft (0.15 m) away from the camera, because the detector marks the near side of a robot. | Position on twelve simulated matches: median 0.56 ft (0.17 m) off. Robots unseen for more than a second: per event in the [status page](status.md). Distance travelled read about 10% low in the one test made (14 Dec). With the alliance views as witnesses (22 Dec, 12 Ontario matches not used for tuning) robots go unseen for 23% less time; on a simulated match with new movement 0.5% of the robot time is lost and no name is wrong. |
| Scoring and passes | video and tracks, `launches.csv` | Physics fit: moving yellow pixels linked into tracks, each fitted as the flight of a piece of fuel sent by a robot, thrown by a human player or leaving a hub. A scoring attempt is a piece of fuel sent at the own hub, in or not. | Sees 31 of 49 labelled pieces of fuel (63%) on ten truth-set matches; 84 of 99 reported scoring attempts (85%) are real. Against the score bar's exact counter over 727 matches (14 Dec 2026), detected attempts are 76% of counted fuel overall, and 53% where one robot scores alone (29% at 5 or more fuel a second): dense streams are undercounted most. |
| Scoring counter (on by default, `FRC_FUEL_FROM_VIEWS=0` = off) | alliance views, or the field picture in the Houston layout; `view_launches.csv` | The same fit in a closer picture, where every piece may be explained only once. Version 2. Fuel rolling over the floor or tumbling in a robot is left out. | On eight real matches, one high scorer each: 3.9% below an AI count of 2,725 attempts, 8 of 8 robots within 20%. On four simulated ones 89% of attempts go to the right robot (older finder on simulated matches: 49%). In Houston and California 77 and 90% on two simulated matches; on the last 19 real ones 13% of alliances have fewer attempts than fuel scored, 10% were allowed. It missed one of its own rules in each layout. The fuel range that rests on its counts holds the true value for 94% of robots on three simulated matches kept for testing, a quarter narrower than before (docs/pipeline.md, Range). Its passes are not used. |
| Fuel | fuel count and scoring attempts, `robot_fuel.csv` | Statistical split fitted per match: each counter increase shared by the attempts seen in a fitted lag window. The low-high range allows for attempts that were not seen and for one robot's being seen less often than a partner's (experiment 40, 14 Dec 2026); the grade A to D says how wide that range is beside the estimate. The delay from attempt to count is fitted per match, with a spread of at least 0.4 s. Fuel that no robot's attempt explains goes to the human player whose throw was seen, else to nobody. | Alliance totals equal the results screen, or the score bar where there is none. Team fuel per match in Ontario agrees with Statbotics fuel ratings at 0.98 over 336 team-events (23 Dec 2026; the site before it 0.97). How even or spread the split is: "Where things stand". With the scoring counter's attempts, on eight simulated matches held back: 6.9 fuel off per robot, before 14.0, and the truth inside the range for 88% of robots, before 65%; on one of the eight it was worse (14.2 against 6.7). A score bar that stands still and then jumps is mended first: on 21 simulated matches with two such stops of 14 s the error per robot falls from 12.4 to 6.5 (5.8 without a stop). |
| Passes, dead time | tracks and fuel flights | Fixed rules with thresholds set by eye checks (below). | Pass rule: 35 of 40 right in a Claude eye check; robot passes are not counted at present. Dead time: 21 of 28 reported stretches real on the ten labelled matches (7 Dec, a Claude agent's look). |

Three learned models carry the results: the robot detector, the bumper reader and the visual matcher. A fourth, small one gives the
robots' headings, which only the 3D replay shows. Everything else is geometry, physics or rules, so most of what the tracker gets right or
wrong comes from the first three and from how well the cameras are placed.

Records cover the match only: from the start of autonomous to the final buzzer.

### What the broadcast did not show

A match on video has holes, and the software says so instead of filling them. Details: [pipeline.md](pipeline.md#broadcast-stalls-frc_stall_cut-on-by-default-since-21-dec-2026).

| What happens | What the software does |
|---|---|
| The broadcast froze and played a stretch again | The repeated stretch is cut out (`stalls.py`); a survey of 1,830 matches found this in 169 |
| Only the score graphic hung, then jumped | The fuel of the jump goes to the attempts made meanwhile (`standstill.py`) |
| Seconds are missing from the recording | They are named, and the fuel scored in them goes to no robot (`clock_gap.py`) |
| The picture is black, broken or of something else | Entered by hand. No places, speeds or attempts from it |
| The start was not shown, or the video begins late | No starting place |
| A robot's first place is on the other alliance's half | No starting place |
| More than half of a part (auto, a shift, the end game) was not shown | That part is "not known", never 0, and enters no average (`not_shown.py`) |
| The field camera was moved or turned during the match | The pictures are laid back onto the usual one before measuring; the page still draws on the original video |
| The broadcast changes its layout during the match | A warning where a camera is fitted anew; the change is then entered by hand (`layout_change.py`) |
| A robot is out of sight for more than a second | Shown as "not seen". The data files say how much of the match a robot's distance rests on (`distance_seen.py`); the pages do not show it yet. The 3D view lets the faint ghost move on an estimated path for gaps of up to 10 s, for the picture only |
| A robot stood hidden all match, or was never there | No track and no fuel. One that drove in sight for a part of the match keeps its track, and only its numbers are left out. The software only names such robots; the video decides, and two Claude agents look at it |

### New since 27 December 2026

The owner switched these on after a comparison over 95 matches of two events. Events processed from then on use them; no match that was on
the site that day was made with them. In the comparison the time robots have a sure name rose from 69.7 to 70.5 %, 168 of 570 robots gained
more than a point and 79 lost more than one, and the 85 matches of the NE District UVM Event took 43 instead of 50 minutes.

- **A new number reader** ("look-and-read"): a network that says for every digit where it looks. Its file takes the default place of
  the small reader above; `FRC_IDENTITY_SMALL=<file>` names another one
  ([identity.md](identity.md#the-look-and-read-network-27-dec-2026)).
- **One lone contrary read** no longer makes a whole stretch of a robot's track unknown (`FRC_IDENTITY_LONE_READ`, on by default).
- **A stretch under a partner's name** is tracked again with the photos' answers as labels (`FRC_NAMES_AGAIN`, on by default, 29 Dec 2026).
- **The robot detector as a compiled program** for AMD cards: the same weights, 27 instead of 32 s a match. It needs a program made
  beforehand for the card, so it runs only where `FRC_DETECT_COMPILED=<folder>` names them; the season queue does.

One part of the same work is on by default: the small reader does not count a number that fits a robot of the other alliance better
(`FRC_IDENTITY_OTHER`).

### The part that belongs to one game

Field, clock, score bar and scoring of a game live in a folder of their own, `src/frc_vision_scout/seasons/y2026/`; `FRC_SEASON` picks the
folder. Folders for 2024 and 2025 hold enough to follow and name robots, without scoring. A trial on six matches of each showed what
carries over: the field, the clock, the cameras and the names do. The robot detector does not, but 25 labelled pictures and six
minutes of training raised the share of robots found in 2025 from 65 to 92%. How to add a game: [seasons.md](seasons.md).

### Derived measures on the site

- **Pass**: a piece of fuel not going to a hub, sent by a robot outside its own alliance zone (from its own side it is
  always a scoring attempt), starting within 4.1 ft of the robot and travelling at least 10 ft toward its own alliance wall. The 10 ft
  cut-off is a judgement. **The site shows no passes since the re-match:** the old way missed most of them (on 41 clips of the
  provincials' Technology division 13 where an AI count has 312), and the new counter is not good enough yet.
- **Dead time**: a robot counts as still when a camera (the field's or an alliance's) sees it stay within 0.5 ft for a second; dead time is still stretches of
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
GPU training, a NAS holds the videos and the newer working files, and Cloudflare serves the public site and keeps the old working files.
Season-wide reruns (15, 16 and 23 Dec 2026) also used rented graphics cards.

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
  nas[("NAS: match videos, archives since 23 Dec")]
  subgraph cf["Cloudflare"]
    site["Worker and static site"]
    r2[("Private bucket: site data")]
    old[("Private archive: older match data")]
  end
  code -- "code, weights, TBA cache over SSH" --> batch
  nas <-- "videos in, packed events back" --> batch
  nas -- "data from before 23 Dec" --> old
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
- **NAS**: match videos in event folders named by Blue Alliance match key, datasets and the archives of finished events.
  The batch only reads the videos; the queue stores a compared archive of each finished event there.
- **Cloudflare**: the static site and a Worker in front of a private R2 bucket (below). A second, private bucket is the archive: on 27 Dec 2026 the match data
  made before 23 December moved there from the NAS, 28 archives with 118 GB. Each was compared by size and checksum before the original was removed,
  and a manifest lies beside them.

Development is done with Claude Code: a main session plans and checks, and sub-agents build, run and deploy. That is
why many checks in these docs are described as made by a Claude agent.

### Processing time

The target is one match length, about 160 s a match. Whole events are well under it.

- **Now, on the home PC** (RX 9070 XT, Ryzen 7 9800X3D, 16 GB): the 85 matches of the NE District UVM Event took 43.4 minutes on 27 Dec 2026, 31 s a match, from the
  video to the files of the site, with the small number reader and the compiled detector. Its broadcast has only the field camera. Most events (33 of the 43 on
  the site) also show two alliance cameras; those are used too: the 78 matches of the ONT District University of Waterloo Event took 70 minutes, 54 s a match, with the
  cameras' fits reused. The cameras are not the whole difference: run by itself, such an event also overlaps its steps less. At the UVM
  Event, finding the robots in the next matches runs beside the naming of the last ones.
- **On a Mac mini** (M4, 16 GB): 340 s a match on six matches of the same event, one at a time. PyTorch on Apple's graphics, the detector not compiled, the
  matcher with 64 pictures at a time so that the memory holds. The pipeline is tuned for the PC, not for the Mac.
- **Then and now:** the same five Waterloo matches, one after the other on the home PC, took 178 s a match with the pipeline of the morning of 23 Dec 2026 and take 54 s now, 3.3 times
  faster. New are the small number reader (the largest step by far), the compiled detector, faster code and newer AMD software (ROCm 10.2, PyTorch 2.16); the test does not split the gain
  between them. The robot detector and the photo matcher were ours before too, so it is not a comparison with and without our own models. Five matches only, camera fits reused in both. Seconds of work a match, then and now (steps overlap, so they add up to more than the time a match): number reader
  81 and 1.2, finding robots and fuel 48 and 31, checking the video and the score bar 22 and 9, fuel 17 and 6.5, tracker 14 and 9, scoring attempts 8.4 and 2.3, photo matcher 7 and 6,
  pictures and files 4 and 4.5.

| Seconds a match | RX 9070 XT, whole event | Mac mini M4, one at a time |
|---|---|---|
| Finding robots and fuel (with the headings pass) | 27 | 235 |
| Checking the video and reading the score bar | 16 | 33 |
| Number reader | 3 | 3 |
| Photo matcher | 8 | 75 |
| Tracker, both passes | 10 | 9 |
| Scoring attempts, fuel, figures, export | 14 | 10 |
| **Time a match** (the steps overlap) | **31** | **340** |

Not in these times: the camera fits, made once an event, and the second look at the names.

- **On a rented card** (23 Dec 2026, large number reader, everything read afresh, before the loops were rewritten in Blood):

| | Time a match |
|---|---|
| 32 mixed matches, four side by side on an RTX 5070 Ti | 107 s, about $0.008 |
| One match alone on that machine, Ontario | 238 s |
| Houston | 257 s |
| California | 216 s |
| Durham with the large bar | 216 s |
| One camera (Cabarrus) | 111 s |

Older timings by stage are in [pipeline.md](pipeline.md#batch-speed-switches) and [vast-rematch.md](vast-rematch.md#time-and-cost).

### When a graphics card is wrong without saying so

- **Wrong numbers, no error.** Once the card gave one robot no position in one picture, and with that no double box was removed in the
  whole batch. A batch with such numbers is now computed again. Ten batches of every match, drawn by chance, go through the network twice, and other
  numbers for the same pictures fail the stage. All 3,793 matches then on the site were searched for this fault: none had it.
- **A fault in the matrix library of ROCm 10.0** (hipBLASLt) on the RX 9070 XT: it can read past the end of a matrix, and the card faults. Do not train
  in the half precision `bf16` on this card with that version. ROCm 10.1 has the repair. A compiled detector that would call the library is refused.
- **A video that ends too early** looks to the reader like the end of the match. The stage fails when more than 30 frames are missing before the buzzer.

## The website

The dashboard ([dashboard/README.md](../dashboard/README.md)) is static HTML, CSS and JavaScript with no build step,
reading the exported JSON. It is laid out the way scouting sites usually are: a list of events; an event page with
three tabs, one source of numbers each (every official match with its score and a replay link, untracked matches greyed;
what the video tracking saw of each robot; official ranks beside EPA ratings); a match page with playback;
team pages with each team's matches across the season; and a season ranking table that puts the tracker's
per-match averages (fuel with range, auto and teleop fuel, scoring attempts, passes, dead time, distance, top speed,
zone time) beside official ranks and EPA ratings (Statbotics' method, worked out here from the official results by `frc_vision_scout.epa`; on 11 Ontario events within about 0.01 points of Statbotics' own). A team needs at least three tracked matches to be
ranked. Its folded "All scouting numbers" count for each team the matches named by software (a small grey "A") and the ones whose alliance is flagged for a check of the names.

On matches with name grades a confirmed name is a filled label, a probable one an outlined label, and an unknown one shows
only the slot (R1 to B3). A robot undetected for more than a second is not drawn as if its place were known. These rules
are display only: team statistics still count a robot's whole track under one name, estimated stretches included. The match page
names the parts of a match the broadcast did not show; those enter no average.

The match page plays the broadcast's YouTube "Full Field" upload beside a field view. A one-line score strip under
the video comes from the score bar read at the frame shown. The field view is the 3D replay by default, with a
switch back to the 2D map.

Data files are versioned in their URLs (`?v=<export time>` or a content hash from `index.json`), so the hosted
copies can be cached for a year and a re-export is a new address. List pages load only `index.json`, the event
files and two season files (`season.json`, `season_matches.json`), never a match's full data.

The Data page (`/data`) offers everything to download: spreadsheets, one ZIP for each event and a short script. It also lists the simulated matches
with their videos and exact data, and says how long a match takes to process.

A low-key "Training data: robot photos" page (linked from the footer) shows the robot photo library used by the
identity experiments. Visitors can mark photos as right, wrong or unclear; the marks stay in their browser.

## Hosting

The site is live at <https://frcscout.app>. Details, deploy and rollback steps are in [hosting/README.md](../hosting/README.md).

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
  hosted site send the same policy. It allows the page's own files, YouTube's player, and two outside scripts:
  three.js 0.170.0 from jsDelivr, and Cloudflare's visitor counter, which sets no cookies
  ([`hosting/README.md`](../hosting/README.md#visitor-numbers)).
- **Match data** lives in a private R2 bucket with no public address. Only the Worker reads it, through a binding.
  The Worker refuses requests whose `Sec-Fetch-Site`, `Origin` or `Referer` says they come from another site, and
  keeps answers in Cloudflare's cache. This stops other sites reading or embedding the data; it does not stop
  someone fetching a data file directly, because the site itself is public.
- **Video** is never stored on Cloudflare: it is YouTube's embedded player.
- **The season's results after an added event** (`dashboard/season_store.py`) come from a store with what the index, the season, the robot sizes and the
  page's own check need from each match (about 6 kB of 2 MB), under the checksum of its files and of the code. Only new or changed matches are opened;
  before, every match was read four times. `season_store.py check` rebuilds everything in full once a day and compares; when it finds the store wrong,
  no release can use the store until `season_store.py rebuild` has passed.
- **Publishing** (`hosting/sync.py`) runs a privacy check on every file first (the TBA key, email addresses, private
  network addresses, local paths; one hit stops the run), uploads photos and match files before `index.json`, keeps
  the replaced index in a history folder, and deletes nothing unless asked. `--verify` fetches every file back
  through the site and compares.
- Size: about 2.6 GB per 1,000 matches with the downloads for each event, about 10 GB in all on 26 Dec 2026. Storage is paid for, so it does not limit new events ([hosting/README.md](../hosting/README.md#cost-alerts-and-the-spend-cap)).

## The 3D replay

The match page's 3D field ([explainer](https://claude.ai/artifact/AghFgbcMYTcJBcuiqyyt3w)) is developed in
[its own repository](https://github.com/jonathannorris/frc-match-3d-replay) which is the git submodule `replay3d/` here;
the site serves its scripts as `/js/replay3d/`. It takes no new measurements: it is built in the browser from the same
`frames.json` and `meta.json` the page already loads (converted by `sitedata.js`), plus one season file of robot
types (`team_types.json`, tall or low, inferred from trench passes; all 3,280 teams on 30 Dec 2026). 67 teams
are drawn from a description of their robot. Since 22 Dec 2026 others get one of seven generic robots, by a kind of scoring
mechanism that a Claude agent read from match video ([`experiments/robot_types/`](../experiments/robot_types/)); no person confirmed
those readings, and uncertain robots stay plain. Since 1 Jan 2027 turret or not, and wide, are
measured over the whole season from the angle and the pace at which robots score
([`experiments/robot_types/season/`](../experiments/robot_types/season/)): 674 teams had a generic type instead of 199. With the teams' own photos and stills from match video, read by Claude agents the same day, it is 1,255.
The tracks begin at `match_start`, at many events up to 1.5 s after the robots set off, so the replay brings each robot from its
starting line (rule G303) to its first measured place; the 2D map and the Auto tab still show the raw start places. On 25 Dec 2026 the look was redone with the colours our Blender
simulation was fitted to (fuel, carpet, paint), shading between pieces of fuel, motion streaks and a slight lean of
the robots, and the fuel simulation was made about three times faster in Chrome with the same result to the last bit.
An experiment with the simulation in Blood (WebAssembly) was a little faster still, but most of the gain was in
the data layout, so the replay stays plain JavaScript. The self-test passes in Chrome, Firefox and Safari's engine on a
Mac; no real phone was tested. The page sends the replay whole video frames, 30 a second; since 25 Dec 2026 the replay
runs its own time on between them and draws the robots on a lightly smoothed path (positions are saved to the
centimetre), because a followed robot shook: it stood still in every other picture. Since 27 Dec 2026 its Broadcast view
looks from the side of the field the video is filmed from, read from the tracks: at 26 of 45 events red is on the right of
the video, and the replay used to show those from the opposite side. The picture below is older.

![The 3D replay seen from a red driver station, Waterloo qualification 27](images/3d-red2-station-waterloo.png)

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
- **Look for the step that sets the pace, again after every gain.** Detection alone fell from 81 s to 15.3 s a match in the first tuning; then the bumper reader
  was the slowest, then the search for fuel, and now it is detection again. Much of the time was never the network's: it was copying pictures, one thread that did
  everything, and one-at-a-time flight fits.
- **What nobody saw is not zero.** A black picture gave six robots 0 fuel in autonomous, and that went into their averages. Such parts are now "not known".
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

As of 28 Dec 2026:

- **What is on the site,** which version made each event, the shares of confirmed names and unseen time, flagged matches,
  absent robots and missing matches: the generated table in the [status page](status.md). It is the only
  place that keeps them. On 30 Dec 2026 it was 13,173 matches of 161 events with 3,280 teams.
- **One set of methods, then small steps:** all 2,037 matches of 23 events were computed again on 23 Dec 2026
  ([how and what it cost](vast-rematch.md#time-and-cost)). Only hand entries and checked camera fits were kept. One hundred and thirty-eight events and 27 more matches from Durham and Humber
  were added by 30 Dec. Methods went on changing, and a match keeps the version that made it: the first events were read whole with the large number reader, later
  ones with the short reading, and DTE Energy Foundation, Aptiv, Apollo, South Florida, Rocket City and Kentwood with the small one. Green Country, New York Tech Valley, Greater Pittsburgh, Chesapeake's championship, Haliç, Avrasya, UNH, Hartford, Minnesota 10,000 Lakes, St. Louis, Ferris State, Midwest, Orlando, Oklahoma, Mt Pleasant, Wayne State, Saline, Kearsley, Columbus, Lakeland, Silicon Valley, Pikes Peak, Greater Boston, Finger Lakes, Smoky Mountains, Long Island, Iowa, Western NE, Midland, Monterrey, URI, SunDome, Minnesota Bluff Country, Lake City, Lafayette, Chelsea, Central Illinois, Bethesda, Sammamish, Mount Olive, Berrien Springs, Belleville, Granite State, Glen Allen, Alexandria, Hudson Valley, Northern Lights, Appleton, Minnesota North Star, Minnesota Granite City, Bayou, Escanaba, Hatboro-Horsham, Canadian Pacific, Wake County 1, Orange County, San Diego, Contra Costa, Ventura County, Denver, Aerospace Valley, North Shore, Brazil, Oregon State Fair, Heartland, WPI, East Bay, West Michigan, Centennial, Elon University, Mercury, Minuteman, Seven Rivers, Idaho, Arizona North, Wilsonville, UNC Pembroke, Blacksburg, Glendale, Fenton, Mason, Woodhaven, Lakeview, Las Vegas, Buckeye, Battle Creek, Jackson at Columbia, Muskegon, Milford, Livonia, Auburn, Glacier Peak, Seneca, Bensalem, Farmersville, Waco, Space City 1, Manor, Wake County 2, Severn MD, Pasadena MD, Chesapeake VA, Richland, Pine Tree, Greater Kansas City, Robbinsville, New York City, Miami Valley, the Houston district event, Başkent, Ankara, NE District Waterbury Event, FIRST North Carolina State Championship, FIM District LSSU Event, FIM District Traverse City Event, CA District Los Angeles Event, WIN District Mukwonago Event, FIRST Wisconsin State Championship and FMA District Montgomery Event were read by the look-and-read network of 27 Dec.
- **Archimedes was made again** on 26 Dec 2026, with a better camera model and a narrower mask for the score bar: 7% more scoring attempts, and fuel per team nearer to the
  official ratings. The other Houston divisions are to follow, so until then they are not all made the same way.
- **Named twice:** the first 12 matches of an event, and nearly every match in which a team had no photo yet, were named again with the photos of
  the whole event ([vast-rematch.md](vast-rematch.md#the-start-of-an-event)). For 54 matches whose photo matcher had been dropped because
  one team had no photo, confirmed names rose from 56% to 74% on average; 53 got better, one stayed the same.
  Fourteen such matches at Curie were named with both methods in its second version (24 Dec 2026).
- **What it brought:** [the table below](#what-the-re-match-brought). Unknown names did not fall,
  robot passes are not counted at present, and attempts are not counted at the ten events with one camera.
- **Names:** every robot has a team number given by software, and none is confirmed by a person.
- **Curie** was recorded with every frame woven from two moments (interlaced). That blurs the numbers. Since 23 Dec 2026 the pipeline
  finds and undoes this by itself, and since 24 Dec 2026 the site has all 117 Curie matches made that way: confirmed names rose from 71% to 76% of named time.
- **Absent robots** have no track or stats; those that "may not have played" are left out of averages
  ([pipeline.md](pipeline.md#when-a-robot-does-not-show-up-no-show-rule)). Since 23 Dec 2026 a robot is entered as absent only when two
  agents who do not know each other's answer both say so from stills, and since 25 Dec the rule alone never decides it. Ten entries of that day whose second look was not
  independent were checked again by fresh agents, on clean pictures with control matches among them: all ten stood. About 70 older
  entries rest on one agent's look. No person has checked them.
- **Why matches are missing:** 18 at McMaster, 15 of them playoffs (the reason is not recorded here); 10 at Durham, mostly without a readable
  score bar; in Houston mostly camera
  fits that could not be trusted. For the newer events the [status page](status.md) gives the reasons event by event.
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
  1,821 matches changed that day, and exact totals rose from 30% to 95%. On the site's data of 26 Dec 2026, 7,589 of 7,940 alliances (95.6%) have exactly the official count and 7 are off by more than 30
  (`dashboard_season.counted_fuel` against the official result). Not counted are the 10 matches whose video shows a play that was later repeated, and 2026oncmp1_qm1, whose scoreboard broke. Most of the rest are at
  Windsor and Kentwood, where many videos have no results screen that can be used. The checks of the split below and above were made before this change.
- **Fuel that no robot gets:** 6.2% of the official count (26 Dec 2026): human players 4.9%, no source 1.2%, not read 0.1%. At Cabarrus 25%.
- **Human players' throws** (24 Dec 2026): 450 matches of 24 events were counted again with the throws an alliance view shows, where the field camera
  misses them ([pipeline.md](pipeline.md)). The totals above hardly moved; 610's average at North Bay rose from 161 to 168. In 1,004 matches (26 Dec 2026), most of them in Houston, no
  camera shows the throws of one or both human players. Robots' autonomous fuel is probably too high there, often by 2 to 3 each; the site says so on those matches.
- **Two new limits in the fuel split** (28 Dec 2026, [pipeline.md](pipeline.md)): no robot gets more than its 8 starting fuel until it could first have picked up more (657 of 8,814 robot
  results change), and the human player gets only what their throws explain (8.67% to 8.31% of the fuel on 1,749 matches). On simulated matches the average error does not really change.
  Since 29 Dec 2026 the first of them also holds for robots that stand still beside the hub all the time, which it let through before (274 of 4,484 matches change).
  The 85 events added on 29 and 30 Dec 2026 have both limits; those that were on the site before got the start limit on 29 Dec (371 matches changed) and wait for the human player's limit until they are processed again.
- **Side cameras in Houston and at three California events:** they were read with a picture centre that had been measured at another event. Places seen by a side camera
  alone (2 to 3% of robot time in Houston, under 2% in California) are typically 0.3 to 2 ft further off than they need be. Houston is to be made again.
- **Built, not in use:** a pass counter (off by default: right on simulated matches, finds about half of the passes at the
  hardest real event, and about a quarter of what it counts in a whole real match are no passes) and matcher-first naming (an option).
- **Ready, not run yet:** a field picture of more than 540 rows can be read (`field_tall`, [pipeline.md](pipeline.md)). Two championship divisions
  need it (`2026necmp1` and `2026necmp2`).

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
| Small bumper reader (on by default where its file lies) | 20 matches of an event new to both readers: 94.4% of names confirmed, before 85.3%, and no place where the two confirm different names | It reads far more, so "probable" names are wrong more often: 4.0%, before 1.9% |
| Weak reads that agree (on by default) | Of 634 robots never read in a match, 218 got the right name and none a wrong one | Changes next to nothing where there are photos |
| Boxes with the wrong alliance colour (a step after an event's first pass) | At Michigan's DTE division 122 pieces of track turned back, 72 looked at, all right | Cannot bring back moments without any box |
| Robot heading (on by default) | Two cameras within 15 degrees 94% of the time | The front is sure for 13% of robot time in Houston and less elsewhere (8% at best in the Ontario tests) |
