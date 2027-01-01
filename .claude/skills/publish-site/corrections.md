# Correcting or withdrawing a live match

**Use it** when a match on the site is wrong: names, fuel, a path, a note, another play. First prove it (`check-event`, `check-robot-names`), with two readers if numbers change.

## Make the correction

1. Keep a copy of the live match folders and note the live index's time.
2. Change the **input** and run the stage again (`no_show_checks.json`, `bumper_reads.json`, the camera fit, or the fuel stage with `experiments/vast_rematch/refuel.py`). Never edit `meta.json` or `frames.json` by hand.
3. Every changed match needs a **new `exported_at`**. Browsers keep a match file for a year under its old time. A match that did not change keeps its old one.
4. Export into a folder of its own, with the code version the event was made with unless the code is the correction.

## Prove that only this changed

```sh
python3 hosting/compare_exports.py <folder of new match folders> --site data/dashboard --robots
```

- FAULT: other teams in the slots, another official result, or an export time that is not newer. Nothing goes out.
- Then it lists every place that differs, with the number of matches. Each line must be a change you wanted. "Alliance totals or end score differ" must be `none`, unless the total was the fault.
- Look at the largest change of a robot in the pictures.
- If it cannot be settled who did it: **withhold, do not guess.** A note stays "withheld" until somebody has seen the robot.

## Put it live

- `hosting/add_event.py <event> --from-dir <folder> --only <match_id> ... --replace`, then `publish-site` from step 2. Files, lists, season files and ZIPs go up before the index; `sync.py` keeps that order.
- Season figures, rankings and team pages change too: compare one team that is concerned before and after.
- Many corrections go in groups of whole events, not match by match, and each group is checked live before the next starts. The season store opens only the corrected matches (`publish-site`, "Several events at once, and the season store").

## Withdrawing a match

Ask the owner first if it means deleting. Usually it is enough that the index no longer names it: take the folder out of `data/dashboard` into a dated backup folder, rebuild the index
(`hosting/add_event.py <event> --no-copy`), then `publish-site` from step 2. Nothing is deleted in the bucket. **The video stays where it is, always.**

## Watch for

- **The old export time:** visitors go on seeing the wrong version, for up to a year.
- **Newer code** names a match again or splits its fuel anew while it repairs something else. The comparison shows it.
- **A list of suspects is no proof.** In December 2026 every one was proven again from stored data before it was changed: 24 of 10,544 live matches.
- **An interrupted group** (1 January 2027): find out which files and which index are live before you go on; do not start again from the top.

## Record

In the check log: date, matches, what was wrong, how it was seen, what changed, by whom. In the public history (`RUNS` in `docs/architecture/index.html`) when more than a few matches are concerned.
