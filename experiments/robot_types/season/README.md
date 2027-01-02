# Robot types from a whole season (1 January 2027)

Which robots have a turret, and which fixed ones a wide scoring roller, measured from the exported matches alone: no video is read.
Made by a Claude agent; the truth it is tested on is described by a Claude agent from match video, not confirmed by a person.

```bash
python experiments/robot_types/season/season_types.py measure <work folder>              # some 3 minutes, reads data/dashboard
python experiments/robot_types/season/season_types.py decide <work folder> list.json     # verdicts, season_types.csv, the list for the replay
```

Then copy `list.json` to `team_types_season.json` in the 3D replay's repository and run its `build_teamlooks.py`.

## The two signs

- **Turret.** A fixed mechanism aims by turning the robot, so the hub lies on one of the chassis's four axes. For a turret it lies anywhere.
  The share of bursts (five or more attempts, robot standing) with the hub within 15 degrees of an axis is 25 to 50 % for turrets and mostly 70 to 95 % for the others; chance is 33 %.
- **Wide.** Fuel leaves a wide roller faster and side by side. Of the described fixed robots no single one goes over 5.6 fuel a second, and 18 of 30 wide ones do.

## Result: 16,170 matches, 3,660 teams

| Verdict | Teams | | Described robots | Called turret | Called fixed | Not clear |
|---|---|---|---|---|---|---|
| turns (turret) | 495 | | turret (17) | 15 | 0 | 2 |
| fixed and wide | 232 | | wide (31) | 0 | 26 | 5 |
| fixed, width not known | 1,760 | | single (17) | 2 (2609, 2702) | 9 | 6 |
| not clear or too few attempts | 1,173 | | | | | |

- Wide, each robot left out of its own fit: 17 of 31 wide ones called, 0 of 14 single ones called.
- Against the pictures of December (`../README.md`), which played no part in the limits: of 24 robots whose turret was plain to see all 24 turn; of 98 plainly wide ones 93 do not and 4 or 5 do.
- 2609 and 2702 were described as single and fixed from a few frames of one event each. They turn in 149 and 194 standing bursts (share 0.37 and 0.35). The replay now draws them with a turret.
- The speed limit, the burst length and the 0.50 were chosen on the described robots, so their own table is not a blind test. The December pictures are the better one.

## What it cannot say

- **One turret or two.** The rate of a robot with two is no higher than that of a fast single one. Needs a picture or somebody who knows the robot: 1690 has one turret (the owner's word, 1 January 2027; measured here: share 0.26 in 87 bursts).
- **Single.** A low rate does not prove a single mechanism; seven plainly wide robots are as slow as single ones. Those teams are drawn plain.
- A robot rebuilt during the season gets one verdict for all events.

`season_types.csv` has every team with its numbers.
