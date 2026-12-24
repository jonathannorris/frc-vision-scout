# Seasons: what belongs to one game, and how to add the next

The pipeline was built for the 2026 game (REBUILT). Every January there is a new one. This page says which parts of the code are the
same for any game, which are tied to 2026, how the two are kept apart, and what a person has to do for a new season.

## The shape

One folder per season, and one line that picks it:

```
src/frc_vision_scout/
  seasons/
    __init__.py     FRC_SEASON=2025 picks seasons/y2025; unset = 2026. `game` is that folder; a match of another year is refused
    parts.py        what every field.py builds from (inch, rectangle)
    y2026/          REBUILT:    __init__.py (clock, layouts, stages), field.py, and its scoring: shots*, view_launches, view_balls, view_passes, fuel*, standstill, results_screen, right_play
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
| Video, frames, interlacing | `video`, `interlace`, `config`, `parallel`, `gpu_share`, `stage_limit` | yes | `interlace` names the `cmp2026` layout for its picture parts |
| Screen layouts | `layout` | mechanism yes, content no | `CANON` (the small bar's places), `LARGE`, `COMPOSITES`, `STRIPS`, `ABOVE_MASKS` |
| Score bar and clock | `overlay`, `overlay_templates` | clock yes, rest no | 0:20 and 2:20 (now `game.AUTO_S`, `TELEOP_S`); `N / target` counters, `k / 6` shift, hub arrows; digit templates |
| Camera fit | `field`, `field_landmarks`, `fit_rule` | yes | drawing of hubs and towers; the limits in `check_robots_on_field` (10 to 15.45 m along the field, 4.6 to 7.4 m across) come from 2026 matches; `MANUAL_PICKS` is one match |
| Robot detector | `detect`, `detect_train`, `detect_eval` | code yes, weights no | trained on 2026 pictures only |
| Alliance views | `views`, `view_tags`, `side_views` | yes | `view_camera_library.json`; `expected()` skips tags lower than 0.7 m (2026's wall tags) |
| Tracking | `track`, `track_milp`, `track_joint`, `track_views`, `track_noshow` | yes | `hub_boxes` (now `SOLIDS`); tuned on 2026 matches |
| Colours of a robot | `track_appearance` | nearly | masks yellow, the colour of 2026's fuel, as well as the grey carpet |
| Naming | `identity*` | yes | the matcher's and reader's weights saw 2026 robots; photos never cross seasons |
| Freezes and rewinds | `stalls` | yes | also compares the fuel counters and the shift; without them it has the clock and the picture |
| Match length, seconds after the buzzer | `match_window` | trimming yes | `FINAL_MAX_S`; knows every fuel and shift file by name |
| Headings | `headings` | nearly | which side is the front is learnt from scoring at the hub |
| Fuel in flight, attempts, passes | in `seasons/y2026/`: `shots*`, `view_launches`, `view_balls`, `view_passes`; kernels in `native` | no | yellow, ball radius, hub place and height, human players' places |
| Fuel per robot | in `seasons/y2026/`: `fuel*`, `standstill`, `results_screen`, `right_play` | no | counters, shifts at 0, 10, 35, 60, 85, 110 s, hub arrows |
| Defence, dead time | `defence`, `dead_time` | rules yes, zones no | the opponents' side comes from 2026's zones |
| Site data | `dashboard_export`, `dashboard_season`, `dashboard_extras`, `render` | half | tracks, names and distances are generic; periods, fuel, lanes past the hub and `field.json` are not |
| Blue Alliance, ratings | `tba`, `statbotics`, `epa` (`PARTS`, `slim_side`) | yes | `hubScore` in the score breakdown |
| Queue, batch | `batch`, `batch_matcher`, `season_queue`, `one_pass` | yes | the list of stages after the tracker |
| Website | `dashboard/`, `experiments/replay3d` | half | field drawing, 3D field, fuel charts, the words |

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
6. **The site:** `field.json` comes from the season already; the pages get the season from the index and show only the tables a season has.

Steps 4 to 6 are better done with the 2027 game known, because only then is it clear what the second game needs.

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
7. **The detector.** See "What the experiment on 2024 and 2025 says" below.
8. **Scoring,** the only part that has to be thought out anew: `seasons/y2027/` gets its own stages, and their names go into `STAGES`.
