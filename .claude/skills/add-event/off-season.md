# Off-season events

**May it be processed?** Yes for these six, approved by the owner on 1 January 2027: Chezy Champs (`2026cc`), Indiana Robotics Invitational (`2026iri`), STEMley Cup Championship (`2026onham1`), Overtime Sunday
(`2026onham2`) and the two days of Robots@Mary Ward (`2026onsca`, `2026onsca1`). Any other event of type 99 or 100 (`screen-event-videos`, step 0): only on the owner's word.

**Can this code do it?**

```sh
grep -n "^OFFSEASON_EVENTS" src/frc_vision_scout/config.py
```

- **It prints a list:** the support is in. Only events on that list run, without any switch. What the program does differently: `docs/pipeline.md`, "Off-season events".
- **It prints nothing:** the support is not in this version. You can look at the videos and read the wall tags; stop before the run and say "waits for the off-season code".
- In neither case `FRC_INCLUDE_OFFSEASON=1`: it lets every event in and changes none of the rules below.

What you have to know for the checks, once the support is in:

- **Names.** Robots play with lent numbers and bumpers, in the other alliance's colour, or under a number that is not on the match's list. An unlisted number is never forced onto a listed team. A robot nobody can name stays
  without a name, and that is right. Do not fill names by elimination by hand.
- **The small bumper reader is required**; the run stops without it.
- **A team's second robot** (a letter behind the number) needs a number of its own in `match.json`.
- **Camera:** the first automatic fit looked right and was wrong at both end walls at all four Ontario events tried. Read the wall tags by hand (`fit-camera`). A camera that is turned between matches needs a fit for each.
- **Screens:** some have their own score bar and a results screen that comes minutes after the buzzer; a recording can run on into the next match (`teach-screen-layout`).
- **Checks:** `check-event` as usual, with two changes: several nameless robots are no fault, and a robot in the other colour is none either. Look at ten robots with a name that was given late or by few reads.
- **Absent robots:** where the event has side views, both readers look at them over the whole match before a robot is entered as absent. In `2026cc_qm18` a red robot stood behind its own hub from start to end, and the field
  picture showed only five (`check-robot-names`, part B: "doubtful" with "hidden").
- **In no season number.** An off-season match counts for its own event only. After the release compare: season averages, rankings, robot sizes and the number of official matches are the same as before.

Report as for any event, and name how many robots stay without a name, how many wore the other colour, and how many carried another number.
