# Robot headings

Which way each robot's chassis points, about five times a second. Off by default: `FRC_HEADINGS=1` turns it on.
Code: `src/frc_vision_scout/headings.py`; study: `experiments/orientation/`; tests: `tests/test_headings.py`.

## The key in frames.json

One added top-level key, `headings`. Nothing else in the export changes. The 3D replay reads it (tried on made-up headings only, until the first event has the key).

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

- **In the pipeline** (`FRC_HEADINGS=1`): the alliance-view pass looks at the robots in the frames it decodes anyway; the batch
  turns the looks into headings just before the export. A match without alliance views is looked at in a decode of its own.
  Cost on the home PC with two cores: 6 to 7 s a match on top of a view pass of 27 to 36 s, plus about 6 s once per process
  (the card builds its kernels); 0.3 s in the batch. A decode of its own takes about 20 s.
- **In the season queue:** add to `env` in `queue.json`: `FRC_HEADINGS` 1, `FRC_HEADINGS_WEIGHTS` and `FRC_HEADINGS_FRONTS`
  (full paths). The views and final phases then do the rest.
- **Alone, on a finished match:** `python -m frc_vision_scout.headings --match <id>[,<id>]`, then export again.
- **Without the video:** `--only cut --crops <folder>` stores a picture of every robot, 10 looks a second (about 45 MB a match);
  `--crops <folder>` later reads them, and so does the batch with `FRC_HEADINGS_CROPS=<folder>` when a match has no looks. They
  belong to the detections they were cut with; with other detections they are refused.
- After a change of names or tracks only: `--only track`. The looks do not depend on the tracks.

## The model file

`data/work/models/headings/headings_d12.pt` (`FRC_HEADINGS_WEIGHTS` for another place), 2,258,575 bytes, sha256
`ee1201676e68f0440ac10afbbae6ad4ce1374257e525dfcd8a3e024b28d919cc`. Not in the repository. With the option on, a missing file is an error.
Two networks of 277,520 weights (field picture, alliance views), trained on the twelve simulated matches of December 2026 only.

## Which side is the front

The network was taught the front on simulated robots. On real ones it usually picks the intake side, but for some teams it
picks another side, the same one every time. `data/work/models/headings/team_fronts.json` (`FRC_HEADINGS_FRONTS`) says, per team,
how many quarter turns to add and whether that is settled. Only a settled team ever gets `f`. Without the file every robot gets `a` or `u`.

`experiments/orientation/fronts95.py` makes the file from all matches that have headings, from which side leads when the robot
drives fast, and which side its launches leave from. Run it again as events are processed, then `--only track` and export.

As of 22 Dec 2026: 576 teams seen (78 with headings, the others only at launches), 38 settled, all on the network's own side. For 179
teams the network keeps to one side but nothing says whether that is the intake or the back: one look by a person settles
them (`--tap` writes the list, `tap95.py` adds a picture of each). For 29 teams with headings the network jumps between sides;
no fixed turn can repair those.
