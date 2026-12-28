---
name: report-results
description: Write up a pipeline run, a fix or an experiment for the FRC scouting project in its house style (counts, what was not measured, who checked what, feet and ft/s), then update docs/ and commit. Use when asked to "write up the run", "report the results", "summarise the experiment", "update the docs with the results", or "log this run".
---

# Report results

The docs are `docs/architecture.md`, `docs/pipeline.md`, `docs/identity.md` and `docs/season-queue.md`; the living run log is the `RUNS`
array in `docs/architecture/index.html` (the source of the public architecture explainer). Read the relevant page
before writing, and match its tone.

## How to state results

- **Counts, not adjectives.** "243 of 249 readable moments right", not "very accurate". Give n with every
  percentage. Never round a result up into a claim.
- **Say what was not measured.** If a check was skipped, a sample is small, a rule was chosen after looking at the
  test data, or a result rests on one seed, say so in the same paragraph.
- **Words for scoring (the owner's rule, 22 Dec 2026).** Where readers see it (README, architecture page and its `RUNS`,
  the site): "fuel scored", "scoring attempt" (a piece of fuel sent at the hub, in or not), "pass", "fuel flight" for both together,
  "high scorer", "scoring counter". Never shot, shoot, fire, launch or shooter, and fuel instead of balls
  ("a piece of fuel" for one; "8 fuel off per robot"). Code, data fields, switches and
  `docs/pipeline.md` keep their names. Old "launches" were attempts, never balls scored.
- **What is not seen.** Write "the software does not see every scoring attempt" (or "every pass"), with how many it saw.
- **Units.** Speeds in ft/s and distances in feet; metres may follow in brackets. Times in seconds.
- **Identity tests.** Quote the digits-painted-out figures as the headline (that is what the matcher must do on a
  robot it cannot read); give digits-visible figures only beside them. Say whether the test teams were seen in
  training.
- **Who checked what.** Truth labels, eye checks, photo approvals, camera-fit approvals and judge verdicts made by
  Claude agents are written as "judged by a Claude agent" (or similar). Never describe them as confirmed, approved
  or checked by the owner or by a person. Only these are the owner's own: one alliance's autonomous line-up in
  `2026oncmp2_qm75`; 38 labelled robots; answers on naming differences in review videos; and 60 blind detector cases
  (22 Dec 2026). The pipeline does not use them.
- **"Confirmed" names.** The certainty grade says confirmed by the software's evidence, never by a person. Say so.
- **Which version made it.** Give the detector version, the naming mode and the export date of the matches. Most of the
  site is older than the code: a result of today's code is not a statement about the site.
- **Simulated matches** have exact truth but are not a forecast for real video. Say when a method was built on the same
  matches it is scored on.
- **Event names.** "Provincials" for the Ontario provincial championship; "championship" means Houston.
- **Live or experiment.** Say plainly whether a change is in the live pipeline and on the site, behind a switch, or
  experiment only.
- **Dates.** Put "as of <date>" on anything that will change (match counts, flags, timings).
- **Scope.** Official in-season events only. Climb level is out of scope; do not list it as planned work.
- **Timing.** Give per-match time against the target of about one match length (roughly 160 s) per match.

## Privacy

No host names, IP or MAC addresses, home-directory paths, account or bucket ids, keys, tokens or email addresses.
Refer to machines as "the Mac", "the GPU PC" (a Linux PC with an AMD Radeon RX 9070 XT) and "the NAS". The TBA key is never
quoted. No personal names beyond what `LICENSE` states.

## Steps

1. Collect the numbers from the run's own outputs (`batch status <event> --long`, `status.csv`, reports under
   `data/work/`), not from memory.
2. Write the entry: what was done, the result with counts, the comparison with before, the limits, and whether it
   is live. Short paragraphs; a table where results are compared.
3. Update the docs it affects (the full list of what stands where is `docs/keeping-docs-current.md`; `python3
   hosting/site_counts.py` prints today's counts):
   - a new run or experiment: add an entry to `RUNS` in `docs/architecture/index.html` (fields `when`, `tag`,
     `title`, `text`, `chips`), update the page's fixed sections that it changes
     (`FACTS`, `MODELS`, `STATUS`, `GAPS`, the stage cards and diagrams), and "Where things stand" in `docs/architecture.md`.
     The page is public: no host names, addresses, personal names or site address, and no file paths;
   - identity work: `docs/identity.md` (keep its "live against experiment" table true);
   - a changed command, switch or output: `docs/pipeline.md`;
   - an event added or run again: its row in `docs/site_versions.json`, then `python3 hosting/site_counts.py --write`, which
     fills the table in `docs/status.md` and the counts on the architecture page. Never type those counts by hand;
   - a changed command or default: also the skill in `.claude/skills/` that uses it.
   Keep relative links working.
4. If the architecture explainer is republished from `docs/architecture/index.html`, do that after the file is
   updated, so the Markdown and the page agree.
5. Re-read what you wrote for: numbers that do not match the outputs, missing n, "missed", metres without feet,
   agent checks described as a person's, and any privacy item above.
6. Commit with a conventional-commit message, for example:

   ```sh
   git add docs/ README.md
   git commit -m "docs: record the Waterloo rerun with the fine-tuned bumper reader"
   ```

   Use `docs:` for write-ups, `feat:` / `fix:` with a scope (`feat(identity): ...`) when code changed in the same
   commit. Commit only the files you changed; never `data/`, `.tba_key` or anything git-ignored.
