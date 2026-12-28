# Robot headings

Which way each robot's chassis points, about five times a second. On by default since 22 Dec 2026: `FRC_HEADINGS=0` turns it off.
Code: `src/frc_vision_scout/headings.py`; study: `experiments/orientation/`; tests: `tests/test_headings.py`.

## The key in frames.json

One added top-level key, `headings`. Nothing else in the export changes. The 3D replay reads it. The events on the site have it since the re-match of 23 Dec 2026.

```json
"headings": {
  "f0": 180, "step": 6,
  "robots": {
    "R1": {"deg": [174, 174, 171, null, 85], "sure": "ffa-u"}
  }
}
```

- Entry `i` belongs to video frame `f0 + i * step` (the same frame numbers as `tracks_f0`; time = frame / fps).
- `deg`: whole degrees, 0 to 359, the heading of the robot's front (the side of its intake) on the floor, in the plane
  of `tracks[slot].x, y`: 0 = along +x (from the blue wall to the red wall), 90 = along +y (toward the main camera).
  A point `d` metres ahead of the robot is `x + d cos(deg)`, `y + d sin(deg)`. `null` = no heading.
- `sure`: one character per entry.

| Character | The angle | The front |
|---|---|---|
| `f` | sure | sure |
| `a` | sure | not settled: the robot may really face `deg` + 90, 180 or 270 |
| `u` | a guess | a guess |
| `-` | none (`deg` is null) | none |

- **Absent means no heading:** no `headings` key (the option was off, or an older export), a robot missing from `robots`
  (never seen well enough), a `null`. Never fill these with the direction of travel without saying so.
- Between two entries, turn the short way round. Across a `null`, do not.
- With `a`, the shape drawn on the floor is right and its front may not be. A replay can still draw the bumper square, and
  show no front, or keep the side it drew before.
- Entries cover the match only, from the start of autonomous to the buzzer. They have their own time grid, so cutting the
  tracks to the match window does not touch them.

Size: about 23 kB a match before compression (frames.json is about 1.7 MB).

## Files

| File | What |
|---|---|
| `work/<match>/headings/looks.npz` | every look: frame, camera, place, 120 probabilities. Remade from the video or from stored pictures |
| `out/<match>/headings.csv` | frame, slot, angle (0-90), sure, cams (`f` field, `r` red view, `b` blue view), quarter, front_sure, front_p |
| `out/<match>/headings.json` | settings, weights, share of sure time per robot, what the match says about each front |

The angle is good to a quarter turn because a square robot looks the same every 90 degrees. The front is the quarter turn on top
of it, with its own certainty.

## Running it

- **In the pipeline** (unless `FRC_HEADINGS=0`): with one reading of the video (`FRC_ONE_PASS=1`, the season queue) the looks are taken in the robot detector's
  pass, also where there are no alliance views. Without it the alliance-view pass takes them in the frames it decodes anyway, and a match
  without alliance views gets a decode of its own. The batch turns the looks into headings just before the export.
  In the detector's pass the robots are cut group by group, and the pictures are used when they are those that `detections.csv` would give: the same frames, positions and
  scales equal to a millionth of a pixel (`headings.SAME_PX`), every robot cut at the same whole pixels, so the pictures are equal to the byte. Until 28 Dec 2026 the
  computed scales had to be equal to the last digit; rounding of 1e-13 refused the pictures of most matches, and the video was read once more for the same ones.
  Cost on the home PC with two cores, before the one reading: 8 to 10 s a match on top of a view pass of 27 to 36 s, plus about 6 s once per process
  (the card builds its kernels); 0.3 s in the batch. A decode of its own takes about 20 s.
- **In the season queue:** put the two files into the queue's own `data/work/models/headings/`, or name them under `env` in `queue.json`:
  `FRC_HEADINGS_WEIGHTS` and `FRC_HEADINGS_FRONTS` (full paths). The views and final phases then do the rest.
- **Alone, on a finished match:** `python -m frc_vision_scout.headings --match <id>[,<id>]`, then export again.
- **Without the video:** `--only cut --crops <folder>` stores a picture of every robot, 10 looks a second (about 45 MB a match);
  `--crops <folder>` later reads them, and so does the batch with `FRC_HEADINGS_CROPS=<folder>` when a match has no looks. They
  belong to the detections they were cut with; with other detections they are refused.
- After a change of names or tracks only: `--only track`. The looks do not depend on the tracks.

## The model file

`data/work/models/headings/headings_r102.pt` (`FRC_HEADINGS_WEIGHTS` for another place), 4,406,283 bytes, sha256
`f7f145208fbc336f4ba18fc65a1dca9a6db2c0efd47199078effb0640d0541ba`. Not in the repository but [on Hugging Face](models.md). Where the file is missing, the pipeline says so and the match has no angle; `python -m frc_vision_scout.headings` stops.
Two networks of 545,512 weights (field picture, alliance views), trained on eight simulated match files and on pictures of 102 real
teams from 66 matches (Niagara, Cabarrus, Pinnacles, Half Moon Bay). The real pictures were labelled by the other looks at the same
robot, first with the older network, then again with networks that had not seen that event.

How good, on 12 real Ontario matches kept out of training and scored once (22 Dec 2026):

| | First network (`headings_d12.pt`) | This one |
|---|---|---|
| Field and alliance camera within 15 degrees, both sure | 86.8 % | 94.2 % |
| Median difference | 5.5 degrees | 4.1 degrees |
| Robot time with a sure angle | 66 % | 71 % |
| Jumps of over 75 degrees between sure neighbours | 289 | 3 |

The older weights still load (the layer widths come from the file). Looks made with one weights file are made again for another.

## Which side is the front

For most teams the network picks the intake side. For a few it picks another side in part of a match, a quarter turn off, and is sure of
it. So **no front is `f` unless the fronts file allows it for the team or the event**, `data/work/models/headings/team_fronts.json`
(`FRC_HEADINGS_FRONTS`), and the moment's certainty is `FRONT_SURE` (0.94) or more. The certainty is that of the course through the
match times the share of single looks within 20 s that agree with it. Without the file, or for a team not in it, every robot gets `a` or
`u`. The file names the weights it was made for (`"weights": "headings_r102.pt"`) and is not used with others.

**Settled** means: Claude agents have read the intake side on close pictures, with the network's answer hidden, and either two readers
name the same side (each on two or more pictures, 75 % or more of them), or one reader is clear on three or more pictures from two
matches or with the other agreeing, and nothing speaks against it. No person has confirmed any of them. As of 22 Dec 2026 54 teams are
settled, all on the network's own side.

Tested once on 14 Ontario matches nobody had opened, on pictures drawn by lot (22 Dec 2026):

| Pictures | Right |
|---|---|
| Settled teams, 0.94 or more, two readers agree and are sure | 52 of 52 (26 robots, 22 teams) |
| The same, every picture at least one reader could read | 86 of 90 (24 teams) |
| Settled teams, 0.90 to 0.94, two readers agree and are sure | 18 of 20: too many wrong, so the limit stays at 0.94 |
| Teams not settled, 0.94 or more, two readers agree and are sure | 24 of 24 (12 teams): promising, too few to switch on |

- 9785 was settled before this test and is not any more: its front was a quarter turn off in three of eight readable pictures.
- **Little is shown.** With this file 8 % of robot time in those matches has an `f` (12 % of the time of settled teams).
- The two readers name the same side in 124 of 126 pictures. About half of the drawn pictures could not be read, and pictures only one
  reader could read are right less often (26 of 29). So the test says more about clear moments than about unclear ones.
- An earlier blind sample on 12 other matches gave 47 of 56 against one reader and 59 of 59 against another; the first reader had
  probably misread two robots.

### Any team, at the eight Houston divisions

The fronts file can also name events (`"events"`) where any team may be `f` at 0.94 or more, except the teams listed as not steady.
It names the eight divisions of the 2026 championship in Houston, because a second blind test covered them (23 Dec 2026, rules fixed
before the keys were opened; 44 Ontario and 34 Houston matches nobody had opened; teams not settled before; two readers, both Claude
agents, no person):

| Both readers sure of the same side | Pictures right | Teams all right | 95 % interval by team | |
|---|---|---|---|---|
| Houston, eight divisions | 126 of 126 | 91 of 91 | 96.0 to 100 % | passed |
| Ontario | 47 of 47 | 38 of 38 | 90.7 to 100 % | not passed: 60 teams were asked for |

- **The counted pictures are the clear ones.** Counting every picture at least one reader could read, Houston is right in 96.2 % of
  221 pictures and 108 of 117 teams are free of any objection (lower end 85.9 %); Ontario in 87.9 % of 91 pictures. So a wrong `f`
  does happen, most often when the robot is hard to see. 122 of 434 pictures nobody could read.
- **Ontario** keeps `f` for the settled teams only.
- **Not covered, so not switched on:** Einstein, and the California events, whose cameras were not tested.
- **Not steady** (14 teams): the front was wrong, or a reader was sure it was and nobody contradicted it. Never `f`, at no event.
- **How much is shown:** `f` in 13 % of robot time in those Houston matches, 2 % in those Ontario matches (few settled teams play in
  them; 8 % in the first test's matches).
- Fixed shooters agree: of 11 teams with launches in two or more of these matches none changed its launch side between matches.

To settle more teams: `experiments/orientation/sheets95.py` makes the reading sheets, `reading_brief95.md` tells a reader what to look
for. The side that leads when a robot drives fast does not help: over 97 robots with a known front it did not tell right fronts from
wrong ones.
