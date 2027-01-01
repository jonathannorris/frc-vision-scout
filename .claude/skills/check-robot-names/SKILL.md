---
name: check-robot-names
description: Check by eye which robot is which - a disputed name, partners whose names were exchanged, a robot that may be absent or is only hidden, bumpers in the wrong colour, numbers the reader never reads. Use when asked to "check the names", "is this really team 1234", "did this robot play", "look at the no-shows", "read the bumper numbers", or when name_check, partner_reads or not_on_field name a match.
---

# Check robot names against the video

**When:** a script or a person doubts a name, or before a robot is entered as absent. **Not for:** the whole event (`check-event`), or the photo library (`approve-robot-photos`).

**You need:** the exported match (`meta.json`, `frames.json`), its video, the pipeline's tables (`data/out/<match>`), and the match's six teams. `python` is `.venv/bin/python` with `PYTHONPATH=src`.

## Rules

- **The pictures decide.** Not the software's name, not the matcher's answer, not the official score.
- **What counts, in this order:** the number on the bumper; then the build (height, intake, turret, climbing arms); then colours. Colour of the bumper cloth alone never decides.
- **Two readers** before anything is entered. The second does not know the first answer, gets the cases in reverse order, and some cases are mixed in that are known to be fine.
- An entry says who looked: `"checked_by": "a Claude agent (<run>)"`, `"confirmation": "not confirmed by a person"`.
- "Cannot tell" is a full answer. The name is then withheld, not guessed.

## A. A disputed name or an exchange

1. Get the stretch: `python experiments/event_checks/name_check.py <staged event> --data <data/out>` prints robot, seconds and the partner whose number is read.
   In a queue folder, `experiments/vast_rematch/partner_reads.py <folder> <match>` does it from clear reads only.
2. Cut at least **six moments in the stretch** and two before and after:
   `python experiments/synthetic/data_overlay.py --data <match folder> --video <file> --stills <frame>,<frame>,... --out <folder>`. Frames count as in `frames.json`; match start is `meta.json` `events.match_start`.
   The two alliance views below the field often show a number that the wide picture never shows.
3. Find **both** robots in every picture, not only the one in question. An exchange is only an exchange if the partner is in the other place.
4. Compare with both teams where their names are not in doubt: another part of the match, or another match of the event.
5. Answer for each stretch: `right`, `partner` or `cannot tell`; how sure, 0 to 100; the seconds you looked at; the digits you read.
6. What follows:
   - `partner`, both readers sure: clear reads go into `data/out/<match>/bumper_reads.json` (`docs/pipeline.md`, "Per-match inputs"), and the match runs again from the tracker. Never rename in `meta.json`.
   - Fuel in the stretch under about 15: note it, the release goes on. More: the match waits, or the two robots' fuel is withheld.

## B. Robots that are not there, or only hidden

Follow `docs/pipeline.md`, "Checking a possible no-show on stills": it holds the rule and the form of the entry.

1. Find them: `python experiments/vast_rematch/not_on_field.py <event folder>` (seen under 35 % and never read), and `identity.json` with `possible_no_show`.
2. Stills: `python -m frc_vision_scout.noshow_stills <match> <colour> --out <folder>`. In the PC's run folder also `three_seen.py` (three of one colour at once: nobody is absent), `side_median.py` (who stands still all
   match stays in the picture) and `hub_look.py` (behind the hub). In a broadcast with side views read **every** number there first.
3. **absent** only if three stills or more, the start among them, show exactly two robots of the colour, nothing could hide a third, and both are identified. Two readers, both certain.
4. On the field but out of sight: the list `"doubtful"` with `"hidden": true` (no track is kept), and with `"drove": true` beside it when its track is right and only its own numbers are not.
   Nobody can tell: `"doubtful"` alone. Three robots seen: `"played"`.
5. Enter it in `no_show_checks.json` and run the match again from the tracker; on the PC `experiments/pc_rematch/absent.py <folder> <entries.json> --try` shows the result without replacing anything.
6. A note on the page says "on the field" only when somebody saw the robot there.

## C. Bumpers in the wrong colour

`python experiments/pc_rematch/colour_check.py <data/out> <event>` names teams that are seen much less in one colour; `python -m frc_vision_scout.box_colours --dry --match ...` the pieces it would turn.
Look at a sample (`experiments/pc_rematch/colour_sheet.py`, the answer is not on the sheet) before `experiments/pc_rematch/box_colours.sh <event>` repairs them. Pieces that are wrong go into `box_colours_not.json`.

## D. Numbers the reader never reads

`docs/season-queue.md`, "Numbers the reader never reads" and "Numbers from the side views", with the rules (a) to (d) for what may be entered from two readers.
The four scripts named there (`never_read.py`, `eye_tracks.py`, `eye_agree.py`, `hand_reads.py`) are not on `main` yet (1 January 2027). Without them: the teams without an accepted read are in `identities.json` (`method`), pictures come
from step A2, and the entries go into `bumper_reads.json`.

## Limits

| What | Limit |
|---|---|
| A stretch counts | partner seen 8 times or more in 4 s or more, own number at most a quarter as often |
| Moments looked at | six in the stretch; three stills for an absence |
| A number is entered | both readers certain, or one certain and one likely without another team of the match among the alternatives |
| Seen share that asks for a look | under 35 % without a read of its own; under 50 % when a decision hangs on it |

## Mistakes that happened

- **"Certain" of a team that was not at the event.** A 3 that is flat on top was read as a 7. Certain means certain of the shape; the alliance's list decides the rest.
- **"Absent" while it stood in the side view** the whole match, number readable.
- **Hidden behind its own hub:** two robots followed all match do not prove that the third is missing.
- **The boxes of a robot were a referee's tablet.** Look at some 16 of its boxes over the match before you judge by its seen share.
- **The software was usually wrong where its evidence was split:** of 62 stretches that changed their name in one review, the old name was wrong in 61. But a partner's number on a track can also mean that the partner stands behind it.
- **"On the field" was written by rule,** not by sight, and was wrong in 74 live matches.

## Record and report

A table, one line a case: `match, robot, from_s, to_s, named, verdict, sure, seen_at_s, digits, reader`. Keep both readers' tables and the differences. In the check log: cases, changed, withheld, open.
Report: verdicts by kind, each change with its evidence (second and digits), the cases where the readers differed, and what was not looked at.
