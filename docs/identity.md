# Robot identity

Which tracked robot is which team. This page explains the problem, what the live pipeline does about it today, why
reading bumper numbers is not the long-term answer, and the experiments on naming robots by how they look. Commands
and switches are in [pipeline.md](pipeline.md#automatic-team-identification); the run-by-run history is on the
[architecture explainer](https://claude.ai/artifact/UjrL9TJNk6RH7gGhd6r3hW).

## Who checked what

Most truth labels, eye checks, photo approvals and judge verdicts on this page were made by Claude agents from video
frames. None of them is confirmed by the owner or by any person. Only two things were checked by a person:

- one alliance's autonomous line-up in one match (`2026oncmp2_qm75`);
- 38 robots labelled on the site's Robot Label Check page, where a vision model and the software disagreed.

Those owner labels are used to score experiments; the pipeline does not use them.

## The problem

The schedule from The Blue Alliance gives the six teams in every match for free. What it does not say is which of
the six tracked robots carries which number. Without that, a track is only a slot (`R1`..`B3`), and a slot means
nothing from one match to the next, so no per-team result can be built. Two alliance partners look alike from the
broadcast camera (same bumper colour, often similar size), and when their paths cross, or one passes behind the hub,
a referee or a camera operator, the tracker can join the wrong pieces and the labels swap.

## What the live pipeline does today

Every match on the site was named this way (rerun of all 727 matches finished 10 Dec 2026):

```mermaid
flowchart TD
  crops["Bumper crops, every 10th frame"] --> reader["Number reader: TrOCR large plus adapter"]
  sched[("Six scheduled teams")] --> reader
  reader -- "margin at least 10" --> reads["auto_reads.json"]
  reads --> milp["Tracker stitching: reads are hard constraints"]
  milp --> elim["Unread slots: elimination, then vote fill"]
  elim --> idj["identity.json: how each slot was named"]
  idj --> flag{"Alliance needs a check?"}
  flag -- "yes" --> mark["Flagged for an identity check"]
  flag -- "no" --> named["Not flagged"]
```

On the site, every team number named by software carries a small grey "A", flagged or not; its tooltip says how the
slot was named.

- **Crops** come from the wide field view and from the two end-camera views under it, from detections with
  confidence at least 0.3. End-view reads are tied to a tracked robot by solving the end camera's position from the
  hub tags and projecting the tracked positions into it.
- **The reader** is never asked to read freely. For each crop it only scores how likely each of the match's six
  numbers is. Each number's typical score over the match is subtracted, which removes the model's built-in preference
  for some digit strings. A crop counts as a read only when the best of its alliance's three numbers beats the second
  best by a wide margin.
- **The tracker** treats reads as hard constraints when it stitches track pieces into six chains. A slot still
  unnamed is named by elimination or by a vote over weaker crops, and its alliance is flagged for a check.

What it measures (labels by Claude agents unless stated):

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

None of these is in the live pipeline or on the site.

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
model reading numbers. That led to a trained matcher. (The line-up idea came from reading the source of Team 2102's
Parallax, an open-source project in the same space; nothing from it was copied or run.)

### The same-robot matcher (11 to 12 Dec 2026, work in progress)

The matcher is an appearance embedding (DINOv2-base fine-tuned at 196 px) that says whether two robot crops show the
same robot, so identity can come from what a robot looks like rather than from reading bumper digits. It picks which
of an alliance's three robots a crop shows by comparing it with the event's library photos from other matches. All
headline tests paint the bumper digits out of the crops. It is trained on a single AMD Radeon RX 9070 XT (16 GB).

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

Round two held out 24 of the 119 teams; round three used five folds so every team is held out once.

| Test | Result |
|---|---|
| Round one, teams seen in training (other matches), digits painted out | 99.3% right; this measures recognising a known robot, not a new one |
| Round two, robots never seen (24 of 119 teams held out), per crop, n 1,484 | 94.9% right first time; 98.5% right when it answers the most confident 80% |
| Same crops, controls | colour alone 68%; an untrained DINOv2 47% |
| Round three, five folds, every team held out once, pooled, per crop, n 6,957 | 93.8% right first time; 98.6% right at 80% answered; by fold 91.8% to 95.1% |
| Round three, per tracked robot, n 2,779 | 96.0% right first time; 1.1% wrong at 90% answered |
| Round three with digits visible | 96.0% per crop, 97.9% per tracked robot |

Round three misses the targets set beforehand (at least 97% per crop, and at least 99% right at 80% answered).

Against the pipeline, on robot-moments judged afresh by Claude agents:

| Test set | Pipeline: right, wrong, no answer | Photo library only, number reader off | Pipeline plus matcher |
|---|---|---|---|
| 181 moments in 20 test matches where the reader already names robots | 177, 4, 0 | 169, 4, 8 | 177, 4, 0 (fixes 2, breaks 2) |
| 401 moments in 32 matches where the pipeline lacks or doubts identity | 350, 7, 44 | 363, 6, 32 | 388, 7, 6 (96.8% right) |

Where the number reader already names robots, the matcher adds nothing. In the 32 harder matches all of the gain is
in three matches that had no identity at all (38 of 42 right, 0 wrong there). The middle column is the matcher with
the number reader switched off entirely, naming robots from the photo library alone.

Speed: the matcher's pass over a match takes about 10 s at one crop per robot per second (about 28 s at five, with
the same accuracy).

The direction being tested, if it reaches the pipeline, would put the matcher beside the reader rather than replace
it:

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

- Truth labels were read by Claude agent judges, not checked by a person.
- Tracks were built with the number reader's help, so the matcher was tested on tracks that already benefit from it.
- The library photos come from reads and agent approvals; teams with no photo at an event cannot be matched.
- Nothing from the matcher is in the live pipeline or on the site yet.
- A per-event update test (how fast it learns an event's new robots) is still running.

## Summary: live against experiment

| Piece | Status |
|---|---|
| Closed-set bumper reader (TrOCR large plus adapter), field and end views | Live on every site match since the 10 Dec 2026 rerun |
| Tracker with reads as constraints, elimination, vote fill, check flags | Live |
| Manual reads (`bumper_reads.json`) | Used on the development matches and two corrected site matches |
| Vision-model line-ups at match start | Experiment |
| Risky-join rule | Experiment |
| Robot photo library | Built and shown on the site's training page; used only by experiments |
| Same-robot matcher | Experiment, work in progress |
