# Robot identity

Which tracked robot is which team. This page explains the problem, what the live pipeline does about it today, why
reading bumper numbers is not the long-term answer, and the experiments on naming robots by how they look. Commands
and switches are in [pipeline.md](pipeline.md#automatic-team-identification); the run-by-run history is on the
[architecture explainer](https://claude.ai/artifact/UjrL9TJNk6RH7gGhd6r3hW).

## Who checked what

Most truth labels, eye checks, photo approvals and judge verdicts on this page were made by Claude agents from video
frames. None of them is confirmed by the owner or by any person. Only these were checked by a person:

- one alliance's autonomous line-up in one match (`2026oncmp2_qm75`);
- 38 robots labelled on the site's Robot Label Check page, where a vision model and the software disagreed;
- the owner's verdicts on review videos where the reader and the matcher disagreed (experiments 57 and 71), which
  give the 49 judged stretches below.

Those owner labels are used to score experiments; the pipeline does not use them.

## The problem

The schedule from The Blue Alliance gives the six teams in every match for free. What it does not say is which of
the six tracked robots carries which number. Without that, a track is only a slot (`R1`..`B3`), and a slot means
nothing from one match to the next, so no per-team result can be built. Two alliance partners look alike from the
broadcast camera (same bumper colour, often similar size), and when their paths cross, or one passes behind the hub,
a referee or a camera operator, the tracker can join the wrong pieces and the labels swap.

## What the live pipeline does today

Runs with `--identity` name robots with the bumper reader and the visual matcher together
([combined naming](#combined-naming-reader-and-matcher-together-experiment-71-the-default-since-19-dec-2026)), and so are nearly all matches
on the site. The table in the [status page](status.md) says for every event which reader it had and how sure the names are.

```mermaid
flowchart TD
  crops["Bumper crops, every 20th frame"] --> reader["Bumper reader: small network"]
  sched[("Six scheduled teams")] --> reader
  reader -- "clear lead" --> reads["Reads"]
  reader -- "no clear lead" --> weak["Weak reads: count when several agree"]
  crops --> matcher["Visual matcher"]
  lib[("Photos of the teams")] --> matcher
  reads --> trk["Tracker: names are evidence"]
  weak --> trk
  matcher --> trk
  trk --> elim["Still unnamed: elimination, then a vote"]
  elim --> grade["Grade for every moment: confirmed, probable, unknown"]
```

- **Which reader:** the [small network](#the-small-reader-experiment-106-25-dec-2026) where its file lies, else TrOCR large with an adapter. Six events on the site were
  read with the small one, the others with the large one.
- **A robot without a photo** can only be named by its number or by elimination; its partners get both methods
  ([below](#a-team-without-a-photo-24-dec-2026)).
- **Guards against wrong reads:** a number that fits a robot of the other alliance better is no read; a team's only read on a piece does not count when the piece's
  other crops speak for another team; a crop on which another team's number was read never becomes a photo.
- **On since 27 Dec 2026:** the [look-and-read network](#the-look-and-read-network-27-dec-2026) and the rule for
  [lone reads of another team](#lone-reads-of-another-team-26-dec-2026-frc_identity_lone_read-on-by-default). No match that was on the site that day was made with them.

On the site a match shows the team numbers without a mark, flagged or not. How a slot was named and why its alliance is
flagged is only in the match's `meta.json` (`robots[slot].identity_method`, `identity_check`). Visitors see counts: "All scouting
numbers" lists for each team the matches named by software (grey "A") and the flagged ones, and the data page gives the total.

- **Crops** come from the wide field view and from the two end-camera views under it (in the Houston and California layout
  since 22 Dec 2026, with [rules of their own](pipeline.md#side-views-of-the-houston-and-california-layout-frc_side_views-on-by-default)),
  from detections with confidence at least 0.3. End-view reads are tied to a tracked robot by solving the end camera's position from the
  hub tags and projecting the tracked positions into it.
- **The reader** is never asked to read freely. For each crop it only scores how likely each of the match's six
  numbers is. Each number's typical score over the match is subtracted, which removes the model's built-in preference
  for some digit strings. A crop counts as a read only when the best of its alliance's three numbers beats the second
  best by a wide margin.
- **The tracker** treats reads as strong evidence, no longer as hard constraints, when it stitches track pieces into six chains. A slot still
  unnamed is named by elimination or by a vote over weaker crops, and its alliance is flagged for a check.

What the large reader alone measured in the rerun of 10 Dec 2026 (labels by Claude agents unless stated):

| Measure | Before the 10 Dec rerun | After |
|---|---|---|
| Truth set, nine matches: readable moments right | 237 of 249 | 243 of 249 |
| Teams 610 and 2056, 97 matches, moments every 10 s: right, wrong | 438, 52 | 450, 18 |
| Slots named from reads, of 4,362 | 3,586 | 4,145 |
| Slots named by elimination | 454 | 195 |
| Slots named by vote fill | 310 | 22 |
| Matches flagged for an identity check, of 727 | 490 | 330 |

Before the adapter, confident reads were wrong 1 time in 289 on the two development matches. The two readers never
named different teams on the same picture; the fine-tuned one reads more pictures.

### Teams that did not play (12 Dec 2026)

Sometimes a scheduled team is not on the field. The tracker's no-show rule
([pipeline.md](pipeline.md#when-a-robot-does-not-show-up-no-show-rule)) empties that slot by the detector alone
only when exactly one team of the alliance has no read. Reads therefore decide which team is missing: if two
teams have no read, the rule cannot tell them apart and only flags the alliance (`possible_no_show`). Two other
inputs can settle it:

- the official record: a disqualified team without a read, in an alliance the detector already sees as short;
- the checked list `no_show_checks.json`, next to the hand reads in `data/out/<match>/`: someone looked at the
  video and names the team that did not play. Each entry says who checked it, when and from what. An entry made
  by a Claude agent is labelled that way on the page and in `identity.json`; it is not a check by the owner.

In the 12 Dec 2026 pass, the list holds 7 entries. For `2026onwat_qm22` the owner pointed out that only two blue
robots played; which team was missing (6725) was read by a Claude agent. `2026onwat_qm38` (4308) was checked by
Claude (main session) on four full-size stills. The other five were checked by a Claude agent on four full-size
stills, with both robots that played named by their bumper numbers. The list replaced an agent-entered bumper
read for qm22 that the first pass had used.

The eye checks behind the rule (66 alliances from the official 2026 Ontario events, 12 Dec 2026) were made by a
Claude agent from six video frames per alliance; none is confirmed by a person. The table is in
`data/work/exp21_noshow_20261212/tables/verdicts_claude_agent_20261212.csv`.

### What the reader costs, and how much of its reading is needed (12 Dec 2026)

This section is about the large reader. It was the slowest stage then: a mean 171 s per match in the 9 to 10 Dec reruns. A study of its own logs for 727
matches, with no new GPU runs, found:

| Step | Mean time per match |
|---|---|
| Main view, recognition model | 93.5 s |
| End views, recognition model | 66.8 s |
| Decoding, detecting, camera pose, other | 10.8 s |

The model reads about 26 crops a second (103 windows, four per crop) in every match, so the time is the number of
crops. Three things made the reruns 2.8 times slower than the first run: end-view reading was added (74 s), the
faster scoring setting `FRC_IDENTITY_FAST` was off, and the adapter runs as separate layers.

To see how much reading is needed, the tracker was re-run on 100 matches from stored reader scores with some reads
left out. With all reads it reproduced the site's tracks byte for byte. "Agreement" is the share of robot-seconds
where a team's track is within 3.3 ft (1.0 m) of its track with all reads. The moments were labelled by Claude
agents, not by a person.

| Reads kept | Saved per match | Agreement, n 100 matches | 401 moments: right, wrong | Truth set, of 249 |
|---|---|---|---|---|
| All, as today | 0 s | 100% | 350, 7 | 243 |
| Main view every 20th frame, not every 10th | 46 s | 99.1% | 351, 6 | 243 |
| Main view every 30th frame | 61 s | 98.6% | 349, 8 | 243 |
| Only end-view crops the geometry ties to a tracked robot | 27 s | 99.6% | 350, 7 | 243 |
| Both: every 20th frame and tied end-view crops | 73 s | 98.7% | 351, 6 | 243 |
| End views dropped | 74 s | 91.6% | 340, 19 | 239 |

- Main-view reading is highly redundant. End-view reading is not, and stays.
- 41% of end-view crops are read although the end camera's geometry can never tie them to a tracked robot. That
  can be decided before reading.
- Fewer windows per crop costs more identity than fewer frames for the same saving.
- Estimated reader time with tied end-view crops, every 20th frame, the fast setting and a merged adapter: about
  62 s. A GPU test on 13 Dec measured 61 s (below).
- End-view reading needs tracks from an earlier run, and the reader runs before the tracker, so a brand-new match
  would skip it. The reruns worked because older tracks existed. See
  [End views on a brand-new match](#end-views-on-a-brand-new-match-13-dec-2026).

Nothing in the pipeline was changed by this study. Tables: `data/work/exp20_reader_speed_20261212/tables/`.

#### Measured on the GPU (13 Dec 2026, experiment 23)

The three savings were then built into the reader as switches and run for real on the GPU: the identify stage, then
the tracker, on 30 matches: 9 from the truth set, 13 with experiment 19's judged moments, 2 picked for a team that
did not play and 6 at random. 11 of the 30 have a team that did not play. Settings: main view every 20th frame, the fast setting, the adapter
merged into the model's weights, and only tied end-view crops read. Everything else as on the site. The site's own
files are the baseline.

```mermaid
flowchart TD
  old["Site reader: 164.8 s per match"] --> s1["Main view every 20th frame: half the crops"]
  s1 --> s2["Fast setting and merged adapter: 1.7 times more windows a second"]
  s2 --> s3["End views: read only the 61% of crops that tie to a robot"]
  s3 --> new["Measured: 60.9 s per match"]
```

Time per match, mean of 30 matches:

| Step | Site run (stored) | New settings |
|---|---|---|
| Whole stage | 164.8 s | 60.9 s |
| Main view, recognition model | 89.7 s | 26.7 s |
| End views, all steps | 71.1 s | 30.2 s |
| End views, recognition model | 66.2 s | 23.6 s |
| End views, decoding and detecting | 5.2 s | 5.0 s |
| End views, camera pose | 1.2 s | 1.2 s |
| End views, tie before reading | none | 0.6 s |
| Main view, decoding and cutting crops | 3.9 s | 3.7 s |

- The stage took 36 s to 80 s per match (median 62 s); the site run took 97 s to 220 s (median 165 s). That is 2.7
  times faster.
- One match took 59 s longer end to end than the stage's own clock (139 s against 80 s). The time went before the
  stage started its clock. The cause was not found. Counting it, the mean is 63.0 s.
- The model scores about 170 windows a second with the fast setting and merged adapter, against about 100 before.

What was read, totals over the 30 matches:

| | Site run | New settings |
|---|---|---|
| Main-view crops read | 69,485 | 34,810 (50%) |
| Main-view reads that pass the margin | 8,307 | 4,149 (50%) |
| End-view crops found | 51,031 | 51,031 |
| End-view crops read | 51,031 | 31,138 (61%) |
| End-view reads that pass the margin | 8,800 | 8,738 (99.3%) |

What it changed, against the site's tracks. "Agreement" is the share of robot-seconds where a team's track is within
3.3 ft (1.0 m) of the site's track of that team. All truth labels were made by Claude agents, not by a person.

| Measure | Site | New settings |
|---|---|---|
| Agreement, n 28,510 robot-seconds | 100% | 99.4% |
| Matches with any change, of 30 | | 12 (40%) |
| Matches with tracks byte-identical to the site's, of 30 | | 15 (50%) |
| Matches with more than 5% of robot-seconds changed | | 1 (`2026onnob_qm43`, 92.6%) |
| Teams moved to another robot for more than half a match | | 0 |
| Truth set, nine matches: readable moments right | 243 of 249 | 243 of 249, none changed |
| Experiment 19 moments, 13 matches: right, wrong, silent | 176, 0, 1 of 177 | 176, 0, 1, none changed |
| Alliances with a team that did not play: same team emptied | 11 | 11 of 11 |
| Matches flagged for an identity check, of 30 | 13 | 11 |

- Two matches lost their flag (`2026onwin_qm18`, `2026onbar_qm11`): the reads no longer conflict.
- One match kept its flag and got a second reason (`2026onham_qm13`): "possible no-show" for a team that now has no
  read. No team was emptied and its tracks are byte-identical to the site's.
- The replay study expected 98.7% agreement for these settings on 100 matches. The real runs gave 99.4% on 30.

With every switch at its old value, the changed code gave the same files as the code before it, byte for byte, on
two matches (reads, scores, window scores, end-view files, tracks, robot summary). Only the path of the reads file
recorded in `identity.json` differs, because each test wrote to its own folder.

These settings are now the defaults of the batch runner and of the single-match command; see
[pipeline.md](pipeline.md#automatic-team-identification). The site's stored matches were read with the old settings
and are not re-run. Tables: `data/work/exp23_reader_fast_20261213/tables/` (`V_new_*.csv`, `B_byte_identical.csv`).

### End views on a brand-new match (13 Dec 2026)

End-view crops are tied to a robot through tracks. Until now those tracks came from an earlier run of the tracker.
A match seen for the first time has none, so its end views were skipped. In the replay study, dropping end views cost
the most identity of anything tried (91.6% agreement; 19 of the 401 judged moments wrong instead of 7).

The switch `FRC_IDENTITY_END_PRETRACK` fixes this inside the identify stage:

```mermaid
flowchart TD
  main["Main-view reads"] --> q{"Earlier tracks for this match?"}
  q -- "yes" --> tie["Tie end-view crops to the earlier tracks"]
  q -- "no, with auto" --> pre["Run the tracker on the main-view reads only"]
  pre --> tie2["Tie end-view crops to those tracks"]
  tie --> read["Read the tied end-view crops"]
  tie2 --> read
  read --> out["auto_reads.json"]
  out --> track["Track stage, as always"]
```

- `auto` runs the tracker inside the stage only when no earlier tracks are found. `always` does it every time.
  Empty or `0` skips end views without tracks, as before. It is off in the code. Since 13 Dec 2026 `auto` is a
  default of the batch runner and the single-match command (`identity.PIPELINE_DEFAULTS`); set
  `FRC_IDENTITY_END_PRETRACK=` (empty) to turn it off there.
- The stage writes an interim `auto_reads.json` and `tracks.csv` for this. The track stage overwrites both, as it
  always does after identify.

The test: six matches read in one run with `always` (the tracks made inside the stage), against the same matches
read with earlier tracks (the 30-match run above). Same settings otherwise. Then the tracker on each.

| Measure | Result, six matches |
|---|---|
| Main-view crops and reads | the same in all six |
| End-view reads that pass the margin | 1,931 against 1,924; per match from 17 fewer to 25 more |
| Tracks byte-identical to the two-run result | 3 of 6 |
| Agreement with the two-run tracks, n 5,686 robot-seconds | 99.86% (one match changes, 8 robot-seconds) |
| Agreement with the site's tracks | 99.82% (two matches change) |
| Truth set, four matches: readable moments right | 124 of 126, the same as two runs |
| Experiment 19 moments, one match | 12 of 12 right, the same as two runs |
| Alliances with a team that did not play | 2 of 2, same team emptied |

Cost:

- The tracker inside the stage took 13.0 s per match on average (6.7 s to 20.0 s). The stage took 76.1 s per match
  against 62.6 s for the same six matches with earlier tracks.
- On one match with no tracker files at all (`2026oncmp2_qm23`, its tracker caches removed first), the tracker
  inside the stage took 23.6 s, against 18.2 s with its caches. The stage took 91.2 s against 82.6 s. Reads and
  tracks were byte-identical to the run with caches.
- The six-match timings ran while a low-priority tracker job used the CPU, so they may be a little high. Seven
  matches are a small sample.

It costs nothing on a match that already has tracks, and on a new match it buys back the end views for about 13 s
to 24 s. Tables: `data/work/exp23_reader_fast_20261213/tables/V_pretrack_*.csv`.

#### Through the batch runner on six brand-new matches (13 Dec 2026, experiment 24)

`auto` is now a default of the batch runner and the single-match command. Before that, the same six matches were
run through `batch run --identity` as if seen for the first time: scratch folders holding only what `batch prepare`
writes (`match.json`) and the camera calibration. Four matches reused the calibration of the same hand-fitted match
as on the site (the batch's own reuse check passed, worst tag error 0.19 px to 0.30 px). The other two have their
own approved automatic fit, which was copied in. No tracks, reads, detections, tracker caches or checked list were
there. The variable was not set, so the default applied. Adapter and end views on, margin 10.

```mermaid
flowchart TD
  prep["batch prepare: match.json"] --> pre["precheck, overlay, calibration reuse"]
  pre --> det["detect (GPU process)"]
  det --> idf["identify: main view, tracker inside, end views (GPU process)"]
  idf --> post["track, shots, fuel, figures, export (CPU workers)"]
```

| Measure | Batch run, six brand-new matches |
|---|---|
| End views read | 6 of 6 matches; 1,903 reads pass the margin (site 1,926; experiment 23 1,931) |
| Main-view reads | 806 (the site's 1,628 are from every 10th frame; experiment 23 also 806) |
| Detections | byte-identical to the site in 4 of 6; the other two have the same rows |
| Agreement with the site's tracks, n 5,686 robot-seconds | 99.17% (5,639); lowest match 96.4% |
| Agreement with experiment 23's two-step tracks, same n | 99.35% |
| Teams moved to another robot | 0 |
| Flagged matches and batch verdicts | the same 2 of 6 flagged; 6 of 6 verdicts the same as the site |
| Truth set, four matches (labels by Claude agents): readable moments right | 124 of 126, the same as the site |
| Experiment 19 moments (judged by a Claude agent), one match | 12 of 12 right, the same as the site |
| Alliances with a team that did not play | 0 of 2 emptied, both flagged `possible_no_show` (see below) |

The two teams that did not play are in the checked list on the site. Without it the rule alone flags the alliance
instead of emptying the slot: three red robots were seen together in 1.7% and 1.3% of match frames, above the 1.0%
line. The site's records say the same ("the no-show rule alone gives 'flag'"), so this is the rule working as
designed on a new match, not a fault of the new default. In one of the two matches the flagged team and a team
that played swapped slots, which explains the lowest match agreement. With the checked list added and the batch
re-run from the tracker on, both slots were emptied with the same team as on the site, and agreement was 99.87%
and 100%. One match then lost a blue `conflicting_reads` flag the site has, as in experiment 23.

Cost, from the batch's own status files: the tracker inside identify took 15.3 s to 27.9 s per match (mean 19.4 s).
Identify took 72 s to 97 s (mean 85.6 s), detect 18 s to 23 s. The six matches took 800 s from start to finish
with three CPU workers, about 133 s per match. The single GPU process (detect then identify, one match after
another) was busy for 640 s of that and set the pace; the tracker inside identify used 117 s of it while the card
sat idle. That is about 18% of the GPU process's time. It does not matter for matches arriving one by one at an
event. For a whole-season rerun it is the first thing to move out of the GPU process. Tables:
`data/work/exp24_fresh_batch_20261213/tables/F_*.csv`.

## Why number reading is not the long-term direction

Reading bumpers works where it reads, but it reads too seldom and it depends on having seen a team before:

- **Most crops cannot be read.** Before fine-tuning, the reader was confident on about one field-view crop in ten
  and one end-view crop in three. Some teams' bumpers were read dozens of times a match and others never.
- **Motion blur hides the number first.** Crops of robots moving at 6.6 to 9.8 ft/s (2 to 3 m/s) without combing
  were read 2.1% of the time. Undoing interlace combing at four events did not change that.
- **A soft picture defeats it.** At the far-camera Durham event the field view reads nothing; robots there are as
  large as elsewhere, but the bumper band is less than half as sharp.
- **The gain may be memory.** For teams the fine-tuned adapter never trained on, its gain on independently labelled
  field crops disappeared (7.3% read against 7.5%).
- **Identity must be refreshed often.** Naming each robot once at match start and then ignoring later reads kept
  the label right at only 255 of 490 judged moments, against 438 for the site at the time; the best start-only
  tracker reached 303. Crossing partners are the main way a label is lost, so the tracker needs a fresh identity
  check every several seconds.

The longer-term aim is to process next season's matches as they arrive from an event. That means identity has to
work for robots never seen before, which a reader that improves by memorising known bumpers cannot promise.

## Experiments on naming robots by look

Of these, only the same-robot matcher is in the live pipeline, through
[combined naming](#combined-naming-reader-and-matcher-together-experiment-71-the-default-since-19-dec-2026) since 19 Dec 2026.

### Vision-model line-ups at match start (8 Dec 2026)

A general vision model was shown frames from the start of a match with the six tracked robots lettered and the
scheduled teams listed. With five frames over the first 15 s, Sonnet named 57 of 57 keyed robots on the ten
truth-set matches and Haiku 52. On 97 matches of teams 610 and 2056, Sonnet agreed with the answer key on 339 of 371
keyed robots and Haiku on 308. The 38 robots where a model and the key disagreed went to the owner's label page:
where the owner named a team (27), Sonnet matched 21, the software's label 12 and Haiku 8. In 7 of the 38 the tracked
box changed robot within the first 15 s.

### Which joins are risky (11 Dec 2026)

A robot's track is about 500 short pieces a match joined end to end. The joining step's own confidence was a poor
guide to its mistakes. How close an alliance partner is at the join was a good one: the rule "a partner within 6.6 ft
(2 m), or a gap of 0.5 s or more" caught 35 of 37 known losses, at about 19 questions per match if each burst of
risky joins is checked once.

### Photo line-ups and the robot photo library (11 Dec 2026)

After each risky burst a vision model was shown photos of the alliance's three robots and asked which tracked robot
is which. With photos from the first second of the match it did not help (53 to 55 of 78 judged moments right,
against 55 without a line-up and 65 for the site's tracks). With a library of clear photos from other matches of
the same event it did: 57 to 61 right and 9 to 13 wrong, against 19 wrong without a line-up, and no right label
broken.

The library holds up to 12 clear field-view photos per team per event, chosen where the reader was well above its
cut-off, the robot nearly still and no other robot within 6.6 ft (2 m). Thin rows were filled by a vision model reading the
number. A Claude Sonnet agent then checked every photo under a rule the owner set (number clearly visible, or very
clearly matches an approved photo of the same robot): 2,804 approved on the number, 177 by matching, 27 unchecked
and 10 left out. That leaves 287 of 342 teams-at-an-event with four or more approved photos, 21 with one to three
and 34 with none. No photo has been approved by a person; the site's training page lets anyone mark them.

With the bumper numbers painted out of every photo, line-up answers fell from 69% to 49% of robots and the checked
robot went from 89 right and 0 wrong to 56 right and 8 wrong: most of the line-up's reliability came from the vision
model reading numbers. That led to a trained matcher. (The line-up idea came from another team's
open-source project; nothing from it was copied or run.)

### The same-robot matcher (experiment, four rounds, 11 to 12 Dec 2026, finished)

The matcher is an appearance embedding (DINOv2-base fine-tuned at 196 px) that says whether two robot crops show the
same robot, so identity can come from what a robot looks like rather than from reading bumper digits. It picks which
of an alliance's three robots a crop shows by comparing it with the event's library photos from other matches. All
headline tests paint the bumper digits out of the crops. It is trained on a single AMD Radeon RX 9070 XT (16 GB).
The four rounds ended on 12 Dec 2026. The pipeline uses a later training of the same recipe, with Houston crops added
(83,031 images, 497 teams, experiment 56).

Training labels come from the pipeline's own identities where a confident read on the same track within 2 s backs
them (round one: 75,163 crops from 561 matches); nobody checked those labels. The tests hold out whole matches and,
from round two on, whole teams:

```mermaid
flowchart TD
  teams["119 teams"] --> train["Training teams"]
  teams --> held["Held-out teams, never seen"]
  train --> model["Fine-tune DINOv2-base"]
  held --> test["Test crops, digits painted out"]
  lib[("Library photos, other matches")] --> pick["Pick 1 of the alliance's 3 robots"]
  model --> pick
  test --> pick
```

Round two held out 24 of the 119 teams. Round three split the teams into five groups and trained five models, each
with one group held out, so every team is held out once; results from the five are pooled. "Per tracked robot" below
means all crops of one short unbroken piece of a robot's track decided together. "Hard crops" are crops with no
confident number read nearby.

| Test | Result |
|---|---|
| Round one, teams seen in training (other matches), digits painted out | 99.3% right; this measures recognising a known robot, not a new one |
| Round two, robots never seen (24 of 119 teams held out), per crop, n 1,484 | 94.9% right first time; 98.5% right when it answers the most confident 80% |
| Same crops, controls | colour alone 68%; an untrained DINOv2 47% |
| Round three, five groups, every team held out once, pooled, per crop, n 6,957 | 93.8% right first time; 98.6% right at 80% answered; by group 91.8% to 95.1% |
| Round three, hard crops, n 4,547 | 91.6% right first time |
| Round three, per tracked robot, n 2,779 | 96.0% right first time; 1.1% wrong at 90% answered |
| Round three with digits visible | 96.0% per crop, 97.9% per tracked robot |

The targets set before round three were at least 97% per crop and at least 99% right at 80% answered. Pooled over
the five groups both were missed (93.8% and 98.6%).

#### Round three: how the recipe was chosen and how stable it is

Seven training settings were tried on the first group of held-out teams and the winner was chosen on validation crops
only: DINOv2-base at 196 px, six matches per training batch, the first three of its twelve layers frozen, 2,500
training steps (9.3 GiB of GPU memory at peak). The same recipe was then trained three times with different random
seeds, and once on shuffled labels as a control. First group of held-out teams, digits painted out:

| Model | Per crop, n 1,679 | Hard, n 1,164 | Per tracked robot, n 687 |
|---|---|---|---|
| Seed 1 | 94.8% | 92.4% | 96.7% |
| Seed 2 | 95.2% | 92.4% | 97.1% |
| Seed 3 | 95.1% | 92.3% | 97.1% |
| Three seeds combined | 95.8% | 93.0% | 97.5% |
| Shuffled labels (chance 33%) | 58.2% | 56.4% | 62.6% |

The validation score that picks a model moved by about 0.01 from seed to seed, so differences between settings
smaller than that are noise. The three seeds combined reached 99.5% right at 80% answered on this group, but 95.8%
per crop, still short of 97%.

Pooled over all five groups (n 6,957 crops, 4,547 hard, 2,779 tracked robots):

| Model | Per crop | Hard | Per tracked robot |
|---|---|---|---|
| Round-three recipe | 93.8% | 91.6% | 96.0% |
| Round-two recipe, retrained the same way | 92.4% | 90.0% | 94.8% |
| Both combined | 94.0% | 92.3% | 96.2% |

GPU memory: until the morning of 12 Dec training was limited to 10 GiB of the card. The search that chose the recipe
and the five-group training ran under that limit. The seed repeats, the shuffled control and the round-two recipe ran
after it was lifted; the winning recipe needs only 9.3 GiB, so the limit did not affect it. With the full 16 GB, four
larger settings were trained on the first group: a larger batch (10 matches), larger batches with six layers frozen
instead of three (14 matches at 196 px, 11 matches at 224 px), and the larger DINOv2-large model. None beat the
winner on validation by more than the seed-to-seed spread. DINOv2-large scored highest on validation (0.959 against 0.954) and tied on the test
(94.8% per crop, 92.4% hard, 96.2% per tracked robot, against seed 1's 94.8%, 92.4% and 96.7%). Two DINOv2-large
settings (more layers trained, or 224 px) ran out of GPU memory in short sizing runs, and a batch of 16 matches fit
on the GPU but exhausted the PC's system memory and was stopped. None of the larger settings was run on all five
groups.

#### Round four: against the pipeline, speed, and learning a new event

**Where the pipeline lacks identity.** A stock-take of every processed match covered 829 matches in 12 event codes.
That is more than the site's 727 matches in 11 events because it also includes the offseason Mary Ward event (29
matches, not on the site) and 73 matches at site events that are not published: 70 with no tracks (a broadcast layout
the software does not read, no score bar, or detection not finished) and three McMaster matches (qm15, qm17, qm18)
whose camera fits await review, which have tracks but no identities. Of the 829, 758 have tracks and 755 have
identities. Their 4,530 slots were named 4,273 by number reads, 221 by elimination, 24 by vote fill and 12 by hand
reads entered by a Claude agent; 353 matches are flagged for an identity check.

**The rule was fixed first.** The decision rule was written to a file before any matcher output existed for the test
matches. It decides each alliance's three robots jointly over each stretch of track between breaks, and answers only
when the best assignment beats the second best by a margin set on 16 validation matches. On 334 validation
alliance-moments (labels from confident reads) it made no mistake at any margin, so the margin came out at zero:
always answer. The combination uses the majority read where a stretch has a confident read, else the matcher, else
the pipeline's name. These tests used the model trained on all teams, with digits visible, so every team at these
events was known to it from other matches.

Against the pipeline, on robot-moments judged afresh by Claude agents:

| Test set | Pipeline: right, wrong, no answer | Photo library only, number reader off | Pipeline plus matcher |
|---|---|---|---|
| 181 moments in 20 test matches where the reader already names robots | 177, 4, 0 | 169, 4, 8 | 177, 4, 0 (fixes 2, breaks 2) |
| 401 moments in 32 matches where the pipeline lacks or doubts identity | 350, 7, 44 | 363, 6, 32 | 388, 7, 6 (96.8% right) |

Where the number reader already names robots, the matcher adds nothing. In the 32 harder matches all of the gain is
in the three McMaster matches above that had no identity at all (38 of 42 moments right, 0 wrong there); in the 29
flagged matches the combination scores the same as the pipeline (350 right, 7 wrong of 359). In those three
matches 2,605 of 2,749 robot-seconds gain a name. Of the matcher's 6 wrong moments, 4 are one robot in one match on a
slot the pipeline had named by vote fill; in one other case a wrong read overrode a correct matcher name. The review
list (stretches where the matcher disagrees with the reads, or with the pipeline where there is no read) holds 953
robot-seconds in 28 matches. One, two or five crops per robot per second gave identical counts.

The middle column is the matcher with the number reader switched off entirely, naming robots from library photos
alone. Restricting the library to photos from other events only, which is what a new event would have before any of
its matches is read, changed little:

| Number reader off | 401 moments | 181 moments |
|---|---|---|
| Library photos, this and other events | 363, 6, 32 | 169, 4, 8 |
| Library photos from other events only | 360, 9, 32 | 170, 3, 8 |
| Pipeline, for comparison | 350, 7, 44 | 177, 4, 0 |

These figures are right, wrong, no answer. The teams at these events were in training from other matches, and the
tracks were still built with the reader's help.

**Library photo quality.** Round three's check of whether a box clearly holds a robot passes 2,328 of the 2,422
library photos these tests use (96.1%). Keeping only passing photos, or only each team's best 2, 4, 8 or 16, did not
help: for robots never seen in training, 93.8% per crop with all photos, 93.7% with passing photos only, 92.0% with
the best two; for known robots 98.9% to 99.0% either way. The verdict is to keep all photos. 12 of the 112 teams
have fewer than four photos.

**Speed.** The matcher's pass over a match, measured on 20 matches, takes a median 10.3 s at one crop per robot per
second (worst 11.5 s) and 28.0 s at five (worst 32.5 s). The pipeline's own times needed reconciling:

- The "80 to 90 s per match" figure is batch throughput from the first all-events run (4 to 6 Dec): three CPU
  workers and one GPU process, so about three matches in flight, with the fast launch finder and no end-view reads.
  For example Windsor took 6,631 s for 80 matches (83 s each); five events ran at 78 to 90 s per match.
- One match alone with those settings takes about 180 s end to end.
- The 9 to 10 Dec reruns that produced the site's current identities added end-view reads, used the slower launch
  finder and ran two matches at a time: a median 356 s of stages per match over 718 matches (worst 1,399 s, a
  detection stall).

| Stage, median | First run | 9 to 10 Dec reruns |
|---|---|---|
| Bumper reading | 62 s | 171.5 s |
| Shots | 40 s | 113 s |
| Tracking | 18 s | 14.9 s |

Other stages in the reruns (median): detection 19.4 s, score-bar overlay 18.2 s, precheck 1.4 s, calibration 0.2 s,
fuel 2.1 s, figures 1.1 s, export 1.3 s. The experiment's view that overlapping the GPU and CPU stages could bring one
match to about the 160 s target is an estimate; overlapped runs were not measured.

**Learning a new event as its matches arrive.** For two events, Windsor and Georgian, a base model was trained with
the winning recipe on everything else: none of the event's matches, and none of the first group's teams anywhere.
The event's qualification matches were then fed in schedule order. After 0, 5, 10, 20 and 40 matches, each of 3,000
crops from the event's matches 41 onward (26 matches at Windsor, 23 at Georgian), digits painted out, picked among its
alliance's three robots. Reference photos grow with crops from the matches seen so far that lie near a confident
number read. Two ways were compared: photos only (the base model unchanged), and updated (the base model fine-tuned
for 300 steps on those crops, starting from the base each time). An update took 1.2 to 1.5 minutes of training plus
about 31 s to re-embed about 9,200 crops, so about 2 minutes. Test labels are the pipeline's identities, not checked
by a person.

All the event's robots, reference photos from other events plus this event's matches (n 3,000 crops per event):

| Matches seen | Windsor, photos only | Windsor, updated | Georgian, photos only | Georgian, updated |
|---|---|---|---|---|
| 0 | 90.4% | | 78.5% | |
| 5 | 94.6% | 94.8% | 91.0% | 88.5% |
| 10 | 97.5% | 97.6% | 92.1% | 92.3% |
| 20 | 97.7% | 98.6% | 96.4% | 97.8% |
| 40 | 97.8% | 98.8% | 98.5% | 99.3% |

The strictest case: robots never seen in training (11 teams at each event; 906 crops at Windsor, 1,079 at Georgian),
with reference photos from this event's matches only:

| Matches seen | Windsor, photos only | Windsor, updated | Georgian, photos only | Georgian, updated |
|---|---|---|---|---|
| 0 | 0% | | 0% | |
| 5 | 84.7% | 87.8% | 73.0% | 70.8% |
| 10 | 96.5% | 97.0% | 80.4% | 82.6% |
| 20 | 97.1% | 98.6% | 92.0% | 95.7% |
| 40 | 98.2% | 99.0% | 98.1% | 99.4% |

A crop whose team has no reference photo yet counts as wrong, so early scores are capped by coverage: after 10
matches only 86% of Georgian's crops of never-seen teams had any reference photo. Updating gained about 1 point at 20
and 40 matches; at 5 matches it gained 0.2 points at Windsor and lost 2.5 at Georgian. The experiment's
recommendation, if this reaches the pipeline: photos alone for an event's first 10 to 20 matches, then an update about
every 10 matches. Even in the strictest case the event's reference photos come from confident number reads.

**What carries over to a new season.** The training recipe, the robot-in-box check, deciding an alliance's three
robots jointly with a margin set on validation matches, the rule for combining with reads and the review list, the
per-event update loop, the library-building rules and the matcher pass itself. Tied to this season: field calibration
and the score-bar layout, the shot and fuel stages, the detector's training frames, and this season's robot photos and
library (the trained weights may transfer; not tested).

If it reaches the pipeline, the matcher would sit beside the reader rather than replace it:

```mermaid
flowchart TD
  trk["Tracked robots"] --> crop["One crop per robot per second"]
  crop --> emb["Matcher embedding"]
  lib[("Event photo library")] --> emb
  emb --> conf{"Confident?"}
  conf -- "no" --> noans["No answer"]
  conf -- "yes" --> comb["Combine with number reads"]
  reads["auto_reads.json"] --> comb
  comb --> ident["Team per tracked robot"]
```

Caveats:

- Truth labels were read by Claude agent judges, and library photos were approved by a Claude agent; none was
  checked by a person. Training and per-event test labels come from the pipeline's own reads.
- Tracks were built with the number reader's help, so the matcher was tested on tracks that already benefit from it.
- In the reader-off tests the teams had been seen in training from other matches.
- Teams with no photo at an event cannot be matched.
- The targets set before round three (at least 97% per crop, at least 99% right at 80% answered) were missed per
  crop.
- Not measured: pipeline runs with GPU and CPU stages overlapped, and the update between matches at a live event end
  to end.
- Nothing from the matcher is in the live pipeline or on the site.

## Matcher first, reader as fallback (experiment 28, 14 Dec 2026)

The matcher alone left 10.7% of robot-seconds unanswered and caught none of five no-shows. This test puts it
first and keeps the reader as a fallback. The reader runs on an event's first ten qualification matches, which
fills the photo library. After that the matcher's confident answers are given to the tracker as if they were
reads, and the reader runs on a match only when a rule fires: a slot has no team or only a vote-fill team; the
matcher backs a slot's team for under half its time; the matcher names another team for at least 5 robot-seconds
and 10% of the slot's answers; the detector sees a short-handed alliance or the no-show rule fired; or a step
failed. The thresholds were fixed before the runs.

Over all 158 matches of two events (2026onwin on the home PC, 2026onbar on a rented card):

| Measure | Matcher only (experiment 22) | Matcher first | Site |
|---|---|---|---|
| Matches where the reader ran | 0 | 28 of 158 (8 of 138 after the first ten) | 158 |
| Same team as the site, per robot-second (n 156,612) | 85.6% | 98.2% | |
| Different team / no answer | 2.8% / 10.7% | 1.8% / 0% | |
| Labelled moments right, of 199 | 158 | 198 | 197 |
| Known no-shows handled, of 5 | 0 | 5 (3 removed, 2 flagged) | 5 |
| Partner swaps per match, against the site | 8.5 with no reads | 1.7 | |

Time on the home PC was 51.5 s per match through tracking (n 81), an estimated 60 s with the later stages, against
111 s with the reader on every match. Ten matches run on both an AMD and an NVIDIA card gave identical decisions
and names.

Limits: agreement with the site is not truth, and the labelled moments were made by Claude agents. In 8 matches
where the reader was not called the names differ from the site for 5% of the time or more, and in the worst
(2026onbar_qm26, 23% of one alliance) it is not known which is right. In one match the tracker found no solution
with the matcher's answers and the fallback handled it. The teams had been seen in the matcher's training from
other matches. Experiments 28 and 41 ran a test harness under `data/work`; experiment 44 built it into the package
(below).

### Matcher first in the package (experiment 44, 14 Dec 2026)

`batch run --identity --identity-mode matcher_first` (or `FRC_IDENTITY_MODE=matcher_first`) runs the method above
inside the batch runner. It is chosen by name only: the default since 19 Dec 2026 is combined naming (below). How to
run it, its stages, files and settings: [pipeline.md](pipeline.md#matcher-first-reader-as-fallback---identity-mode-matcher_first).

What is the same as the harness: the matcher pass, the decision, the rule and its thresholds (frozen in experiment
28), the own-photo rules of the library, the GPU order, and the reader settings on fallback matches (its end views
tied to its own tracker pre-pass). What changed, and why:

- **A short-handed alliance seen by the detector is decided before the second tracker pass** (experiment 41's
  addendum). The detector part of the no-show test comes from the first pass, and the seed and failed reasons are
  known then too; when one holds, the pass with matcher answers is skipped, because it could only feed a rule that
  already fires. `2026onbar_qm13`, where that pass found no solution, now goes straight to the reader.
- **No vote fill with matcher answers.** A slot the matcher answers do not name stays unnamed (the harness's fill
  was an arbitrary pick with no scores behind it). The rule calls the reader either way; only the list of reasons
  on such a match can be longer.
- **The seed count comes from the event's photo store**, not from the command line, so running `--matches qm40` on
  a fresh event does not treat qm40 as a seed match, and re-running qm50 later does not either.
- **Photos "as of" a match** are read from a store per event and per model in schedule order; the harness kept them
  in memory in the order matches finished. The two orders sum the same photos in a different order: on the 30
  stored Barrie matches the decision files were byte-identical for 28 and differed in the fourth decimal of one
  margin in 14 robot-seconds of the other two, with the same answers (checked on the Mac from the harness's own
  matcher files).
- **Matcher answers have their own file** (`match_reads.json`); `auto_reads.json` only ever holds the reader's.

Not built yet: the `library embed` command that embeds the published photo library for a new model (the base
library is still experiment 22's), a single-match `frc-vision-scout match` command, and re-using the first tracker
pass's tracklets in the later passes (each pass still runs the whole tracker).

## Combined naming: reader and matcher together (experiment 71, the default since 19 Dec 2026)

The bumper reader runs on every match as before. The same-robot matcher also runs, on a tracker pass made without
the reader's answers, and the final tracker pass uses both:

- a piece of track that carries a confident bumper read keeps the reader's team;
- a piece the reader did not read takes the matcher's team when the matcher names that one team over the whole
  piece with slot margin 0.25 or more;
- everything else is named as before (names carried along tracks, elimination, vote fill).

A piece is one of the matcher's stretches: a robot's track between breaks (a gap of 0.5 s or more, or an alliance
partner's box overlapping). A piece with a bumper read of another team on any part of it gives no names. A matcher
name gives way to a bumper read of the same team at the same time. The no-show rule still decides from bumper reads
only.

Why 0.25: on experiment 56's 26 test matches the matcher's answer agreed with a confident bumper read on the same
robot in 96.7 to 100% of robot-seconds from margin 0.25 up, against 75 to 93% between 0.10 and 0.20. The owner's
judgments were not used to set it.

What it measured on the Ontario provincials (222 matches; judged by a Claude agent unless marked as the owner's):

| Measure | Published names (reader) | Combined |
|---|---|---|
| Stretches the owner judged on review videos, right (of 49) | 25 | 43 |
| Frames of the 38 robots the owner labelled, right | 46 of 73 | 52 of 71 |
| Simulated matches, robot-seconds wrong of 11,822 | 25.1 | 20.7 (within noise) |

It named no team twice and left no line-up team out. It costs about 36 s of process time per match at low load and
about 48 s when the PC is shared. Since 23 Dec 2026 every event on the site has combined names, except in the few matches where a team has no photo:
[status page](status.md).

**The default.** `batch run --identity` uses combined naming with nothing set. `--identity-mode reader` (or
`FRC_IDENTITY_MODE=reader`) is the reader alone, file for file as before. Where the matcher cannot be used, a match is
named by the reader alone and the reason is recorded, so a report can count those matches:

- the matcher's files or torch are missing;
- no graphics card (a Mac's own counts as one since 2 Jan 2027);
- a matcher step failed;
- a single-match run with no matcher steps;
- detection re-run after the matcher;
- a team with no reference photo yet.

The run never fails for these reasons. Where the reasons are written, and the default places of the matcher's
files: [pipeline.md](pipeline.md#combined-naming-the-default-with---identity-since-19-dec-2026).

A team with no reference photo is the case to watch on a new event: the matcher can then only name it by
elimination. At the provincials it would have hit one match (`2026oncmp1_qm9`, team 1360): the matcher named that
team on several pieces with margins up to 0.54, with no photo of it. Such a match is named by the reader alone.

### Name certainty grades

Since 19 Dec 2026 every robot name gets a grade for each frame, from the evidence the pipeline has when it runs
(`FRC_IDENTITY_CERTAINTY`, on by default). The classes, with the default bar:

| State | Classes |
|---|---|
| Confirmed (`C`) | a: bumper read and matcher agree; b: two or more bumper reads; c: a strong matcher answer (3 or more answers over at least 1 s, margin 0.25 or more) |
| Probable (`P`) | h: one bumper read; d: elimination; w: a weak matcher answer; v: vote fill; e: carried along the track with no evidence on this piece |
| Unknown (`U`) | f: carried through a risky join with no evidence since; g: evidence in conflict; z: vote fill with no vote or a tie |

Risky joins are the rule above ([which joins are risky](#which-joins-are-risky-11-dec-2026)). On the provincials'
combined names: 69.7% of named time confirmed, 21.6% probable, 8.7% unknown. On the bumper reads alone the
published names were 41.5% confirmed and 34.8% unknown. The owner-checked items show confirmed time is less clean
on hard stretches than the matcher-based estimate: 425 of 11,362 confirmed owner frames were wrong (3.7%), on items
picked where the two methods disagree. A match named by the reader alone is graded on bumper reads only.

#### Rules 2 (experiment 87, 21 Dec 2026)

Exact truth from simulated matches showed that "probable" hid two very different things. A robot with one bumper read
was nearly always right. A robot named by the vote fill, or carried along with nothing to support the name on that
stretch, was wrong for a large part of the time. At the same time many "unknown" stretches had weaker bumper crops
(margin 4 to 10, never used as reads) that all named the right robot. Rules 2 count those weaker crops as votes on each
stretch. A vote weighs 1 (margin 4 to 5), 2 (5 to 7) or 3 (7 to 10), and the shown name must hold at least three
quarters of the weight against the best other name.

| State | Classes under rules 2 |
|---|---|
| Confirmed (`C`) | a, b and c as before; n: one bumper read and votes of weight 4 or more |
| Probable (`P`) | h, d and w as before; k: no read, but votes of weight 8 or more (16 on a robot named by the vote fill, because its name was picked from the same votes) |
| Unknown (`U`) | f, g and z as before; v and e: a vote-fill or carried name that nothing on the stretch supports |

Elimination also accepts partners in n and k. It never names a robot whose own crops contest the name (z).
`FRC_IDENTITY_CERTAINTY_RULES=1` restores the table above it.

#### Rules 3 (experiment 100, 22 Dec 2026, the default)

Rules 2 with six changes (`FRC_IDENTITY_CERTAINTY_RULES=2` restores them). The letters and states keep their meaning.

- **One odd read puts only the time around it in doubt.** One read of a partner's number against 38 right ones made 91 s
  of a robot unknown. Now the time from the last right read before it to the first one after it is `g`; the rest is graded
  on its own evidence. After a real switch no right read follows, so all that follows stays `g`.
- **Smooth joins are not risky**: at most 3 frames apart, within 0.4 m (1.3 ft), every partner in sight and at least 0.8 m
  (2.6 ft) away. Of 2,335 joins checked against exact truth 28 were wrong, 26 of them jumps of over 0.6 m (2 ft); of 575
  smooth ones 2 were wrong, both beside a jump.
- **Joins an alliance view kept in sight are not risky** ([pipeline.md](pipeline.md), "All views as equal witnesses"). The
  alliance views' reads of that section count as bumper reads here.
- **The team's number read twice or more on another robot** of the alliance puts the name in doubt (`g`) from the last
  read of it on its own track before that to the first one after.
- **Not seen by any camera for over a second**: the place is a guess, so the name on it is unknown (`e`), whatever the
  evidence before and after. Rules 2 called it confirmed when both ends were.
- **A box of the other alliance's colour** puts the name in doubt (`g`) while it lasts, when a robot of that
  alliance is right there or was lost within 2 m (6.6 ft) of it. Otherwise the detector only got the colour of a
  half-hidden robot wrong, as it often does, and the name stays.

#### A stretch under a partner's name (29 Dec 2026, `FRC_NAMES_AGAIN`, on by default)

After a collision the tracker can follow the partner under the first robot's number. Bumper reads undo that, but where no number is read the photos could
not: a piece with a bumper read of another team, read before or after the exchange, gets no matcher label. A count over about 7,000 finished matches found
some 40 stretches of 4 s or more with 10 fuel or more in them; looked at in pictures, most of the large ones carried the wrong name, and in ten of eleven no number was read there.

`names_again.py` now reads the finished tracks against everything seen of the names (`0` = off):

- **Stretch**: at least 4 s and 8 sights of one partner on a robot's track, no two more than 4 s apart, and at most a quarter as many of the name it
  carries. Sights are bumper reads (margin 10, doubted ones 15) and the matcher's answers for pieces it gives to one team with a middle margin of 0.2 or more.
- **Again**: the match is tracked once more with these sights as firm labels, and with those of the partner's own track in the same time, which mostly shows
  the exchange. An exchange put right can show the next one, so this goes on up to three times. The go with the least time under a partner's name is kept.
- A match without a stretch is not touched. Of 205 ordinary matches one had a stretch.

Eleven matches whose wrong name was proven in pictures: in ten the robot really there has its boxes back in that stretch (96 to 100 % of them), and the
rest of the match keeps its names. In the eleventh both names are only taken off the stretch, so the two robots have no position there. In a match where one robot
only stood behind the other nothing changes. Alliance totals never change. `track_report.json` has the stretches under `pipeline_log.names_again`.

#### Lone reads of another team (26 Dec 2026, `FRC_IDENTITY_LONE_READ`, on by default)

"One odd read" above still made a whole stretch unknown when the robot had no right read of its own near it. In `2026ontor_qm38` one read of 4039
on a strip without a visible number took 62 s from 2634, although the matcher's pictures showed 2634 all along. Since 27 Dec 2026 (`0` = off) a lone read is
weighed against those pictures (`identity_certainty.lone_conflicts`):

- **Lone**: the reads of another team between two right ones make one voice. Reads less than 1 s apart are one voice. Two voices for the same team
  work as before.
- **Pictures** (`picture_support`): the matcher's crops one by one, not its answers, because an answer holds for a whole track piece and cannot show
  that the robot changed inside it. A picture counts when three in a row are more like the shown team than like either partner, by 0.1 or more.
- Pictures of the shown team within 1.5 s **on both sides**: the read counts for nothing. Otherwise the time from the last such picture (or right read)
  before it to the first one after it is `g`. After a real exchange the pictures show the other team, so nothing ends the doubt.
- On such a stretch three pictures in a row that show another robot are `g` as well, up to the next sign of the shown team on either side.

| 120 matches of 2026, share of robot time | confirmed | probable | unknown |
|---|---|---|---|
| small reader, off / on | 92.08 / 92.46 % | 5.65 / 5.67 % | 2.27 / 1.88 % |
| look-and-read, off / on | 93.13 / 93.47 % | 4.87 / 4.88 % | 2.00 / 1.65 % |

The gain is 0.37 points (95 % range by event 0.23 to 0.52) and 0.34 (0.16 to 0.55). The rule was chosen on eight of the 15 events; on the other seven
it gains 0.40 and 0.25 (its last two details, which only take names away, were added after made exchanges on all 15). Of 59 random newly confirmed
moments, read by Claude without seeing the name, 41 were right, none was wrong and 18 could not be read. The even sample of judged moments has the same two wrong confirmed names with and without it.

**Does it still catch an exchange of two robots?** Real ones are rare: three were seen on these 120 matches, and nothing changed on any of them. So
exchanges were made by hand: from a moment at which two partners stand within 2 m (6.6 ft) all evidence goes to the other name, and only one contrary
read is left. On 781 robots of a draw that no choice was based on, the wrong name stayed confirmed for over 1 s longer than without the rule on one
(2.6 s), even with the matcher's answers made to go on naming the old team. Two details of the rule come from such trials: with undecided pictures
passed over, and without the last point above, a wrong name stayed for up to 15 s, among others where the matcher half takes 8 for its partner 841
(`2026cancmp_qm24`).

Tried and not taken: two right reads count as two witnesses only when they are 0.5 s (1 s) apart. It costs 0.2 (1.1 to 1.3) points of confirmed time,
and none of the known wrong names went away.

#### Doubted reads (experiment 87, 21 Dec 2026, on by default)

Drive-team members at the near rail can carry their team number on a dark shirt, and the reader gives that number to
the robot behind them. The identify stage now measures the colours in each main-view crop's best window. A crop with
almost no bumper colour (under 30% in every horizontal strip) and many dark pixels (30% or more) is marked as doubted.

Most doubted crops on real video are true bumpers: dark navy covers, or bumpers in shade. So the mark removes nothing.
The tracker uses the reads as before, and only the certainty grades change: a doubted read counts as one weak vote
instead of a read. `auto_read_scores.csv` has the measures (`strip`, `dark`) and the mark (`doubt`). End views are not
measured. `FRC_IDENTITY_DOUBT=0` turns the mark off. Matches read before this change have no marks and are graded
without them.

### Numbers the reader cuts in other pieces (experiment 93, 22 Dec 2026, the default)

The recogniser writes text in pieces. The reader used to score each number only in the tokenizer's own pieces, 9584 as
`9` + `584`, but on clear pictures the model writes `95` + `84`. Its probability for `9` + `584` is then almost nothing,
and the robot is hardly ever read: 9584 was read 5 times in 15 matches at Half Moon Bay. On drawn numbers 64 of the 764
teams at our events lose 3 nats or more this way, among them 9584, 7659, 9762, 2013, 9098, 9659, 7757 and 4678. The shape
of the split alone does not tell: 9005, 9198 and 8757 are also cut 3 + 1 or 1 + 3, and the model writes them just so.

Since experiment 93 every window is scored twice on the same encoder states: in the old way, and by the summed probability
of every split into up to three pieces (`FRC_IDENTITY_SPLITS=either`). Each scoring has its own medians and margins.

- **Read:** a crop is a read when either margin reaches 10. The old scoring is unchanged bit for bit, so no old read of the
  field view disappears. A handful of alliance-view reads can, because the interim tracks they are tied to change.
- **Weak votes** (margin 4 to 10): each crop takes the scoring with the larger margin.
- **Contradiction:** if both reach 10 with different teams, the old read stays for the tracker but is marked doubted, so
  it can never confirm a name. It happened in none of 2,261 calibration crops.
- **Settings:** `own` is the old reader, byte for byte. `all` uses the summed scoring alone. It was tested first and
  failed its rule: ordinary numbers lost some of their reads, and where a robot has only one to three a match that cost
  right names.

The rule was fixed before any whole match was run this way, and all five parts passed on 18 fresh real matches (Half Moon
Bay, Cabarrus, Niagara, provincials) and the ten simulated ones:

| | Old | New |
|---|---|---|
| Real: confirmed names | 11,969 s | 12,635 s |
| Real: unknown | 2,203 s | 1,780 s |
| Simulated: right | 92.18% | 92.86% |
| Simulated: confirmed wrong | 0.63 s | 0.63 s |

No event lost confirmed time. One name was newly confirmed on a robot that had another name before (`2026cahal_qm6`,
27 s), and the picture shows it is right. No confirmed name was lost or moved, and no robot recorded as absent came back.

All looks at pictures were a Claude agent's, not a person's.

### Pieces cut at risky joins, and pictures in the join (experiment 99, 22 Dec 2026, the default)

The owner saw that `2026oncmp_f1m2` shows 7712 going to the middle at the start, where it is 2056. Two partners lost their
boxes behind a referee for less than half a second, and the tracker joined them the wrong way round. The matcher had
both robots right in the pictures before the crossing, but it averages over a whole piece of track, and a piece ended only
at a gap of 0.5 s or a box overlap. So the few pictures before were averaged with the many after, and the wrong names went
to the tracker as fixed labels. The grade had cut there, so the names were only "probable".

```mermaid
flowchart TD
  pass["Tracker pass without reads"] --> cut["Cut each piece at risky joins, the name grades' own rule"]
  cut --> sure{"One team over the whole piece, margin 0.25?"}
  sure -- "yes" --> lab["Fixed label for the tracker"]
  sure -- "no" --> soft["Each picture's scores count as a soft cost"]
  lab --> join["Final joins"]
  soft --> join
```

- **The cut** (`FRC_MATCHER_RISKY_CUT`, on with combined naming, `0` = off) uses the definition the name grades use: a gap of
  0.5 s or more, or a partner within 6.6 ft (2 m) at the join. There is no second definition.
- **The soft cost** (`FRC_IDENTITY_PICTURE_COST`, 3 by default, `0` = off): short pieces get fewer labels, and then only the
  motion was left to decide a join. Now a track piece also costs more for a team its clean pictures do not look like.

What it measured, with the rule written first. All looks at pictures were a Claude agent's; the two names were shown
without saying which was old and which was new.

| Test | Old | New |
|---|---|---|
| Simulated, 11 matches: right / confirmed and wrong | 90.34% / 8.1 s | 90.37% / 8.1 s |
| Provincials, 43 fresh matches: confirmed | 30,712 s | 30,807 s |
| Same: unknown | 4,084 s | 4,051 s |
| Same: tracker switches the pictures can see | 79 | 47 |
| Same: name changes of 1 s or more, repaired / broken / cannot tell | | 18 / 1 / 4 |

The switch count uses the matcher's own scores, so it is not independent of the change; the look at the pictures is.
34 of the 43 matches were picked because the pictures had seen a switch in them, so most matches gain less than this.

What it does not repair: a wrong bumper read (reads still beat the matcher), a crossing with no usable picture on one
side, and a track that jumps to a robot of the other alliance.

## The short reading (experiment 106, 24 Dec 2026)

`FRC_IDENTITY_SHORT=1` (`identity_short.py`; the default of the batch runner and the single-match command since 24 Dec 2026, `0` = off) makes the bumper reader look at fewer pictures. The wide slice of a crop is
read first, and the other three only when the wide one gave a hint that was not yet clear. Crops of one robot within 5 seconds form a
group, best crops first; the group ends after three clear reads that agree, or once five crops gave no hint (they are read two at a time, so six). The setting can also be
written out as `lo:hi:block seconds:clear reads:tries`; `1` means `1:12:5:3:5`.

A read that rests on the wide slice alone and that no other read of the same group agrees with gets the other three slices after all. In
`2026oncmp2_qm81` the video shows why: 5408, half hidden behind a person, read clearly as 4039 in the wide slice of an end view, while all
four slices together are not sure. That one read swapped the two robots for about 6 seconds.

Replayed on the saved scores of 66 matches (full reading: 93.71 % of robot time confirmed). The rules were chosen on other matches; the
check of lone reads came out of `2026oncmp2_qm81`, one of the 66, and most of what it gains here is that match:

| Setting | Slices read | Time under another name | Confirmed time | Matches with over 1 s under another name |
|---|---|---|---|---|
| `1:12:5:3:5` (= `1`) | 60 % | 0.011 % | 93.44 % | 3 |
| the same without the check of lone reads | 59 % | 0.028 % | 93.32 % | 4 |
| `1:12:8:3:4` | 48 % | 0.027 % | 92.94 % | 5 |

`1:12:8:3:4` without that check also ran in the real pipeline on the home PC's graphics card, on six matches of three events (Ontario
provincials qm81 and qm82, Utah qm20 and qm21, San Francisco qm20 and qm21): the model's time fell from 56 to 26 seconds a match, and
the whole reading stage from 70 to 41 seconds; every name stayed the same except in qm81.

In use, `1:12:5:3:5` takes 43.0 seconds a match for the whole reading stage on the home PC (mean of 20 matches, `2026mrcmp` qm11 to
qm30, 65 % of the slices read): 12.3 seconds cutting out the crops and 29.5 scoring them. That is about 32 seconds with the card to
itself and 47 beside a second job. The full reading took 45 to 50 and 66 seconds at `2026micmp3`: another event with another
picture, so no exact before and after. A group of ten matches takes 700 seconds instead of 940, about 51 matches named an hour instead of 38.

**Note of 25 Dec 2026 on the table above:** "confirmed time" there also counted moments in which a robot is briefly hidden, but was divided by the time it is
seen. The levels are therefore some points too high. The differences between the rows are not affected in kind.

## The small reader (experiment 106, 25 Dec 2026)

**When it runs.** The batch runner and the single-match command read with it when its file lies in `data/work/models/small_bumper_reader.pt`. Without the file the
big text model reads as before. `FRC_IDENTITY_SMALL=off` keeps the big one although the file is there; `FRC_IDENTITY_SMALL=<file>` takes another file, and a missing one
stops the run. Whoever asks for a big model by name (`FRC_IDENTITY_MODEL`) or for the cascade gets it. Each match's log says it: `[identify] read with the small
bumper reader, <file> (sha256 e36bf86a)`, or `read with the big text model, ... (the small one: <reason>)`; `auto_reads.json` has it under `model`. The weights are not in git. The one in use is [on Hugging Face](models.md); all are
on the NAS under `FRC Match Tracker Data/exp106_small_reader_20261225/`, to be copied to that place under that name: `night_20261227/look3.pt`, the
[look-and-read network](#the-look-and-read-network-27-dec-2026), since 27 Dec 2026; before that `small_reader_20261225.pt`, the network described next.

`FRC_IDENTITY_SMALL=<weights file>` (`identity_small.py`) replaces the big text model by a network of 2.5 million parameters. It looks once at the whole
bumper strip (48 x 192 pixels) and gives the digits along its width. Each of the match's six numbers gets the exact probability of its digits, so
a team it has never seen is compared like any other. The rest of the stage is unchanged. The rule of the short reading does not apply to it.

**Training.** 167,913 strips with a confirmed name from 223 matches of five events (`2026chcmp`, `incmp`, `flta`, `iscmp`, `mrcmp`), 7,000 steps, 80 minutes on
the Mac. The names are the pipeline's own, not confirmed by a person. The teams of the first two test events are left out of training, and so are the
reserved test matches. The first try learned the robots' looks instead of the digits: 39 % right on unseen teams where the big model reads a number, with 33 % by
chance. What helped was a random number painted on a bumper over the real strip, in all strips of the first quarter of the training and half of them after.

**Single strips**, 48,169 of two unseen events: at 0.2 % of answers against the final name the big model (all four slices) reads 36 % and the small one 62 %.

**Whole matches**, 123 of them, replayed on crops cut from the videos, through tracker, end views and grades. Confirmed / probable / unknown, share of the time robots are seen:

| Event | Matches | Present reader (short reading) | Small reader | Another name than before | Both names confirmed |
|---|---|---|---|---|---|
| Hemlock (`2026micmp3`), one camera | 14 | 91.4 / 6.2 / 2.4 % (all slices 93.1 % confirmed) | 97.4 / 2.0 / 0.6 % | 4 s | 0 |
| Utah (`2026utwv`) | 14 | 93.8 / 5.5 / 0.7 % (all slices 94.0 %) | 97.8 / 1.7 / 0.4 % | 1 s | 0 |
| Southern California (`2026cascmp`), without the numbers entered by hand | 56 | 75.5 / 15.1 / 9.4 % | 84.3 / 10.5 / 5.2 % | 202 s, 0.46 % | 18 s |
| Northern California (`2026cancmp`), 39 matches with hard cases | 39 | 62.3 / 18.7 / 19.0 % | 81.3 / 12.0 / 6.7 % | 310 s, 0.93 % | 0.5 s |

The matches of the two Californian events are not a random choice: most were picked because a robot in them had no confirmed name. The cut (a margin of 7 counts as a read) was chosen on the
first two events with an earlier state of the network.

**Against numbers read by eye** (by Claude agents, not confirmed by a person):

| Set | Present reader | Small reader |
|---|---|---|
| Northern California: 53 pieces without a confirmed name, number readable in the picture | 1 confirmed and right | 33 confirmed and right, 3 more in part of the frames; none confirmed wrong, 2 wrong without being confirmed |
| Southern California: 47 entries | 33 confirmed and right, 2 confirmed wrong, 1 wrong | 39 confirmed and right, 2 confirmed wrong, 1 wrong |

The first set was picked by what the present reader left open, so its own number says nothing; the second set also leans that way. One of the two confirmed wrong ones is the same for both
readers. The other is new (`2026cascmp_qm1`, 4322): the small reader reads 4322 there clearly, but the track piece it lies on belongs to 4079.

**Changed names.** A Claude agent looked at the strips of the 23 changes of 5 or 6 seconds and more in the two Californian events, knowing both names: the bumper speaks for the new name in 15, for the old
one in 3, and does not decide in 5. One of the 3 came from the medians, see below. In the others the reader reads the old name clearly and the tracker still gives another. That is rare: 40 of 28,000 very clear reads end up on a robot with another
name, 60 with the present reader. Where both names are confirmed the strips speak for the new one (3128 for 4414 over 12 s in `2026cascmp_qm112`, 6995 for 4079 over 6 s in `2026cascmp_qm12`).

**No medians.** The big reader's scores need the per-team median of the match taken off. For the small one this was wrong: a one-digit number is unlikely on most strips, so its median is low, and taking it off
made a read of "8" out of a small logo. `2026cancmp_qm114` had 701 confirmed as 8 for 11 seconds. Without medians this and a second case are gone, the rest stays the same.

**Passing unsure strips on to the big reader** was replayed as well and is not built: the same names, no more of them confirmed, and 1,200 to 1,800 slices a match for the big reader on top.

**The trial on the season run** (25 Dec 2026, the first 20 matches of `2026micmp1`, an event neither reader had seen; every match named by both readers in the run's own way, each with
its own photo library). After it the season run took the small reader.

| | Present reader | Small reader |
|---|---|---|
| Confirmed / probable / unknown | 85.3 / 10.2 / 4.5 % | 94.4 / 4.1 / 1.5 % |
| Photos in the library after 20 matches | 1,143 | 1,200 |
| Naming, 20 matches, seconds | 1,435 | 1,222 |

The two give another name for 15 seconds (0.08 %), and never confirm two different ones. A Claude agent read the bumpers without knowing which reader said what, so no person has confirmed this. Of 11 places
with different names the small reader was right in 6 and the present one in 3; 2 could not be read. Of 146 stretches that only the small reader confirms, 30 were drawn and looked at: 30 right.
One photo in its library is wrong: 67 stands there as 9771 (`2026micmp1_qm4`). The track is at fault, on two robots in one box, and carries that name with the present reader as well, which took its photo from another frame.

**Time on the home PC's card** (25 Dec 2026, the queue's own naming command on copies of five matches of `2026micmp2` with kept pictures, names to export):

| | Present reader | Small reader |
|---|---|---|
| Reading stage a match, card to itself | 23 s | 0.8 to 2 s (first match of a process 4 to 11 s) |
| Reading stage a match, beside detection | 34 s | 1 to 2 s |
| Five matches, card to itself | 173 and 171 s | 134 and 128 s |
| Five matches, beside detection | 245 s | 167 s |
| Detection of four matches beside it | 205 s | 134 s |
| Least free memory beside detection | 3.4 GB | 3.3 GB |

Repeated runs gave identical files, also beside detection. No card error. The processor work now sets the pace of the naming stream: the search for fuel in the field picture (28 s a match on a worker) used to
be done while the reader ran, and is now waited for in the later matches of a group.

**The larger check (26 Dec 2026).** 120 matches of 15 events, drawn at random from matches the reader was not trained on, replayed with both readers. Claude agents, Fable, GPT and Gemini
read the bumpers of 2,997 random moments without knowing any answer; a team counts as read when two readings name it and no fairly sure one names another.

| | Big reader | Small reader |
|---|---|---|
| Confirmed / probable / unknown, share of robot time | 90.1 / 7.5 / 2.4 % | 92.1 / 5.7 / 2.3 % |
| Confirmed under a wrong name, of the readable confirmed moments | 2 of 1,891 | 2 of 1,927 |
| Probable under a wrong name | 1.9 % | 4.0 % |

About a quarter of the moments are confirmed although nobody could read the bumper there; nothing is known about those. The owner looked at 64 of the hardest moments and named a team in 55.

**Matches of 2024 and 2025.** The 31 matches of experiment 110 (Ontario provincials), none of them in training, same rules: 66.8 % of robot time confirmed with the big reader, 80.6 % with the small one
(2024: 73.1 and 82.8; 2025: 60.6 and 78.4), more in every match. Read blind by two Claude agents, 310 random moments: 1 of 110 and 2 of 135 readable confirmed names were wrong.

**Robots of the other alliance** (`FRC_IDENTITY_OTHER`, 26 Dec 2026; on by default with the small reader, `0` = off; `identity.mark_other_alliance`). The reader chooses among the three teams of the alliance
the detector gave the robot. When a dark blue bumper was called red, its true number is not among them, and the least bad of the three could still win clearly: in `2026txcmp2_qm11` 5572, blue, was read as
3310, red, in frames 3376, 3416 and 3436. Now a crop is no read (margin 0, column `other`) where the best number of the other alliance beats the best of its own by 7, or by 3 when less than 0.30 of the
strip is in its own bumper colour. On 96,613 pictures of 74 matches in Michigan and Texas it takes away 45 of 43,226 reads, among them all 19 on robots whose number of the other alliance is plain to the
reader (partly so by the way these were picked: by the same scores). On the 120 matches above nothing changes: 92.1 % confirmed, the same two wrong. How often it changes a final name at the events with dark bumpers was not measured.

**Training pictures.** The numbers painted on strips (see Training) were flat drawings. The owner decided on 26 Dec 2026 that such pictures are no longer used, for training or tests: only real pictures and
rendered ones. This reader is still from before. Every check in this section was made on real pictures.

**Limits.** "Confirmed" is the pipeline's own grade, and more reads raise it by themselves. No number here was confirmed by a person. The replay keeps the photo matcher's answers of the season run,
whose photos came from the big reader. The times were taken before the medians were left out, which does not change the work.

### The look-and-read network (27 Dec 2026)

A second small network for the same setting (`"kind": "look"` in the weights file; `identity_small._look`). It says for each digit in turn where it looks and what it reads there, and
where the number ends; a digit is read only from the place it looks at, 45 of the strip's 192 pixels. So it can be shown where a read comes from, and it learns a robot's looks less easily. It has 2.0
million parameters and takes no longer: the reading step takes 1.0 s a match on the home PC, against 1.3 s.

**Training.** 454,744 strips of 706 matches, with the names the pipeline gave them, and 29,945 strips rendered in Blender with random numbers, slanted and joined digits among them. Nothing painted
or pasted, by the owner's decision (see Training pictures above). The strips of robots whose number the picture contradicts are left out. Three- to five-digit numbers that no training strip shows are read right in 82, 67 and 83 %.

**A read needs three things:** a lead of 7 over the alliance's other two numbers, a probability above e^-9 (`FLOOR`, so that the least bad of three does not win on an empty strip), and no better number in the
other alliance (`FRC_IDENTITY_OTHER`, above).

**Whole matches**, replayed; share of the time robots are seen. "Today" is the reader before it exactly as the season run used it: without the check of the other alliance and without the rule for lone reads. "New" has both.

| | 120 matches, today | new | 48 fresh matches of 16 events, today | new |
|---|---|---|---|---|
| Confirmed | 92.2 % | 93.4 % | 91.5 % | 92.9 % |
| Probable | 5.6 % | 4.9 % | 5.9 % | 4.7 % |
| Unknown | 2.2 % | 1.7 % | 2.7 % | 2.4 % |
| Confirmed under a wrong name, of the moments read by eye | 2 of 1,930 | 2 of 1,947 | not looked at | |
| Robots more than a point better / worse | | 217 / 46 | | 91 / 12 |

On the 48, the two readers never confirm two different names in the 1,093,166 boxes that both confirm. The gain is 1.2 points (95 % range 0.9 to 1.5) and 1.4 (0.9 to 2.2). About a third of it comes from the rule for lone reads.

**Two events processed twice** (27 Dec 2026: the 85 matches of the NE District UVM Event and ten of the Ontario provincials, Technology Division), before and after, with the compiled detector and
PyTorch for ROCm 10.2 on the new side:

| 570 robots | before | after |
|---|---|---|
| Confirmed / probable / unknown, share of the match | 69.7 / 8.7 / 21.7 % | 70.5 / 8.0 / 21.5 % |
| Robots more than a point better / worse | | 168 / 79 |
| Boxes under another name | | 2,274 of 2.2 million, none confirmed on both sides |
| Fuel, all robots | 44,589 | 44,598 |

A Claude agent that did not know which side was which named the robot in 38 of the largest differences: the new side was right in 18, the old one in 16. Twelve of the 38 were chosen because the new side
was less sure and twelve because it was surer, so the count does not say how often each happens. Where the names differ, both sides were right equally often. In two cases the old name was
confirmed and right and the new one wrong, about 3 s each, never confirmed.

**Limits.** The names used as truth are the pipeline's own or were read by Claude agents, not by a person. The 48 matches were used to judge four versions of the network, so they no longer choose between versions fairly. A
further training with 42,531 rendered strips brought nothing more. Weights: `look3.pt` (sha256 90999ea5) on the NAS, `FRC Match Tracker Data/exp106_small_reader_20261225/night_20261227/`; training scripts beside it.

## A team without a photo (24 Dec 2026)

The same-robot matcher compares a robot with photos of the alliance's three teams. Photos come from bumper numbers the reader has accepted. A team whose number is
never read has none, and until 24 Dec 2026 one such team cost the whole match its photo matcher, both alliances. Three rules now, all on by default:

- **Partners keep their names** (`FRC_MATCHER_MISSING=partners`). The other alliance is named as usual. In the team's own alliance an answer counts only for a partner that
  has photos, and only when the robot looks like it by itself: mean similarity 0.60 or more over the piece. The team without a photo is never named by the matcher, only by
  its number or by the tracker. `alliance` leaves out the team's whole alliance, `0` is the old rule. The match records which rule was used, and its grades keep to it.
- **Photos of every other event of the season** (`FRC_MATCHER_EARLIER_EVENTS=season`), before or after this one, the nearest in time first, 24 a team at most. Until then only
  events that had ended before counted. Never the event itself, another year or a simulated event. `experiments/vast_rematch/make_base.py` builds the folder from the stores.
- **Own photos end the others** (`FRC_MATCHER_OWN_FIRST`). A robot may have been rebuilt, so a team's photos of other events stop counting with its first photo of this one. Until
  then the match's own accepted numbers decide: if they agree with the photos and none is against them, the photos count like own ones. If more are against them than for them, the
  team counts as one without a photo. If there is no number, or it is not clear, every answer in its alliance needs the 0.60. The match records these teams, where their photos came
  from and both counts (`identity.json` `combined.other_events`); `experiments/pc_rematch/other_events.py` sums them up for an event.

Measured on Hemlock (one camera), named again on copies with nothing else changed:

| Matches | `0` | `alliance` | `partners` |
|---|---|---|---|
| The 15 matches of team 33, which had no photo in the whole event | 53.7 % | 66.4 % | 72.7 % |
| The event's first 14, each with the photos of the matches before it | 64.7 % | 70.1 % | 71.8 % |
| The same 14, with photos of the season's other events as well | 71.8 % | 73.1 % | 73.3 % |

Share of robot time with a confirmed name. Confirmed under another name than the present version's: 0.001 % at most in every row.

**Looked at by a second Claude agent (not a person), without knowing the names:** 40 stretches that only `partners` confirms, drawn at random from 15 matches, and 15 that both rules
confirm, each beside clear pictures of the alliance's three robots from other matches. All 55 answers agreed with the names.

**Do photos of another event still fit?** Mostly, not always. Every robot in the photo stores of 24 events (4,594 times a team in a match, 370 teams at an event with three matches
or more) was compared with its photos from other events. 85 of the 370 stay below 0.40 there, a few near 0: rebuilt, or seen by a very different camera. That is why the match's own
numbers decide first. At Hemlock over 600 numbers of these teams agreed with their foreign photos and none was against them.

Without a number the floor decides. Share of robots named by it, and named as a partner instead, together with the matcher's margin of 0.10:

| Floor | Right | A partner's name |
|---|---|---|
| 0.45 | 74.3 % | 0.24 % |
| 0.50 | 66.9 % | 0.15 % |
| **0.60** | 44.8 % | 0.00 % |

Without any floor for these teams the first 14 matches reached 76.1 %, also without a wrong name found. But team 33 reaches only 0.24 to 0.39 against its Houston photos: it was
named because the other two were taken. That is not good enough evidence, so the floor stays.

**Limits:** in 53 of the 55 a number could be read somewhere, so this says little about stretches without any. 40 without an error still allow a true error rate of about 7 %. The
percentages compare with the present names, not with a truth. All of it is one event with one camera.

## Weak reads that agree (experiment 111, 24 Dec 2026)

A crop is a read when its team leads by a margin of 10. For some numbers that is harder than for others. A score is the logarithm of
P(number | picture) minus the number's median over the match, and that logarithm is never above 0: no picture can score more than minus the
median, the number's *ceiling*. It is about 19 for four and five digits, 11 to 23 for three, 10 to 14 for two. In 1,998 finished matches 19 % of
the robots with a ceiling under 14 had no read (56 of 298), against 3 % of the others. It is not the ceiling alone: a clear number is still
read when its partners' numbers score below their medians on the same picture, as 195 and 70 mostly are, while 33 is never read.

`FRC_IDENTITY_WEAK=1` (`identity_weak.py`; the default of the batch runner and the single-match command since 24 Dec 2026, `0` = off) counts weak crops of one
robot together. A piece of track without a read, from the tracker's pass without names and cut at its risky joins, gets a team when

- at least 3 blocks of 2 seconds name it (crops with a margin of 4 or more). A block has one voice per camera, however many crops it has, and
  none when its crops name two teams;
- they are at least 80 % of the blocks with a voice;
- the number moves along: the voices' places in the picture lie 80 px apart, or two cameras saw it;
- no other robot of the alliance has a read of that team, or as many voices for it, at the same time.

One crop per voice then becomes a read, marked `"source": "weak"` in `auto_reads.json`, with the crop's own gap in `was`. In `auto_read_scores.csv` and
`end_scored.csv.gz` the column `margin` stays the crop's own gap; a second column, `counts_as`, says that later steps take it for a read (10), so none counts it a
second time as a weak vote. All steps read these files through `identity_weak.effective()`. (Files made before 26 Dec 2026 have 10 in `margin` and the own gap in
`was`; both forms are understood.) Such reads can confirm a name. This happens at the start of the track stage, from files alone, because the
season queue reads the numbers before the tracker's pass without names exists.

**Lone reads** (`FRC_IDENTITY_LONE`, 26 Dec 2026; on by default with the small reader, `0` = off). A piece of track can hang on one read by chance. A team's only read on a piece,
with a gap under 15, then does not count when the gaps of another team's crops on the same piece add up to more. It leaves `auto_reads.json` (kept there under `lone`) and goes on as a weak
voice. At the Texas Apollo division it takes out 30 of 28,635 reads in 99 matches; an agent looked at all 30 without knowing which number had been read, could name the robot in 12, and 8 of those 12 reads
were wrong. At the Michigan DTE division, with clear numbers, it is 29 of 68,663: 18 could be judged in the same way, and 12 of them were wrong. More than half at both events, so it is the default for the small reader.
The big text model was not looked at in this way and keeps such reads.

**Photos.** Until now the event's photo store took pictures beside every accepted read, without asking further. Beside weak reads it takes them only when no crop
of the piece named another team, no read of another team lies on the robot within the piece, and the team has no photo beside an ordinary read in that match.
Weak reads do not decide whether another event's photos of a team count.

The rule was chosen on 686 matches of eight events and tested on 1,312 others. "Known" robots are known by their clear reads, which were
then taken away, or by the photo matcher:

| Test, short reading | Named right | Named wrong |
|---|---|---|
| Pieces known by clear reads, clear crops of the whole match taken out | 12,692 | 2 |
| The same, everything within the same 5 s taken out too | 1,915 | 5 (0.3 %) |
| Pieces without a read, known by the photos | 1,431 | 3 (0.2 %) |
| For comparison: pieces with one clear read, against the photos | 8,778 | 57 (0.6 %) |

Of 634 robots known in a match but never read there, 218 got a right name (17 of the 54 with a ceiling under 14) and none a wrong one. The rule as built,
replayed through the tracker and the grades on 60 of the test matches:

| | Without | With |
|---|---|---|
| All evidence, photos too: confirmed | 88.67 % | 88.68 % |
| No photos at all, and two robots a match without their clear crops: confirmed | 50.0 % | 63.0 % |
| The same: unknown | 22.5 % | 19.5 % |
| The same: confirmed and wrong | 0.016 % | 0.005 % |
| The same: robots of a match with photos for the store | 271 | 341 |

So it helps where photos are missing, at the start of an event, and changes next to nothing where they are there. Of the 728 photos that only weak reads brought in
the second case, 708 show the robot the full evidence names, 20 could not be told, none is wrong; with all evidence it is 10 photos in 60 matches. At the first
ten Mid-Atlantic matches, looked at once at the end, two Claude agents had read 20 robots by eye with the same result, all of them robots the reader had never
read: the rule reads 10 of them, none wrongly.

- **Looser:** `2:3:0.8:3` also takes crops with a margin of 3. It was the first choice on the first events and passed the test too, but it named 4 pieces of never-read robots wrongly for
  58 more right ones, and an error would spread through the photos.
- **Tried and not taken:** a crop as a read when the reader itself would write the number (right, but it adds little), a bar that follows the ceiling, scores stretched to one
  ceiling (11 instead of 4 wrong reads of two-digit numbers), and one baseline per length (166 instead of 47 wrong reads of three-digit numbers).
- **Not cured:** a number the reader cannot make out. Team 33 at Hemlock gets no name: its best margin there is under 5 with a ceiling of 13.
- **Limits:** no truth here comes from a person. The 60 matches of the replay are among those the test had used. What the photos brought by weak reads do to later
  matches was not measured, and nothing was run on a graphics card.

## Summary: live against experiment

| Piece | Status |
|---|---|
| Small bumper reader (`FRC_IDENTITY_SMALL`), field and end views | The default where its file lies; the network of 25 Dec 2026 read six events on the site |
| Large bumper reader (TrOCR large plus adapter) | Used where the small one's file is missing; all other events on the site |
| Check against the other alliance's numbers (`FRC_IDENTITY_OTHER`) | On by default with the small reader; merged on 27 Dec 2026, so no match on the site had it that day |
| A lone read on a piece whose other crops say otherwise (`FRC_IDENTITY_LONE`) | On by default with the small reader |
| No photo from a crop with another team's number (`FRC_PHOTO_NUMBER_GUARD`) | On by default |
| Look-and-read network; lone reads of another team (`FRC_IDENTITY_LONE_READ`) | On since 27 Dec 2026 |
| A stretch under a partner's name is tracked again (`FRC_NAMES_AGAIN`) | On since 29 Dec 2026 |
| Tracker with reads as evidence, elimination, vote fill, check flags | Live |
| Manual reads (`bumper_reads.json`) | Used on the development matches; hand entries are kept in every re-run |
| Vision-model line-ups at match start | Experiment |
| Risky-join rule | Experiment |
| Robot photo library | Built and shown on the site's training page; the matcher compares robots with it |
| Same-robot matcher | Four rounds finished 12 Dec 2026; in the pipeline through combined naming since 19 Dec 2026 |
| Matcher first, reader as fallback | In the package behind `--identity-mode matcher_first` (14 Dec 2026); not used on the site |
| Combined naming (reader and matcher together) | The default with `--identity` since 19 Dec 2026; matches on the site per event in the [status page](status.md); the reader alone where the matcher cannot be used |
| Name certainty grades | On by default since 19 Dec 2026; matches on the site per event in the [status page](status.md) |
| Numbers scored by their own split and by all splits (`FRC_IDENTITY_SPLITS=either`) | The default in the code since experiment 93 (22 Dec 2026); events on the site read this way: [status page](status.md), "Bumper scoring" |
| A team without a photo (`FRC_MATCHER_MISSING`, `FRC_MATCHER_EARLIER_EVENTS=season`) | The default since 24 Dec 2026; matches made before that used the old rule |
| Short reading (`FRC_IDENTITY_SHORT`) | The default of new runs since 24 Dec 2026 (experiment 106); matches made before that were read whole |
| Weak reads that agree (`FRC_IDENTITY_WEAK`) | The default of new runs since 24 Dec 2026 (experiment 111); no match on the site was made with it before that |
| Name certainty rules 3 | The default in the code since experiment 100 (22 Dec 2026); every match on the site since the re-match of 23 Dec 2026 |
| Name certainty rules 2 and doubted reads | Experiment 87 (21 Dec 2026). Replaced by rules 3; no match on the site has rules 2 since 23 Dec 2026 |
| Pieces cut at risky joins, and pictures in the join (`FRC_MATCHER_RISKY_CUT`, `FRC_IDENTITY_PICTURE_COST`) | The default in the code with combined naming since experiment 99 (22 Dec 2026); every match on the site since 23 Dec 2026 |
