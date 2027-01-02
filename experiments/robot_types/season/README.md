# Robot types from a whole season (1 January 2027)

Which robots have a turret, and which fixed ones a wide scoring roller, measured from the exported matches alone: no video is read.
Made by a Claude agent and checked by a second agent (Codex, GPT-6.3-Astra), whose findings changed the turret rule twice. The robots it is tested on
were described by a Claude agent from match video; no person confirmed them.

```bash
python experiments/robot_types/season/season_types.py measure <work folder>              # some 3 minutes, reads data/dashboard
python experiments/robot_types/season/season_types.py decide <work folder> list.json     # verdicts, season_types.csv, the list for the replay
```

Then copy `list.json` to `team_types_season.json` in the 3D replay's repository and run its `build_teamlooks.py`.

## The two signs

- **Turret.** A fixed mechanism aims by turning the robot, so the hub always lies at the same angle to the chassis. For a turret it lies anywhere.
  `same_angle` compares a team's bursts (five or more attempts, robot standing) within each event and alliance: 1 = always the same angle, 0 = any.
  Measured so, the described turrets have 0.01 to 0.16 (7480: 0.44), the described wide robots 0.41 to 0.91. "Turns" up to 0.17, "fixed" from 0.50, else not clear.
  "Turns" must also hold without any single match, in each large group by itself, and for a robot with two fixed directions.
  Teams with too few standing bursts are judged on all their bursts, which can only say "fixed" (from 0.40): there stray attempts make fixed robots look like turrets (8764 and 10514, described as wide, have 0.04 and 0.11).
- **Wide.** How fast fuel leaves and how often two leave together, in one logistic fit. Called from 90 % on, and only for a robot that does not turn.

## Result: 16,170 matches, 3,660 teams

| Verdict | Teams | | Described robots | Called turret | Called fixed | Not clear or too few |
|---|---|---|---|---|---|---|
| turns (turret) | 378 | | turret (17) | 16 | 0 | 1 |
| fixed and wide | 241 | | wide (31) | 0 | 27 | 4 |
| fixed, width not known | 1,594 | | single (17) | 2 (2609, 2702) | 8 | 7 |
| not clear | 779 | | | | | |
| too few attempts (not in the table) | 668 | | | | | |

The limits were chosen on these described robots, so this is not a blind test. The pictures of December (`../README.md`) played no part in them:

| Shooter plain to see in December | Robots | Called turret | Called fixed | Not clear or too few |
|---|---|---|---|---|
| one turret | 24 | 20 | 0 | 4 |
| wide | 114 | 4 (364, 4646, 5000, 8393) | 102 | 8 |

- Wide, each robot left out of its own fit, as used: 15 of 31 wide ones called, 0 of 14 single ones. The 90 % was picked after a look at 93 and 95 % on the same robots.
- 2609 and 2702 were described as single and fixed from a few frames. Their angle is never the same (0.04 and 0.02), so the replay now draws them with a turret. They are left out of the fit for wide.

## What did not work

The first rule asked whether the hub lies on an axis of the chassis, over all events together. The review found robots that always score at the same slanted
angle (540: some 15 to 23 degrees off in four events) or that differ between events (5674: 100 % on an axis at one, 0 % at the next, each time the same angle).
They looked like turrets. Comparing within one event and alliance puts them with the fixed ones, whether the slant is real or the heading pass is off there.

## What it cannot say

- **Fixed, for sure.** "Fixed" means that the robot always faces the hub the same way. Of 23 such robots whose own photo was read as a sure turret, 21 plainly show one (looked at again by Claude). The replay now lets a sure turret photo win.
- **One turret or two.** Needs a picture or somebody who knows the robot: 1690 has one (the owner's word, 1 January 2027; measured here: 0.11).
- **Single.** A slow pace does not prove a single mechanism: many wide robots are as slow. Those teams are drawn plain.
- A turret whose robot always parks the same way looks fixed or not clear (7480). A robot rebuilt during the season gets one verdict for all events.

`season_types.csv` has the 2,992 teams with enough bursts.
