# Which way does each robot point? (experiment 95)

The study behind `src/frc_vision_scout/headings.py` (docs/headings.md), an optional pipeline step. A small network looks at one robot's picture (104 x 72 pixels, 64 per metre) and gives the chassis angle on the floor, with a certainty, and a guess of which side is the front.
It was trained only on simulated matches (`experiments/synthetic`), on two processor cores, in 7 minutes per camera kind.

It works on real video (network trained on 4 matches; one trained on 12 is slightly better): over 16 held-back real matches the field camera and an alliance camera, measured separately, are 5.3 degrees apart (median) and within 15 degrees in 89 % of 5,484 moments (shuffled: 37 %).
The front is steady but not always the right side. Knowing the angle does not improve robot positions or the choice of the shooting robot.

| File | Does |
|---|---|
| `orient95.py`, `lib95.py` | cameras, square footprints, loading a match's small tables |
| `detcpu95.py`, `crops95.py` | robot boxes in the alliance views without a graphics card; one picture per robot at one physical scale |
| `net95.py`, `pred95.py` | the network: training, prediction; 120 headings relative to the line of sight |
| `pairs95.py`, `realtest95.py` | the same robot in two cameras; the pass rule on real matches |
| `track95.py`, `slip95.py`, `realtime95.py` | one heading per robot through a match; quarter-turn slips; real matches |
| `evalnet.py`, `simtable.py`, `front95.py` | against the truth of simulated matches |
| `launch95.py`, `frontfix95.py` | launch direction against the heading |
| `position95.py`, `assign95.py` | does the angle improve positions or the choice of the shooter (no) |
| `fronts95.py`, `tap95.py` | one front per team for the pipeline; the list and pictures for the owner's one tap |
| `band95.py`, `band_all.py`, `evalband.py` | the colour method, no training, weaker |
| `calm95.py` | waits while the computer is busy |

The folder `E` holds `packs/`, `corners/`, `preds/`, `nets/` and `viewcams.json` of a run. Weights, tables and pictures stay in the experiment's work folder, not in the repository.

## Part 3: real robots in the training, and reading the front

| File | What |
|---|---|
| `hl95.py` | looks of a match with, for each, the angle from all OTHER looks at that robot; shared by the files below |
| `labels95.py` | training labels from those angles (real) and from the truth (simulated), pictures kept as JPEG |
| `relabel95.py` | labels of an event again, with networks that never saw it |
| `train_real95.py` | the training itself, self-contained for a rented card |
| `sheets95.py` | sheets for reading the intake side: one team a row, sides numbered by lot |
| `blind95.py` | blind sample of marked moments, drawn by lot |
| `reading_brief95.md` | what a reader looks for |
| `blind_teams95.py` | the second blind test: teams by lot, two moments each, in rounds |
| `score_teams95.py` | its verdict, by picture and by team (Clopper-Pearson) |
| `launch_check95.py` | does a team's launch side stay the same between matches? |

The scripts expect the folders of the experiment's work directory. Results: [docs/headings.md](../../docs/headings.md).
