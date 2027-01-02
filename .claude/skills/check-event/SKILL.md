---
name: check-event
description: Check a finished event before it goes on the site - scripts over every match, pictures only for what they flag, a verdict GO, GO WITHOUT or NOT YET, and a line in the check log. Use when asked to "check the event", "is this event ready", "review the matches before release", "verify <event key>", or after an event was run again.
---

# Check a finished event before its release

**When:** every event, and every match that was run again, between the end of processing and `publish-site`.
**Not for:** one disputed name (`check-robot-names`), a recording with the field partly hidden (`partial-matches`).

**You need:** the staged folder (`<staged>/<match>/meta.json` and `frames.json`), the pipeline's own tables (`data/out/<match>/`), the videos, and the project's check log (`release_checks/CHECKS.md` in the private work
folder). The scripts change nothing. Limits and where they come from: [limits.md](limits.md).

**The way of checking** (agreed with the owner, 28 Dec 2026): 1. scripts go over every match; 2. pictures only for the matches they flag and one or two taken at random, a playoff match among them;
3. a difference under about 15 fuel does not hold up a release, it is written down. A robot marked "may not have played" does not hold one up either.

`python` below is the project's `.venv/bin/python` with `PYTHONPATH=src`, started in the repository. A fresh clone or a clean copy has neither `.venv` nor `data/`: name both with their full path in the main checkout
(`<main checkout>/.venv/bin/python`, `--site <main checkout>/data/dashboard`), where `data/` is a link to the data disk.

## 1. Scripts over every match

```sh
S=<staged event folder>; O=<data/out>; E=<event key>
# need only the exported matches (meta.json, frames.json)
python experiments/event_checks/scan.py $S                                             # parts that do not add up, shares, standing robots, attempts per fuel, holes
python experiments/vast_rematch/check_event.py $S --site data/dashboard --data $O      # names and fields against the live version; stages, camera and delay only with --data
python -m frc_vision_scout.not_shown $S                                                # parts of a match that the broadcast did not show
python experiments/vast_rematch/quality_check.py measure $S --out <m.csv> --data $O    # camera checks only with --data
python experiments/vast_rematch/quality_check.py list <m.csv> --limits experiments/vast_rematch/quality_limits.json
# need the pipeline's own tables as well (data/out)
python experiments/event_checks/clock_check.py $S --data $O                            # double speed, cuts nobody noted
python experiments/event_checks/name_check.py $S --data $O                             # a partner's number on a robot's track
python experiments/pc_rematch/colour_check.py $O $E                                    # a team seen much less in one alliance colour
python experiments/vast_rematch/not_on_field.py <event folder>                         # robots that perhaps never played; the folder holds data/out
# needs the reader's scores too (data/work): run it where the event was processed
python -m frc_vision_scout.box_colours --dry --match <match>,<match>,...               # boxes in the wrong colour (FRC_OUT_DIR, FRC_WORK_DIR)
```

`experiments/vast_rematch/partner_reads.py <event folder>` does a part of what `name_check.py` does, from clear reads only.

**An event that is already live.** `data/dashboard` holds all events side by side, so give the scripts a folder of links to this one:

```sh
S=<new empty folder>; for m in "$(cd data/dashboard && pwd)/${E}"_*; do ln -s "$m" $S/; done
```

- The first group then works without `--data`; `check_event.py` compares the live version with itself, so its comparison says nothing and the rest of it still holds. `scan.py --event $E data/dashboard` needs no links.
- The second group needs the tables of **the run that made the live version**: from the event's archive, unpacked into a folder of its own. `name_check.py` says "tables of another run" when they do not belong together. No archive at hand:
  leave these out and write in the log which checks were not run.
- A fault in a live match: `publish-site`, [corrections.md](../publish-site/corrections.md).

FAULT = that match does not go out until you can explain it. LOOK = step 2. Everything else: one line in the log.
"Made with more than one version": the event was made partly with other code (`docs/pipeline.md`, "One event, one version"); do the rest of it again, do not explain it away.
"Its screen needs the finder ..." on every match of an event detected with `FRC_DETECT_LAYOUT_WEIGHTS=off` on purpose is explained by that; write it in the log.
"accepted: made with the finder ..." stands only for the events in `ACCEPTED_FINDERS`, with the reason; nothing to do. An event goes into that list only on the lead's decision, after matches were compared with both finders.
`check_event.py` calls it a fault when the live version has a field that the new one lacks; `partial` is such a field and comes only later, from `hosting/partial.py`.
**Two counts of attempts.** `scan.py`'s "attempts per fuel" takes the attempts that the fuel split gave to robots (`robot_fuel`, `hub_launches_detected`), which every match has. `check_event.py`'s "attempts not counted (source none)" means the
scoring counter did not run on this screen (`robot_launches`; `docs/pipeline.md`, "Houston and California"). Both can be true of one match; the second is no fault.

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

One of these three, in the log and in every report; no other words (older rows say WAIT, Prepared or Reviewed: read WAIT as NOT YET, and the other two as no verdict).

- **GO**: nothing open but what is written down.
- **GO WITHOUT `<matches>`**: the rest is right. Each match left out has a reason and a next step.
- **NOT YET**: the fault runs through the event (wrong camera fit, names exchanged in many matches, over half of the fuel with grade C or D and wrong in the pictures), or a question is open that decides it. Say what would lift it.

A verdict holds until a newer one in the log. **Nothing is released over a NOT YET:** first a new line, `<date> <event>: NOT YET of <date> lifted by <who>, because <what changed>; now GO`.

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
