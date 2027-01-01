---
name: check-event
description: Check a finished event before it goes on the site - scripts over every match, pictures only for what they flag, a verdict GO, GO WITHOUT or NOT YET, and a line in the check log. Use when asked to "check the event", "is this event ready", "review the matches before release", "verify <event key>", or after an event was run again.
---

# Check a finished event before its release

**When:** every event, and every match that was run again, between the end of processing and `publish-site`.
**Not for:** one disputed name (`check-robot-names`), a recording with the field partly hidden (`partial-matches`).

**You need:** the staged folder (`<staged>/<match>/meta.json` and `frames.json`), the pipeline's own tables (`data/out/<match>/`), the videos, and the project's check log (`release_checks/CHECKS.md` in the private work
folder). `python` below is `.venv/bin/python` with `PYTHONPATH=src`. The scripts change nothing. Limits and where they come from: [limits.md](limits.md).

**The way of checking** (agreed with the owner, 28 Dec 2026): 1. scripts go over every match; 2. pictures only for the matches they flag and one or two taken at random, a playoff match among them;
3. a difference under about 15 fuel does not hold up a release, it is written down. A robot marked "may not have played" does not hold one up either.

## 1. Scripts over every match

```sh
S=<staged event folder>; O=<data/out>; E=<event key>
python experiments/event_checks/scan.py $S                                             # parts that do not add up, shares, standing robots, attempts per fuel, holes
python experiments/vast_rematch/check_event.py $S --site data/dashboard --data $O      # stages, camera, delay, names against the live version
python experiments/event_checks/clock_check.py $S --data $O                            # double speed, cuts nobody noted
python experiments/event_checks/name_check.py $S --data $O                             # a partner's number on a robot's track
python experiments/pc_rematch/colour_check.py $O $E                                    # a team seen much less in one alliance colour
python -m frc_vision_scout.box_colours --dry --match <match>,<match>,...               # boxes in the wrong colour (needs FRC_OUT_DIR and FRC_WORK_DIR)
python -m frc_vision_scout.not_shown $S                                                # parts of a match that the broadcast did not show
python experiments/vast_rematch/quality_check.py measure $S --out <m.csv> --data $O && \
python experiments/vast_rematch/quality_check.py list <m.csv> --limits experiments/vast_rematch/quality_limits.json
```

Also: `experiments/vast_rematch/not_on_field.py <event folder>` lists robots that perhaps never played. `partner_reads.py` needs the queue's folder; `name_check.py` finds the same and more.

FAULT = that match does not go out until you can explain it. LOOK = step 2. Everything else: one line in the log.
`check_event.py` calls it a fault when the live version has a field that the new one lacks; `partial` is such a field and comes only later, from `hosting/partial.py`.
`box_colours` skips matches whose reader scores (`data/work/<match>/identity/`) are not on this machine: run it where the event was processed.

## 2. Pictures for the flagged matches

1. In `frames.json`, `fuel`, find the **three moments of the largest gain** of the match or robot in question.
2. `python experiments/synthetic/data_overlay.py --data $S/<match> --video <file> --stills <frame>,<frame>,... --out <folder>` draws boxes and names on those single frames. At least three frames a moment, and one before and after.
3. Ask one question: **does the robot that gets the fuel stand where the fuel comes from, and is it the robot it is called?**

| What you see | What it is | Do |
|---|---|---|
| A robot scores behind a standing partner or behind the hub; the partner, a human player or nobody gets the fuel | overlap, the most frequent fault | under 15 fuel: note it. More: enter both robots as `"doubtful"` with `"hidden": true, "drove": true` (track stays, their numbers are left out), or leave the match out |
| A tablet, a referee, a pile of fuel or a hub panel carries a robot's box | fixed object, same place in many matches | look at the same place in three other matches; the box is taken out and the event run again from the tracker |
| Two partners' names exchanged | | `check-robot-names` |
| A team that is never seen | | `check-robot-names`, "Robots that are not there" |
| Counted fuel far under the official count, in every match | the results screen was not read or not copied, or the bar covers the end | look for `results_screen.json` in `data/out/<match>` |
| Counted above the official count | another play of the match, or a misread bar | `experiments/pc_rematch/right_play.py` |
| Half the robots' time unseen | | `partial-matches` |

4. For the random matches: one still every 20 s, names and places only.

## 3. Verdict

- **GO**: nothing open but what is written down.
- **GO WITHOUT `<matches>`**: the rest is right. Each match left out has a reason and a next step.
- **NOT YET**: the fault runs through the event (wrong camera fit, names exchanged in many matches, over half of the fuel with grade C or D and wrong in the pictures).

**The totals can be right while the split is wrong.** They come from the score bar. An event with every total right was held because 83 % of its fuel had grade C or D and the split was wrong.

## Rules

- The official score only checks; it is never put into a result.
- Whoever processed the event is not its only checker. Anything over about 15 fuel gets a second reader who does not know your answer.
- No note says "on the field" about a robot unless somebody saw it there. Say `withheld` when you cannot tell. The page's words: a note begins with "On the field", "Not on the field" or "May not have played".
- Repairs are never made by hand in `meta.json`: change the input (`no_show_checks.json`, `bumper_reads.json`, the fit) and run the stage again. Then repeat step 1 for these matches.
- Stop when a check cannot be run, and say which.

## Record and report

One row an event in the check log, on the same day: event, matches on the site, second look by whom and when, what it led to, whether the limit for starting fuel (8) is in, what is open. An agent is named as an agent.

Report: verdict first; matches checked by script / looked at in pictures; each finding with match, robot, second, fuel concerned, and what you saw; matches left out and why; what you could not check.
