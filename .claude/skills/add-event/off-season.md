# Off-season events

**First:** `grep -n OFFSEASON_EVENTS src/frc_vision_scout/config.py`. No output = the support is not in this code yet: stop and say so. Do not use `FRC_INCLUDE_OFFSEASON=1` instead: it lets every event in and changes none of the rules below.

Only the events in that list, on the owner's word. What the program does differently stands in `docs/pipeline.md`, "Off-season events". What you have to know for the checks:

- **Names.** Robots play with lent numbers and bumpers, in the other alliance's colour, or under a number that is not on the match's list. An unlisted number is never forced onto a listed team. A robot nobody can name stays
  without a name, and that is right. Do not fill names by elimination by hand.
- **The small bumper reader is required**; the run stops without it.
- **A team's second robot** (a letter behind the number) needs a number of its own in `match.json`.
- **Camera:** the first automatic fit looked right and was wrong at both end walls at all four Ontario events tried. Read the wall tags by hand (`fit-camera`). A camera that is turned between matches needs a fit for each.
- **Screens:** some have their own score bar and a results screen that comes minutes after the buzzer; a recording can run on into the next match (`teach-screen-layout`).
- **Checks:** `check-event` as usual, with two changes: several nameless robots are no fault, and a robot in the other colour is none either. Look at ten robots with a name that was given late or by few reads.
- **In no season number.** An off-season match counts for its own event only. After the release compare: season averages, rankings, robot sizes and the number of official matches are the same as before.

Report as for any event, and name how many robots stay without a name, how many wore the other colour, and how many carried another number.
