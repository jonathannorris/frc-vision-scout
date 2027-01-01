# Seasons: what belongs to one game, and how to add the next

The pipeline was built for the 2026 game (REBUILT). Every January there is a new one. This page says which parts of the code are the
same for any game, which are tied to 2026, how the two are kept apart, and what a person has to do for a new season.

## Event calendars on the website

`/events` and the homepage follow the newest year with a published match. A date on the calendar or an event in the queue
doesn't change the year. Each season also has a permanent list at `/events/<year>`. Event and match keys already include
the year, so `/event/<key>` and `/match/<id>` stay the same. `/teams/<year>` lists a season's teams; our own team
statistics and `/team/<number>` are still for 2026.

| Season | Game | Official events in the saved list | Events with tracking |
| --- | --- | ---: | ---: |
| 2024 | CRESCENDO | 190 | 0 |
| 2025 | REEFSCAPE | 203 | 0 |
| 2026 | REBUILT | 215 | 192 |
| 2027 | | 224 | 0 |

The 2027 list is provisional. Save The Blue Alliance responses for `/events/<year>` and `/districts/<year>` as
`events_<year>.json` and `districts_<year>.json` in one folder for all four years. With the match export in
`data/dashboard`, run these from the repository root when the schedule changes.

```sh
python3 dashboard/seasons.py path/to/saved/answers
python3 dashboard/landing_bake.py
```

The first command works offline. It keeps event types 0 through 6, preserves TBA's zero-based week and writes
`data/lists/season-<year>.json` keyed by event. `lists/seasons.json` gives the default year and each year's game,
event count and tracked event count. Typing in either event search loads `lists/event-search.json` with names, places
and dates across seasons. Browsing a year only needs that year's calendar. The second command refreshes the homepage
and the sitemap. Use `python3 dashboard/sitemap.py` to refresh just the sitemap.

`/teams/2024`, `/teams/2025` and `/teams/2027` need a team list each. Save The Blue Alliance's `/teams/<year>` (all pages
in one list) as `teams_<year>.json` in the same folder, then run:

```sh
PYTHONPATH=src .venv/bin/python dashboard/season_teams.py path/to/saved/answers
```

It works offline and writes `data/lists/teams-<year>.json`. A season with results in `data/epa_results/<year>/` gets every
team that played an official match: record (playoffs included), number of events, EPA from `epa.py`, district and whether it
played in Houston. A team belongs to the district where it played most, its district championship first, so a guest stays
with its own district (`epa.py` takes the first one it finds). A season without results gets the registered teams and their
rookie years. Places are worked out on the page from the EPA shown, so equal numbers share one. Numbers 9970 to 9999 are
left out. Those lists change only when the saved answers do: for 2027, as teams register. The four years are never team
numbers in `/teams/<number>`; team 2027 is at `/team/2027`.

Keep those calendars and team lists beside the export on the publishing machine. They are ignored by Git. The local server, packer
and publisher use `dashboard/site_lists.py` to update the counts, tracking flags and default from the matches they
actually include. A local download without calendars still lists its tracked events.

`dashboard/js/seasons.js` records which scoring tables, field file and periods the site can use for each game.
For 2024 and 2025 the calendar works without a field or scores. Before adding tracked matches from another season,
split team statistics and downloads by year, supply the right field, and check the match views and their Markdown pages.

Off-season events (The Blue Alliance's types 99 and 100) are not in these calendars. The pages take them from `index.json` and list them
in a group of their own, outside every number of the season: see "Off-season events" in `dashboard/README.md`.

## The shape

One folder per season, and one line that picks it:

```
src/frc_vision_scout/
  seasons/
    __init__.py     FRC_SEASON=2025 picks seasons/y2025; unset = 2026. `game` is that folder; a match of another year is refused
    parts.py        what every field.py builds from (inch, rectangle)
    y2026/          REBUILT:    __init__.py (clock, layouts, stages), field.py, and its scoring: shots*, view_launches, view_balls, view_passes, fuel*, standstill, clock_gap, results_screen, right_play
    y2025/          REEFSCAPE:  the same, plus overlay_templates.npz (its bar's digits)
    y2024/          CRESCENDO:  the same
  field_geometry.py the picked season's field.py, and what is the same for every field (tag corners, guardrail and floor lines)
  moved.py          old names of the modules that moved: frc_vision_scout.fuel is seasons.y2026.fuel, the same module
  everything else   asks `game` or field_geometry
```

- **One process works on one season.** The queue runs one event at a time, so nothing has to switch between games while it runs.
- **No framework.** There is no base class and no registry. A season is a Python folder with the names listed below. A missing name is an
  error at the first use.
- **2026's results stay byte for byte the same** at every step.

### What a season gives

| Name | In | What it is | 2026 |
|---|---|---|---|
| `NAME` | `__init__.py` | the game's name | REBUILT |
| `AUTO_S`, `TELEOP_S` | `__init__.py` | first value the clock shows in each period | 20, 140 |
| `BARS`, `LAYOUTS` | `__init__.py` | where the broadcast draws the clock, the field camera and the alliance views; which graphics lie over them | in `layout.py` (many) |
| `overlay_templates.npz` | file | the bar's digits, only when its letters differ from 2026's | beside `overlay.py` |
| `VIEW_CAMERAS` | `__init__.py` | measured alliance-view cameras of this season, or `None` | `view_camera_library.json` |
| `STAGES` | `__init__.py` | what runs after the tracker, in order. Empty: a run ends with the tracks | shots, fuel, figures, export |
| `FIELD_LENGTH`, `FIELD_WIDTH`, `GUARDRAIL_H`, `TAG_SIZE`, `TAGS` | `field.py` | size of the field, places of the AprilTags | from WPILib's JSON |
| `WALL_TAGS` | `field.py` | the tags on the two alliance walls, by alliance, in pairs: the check of a camera fit at the edges of the picture (`field.check_walls`) | `{}` where there are none; nothing is judged then |
| `elements()`, `LOW`, `HIDES_TO` | `field.py` | what stands on the field, and what of it hides the floor behind | hubs, bumps, trenches, towers, depots |
| `SOLIDS` | `field.py` | where a robot's centre cannot be | the two hubs |
| `SPANS`, `NO_LINE` | `field.py` | which parts of the guardrail and which floor lines are there | all |
| `zone_bounds()` | `field.py` | zones along the field | five zones |
| `landmark()` | `field.py` | extra points for a camera fit by hand | tower uprights |
| `POSTS`, `draw_more()` | `field.py` | thin posts on the camera overlay; small parts and labels of the drawing. May be empty | towers, outposts, labels |

## What is generic and what is not

Line counts are those of 24 Dec 2026; the column "tied by" names the constants to look for.

| Part | Modules | Generic? | Tied to 2026 by |
|---|---|---|---|
| Video, frames, interlacing | `video`, `interlace`, `config`, `parallel`, `gpu_share`, `stage_limit`, `bar_video` | yes | `interlace` names the `cmp2026` layout for its picture parts |
| Screen layouts | `layout`, `layout_change` | mechanism yes, content no | `CANON` (the small bar's places), `LARGE`, `COMPOSITES`, `STRIPS`, `ABOVE_MASKS` |
| Score bar and clock | `overlay`, `overlay_templates` | clock yes, rest no | 0:20 and 2:20 (now `game.AUTO_S`, `TELEOP_S`); `N / target` counters, `k / 6` shift, hub arrows; digit templates |
| Camera fit | `field`, `field_landmarks`, `fit_rule`, `wall_plates` | yes | drawing of hubs and towers; the limits in `check_robots_on_field` (10 to 15.45 m along the field, 4.6 to 7.4 m across) come from 2026 matches; `MANUAL_PICKS` is one match |
| Robot detector | `detect`, `detect_train`, `detect_eval`, `detect_compiled` | code yes, weights no | trained on 2026 pictures only |
| Alliance views | `views`, `view_tags`, `side_views` | yes | `view_camera_library.json`; `expected()` skips tags lower than 0.7 m (2026's wall tags) |
| Tracking | `track`, `track_milp`, `track_joint`, `track_views`, `track_noshow` | yes | `hub_boxes` (now `SOLIDS`); tuned on 2026 matches |
| Colours of a robot, boxes with the wrong alliance colour | `track_appearance`, `box_colours` | nearly | masks yellow, the colour of 2026's fuel, as well as the grey carpet |
| Naming | `identity*` | yes | the matcher's and reader's weights saw 2026 robots; photos never cross seasons |
| Freezes and rewinds | `stalls` | yes | also compares the fuel counters and the shift; without them it has the clock and the picture |
| Match length, seconds after the buzzer | `match_window` | trimming yes | `FINAL_MAX_S`; knows every fuel and shift file by name |
| Headings | `headings` | nearly | which side is the front is learnt from scoring at the hub |
| Fuel in flight, attempts, passes | in `seasons/y2026/`: `shots*`, `view_launches`, `view_balls`, `view_passes`; kernels in `native` | no | yellow, ball radius, hub place and height, human players' places |
| Fuel per robot | in `seasons/y2026/`: `fuel*`, `standstill`, `clock_gap`, `results_screen`, `right_play` | no | counters, shifts at 0, 10, 35, 60, 85, 110 s, hub arrows |
| What the video did not show | `not_shown`, `distance_seen` | rule yes | the parts of a match (auto, shifts, end game) are 2026's |
| Defence, dead time | `defence`, `dead_time` | rules yes, zones no | the opponents' side comes from 2026's zones |
| Site data | `dashboard_export`, `dashboard_season`, `dashboard_extras`, `render` | half | tracks, names and distances are generic; periods, fuel, lanes past the hub and `field.json` are not |
| Blue Alliance, ratings | `tba`, `statbotics`, `epa` (`PARTS`, `slim_side`) | yes | `hubScore` in the score breakdown |
| Queue, batch | `batch`, `batch_matcher`, `season_queue`, `season_page`, `one_pass`, `kept_crops` | yes | the list of stages after the tracker |
| Robot sizes for the 3D replay | `robot_sizes` | no | low or tall is read from drives under 2026's trench |
| Website | `dashboard/`, [frc-match-3d-replay](https://github.com/jonathannorris/frc-match-3d-replay) | half | field drawing, 3D field, fuel charts, the words |

## The order of the move

Each step is one commit, tested on finished 2026 matches with byte-for-byte equal files.

1. **Done (24 Dec 2026):** `seasons/`, field, clock, bars and layouts of other seasons, digit templates per season, a run that ends with the
   tracks where the season has no scoring. This was enough to run 2024 and 2025.
2. **Done (24 Dec 2026): stages after the tracker as a list of the season.** `game.STAGES` names them; the batch, the command line and the queue build their
   lists from it. How each stage is run still stands in `batch.task_post` and `cli.run_stage`; that moves with the modules in step 3.
3. **Done (24 Dec 2026): the scoring modules moved into `seasons/y2026/`:** 19 modules of `shots*`, `view_*`, `fuel*`, `standstill`, `results_screen`, `right_play` and their two data files. Only imports changed.
   Old names go on working (`moved.py`), also `python -m frc_vision_scout.fuel`; code of the package imports from the new place. A copy of the code updated without deleting
   (rsync without `--delete`) would keep the old files, and those would win: the package then refuses to be imported and names them. **`native` stayed:** the tracker's solver is one of its kernels. `prefetch` went to
   `parallel` and `row_comb` to `interlace`, because the detector and every video use them. `batch.task_post`, `cli.run_stage`, `one_pass`, `overlay`, `dashboard_export` and `native` still name 2026's modules
   themselves; a second game with scoring needs a place there for its own, and what that has to look like shows only with the game.
4. **The export in two halves:** tracks, names, distances, headings (shared) and the game's tables (season). The biggest step, since `dashboard_export` and
   `match_window` mix both in one file.
5. **The score bar:** `overlay` keeps clock and team numbers; the counters, shift and arrows become fields of the season's bar.
6. **The site** now lists four seasons. The next step is to use each game's field and periods throughout the match views
   and keep every team's figures within one season.

The remaining work in steps 4 to 6 depends on what the 2027 game needs.

### What stays where it is

- **2026's layouts in `layout.py`.** They are measured, tested and used by name in six modules. Moving them changes nothing for a new season, whose layouts are added in its folder.
- **`field_geometry.py`** as the name everything imports.
- **The tracker's numbers.** They were tuned on 2026 but describe robots, not the game.
- **Match folders and file names.** Seasons do not collide: every match key starts with its year.

## A new season, step by step

In January, after kickoff (first Saturday of the month):

1. **The field, the same day.** Copy `seasons/y2026` to `seasons/y2027`, keep `__init__.py` and `field.py`, set `STAGES = ()`. Take field size and tags from WPILib's
   `2027-*.json` (it ships with the kickoff release), the sizes of the big elements from the game manual, section "Arena". Fill `elements()` and `SOLIDS`. About two hours.
2. **The clock.** `AUTO_S` and `TELEOP_S` from the manual.
3. **The first broadcast** (week 1, end of February; some teams stream practice events earlier). Take one still of every screen layout. Measure in the picture: the clock, a strip of white beside it, a strip of
   each alliance's colour, the rows of the field camera, the rows of the alliance views and every graphic over them. Write them into `BARS` and `LAYOUTS`.
   **Then look at one frame every 10 seconds of one match per division for a change of layout.** In 2025 all 16 matches looked at show other cameras in the two lower
   pictures for the last 20 seconds, and in 5 of the 8 of the Technology Division the field picture sits 90 rows higher then. Such a change goes into the match's `match.json`:
   `"broadcast": {..., "later": {"from_frame": 4289, "field_dy": 90, "views": false}}` (first analysis frame of the new layout; rows the field picture has to go down again; whether
   the alliance views are still shown). `layout_change.py` compares the first minutes with the last seconds of every match whose camera is fitted anew, and the match list then says
   "the broadcast changes during the match". By hand: `python -m frc_vision_scout.layout_change <match>`. It looks only at matches with their own fit: a match that reuses a camera is not looked at.
4. **The digits.** Read one whole match. When the clock jumps, cut the ten digits from that match into `overlay_templates.npz`. 2024 and 2025 both needed this, and ten seconds of one match gave all of them.
5. **The camera.** One fit per event: read the centres of 8 to 12 tags in the median picture, run `field_landmarks --auto` and `field`, look at the overlay (walls, floor edges, tags at both ends).
6. **A trial** of three matches with `FRC_SEASON=2027 ... batch run --until track`. Look at the tracks before any scoring is written.
7. **The detector.** 25 to 50 labelled stills from the first broadcast weekend: see "Teaching the detector a new game" below.
8. **Scoring,** the only part that has to be thought out anew: `seasons/y2027/` gets its own stages, and their names go into `STAGES`.

## What the experiment on 2024 and 2025 says

On 24 December 2026 today's pipeline followed the robots of six matches each of the Ontario provincials of 2024 and 2025, without new training and without any scoring (experiment 110). Everything judged by eye was judged by a
Claude agent, not by a person.

| | 2024 | 2025 | 2026 |
|---|---|---|---|
| Robots found in stills (every robot of which something shows) | 228 of 317 (72 %) | 184 of 314 (59 %) | 139 of 163 (85 %) |
| Time seen by the field camera | 76 % | 69 % | 86 % |
| Not seen for more than a second | 10 % | 15 % | 6 % |
| Names confirmed / probable / unknown | 69 / 13 / 18 % | 57 / 19 / 24 % | 80 / 11 / 9 % |
| Names read blind: right / cannot tell / wrong | 59 / 1 / 0 | 54 / 0 / 1 | 59 / 1 / 0 |
| Wrong names seen in full matches | 7 in 4, longest about 4 s | 12 in 4, longest about 4 s | none in 1 |

**The field, the clock, the cameras and the names carry over. The detector does not.** It misses robots of a shape it has not learned, 2025's with their lifts most of all, and hardly ever sees one where there is none.
A lower threshold does not repair that: from 0.3 to 0.1 it finds 9 of 31 missed robots in 2025 and adds 6 boxes on no robot. Training does (next section).

**Numbers of 2026 in shared code that got in the way**

- `field.check_robots_on_field` looks at boxes of confidence 0.7 and more and wants them in 100 places of the picture. With 2025's weaker detector only 2 of 16 matches were judged at all, so it said nothing about four of the five whose field
  picture jumps. At 0.6 it judges 10 and refuses four of the five and no other. **With a new game, read "not judged" as "not checked".** Its limits along and across the field held for 2024.
- `view_tags.expected` skips tags lower than 0.7 m (2026's wall tags). In 2025 12 of 22 tags are that low. A season's own file of view cameras can name its tags and limits (`seasons/y2025/view_cameras.json`).
- `overlay`'s digit templates of 2026 misread the clock of both years. Each season brings its own.
- `track_appearance` masks yellow, the colour of 2026's fuel. What that does to other games was not measured.
- A team that did not play has to be entered, as in 2026 (`no_show_checks.json`): the rule flagged 9525 in 2025oncmp1_qm9 but did not empty its slot.

## Teaching the detector a new game

25 labelled stills of 2025, trained for six minutes on top of today's weights, raised the share of robots found in other matches of the same event from 65 to 92 % (281 robots at least a third visible, 60 stills).

| Stills | Found | Partly hidden ones found | Boxes on no robot | 2026: found | 2026: boxes on no robot |
|---|---|---|---|---|---|
| 0 | 183 (65 %) | 19 of 100 | 0 | 94.0 % | 59 |
| 25 | 258 (92 %) | 78 | 6 | 93.8 % | 91 |
| 50 | 258 (92 %) | 78 | 5 | 94.3 % | 115 |
| 100 | 266 (95 %) | 85 | 7 | 94.7 % | 99 |

**What it does to the tracks** (the 100 stills; six matches that were not trained on, everything from the detection on made anew):

| | Today's detector | 100 stills learned | 2026 |
|---|---|---|---|
| Time seen by the field camera | 69 % | 84 % | 86 % |
| Not seen for more than a second | 15.1 % | 4.9 % | 5.6 % |
| the six matches | 22.6, 20.0, 6.5, 21.0, 14.7, 7.1 | 7.7, 7.0, 2.3, 7.1, 4.1, 1.9 | |
| Names confirmed / probable / unknown | 57 / 19 / 24 % | 65 / 19 / 16 % | 80 / 11 / 9 % |
| 81 blind questions: not seen / right / wrong | 26 / 54 / 1 | 13 / 68 / 0 | |

Lost time is then where it is in 2026. The names stay behind, and for 10 of 35 robots the confirmed share went down; the reader and the matcher have learned nothing of the new season, which was not tried. The test matches come from the same two
divisions as the stills, partly with the same robots. Tracks were made with the weights of 100 stills only, not with those of 25 or 50.

50 stills of one division alone found 88 % in the other division, against 90 % with stills of both and 67 % before. One run each, one agent's labels; differences under about 4 points say nothing. A venue with another camera will probably do worse than these.

**What to collect, in the first weekend with a broadcast**

1. **25 to 50 stills to train on,** ten a match, from as many matches and teams as there are, and from two venues or divisions if there are two. `new_game.py stills` spreads them over the whole match, so that the start, the end and
   every corner are in it. Do not pick the pretty ones: the gain is in the robots behind people, structures and plexiglass.
2. **30 to 60 stills to test on,** from other matches. Without them nobody knows whether it helped.
3. **One still of every screen layout,** and one frame every 10 seconds of one match per division (step 3 above).
4. **Ten seconds of one clock** for the digits.

**How** (`experiments/new_game_detector/new_game.py`; the matches need the batch as far as the detection, `--until detect`)

```sh
export FRC_SEASON=2027 PYTHONPATH=src       # and FRC_OUT_DIR, FRC_WORK_DIR, FRC_NAS_DIR as for the batch; from the project folder
N="python experiments/new_game_detector/new_game.py"
$N stills lab27 --train 2027xx_qm3 2027xx_qm8 ... --test 2027xx_qm5 2027xx_qm12 ...
#   look at lab27/sheets, write lab27/labels.txt (the format is at the top of new_game.py)
$N labels lab27                             # then look at lab27/drawn: a second person or agent, some of them without seeing the labels
$N tiles lab27 --counts 25 50 --old <the images/train folders of today's training tiles>
python ~/frc-train/train.py --data lab27/50.yaml --base <copy of robot_pose.pt> --epochs 10 --imgsz 640 --batch 4 --workers 2 \
    --close-mosaic 3 --name new50 --hyp scale=0.5 optimizer=AdamW lr0=0.0005 warmup_epochs=1      # on the PC's card
$N predict lab27 <copy of robot_pose.pt> today; $N predict lab27 runs/new50/weights/last.pt new50
$N score lab27 today new50
```

`train.py` is the training script on the PC (`~/frc-train`). Its card is shared: take the lock `~/frc-cmp-lock` and ask who runs the queue.

**Time:** labelling 160 stills took one agent under half an hour, a run on the PC's card 6 to 8 minutes, a test under a minute.

**Before the new weights are used**

- The share found on the test stills is up by more than 4 points, and the boxes on no robot stay under about one in ten stills. Look at ten stills with the new boxes: a number can come from boxes on carts.
- Run two or three test matches with the old and the new weights and compare what counts: time not seen, names, and names read off the bumpers by someone who does not know which version is which.
- **Today's weights stay for 2026.** The new ones find no more robots there and put half as many boxes again, or twice as many, where there is none. They belong in the new season's own work folder (`FRC_WORK_DIR`/models/robot_pose.pt), never over the file in use.
