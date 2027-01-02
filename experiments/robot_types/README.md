# Experiment 96: robot types from match video (22 Dec 2026)

**Newer:** turret or not, and wide, are now measured over the whole season without pictures: [`season/`](season/README.md).

Every reading is a Claude agent's (Opus 5.6); nobody has confirmed any of it. Branch `exp/robot-types`, not merged, not pushed. All sampled from the match period, names graded confirmed.

## Answer
- **283 teams get a type** (163 high, 120 medium). 343 more were looked at and stay plain. The 67 described teams are not in the file.
- **The most useful part is "does the shooter turn", from the chassis angle at launch.** It is right for 47 of 48 described teams where it speaks. It speaks for 317 of the 626 teams.
- The pictures tell wide from turret fairly well, wide from single poorly, net from clear poorly.
- No type disagrees with the photo sorter's kind of shooter on the 17 teams both rate medium or better.

| Type | High | Medium |
|---|---|---|
| wide_clear | 91 | 52 |
| wide_net | 19 | 28 |
| turret | 50 | 34 |
| twin | 3 | 1 |
| single | 0 | 5 |

## How often it is right
26 described teams were held back and read blind (18, then 8 with a slightly changed rule). Always saying the most common kind would be right for 13 of 26 (wide).

| Level, kind of shooter | Blind test | After tightening the levels on the same teams (not blind) |
|---|---|---|
| High | 14 of 15 | 9 of 9 |
| Medium | 2 of 5 | 8 of 10 |
| Low (drawn plain) | 3 of 6 | 3 of 6 |

- Blind, high met my bar of 9 in 10 and medium failed 3 in 4. I tightened both. No untouched test team is left to prove the new levels.
- The interim reports said 14 of 16 and 3 of 6: that was the first 18 teams scored again with the changed rule. The table has the scores as first opened.
- With the hopper wall counted too, high was right for 11 of 15 in the blind test.
- The disputed 2702 is among the low misses in the blind column and left out of the second column.
- **Second reading.** 162 medium answers were read again from other pictures, numbers shuffled, 30 high answers mixed in unmarked.
  The 30 high ones all came out the same. Of the medium ones 120 did (74 %). Only those stay medium; 42 that differed and 21 without fresh pictures went to low.
  It was the same reader in the same session and bumper numbers can be read, so this shows that a reading repeats, not that it is right.

| Signal alone | Result |
|---|---|
| Angle at launch, turns or not | 19 of 19 held-back teams, 28 of 29 seen ones (2609 and 2702 set aside) |
| Pictures, kind of shooter | 19 of 26 held-back teams |
| Front or back, from the network's own front | 27 of 36 described teams |
| Balls leaving together (exp 94's launches), simulation | several outlets against one: AUC 0.98 in the truth, 0.58-0.78 as measured: not used |

## Why the angle works
A fixed shooter aims by turning the robot, so the hub lies along one of the robot's sides. For a turret it lies anywhere. Experiment 95's small networks read the chassis angle in the field camera's picture at each
launch; launches within 1.5 s count once. "Does not turn" = the hub within 15 deg of a chassis axis in 65 % of at least 8 bursts; "turns" = 45 % or less of at least 10.

## Single against wide
**What separates them:** the rear or a view from above. Wide = a roller, drum or row of belts over most of the frame's width, or balls leaving side by side. Single = one hood or channel about a ball wide between two plates.
**Where I cannot tell:** from the side both are a tall plate with a flywheel behind it. Robots of the common kit type (two plywood or metal plates, belts between them) are the usual case.
- The error goes one way: 2 of 4 held-back singles were called wide, none of the 13 wides was called single.
- In the second reading 16 of 114 medium wides became single. Those are plain now, but some of the 80 medium wides that stay will still be singles.
- The angle does not help: neither turns.

## Disagreements
- **2609 and 2702 are described as fixed but fire like turrets:** hub on a chassis axis in 32 % of 42 bursts and 29 % of 73. Counted neither way.
- 2013: all pictures show the side plate, not the shooter. It does not turn (73 % of 28 bursts), so the photo sorter's turret is unlikely. Plain.
- 2708: two flywheels seen from the side, width not seen. Plain.
- 7058: the pictures show a full-width shooter built into the frame, the angle says it turns (31 % of 16 bursts). One of them is wrong. Plain.
- Eight robots I read as wide, four of them plainly, have an angle that says "turns": 771, 1987, 2337, 2630, 4646, 5000, 7058, 8393. Seven I read as turrets do not turn: 2412, 6615, 6907, 9023, 9484, 9757, 10396. All plain.
- Another robot at an older event: 772, 6975, 8081, 9062. The older event is plain in "events".

## What the replay session should know
- Format: {"<team>": {"default": {...}, "events": {"<event>": {...}}}}. 66 teams have events. One extra key, `turns`: true, false or null.
- **`turns` is also filled in for low answers:** 33 plain teams turn and 120 do not. A plain robot could be drawn with a turret or without one on that alone.
- The confidence speaks for the shooter. The hopper is weaker: I missed the net on 3 of 4 wide test robots that have one. If either reading saw a net, the answer is net.
- `fires` is right in about 3 of 4. Experiment 95's team offsets should replace it.
- 341 (twin, medium) may be one large turret. 1706, 3276 and 3536 show two units.
- Colours are read by eye into 16 named colours, not measured.

## Coverage
745 teams on the site: 67 described, 626 read here, 52 not read. Of those 52, 13 have no kept video, the others no or almost no clear picture with a confirmed name.
Houston was exported before the name grades existed; I ran the project's own grading rules on its stored bumper reads.

**What would cover more teams:** the rest of the Houston videos (438 of about 1,100 matches are kept): 21 medium answers failed only for lack of fresh pictures.
More launches per team would let the angle speak for the other 309; 35 robots that look like turrets are plain mostly for that reason. A person looking through `best_pictures/` would settle single against wide fastest.

## Not checked
The new levels on fresh teams; the net or clear wall beyond the test teams; per-event types where a team has under 8 bursts at that event; whether the grading rules are as reliable in Houston as in Ontario.

## Slips
- On the PC the first cutting run used about 7 cores for 5 minutes, on the Mac about 5 cores for 7 minutes: the decoder's own threads. Both stopped and capped.
- Ten teams left the held-back set because I printed simulated truth with team numbers.
- Field-camera pictures of Houston, Half Moon Bay and Cabarrus were first cut too high; found in the first sheet and cut again before any reading.

## Files
`team_types_pipeline.json`, `TEAMS.md` (every team and what it rests on), `best_pictures/` (one picture per team, `index.csv`), `tables/ANGLES_README.md` with the three angle tables, `readings/` (all blind readings),
`tables/second_reading.csv`, `tables/score_final.txt`, `RUBRIC.md`, `PROGRESS.md`, `scripts/`.
