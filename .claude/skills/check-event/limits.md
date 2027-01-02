# Limits of the event check, and where they come from

The scripts hold the same numbers. Change both together, and say on which matches the new one was tried. They were set in December 2026 on the live site and on the events checked then, by agents.

## `experiments/event_checks/scan.py`

| Limit | Named as | Why |
|---|---|---|
| robots + human player + nobody = counter | FAULT | every fuel the bar counts is given to somebody or marked as without a source |
| counted more than 1 above, or more than 25 below the official fuel | LOOK | the results screen adds the fuel that scores after the buzzer, so below is usual; above is another play or a misreading |
| over 30 autonomous fuel with nobody | LOOK | a robot that scores unseen |
| over 8 % of an event's fuel with nobody | LOOK | with the attempts counted, the events in the table of `docs/pipeline.md` have 0.4 to 1.5 % |
| human player 20 or more in autonomous and more than half of the alliance's | LOOK | in autonomous nearly always a robot hidden behind something |
| 15 fuel or more on 8.2 ft (2.5 m) or less in the match; 12 or more on 1.6 ft (0.5 m) in autonomous | LOOK | a robot that stands cannot collect: the fuel is a partner's |
| a robot that never moves in autonomous has more than 8 | fuel stage | it starts with at most 8. Results made before 28 Dec 2026 lack this limit |
| under 0.6 scoring attempts per fuel, over the event | LOOK | too few attempts found to split the fuel |
| over 50 % of the fuel with grade C or D | LOOK | the event held back on 29 Dec 2026 had 83 % |
| over 15 s of a match missing | LOOK | |
| a box 5 s or longer on a depot | LOOK | the fuel lying there was taken for a robot |
| "may not have played" in more than 2 matches of a team | LOOK | rather a robot that is not recognised |
| matcher missing in more than half of the matches | LOOK | named by the reader alone: weaker names |

## `name_check.py` and `clock_check.py`

| Limit | Why |
|---|---|
| a partner's number for 4 s or more, 8 times or more, gaps of at most 4 s, the robot's own number at most a quarter as often | shorter runs were misreadings |
| reads count from a margin of 10, doubted ones from 15, photos from 10 | black bumpers are only found with the doubted ones |
| 10 s windows more than 5 % off in the middle, or a tenth of them more than 20 % off: leave the match out | recordings at double speed |
| a jump or standstill of more than 3 s that the page does not mention; more than 25 s missing in all | speeds and times are wrong there |

## Elsewhere

| Limit | Where |
|---|---|
| 8 reads in a row of a partner's number | `partner_reads.py` |
| a team seen 10 points less in one colour than the event's teams usually are | `colour_check.py` |
| autonomous more than 10 off, total more than 60 off: another play | `right_play.py` |
| an alliance's autonomous fuel more than 5 off the official count: LOOK | `check_event.py` (`AUTO_LOOK`); 16 of 3,000 alliances of 1,500 published matches, 2 Jan 2027. Usual cause: a bar that stood still or was not readable around the start of teleop |
| ends of the spread of the live matches, by kind of broadcast | `quality_limits.json`; how it was made: `docs/vast-rematch.md` |
| about 15 fuel: under that, a difference between partners does not hold a release | owner, 28 Dec 2026 |
