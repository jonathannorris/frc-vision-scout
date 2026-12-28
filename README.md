# FRC Vision Scout

**Open scouting data for FIRST Robotics Competition, read from normal match broadcasts.** The software watches the "Full Field"
match videos of the 2026 game, REBUILT, and works out where each of the six robots went, which team each robot is, when it tried to
score, and roughly how much fuel it scored.

<!-- site-counts:headline (generated, do not edit by hand) -->
So far: **4,064 matches, 1,325 teams and 44 events** (27 Dec 2026).
<!-- /site-counts:headline -->

**[Website](https://frcscout.app)** · **[Download the data](https://frcscout.app/data)** · **[Trained models](https://huggingface.co/jonathannorris/frc-vision-scout)** · **[Training pictures](docs/training-data.md)** · **[How it works](https://claude.ai/artifact/UjrL9TJNk6RH7gGhd6r3hW)** · **[Help out](CONTRIBUTING.md)**

<p align="center">
  <a href="https://youtu.be/ow2CsRAUVME"><img src="docs/images/video-thumbnail.jpg" width="640" alt="Watch the video on YouTube: Match video to data. Left, robot 610 in a real broadcast with a box around it. Right, the same match as data, with every robot's path and the fuel"></a>
</p>
<p align="center"><a href="https://youtu.be/ow2CsRAUVME">▶ Watch the video (under 2 minutes)</a></p>

> [!WARNING]
> **The numbers are estimates.** Fuel per robot comes with a low and a high, and some team numbers are wrong. Read the
> [status and limits](#status-and-limits) before you rely on them.
>
> **This is a young project that changes often.** Data formats and code can change without notice. It is built and measured on
> the 2026 game only, and has never run live at an event. The scoring part has to be built again for 2027.
>
> **All of the code was written by AI,** with a person deciding what to build and checking the results.

**What you can do with this repository:** read how it works, run the website and the tests, reuse the code, or process a match yourself.
For that you also need the [trained models](docs/models.md), the match video, a Blue Alliance key and a camera fit for the event
([what is not in the repository](#what-is-not-in-the-repository)). A match takes 31 to 54 seconds on a Radeon RX 9070 XT, and a bit under 6 minutes on a Mac mini M4.

## What it looks like

<p align="center">
  <img src="docs/images/clip-and-replay.webp" width="640" alt="Animation, eight seconds of one match. Above: the broadcast, with a box and a team number around each robot. Below: the same moment as the live 3D replay, seen from where the broadcast camera stood, with the robots in the same places and simulated fuel">
</p>

*Above, the broadcast with what the software finds in it. Below, the same eight seconds as the site's 3D replay, seen from the
spot of the broadcast camera: the robots drive where the video saw them, the fuel is simulated.*

<p align="center">
  <img src="docs/images/site-team-phone.jpg" width="240" alt="Team 610's page on a phone: its season in a few sentences, with fuel a match, zones, defence and its usual auto start, then the heat map of where it plays">
  <img src="docs/images/site-event-phone.jpg" width="240" alt="An event's Scouting tab on a phone: a row per robot with a dot for the fuel it scored in each match and its average">
  <img src="docs/images/site-teams-phone.jpg" width="240" alt="The Teams page on a phone: a hill with a dot for each of 1,325 teams, team 610 marked in yellow, and the top teams with their icons">
</p>

*A team, an event and the whole season.*

<p align="center">
  <img src="docs/images/site-match-phone.jpg" width="240" alt="A match's Playback tab on a phone: final score, the broadcast video, the score at that moment, the 3D field view and the timeline">
  <img src="docs/images/site-robots-phone.jpg" width="240" alt="A match's Robots tab on a phone: six robots compared by fuel, fuel in auto, scoring attempts, defence and time defended, and a heat map of where each robot was">
  <img src="docs/images/site-home-phone.jpg" width="240" alt="The homepage on a phone: the headline, the broadcast clip with a box around each robot, and the lines the software writes down for robot 610">
</p>

*One match (Playoff 7 at North Bay) as replay and robot by robot, and the homepage.*

<p align="center">
  <img src="docs/images/3d-red2-station-teleop.jpg" width="32%" alt="The 3D replay from the Red 2 driver station during teleop, fuel flying into the red hub">
  <img src="docs/images/3d-robot-selected.jpg" width="32%" alt="The 3D replay following one red robot, with the score bar and a card with its speed and estimated fuel">
  <img src="docs/images/3d-topdown-auto.jpg" width="32%" alt="The 3D replay seen from above during autonomous, with the fuel spread over the middle of the field">
</p>

*The 3D replay of Qualification 75 at the Ontario provincials: from a driver station, following a robot, and from above.*

<p align="center">
  <img src="docs/images/simulated-match.jpg" width="640" alt="A match drawn in Blender in the layout of the Houston championship broadcast: field, robots, fuel, crowd and score bar. A yellow label says: Simulated in Blender. Not a real match or result.">
</p>

*Not a broadcast: a match drawn in Blender. Every robot's place is known exactly in these, so they are used to train and test the
software. [Videos and data to download](experiments/synthetic/DATA.md).*

*Site pictures taken on 27 Dec 2026. Fuel per robot is an estimate, and team numbers were read by the software, not checked by hand. In the Playback
picture the video comes from a file; on the site it is YouTube's player. To take them again: `dashboard/screenshots.mjs`.*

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
- the fuel it saw robots send: scoring attempts at the own hub, in or not, each with the robot, start and
  landing point;
- per-robot fuel scored, as an estimate with a low-high range; alliance totals match the results screen, or the score bar where there is none;
- distance, speed in ft/s, zone time, dead time, close defence and time defended. Robot passes are not counted at present.

Records cover the match only, from the start of autonomous to the final buzzer.

Per event and season: team rankings from per-match averages, shown beside official ranks from The Blue Alliance and
EPA ratings, worked out from the official results with Statbotics' method.

## Where to see it

- **Live site:** [frcscout.app](https://frcscout.app).
  Events, match tables, team pages, rankings, and a match page that plays the broadcast's YouTube video beside a 3D or
  2D field view of the tracked robots.
- **The data:** [frcscout.app/data](https://frcscout.app/data): spreadsheets, a ZIP of every event's match files, and a short script that fetches them.
- **Training pictures:** the pictures our models learned from (bumper numbers, robots with boxes, robots by team, robots with angles), free for training your own: [docs/training-data.md](docs/training-data.md).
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
  v["Broadcast video"] --> sb["Score bar and results screen"]
  v --> cal["Camera fit"]
  cal --> one
  subgraph one["One reading of the video"]
    det["Robot detector"]
    av["Alliance views"]
    ms["Search for moving fuel"]
  end
  one -- "bumper pictures" --> nm["Team names: bumper reader + visual matcher"]
  nm --> trk["Tracker"]
  one -- "places" --> trk
  trk --> sh["Scoring counter and flight finder"]
  ms --> sh
  sh --> fu["Fuel split"]
  sb --> fu
  fu --> ex["Name grades and export"]
  ex --> site["Static site on Cloudflare"]
```

- **Score bar**: template matching of each character against templates cut from the broadcast itself. The results screen after the
  match gives the official fuel count.
- **Camera fit**: a fisheye camera model fitted to the hub's printed tags and the field lines, so pixels map to
  field positions. Every new fit is checked at the alliance walls, in inches on the floor.
- **Robot detector**: a YOLO11s pose model trained here on frames from nine venues, on hard moments labelled by Claude
  agents and on simulated matches (version 4, 22 Dec 2026). It finds each robot, its alliance colour and the centre of
  its bumper. Broadcasts with the Houston championship's layout use weights of their own.
- **One reading of the video**: the season queue takes the alliance views, the bumper pictures, the search for fuel and the robots' angles from the
  detector's own pass. A plain batch run reads the video once for each stage and needs the pass over the alliance views started by hand.
- **Alliance views**: the two low corner cameras under the field view in Ontario broadcasts. They give bumper close-ups
  and count as measurements of place beside the field camera. The smaller side views of broadcasts with
  Houston's layout are read for names and lost robots.
- **Bumper reader**: a small network trained here, or without its file a published text-recognition model (TrOCR) with an
  adapter. It only chooses among the teams the schedule lists for the match. Several weak reads that agree count as one.
- **Visual matcher**: an image model fine-tuned here that names a robot by its looks, from photos of it in other matches.
  The two are combined. A robot whose team has no photo yet is named by its number alone; its partners still get both.
- **Tracker**: joins detections into six tracks, or fewer when a team did not show up, with the names as evidence for
  which track is which team.
- **Flight finder**: fits moving yellow blobs as fuel in flight, sent by a robot, thrown by a human player or leaving a hub. A
  scoring counter does the same in a closer picture: the alliance views in Ontario and at Chesapeake, the field camera in Houston's
  layout. Its counts are what the fuel split uses. Events with one distant camera have no such count.
- **Fuel split**: shares each counter increase among the alliance's robots by their scoring attempts in the window before
  it. Fuel no attempt explains goes to a human player whose throw was seen, or to nobody.
- **What was not shown**: a black picture, missing seconds or a late start are found or entered, and what happened then is given as
  not known, never as 0.

Field, clock, score bar and scoring of the 2026 game live in a folder of their own, so that the next game can be added beside them
([docs/seasons.md](docs/seasons.md)). The slowest loops are written in [Blood](https://blood-lang.org), with the Python code as reference.

**New since 27 Dec 2026:** a new number reader ("look-and-read"), a rule for a single read that contradicts all others, and the robot detector
as a compiled program for AMD cards. Events processed from then on use them; the matches in the table below were made before
([docs/architecture.md](docs/architecture.md#new-since-27-december-2026)).

More: [docs/architecture.md](docs/architecture.md) for the system end to end, [docs/identity.md](docs/identity.md)
for the identity work, [docs/season-queue.md](docs/season-queue.md) for running whole events in the background.

## Status and limits

This table is the one place that says which version made which event. The part between the markers is written by
`python3 hosting/site_counts.py --write`; what each column means is below it.

<!-- site-counts:events (generated, do not edit by hand) -->
As of 27 Dec 2026 the site has 4,064 matches, 1,325 teams and 44 official in-season events:

| Event | Matches on the site | Detector | Bumper scoring | Named by reader and matcher together | Matches with positions from alliance views | Fuel split by counted attempts | Names confirmed / probable / unknown | Robots not seen |
|---|---|---|---|---|---|---|---|---|
| Pinnacles (California) | 70 of 71 | Houston weights | two-way | 70 | 69 | 70 | 77 / 10 / 13% | 10.0% |
| Half Moon Bay (California) | 66 of 67 | Houston weights | two-way | 66 | 65 | 65 | 78 / 8 / 14% | 11.6% |
| Central Valley (California) | 66 of 67 | Houston weights | two-way | 66 | 49 | 66 | 84 / 6 / 9% | 7.4% |
| San Francisco (California) | 90 of 91 | Houston weights | two-way | 90 | 82 | 90 | 67 / 15 / 18% | 12.6% |
| Utah (Utah) | 84 of 86 | Houston weights | two-way | 84 | 82 | 84 | 92 / 4 / 4% | 3.3% |
| Sacramento (California) | 91 of 91 | Houston weights | two-way | 91 | 89 | 91 | 80 / 9 / 11% | 8.5% |
| Southern California State Championship (California) | 126 of 135 | Houston weights | two-way | 126 | 126 | 126 | 72 / 12 / 16% | 12.0% |
| Northern California State Championship (California) | 132 of 136 | Houston weights | two-way | 132 | 131 | 131 | 80 / 11 / 9% | 6.4% |
| Indiana State Championship (Indiana) | 90 of 92 | Version 4 | two-way | 90 | none | none | 75 / 15 / 10% | 7.7% |
| Chesapeake District Championship (Chesapeake) | 121 of 123 | Version 4 | two-way | 121 | 118 | 121 | 76 / 13 / 11% | 7.8% |
| Israel District Championship (Israel) | 58 of 75 | Houston weights | two-way | 58 | 1 | 58 | 77 / 16 / 7% | 4.4% |
| Tallahassee (Florida) | 81 of 83 | Houston weights | two-way | 81 | 78 | 81 | 90 / 4 / 7% | 5.6% |
| Mid-Atlantic District Championship (Mid-Atlantic) | 147 of 147 | Version 4 | two-way | 147 | none | none | 83 / 11 / 6% | 3.8% |
| South Florida (Florida) | 94 of 94 | Houston weights | two-way | 94 | 94 | 94 | 95 / 1 / 4% | 3.3% |
| Rocket City (Alabama) | 94 of 95 | Houston weights | two-way | 94 | 45 | 94 | 94 / 2 / 5% | 3.8% |
| Green Country (Oklahoma) | 83 of 92 | Houston weights | two-way | 83 | 83 | 83 | 73 / 8 / 20% | 16.0% |
| Apollo (Texas) | 99 of 105 | Version 4 | two-way | 99 | none | none | 78 / 10 / 12% | 9.4% |
| Aptiv (Michigan) | 93 of 95 | Version 4 | two-way | 93 | none | none | 84 / 6 / 10% | 7.2% |
| DTE Energy Foundation (Michigan) | 94 of 95 | Version 4 | two-way | 94 | none | none | 92 / 3 / 5% | 4.0% |
| Consumers Energy (Michigan) | 93 of 95 | Version 4 | two-way | 93 | none | none | 92 / 4 / 5% | 3.7% |
| Kentwood (Michigan) | 93 of 94 | Version 4 | two-way | 93 | none | none | 92 / 3 / 6% | 4.6% |
| Hemlock (Michigan) | 96 of 97 | Version 4 | two-way | 96 | none | none | 91 / 5 / 5% | 3.7% |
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
| Houston championship | 1,078 of 1,135 | Houston weights | two-way | 1077 | 1066 | 1078 | 78 / 9 / 13% | 10.2% |

- **Newest versions:** made with detector version 4: Indiana State Championship, Chesapeake District Championship, Mid-Atlantic District Championship, Apollo, Aptiv, DTE Energy Foundation, Consumers Energy, Kentwood, Hemlock, UNC Asheville, Cabarrus, Niagara, Ontario provincials, North Bay, Waterloo, Durham, Georgian, Humber, McMaster and Windsor; the weights for Houston's screen layout: Pinnacles, Half Moon Bay, Central Valley, San Francisco, Utah, Sacramento, Southern California State Championship, Northern California State Championship, Israel District Championship, Tallahassee, South Florida, Rocket City, Green Country and Houston championship. Read with the two-way bumper scoring: every event.
  Fuel split by counted scoring attempts: every event but Indiana State Championship, Mid-Atlantic District Championship, Apollo, Aptiv, DTE Energy Foundation, Consumers Energy, Kentwood, Hemlock, UNC Asheville and Cabarrus.
- **Names:** over the 4,064 matches with grades 82 / 8 / 10% of named time is confirmed, probable and unknown.
  764 matches are flagged for a check of the names.
- **Robots that did not play:** 212 in 199 matches have no track or stats (found by the software 2, by Claude
  agents on the video 209, by the owner 1). 41 more in 39 matches "may not have played" and are left out of averages.
- **Not on the site:** 170 of 4,234 official matches (57 in Houston, 48 in Ontario, 17 in California, 17 in Israel, 9 in Oklahoma, 7 in Michigan, 6 in Texas, 2 in Utah, 2 in Indiana, 2 in Chesapeake, 2 in Florida, 1 in Alabama).
<!-- /site-counts:events -->

- **Reading the table:** matches that are not counted under "named by reader and matcher together" were named by the bumper
  reader alone, because a team had no photo yet. "Not seen" is the share of robot time in gaps longer than a second. Houston's
  screen layout has detector weights of its own. DTE Energy Foundation, Aptiv, Apollo, South Florida, Rocket City and Kentwood were read with the
  small number reader, Green Country with its successor of 27 Dec 2026, all other events with the large one.
- **San Francisco has the weakest names of all events so far**: 67% of named time is confirmed, 15% probable and 18% unknown. Its
  broadcast cuts off the near corners of the field, and people and monitors stand in front of the near side. For the same reason its
  robots are often out of sight: 12.6% of the time in gaps longer than a second, about 19% with the short gaps counted too.
- **Utah:** the best names of the rows above with Houston's weights, 92% confirmed. Its human players get 4.2% of the fuel and 1.4% has no
  source, since the split was made again on the evening of 24 Dec 2026 (before 1.6% and 4.1%). The camera shows only part of red's throws,
  so red robots' autonomous fuel may be a little too high.
- **South Florida** (Florida): all 94 matches, with the best names so far: 95% confirmed. Fuel per robot fits the official ratings well
  (correlation 0.96 over the qualification matches). 186 of 188 alliance totals are exactly the official ones; the other two (qualification 71)
  are 2 and 3 fuel too low. More attempts are counted here for each fuel than at any other event so far, 1.6; a Claude agent looked at
  pictures of three of the matches with the most attempts, found real misses and no fuel counted twice, and checked no other match. In qualification 19 the blue human player
  gets 84 of 271 fuel, and pictures from four moments show it thrown in over the wall. That a team was absent (10 in 10 matches) was judged by two Claude agents each; no
  person confirmed it. 9779 stood half hidden under a trench in qualification 66, so its numbers are left out.
  Two tags on the red wall sit 5 to 6 inches from where the camera fit puts them; the feet of the towers, looked at in three matches, fit within about 3 inches.
- **Tallahassee** (Florida): 81 of 83 matches, with every alliance total exactly the official one and no match with less than 60% of its
  names confirmed. Fuel per robot fits the official ratings well (correlation 0.95). 3.3% of the fuel has no source, because robots score
  from behind their own hub, where the camera cannot see them. In 80 matches the camera shows only part of a human player's throws. In
  seven alliances too few scoring attempts were seen, and in qualification 61 the split of only 78 fuel is weak (grade D for all robots).
  Where 2992 and 6647 play together (qualification 41, playoffs 1, 7 and 11, both finals), 2992 probably gets too little fuel and 6647 too
  much: 2992 scores from behind in a high arc, and the software mostly sees the robot in front. 2992 averages 99 fuel in those six matches
  and 199 with other partners. Found with the official ratings and a Claude agent's look at one of the matches.
- **Southern California State Championship:** 126 of 135 matches. Four matches are left out because 39 to 47 seconds are missing from the event's own recording
  (qualifications 66, 91 and 103, playoff 5). Playoff 2 has no video, playoff 3's picture is frozen, and playoffs 7, 9 and 10 show the field in another view.
  Fuel per robot fits the official ratings well (correlation 0.96). 246 of 252 alliance totals are exactly the official ones; the other six are 34 too low to 1 too high,
  because qualification 105 and playoff 12 show no results screen and qualification 115 keeps the score bar's count. Human players get 6.1% of the fuel, 0.3% has no source.
  Robots are out of sight for a fifth of the time with the short gaps counted, because the near corners lie outside the picture and referees stand in front of the near
  edge. It does not hit all teams alike: 9084 is not seen 31% of the time, 5199, 9452, 4415 and 3647 26 to 27%, but 4201 and 3749 only 10 to 11%, so the fuel of the first
  group rests on less. 72% of the names are confirmed, the least in qualification 40 (49%). Claude agents read 50 numbers by eye, 44 of them in the side cameras, two agents each;
  no person confirmed them. Two short wrong names remain: in qualification 6 7415 is shown as 696 for three seconds, in 44 9452 briefly as 4322. That 1160
  (qualification 43) and 2658 (46) were absent was judged by Claude agents; the first of three answers on 2658 differed. 3309 stood hidden behind the hub all through
  qualification 25, so its numbers are left out.
- **Northern California State Championship:** 132 of 136 matches. Qualification 26 has no video, and in 63, 71 and 81 the camera view does not fit.
  Fuel per robot fits the official ratings well (correlation 0.95 over the qualification matches). 262 of 264 alliance totals are exactly the official ones; both alliances of
  qualification 58 are 6 and 14 too low, because its video shows no results screen. Human players get 5.8% of the fuel, 0.1% has no source. Robots are out of sight for an
  eighth of the time with the short gaps counted, mostly behind the referees at the near edge; 4990 most (23%), 1671, 3501, 4135 and 846 least (7%). 80% of the names are
  confirmed, no match below 60%. Team 8 is the weakest, because only a small 8 stands at the corners of its bumper. Qualification 74 was
  broadcast without the side cameras, so it has no counted scoring attempts. In qualification 41 the video jumps twice by three seconds. That 5817 (qualification 23) and 581 (97) were absent was judged by
  Claude agents, two each; no person confirmed it.
- **Indiana State Championship:** 90 of 92 matches; qualification 57 has no video, and in 4 the camera view does not fit. One camera, so no scoring
  attempts are counted. Fuel per robot fits the official ratings less well than at most events (correlation 0.93). 175 of 180 alliance totals are exactly the
  official ones; the other five (qualification 42, playoff 9 and final 3) are 4 to 12 fuel too low, because the results screen could not be used.
  Human players get 7.1% of the fuel and 3.4% has no source. 75% of the names are confirmed. That took Claude agents, who read 66 numbers in the side cameras and
  a few in the main picture (two agents each) and named six teams whose numbers were never read (45, 135, 1024, 3940, 5484 and 9491) by elimination;
  no person confirmed them. The weakest are qualifications 9 (47%), 34 (55%) and 69 and playoff 11 (58%). In qualification 21 3176 stood still beside
  the hub all match, as two Claude agents judged, so its numbers are left out. Robots are unseen for 11.6% of the time with the short gaps counted.
- **Chesapeake District Championship:** 121 of 123 matches; qualifications 46 and 78 have no video. 238 of 242 alliance totals are exactly
  the official ones. The other four (qualifications 12, 44 and 104) are 5 to 13 fuel too low, because their videos end before the results
  screen. Fuel per robot fits the official ratings well (correlation 0.95). Human players get 9.8% of the fuel, more than at most events.
  Robots are unseen for 14.5% of the time with the short gaps counted, all of it outside the picture. In qualification 10 3361 stood hidden all
  match, so its numbers are left out. That 3258 (qualifications 24 and 36) and 5724 (52) were absent was judged by two Claude agents, not by a person.
  The names are weakest in qualification 12, 42% confirmed. The camera fit of qualification 104 is just over a limit (2.7% against 2%); Claude accepted it.
- **Israel District Championship** (July 2026): 58 of 75 matches, with every alliance total exactly the official one, and fuel per robot
  that fits the official ratings very well (correlation 0.98). Qualifications 1 and 2 and the 13 playoff matches before the finals have no
  video on The Blue Alliance; the two finals are left out because red glass spoils their pictures. The videos are small (1280 x 720, but for qualification 43),
  so the names are weaker: 77% confirmed. Claude agents read the numbers of 8 teams by eye, and later more numbers in the side cameras (43 moments,
  two agents each); no person confirmed them. That put right swapped or wrong names in qualifications 32 and 57. 5614 (67% confirmed) and 11480 (71%)
  stay weak. The absences of 11390 (qualification 7), 9303 (33 and 57) and 8223 (47) were judged by Claude agents too. The software itself uses the side cameras in one match only.
  The red wall in the camera fit is off by 3 to 4 inches. Robots are out of sight for 8.5% of the time with the short gaps counted.
- **Kentwood** (Michigan): 93 of 94 matches. Qualification 60 is left out, because its video has another screen layout. 92% of the names are
  confirmed. One camera, so no scoring attempts are counted; fuel per robot fits the official ratings well (correlation 0.97 over the
  qualification matches). In 97 of 186 alliances the counted fuel is below the official number, by 1 to 18 (median 4, 512 of 30,907 in all,
  1.7%). The score bar stops at the buzzer, so fuel still in flight is missing, and in 65 of 93 matches there is no results screen we can use
  to fill it in (37 show none, 25 don't name the match, 3 can't be read). Human players get 11.4% of the fuel. In 20 bursts of throws checked by
  eye in the two matches where they get the most, all came from behind the wall. That 904 (qualification 6), 6081 (23), 5166 (64) and 10664 (73)
  were absent was judged by two Claude agents each; no person confirmed it. 904 in qualification 31 and 6081 in 18 stood
  hidden behind the hub, 6081 from about 5 seconds in, so their numbers are left out. In qualification 55 the track of 10664 is wrong
  from about 48 to 105 seconds; that is still to be put right.
- **Hemlock** (a division of Michigan's state championship): 91% of its names are confirmed. One camera, so no scoring attempts are
  counted. Fuel per robot fits the official ratings less well than at most events (correlation 0.87), because few scoring attempts are seen
  in its high, wide picture. In qualifications 2, 4 and 58 and playoff 10 the results screen could not be read, and 7 alliance totals
  are 4 to 17 fuel too low. Qualification 35 is left out: its video skips 43 seconds of the match. A Claude agent entered team 33's
  number in three matches; no person confirmed it.
- **Rocket City** (Huntsville, Alabama): 94 of 95 matches, the first event from Alabama. There is no video of qualification 38. 94% of the names are confirmed,
  and fuel per robot fits the official ratings well (correlation 0.97 over the qualification matches). 186 of 188 alliance totals are exactly the official ones; the
  other two (playoff 5) are 7 and 9 fuel too low, because its video has no results screen. In eight matches the video shows another picture during the first
  0.6 to 14.6 seconds, so those robots have no starting place. In qualification 11 that is most of the autonomous period: what its robots did there is given as
  not known, not as 0. In qualification 69 two red robots were stuck behind the blue hub for a long time, so that match has the most time
  unseen. That 5125 (qualification 3), 3492 (42) and 5842 (63) were absent was judged by two Claude agents each; no person confirmed it.
- **Green Country** (Oklahoma): 83 of 92 matches, the first event from Oklahoma, and the first one read with the new number reader of 27 Dec 2026. The broadcast hides the
  near side of the field, about a quarter of the floor, behind the picture of the two side cameras. So red robots are out of sight 21% of the time and blue
  robots 24%, and more names than usual stay open: 73% are confirmed and 20% unknown. Qualifications 1 to 5 and 8 to 10 are left out, because their
  picture hides about half of the floor, and playoff 3, whose camera stood in a different place. All 166 alliance totals are exactly the official ones, and fuel per robot
  fits the official ratings (correlation 0.94 over the qualification matches). Three blue robots were never seen: 10626 (qualification 36), 3465 (48) and 9007 (62). They may
  have stood on the hidden part of the floor all match, so they are given as "may not have played", not as absent. 1832 stood still behind the hub for the whole of
  qualification 42, so its numbers are left out. This was judged by Claude agents; no person confirmed it.
- **Apollo** (a division of the Texas District Championship): the first event from Texas. Qualifications 60 and 88 are left out. In qualification 6 the
  main camera was black for the first 44 seconds, so what its robots did then is given as not known, not as 0. The
  numbers on the bumpers are small and blurred there, so more names than usual stay open: 78% are confirmed and 12% unknown. Of 40 confirmed stretches drawn by
  chance, a Claude agent found 39 right by eye; one could not be judged. All alliance totals are exactly the official ones. One camera, so no scoring attempts are
  counted; fuel per robot fits the official ratings (correlation 0.94 over the qualification matches). In playoffs 10 and 12 the broadcast changed to another cut of
  the field picture for part of the match; those frames were laid back onto the usual picture before the match was measured. From qualification 37 on the camera
  stood a little differently, so heights are not to be trusted there. In qualification 18 only 76 of blue's 132 fuel is given to a robot, because the scorer
  was hidden in the near corner or stood close to another robot. That 4192 (qualification 24) and 8177 (8) were absent was judged by two Claude agents each; no person confirmed it.
- **Aptiv** (a division of Michigan's state championship): 93 of 95 matches. Qualification 34 and playoff 9 are left out. 84% of the names are confirmed. All 186
  alliance totals are exactly the official ones; fuel per robot fits the official ratings (correlation 0.95 over the qualification matches). One camera, so no
  scoring attempts are counted. Part of the field lies outside the picture, 8% of robot time. The blue end of the field is seen worse than the red one: five teams
  (1701, 5152, 1188, 3536 and 4327) are seen for 16 to 23 points less of their time when they play blue, so their numbers in those matches are too low.
  The blue bumpers of 1701 and 6615 are almost black, and the software took them for red in 15 matches; that is put right where it could be (`box_colours.py`).
  5216 was absent in qualification 43. 4237 stood hidden beside the red hub in qualification 46, so its numbers are left out. Two Claude agents judged both;
  no person confirmed it.
- **DTE Energy Foundation** (a division of Michigan's state championship): 94 of 95 matches. Final 1 is left out, because the camera turns during it. 92% of the names are
  confirmed. One camera, so no scoring attempts are counted; fuel per robot fits the official ratings (correlation 0.93 over the qualification
  matches). All 188 alliance totals are exactly the official ones. Human players get 5.1% of the fuel. The blue bumpers of 67 are almost black, and the software
  took them for red in 11 matches. That is put right where it could be (`box_colours.py`), but 67 is seen for only 67% of its time in blue (94% in red), so its
  numbers in those matches are too low. The bumpers were read with the small reader, and the first pass ran without the photo guard; the second pass had it.
  That 3668 (qualification 29), 8126 (33) and 1502 (75) were absent was judged by two Claude agents each; no person confirmed it.
- **Consumers Energy** (a division of Michigan's state championship): 93 of 95 matches. Qualification 29 and playoff 7 are left out. 92% of the names are
  confirmed. One camera, so no scoring attempts are counted; fuel per robot still fits the official ratings (correlation 0.93 over the qualification
  matches). 185 of 186 alliance totals are exactly the official ones; red's in qualification 47 is 15 too low, because fuel was still
  counted after the score bar had vanished. The near edge of the floor lies below the picture, so robots at the near guardrail are partly cut off.
  The blue bumpers of 3656 are almost black: the software often takes them for red or misses the robot, so 3656 has the weakest names (73% confirmed) and
  is lost for 24% of its time. Human players get 6.9% of the fuel; those on the blue side are hardly in the picture.
  That 5982 (qualification 31), 7598 (46) and 3767 (47) were absent was judged by two Claude agents each; no person confirmed it.
- **Mid-Atlantic District Championship:** all 147 matches, with every alliance total exactly the official one. One camera, so no scoring
  attempts are counted; a team's fuel still fits the official ratings well (correlation 0.95). The bumper reader could not read the
  numbers of 32 teams in about 37 matches: two Claude agents read them by eye, and no person confirmed them. 107 matches are flagged for
  a check of the names. Red human players' throws are hardly in the picture. 98 videos begin with the match itself, and in 18 of them up to
  1.4 seconds of autonomous are missing. Robots are out of sight for 3.8% of the time in gaps longer than a second, 7.3% with the short gaps.
- Every robot has a team number, given by software; no person has confirmed them.
- **One version for the whole site** (the re-match, live since 23 Dec 2026): all 2,037 matches that were on the site, of 23 events, were
  computed afresh with the same methods, and 24 more from Durham were added the same evening. Only what was entered by hand and the checked camera fits were kept. It ran in one day on the home PC and
  on rented machines, for about 22 US dollars ([docs/vast-rematch.md](docs/vast-rematch.md)).
- **Time:** the target is one match length, about 160 s a match, and whole events are well under it. On 27 Dec 2026 the home PC (RX 9070 XT) took
  43 minutes for the 85 matches of the NE District UVM Event, 31 s a match. A Mac mini M4 with 16 GB took 5.7 minutes a match on six of them, one at a
  time ([docs/architecture.md](docs/architecture.md#processing-time)). That event's broadcast has only the field camera. Most
  events (33 of the 43 on the site) also show two alliance cameras; those are used too: the 78 matches of the
  ONT District University of Waterloo Event took 70 minutes, 54 s a match. On the same five Waterloo matches, one after the other, the pipeline takes 54 s a match; on the morning
  of 23 Dec 2026, before our own number reader and the faster code, it took 178 s, so it is 3.3 times faster.
  Our own robot detector and photo matcher were in use before too, so this is not a comparison with and without our models.

What the re-match changed, in numbers, and what each part measured in its own test:
[docs/architecture.md](docs/architecture.md#what-the-re-match-brought).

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
- **Where attempts are not or badly counted**: not at all at Cabarrus, UNC Asheville, Hemlock, Consumers Energy, DTE Energy Foundation, Aptiv, Kentwood, Apollo, the Mid-Atlantic District Championship and the Indiana State Championship, whose broadcasts have no alliance views, nor in 23
  matches at Durham, ten at Humber, one at Half Moon Bay and one in Northern California, nor for blue in Chesapeake's qualifications 16, 90, 99 and 105; there the fuel split is the older one. Where 15% or more of an alliance's fuel was
  scored while hardly any attempt was counted, the ranges are wider: 9 of 1,236 alliances at nine Ontario events.
- **Per-robot fuel** is an estimate with a range that was set on simulated matches. No real match has a true count per robot to check
  it against. Alliance totals come from the results screen after the match, which shows the official count, or from the score bar where the
  video has no such screen. 95.6% of the alliance totals are exactly the official count (26 Dec 2026), before the results screen was read 30%. 6.2% of the official
  count goes to no robot (26 Dec 2026): human players get 4.9%, 1.2% has no source, and 0.1% is not read. At Cabarrus it is 25%, mostly given to human players.
  In 1,004 matches, most of them in Houston, no camera shows the throws of one or both human players. Robots' autonomous fuel is probably too high
  there, often by 2 to 3 each; the match and team pages say so.
  One match, Qualification 1 of the provincials' Science division, has no fuel per robot: its scoreboard broke.
- **Time defended** (new) comes from the same rule as close defence, which was checked on 24 stretches of video; the time
  defended itself has had no check against video.
- **Curie**'s recording weaves every frame from two moments. The code undoes that, and since 24 Dec 2026 the site has Curie's matches made that
  way: 76% of named time is confirmed, before 71%. Galileo now has the lowest share in Houston, 74%.
- **Archimedes** was made again on 26 Dec 2026, all 138 matches, for two reasons. The old camera model was inches off along the walls,
  and the software left out a strip of the picture just below the score bar in which fuel flies in plain sight, so whole bursts of throws
  were not counted. The counted scoring attempts rose by 7% (139,000 to 149,000). Fuel per team is now
  nearer to the official ratings (off by 27.8 a match, before 29.3; correlation 0.90, before 0.89). For a single robot in a single
  match no gain could be measured. In 11 stretches of video where it could be judged, a Claude agent who did not know which count was which
  found the new one nearer in ten and could not decide the last. The alliance totals did not change. A robot's fuel in one match moved by 8
  (median), in 197 of 828 cases by more than 20; a team's average over the event moved by 6, for 6 of 75 teams by more than 20.
  In qualification 38 the camera was turned for the first 80 seconds, and that part comes from a straightened copy of the video.
  The other divisions follow one by one, so until then the Houston divisions are not all made the same way.
- **Fuel scored from behind the own hub** is often missed in Houston, because the main camera does not see the robot there. At Archimedes that
  is about one autonomous period in ten and 1.5% of all fuel; the missed fuel goes partly to the robot's partners.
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
| [`src/frc_vision_scout/`](src/frc_vision_scout/) | The pipeline package: `overlay*` score bar, `field*` calibration, `detect*` detector, `identity*` team names (reader, matcher, grades), `view*` alliance views, `track*` tracker, `stalls` broadcast freezes, `not_shown` and `distance_seen` what the video did not show, `one_pass` and `kept_crops` one reading of the video, `native*` the parts in Blood, `render` review outputs, `dashboard_*` export, `batch` event runner, `season_queue` background queue, `tba` and `statbotics` clients, `epa` ratings, `cli` |
| [`src/frc_vision_scout/seasons/`](src/frc_vision_scout/seasons/) | What belongs to one year's game: field, clock and layouts of 2024, 2025 and 2026, and 2026's scoring (`shots*` fuel flights, `view_*` scoring counter, `fuel*` fuel split, `results_screen`) ([docs/seasons.md](docs/seasons.md)) |
| [`dashboard/`](dashboard/) | The static website (HTML, CSS, JavaScript, no build step) and a local server, `server.py` |
| [`hosting/`](hosting/) | Cloudflare Worker, site build, data sync with its privacy check, the script that brings an event in from the batch machine, and the one that counts the site for the docs |
| [`experiments/replay3d/`](experiments/replay3d/) | The three.js 3D replay, developed here and copied into `dashboard/js/replay3d/` |
| [`experiments/synthetic/`](experiments/synthetic/) | Simulated matches with exact truth, and the overlay videos |
| [`experiments/sim_truth_eval/`](experiments/sim_truth_eval/) | Scores each stage against the simulated matches |
| [`experiments/split_check/`](experiments/split_check/) | Judges the fuel split between partners against official fuel counts, with the rating's noise taken out |
| [`experiments/orientation/`](experiments/orientation/) | The robot heading study |
| [`experiments/robot_types/`](experiments/robot_types/) | What kind of scoring mechanism each robot has, read from match video, for the 3D replay |
| [`experiments/new_game_detector/`](experiments/new_game_detector/) | Teaching the robot detector a new game from a few labelled pictures |
| [`experiments/pc_rematch/`](experiments/pc_rematch/), [`experiments/vast_rematch/`](experiments/vast_rematch/) | Whole events on the home PC and on rented machines: setup, checks before an event goes out |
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

The tests need no videos, models or keys:

```sh
uv run python -m pytest tests                                    # the pipeline, about 12 minutes on a Mac mini (M4)
node --test tests/dashboard/*.mjs tests/hosting/*.mjs            # the website, a second
```

The website also runs with public data only: `python3 dashboard/get_data.py` fetches one event, then `python3 dashboard/server.py`.

The scripts in `experiments/pc_rematch/`, `experiments/vast_rematch/` and parts of `experiments/synthetic/` are made for the author's own
computers and rented machines. They are here as a record, not as tools for others.

Each step needs inputs that are not in the repository (next section). The full reference (per-match inputs, the
calibration steps, environment switches, output files, batch verdicts) is [docs/pipeline.md](docs/pipeline.md).
The site is described in [dashboard/README.md](dashboard/README.md), hosting in [hosting/README.md](hosting/README.md).

## What is not in the repository

Deliberately left out, and what you would need to supply:

| Left out | Why | To run, you need |
|---|---|---|
| Match videos | Large; they are the broadcasters' recordings | Full Field videos at 1920x1080 in `data/videos/`, or an archive folder named by `FRC_NAS_DIR`, filed by event and named by Blue Alliance match key |
| `data/` (outputs, labels, caches, exports) | Large and regenerated by the pipeline | Created as you run; per-match settings come from `batch prepare` or `frc_vision_scout.tba match-input` |
| Model weights | Large binary files | Our models from [Hugging Face](https://huggingface.co/jonathannorris/frc-vision-scout), downloaded into `data/work/models/`: robot finders, number reader, visual matcher and angle model ([docs/models.md](docs/models.md) has the commands and the licences). The matcher also needs Meta's DINOv2 base model, and a photo library that the software fills as it goes ([docs/pipeline.md](docs/pipeline.md#combined-naming-the-default-with---identity-since-19-dec-2026)) |
| Python environment | Machine-specific | `uv sync` (add `--extra identity` for bumper reading); `ffmpeg` for review videos |
| API keys | Secrets | A Blue Alliance read key in a git-ignored `.tba_key` file in the project root; the Cloudflare login for publishing comes from `wrangler login` |

Without detector weights nothing from detection onward runs. Without the TBA key, the batch can still run from an
existing TBA cache, but schedules and results cannot be fetched.

## Documentation

- [CONTRIBUTING.md](CONTRIBUTING.md): how to help, and what runs without the models.
- [docs/README.md](docs/README.md): index of the docs.
- [docs/architecture.md](docs/architecture.md): stages, models, machines, site, hosting, 3D replay, lessons.
- [docs/pipeline.md](docs/pipeline.md): running reference.
- [docs/identity.md](docs/identity.md): robot identity, what is live and what is experiment.
- [docs/headings.md](docs/headings.md): which way each robot points.
- [docs/models.md](docs/models.md): the trained models, where to download them, and their licences.
- [docs/season-queue.md](docs/season-queue.md): whole events as a background job.
- [docs/training-data.md](docs/training-data.md): the public training pictures of our models.
- [docs/vast-rematch.md](docs/vast-rematch.md): whole events on rented machines.
- [docs/seasons.md](docs/seasons.md): what belongs to one year's game, and how to add the next.

## License

The code written for this project is MIT: see [LICENSE](LICENSE). You may reuse any of our own files under it.

**The program as a whole is under AGPL-3.0.** It finds robots with [Ultralytics](https://github.com/ultralytics/ultralytics) YOLO, which is
AGPL-3.0, and so are the robot detectors trained with it. If you share the whole program, or something built on it with
the detector in it, or let people use a changed version over a network, AGPL-3.0 applies: offer the complete source under
that licence. Ultralytics' [licence page](https://www.ultralytics.com/license) goes further and asks for your entire project under AGPL-3.0, or its
paid Enterprise licence. Read it before you use the detector in your own project.

Only `detect.py`, `detect_train.py` and `detect_compiled.py` in `src/frc_vision_scout/` and `experiments/orientation/detcpu95.py`
use Ultralytics. The website does not run it.

Not ours, so not covered by the MIT licence:

- **Pictures and clips from broadcasts** (`docs/images/`, `dashboard/img/landing/clip*`, `experiments/synthetic/images/`), and the score bar
  characters cut from them (the `*_templates.npz` files, `tests/nccab_shift_box.png`), belong to the event broadcasters.
- **FIRST's REBUILT artwork** belongs to FIRST. It can be seen in the broadcast pictures and in the simulated matches
  (`experiments/synthetic/sim_matches_images/`, `dashboard/img/landing/sim_*.jpg`, `docs/images/simulated-match.jpg`).
- **Team icons** (`dashboard/img/teams/avatars.png`) belong to the teams. They come from The Blue Alliance.
- **`src/frc_vision_scout/epa.py`** follows the code of [Statbotics](https://github.com/avgupta456/statbotics) (MIT, Copyright (c) 2020 Abhijit Gupta): its licence is in [THIRD_PARTY.md](THIRD_PARTY.md).
- **`experiments/synthetic/baku_hip.diff`** changes files of [Baku](https://github.com/anomalyco/baku) and is under its licence, GPL-3.0-or-later.

**The trained models** are not in this repository. They are on [Hugging Face](https://huggingface.co/jonathannorris/frc-vision-scout): the number reader and the angle model
under MIT, the robot finders under AGPL-3.0, the matcher's checkpoint under Apache-2.0 ([docs/models.md](docs/models.md)). The scouting data is not covered by the
code's licence.

This is not an official FIRST project.
