# Matching events on rented machines

How to run the full pipeline for whole events on Vast.ai machines with NVIDIA cards, with the same code and settings as the
[season queue](season-queue.md) on the home PC. Scripts: `experiments/vast_rematch/`. Tried on 22 December 2026 (experiment 101).
Renting rules (budget first, verified on-demand hosts, a guard, destroy and never stop): the `vast-gpu` skill.

## In short

- The machine runs `season_queue.py` itself, once per event ("lane"), several lanes at the same time. No PC-only code is involved: the lock's place,
  the kernel log, the game check and the load limits are settings of `queue.json`, and `make_roots.py` sets them.
- **Same results as the PC**, apart from rounding: see [How equal](#how-equal).
- **Cost:** about 100 s and $0.007 a match on an RTX 5070 Ti ($0.24 an hour with its disk). 2,300 matches: about 64 machine-hours, $16 to $22 with traffic. The home PC needs
  142 s a match in the queue (91 hours).
- **One night:** five machines, about 13 to 15 hours. More machines help little: an event cannot be split, see [Time and cost](#time-and-cost).
- Nothing secret goes there: no API key, no NAS or GitHub login. The machine downloads only public packages and two public Hugging Face models
  (pinned, compared by sha256). TBA data comes from the cache files.

## Step by step

`W` is a work folder on the Mac's big disk, `R` stands for `python3 experiments/vast_rematch/remote.py --work $W`.

0. **Inputs that must exist** (do not delete before the re-match), on the NAS under `FRC Match Tracker Data`: `rerun_20261215/out` (score bars and checked fits of all Ontario
   matches; the PC's `seed_v4` consists of links into it), `cmp2026_run_20261215/out` (the same for the Houston divisions and Einstein), `exp91_season_queue_20261221` (`inputs`
   and `packs`: Central Valley, Cabarrus, Half Moon Bay, Pinnacles), `pc_experiments_20261222` (photo stores of North Bay and Waterloo), `videos_cmp2026` (Houston videos), and
   the video folder `FRC 2026 Match Videos`. On the PC: `~/frc-season-queue` (`seed_v4`, `seed_v5`, `new/prep/data/out`, `models`, `data/work/models`, `code/data/tba`).
   **Not in the queue's list yet:** the Houston events and new venues. They need an entry in `queue.json` with `seed_from` before `make_lanes.py` can deal them out.
1. **Kit** (once per code version, about 340 MB): `experiments/vast_rematch/make_kit.sh $W/kit main`. Code of that commit, TBA files, detectors, matcher, reader
   adapter, headings, photo library. It takes the models from the PC (read only) and refuses to go on when it finds a key.
2. **Lanes and inputs:** copy the PC's `~/frc-season-queue/queue.json` here, then
   `python3 experiments/vast_rematch/make_lanes.py --queue queue.json --machines 5 --to $W/season --seeds [--entries a,b]`. It writes one lanes file per machine
   (`m1.json` ...) and copies each match's score bar and checked camera fit (0.7 MB a match). An event always stays whole on one machine: a match is
   compared with the photos of the matches before it. A new venue needs its camera fits made and looked at first (season-queue.md, "A new venue").
3. **Rent:** `$R offers --gpus "RTX 5070 Ti,RTX 4070S Ti,RTX 4080S,RTX 5080"`, then `$R rent frc-rematch-1 <offer> --minutes 600 --disk 120`.
   The guard that destroys the machine starts at once; it needs the Mac switched on. Take at least 16 threads of a fast processor, 32 GB of memory and a driver
   with CUDA 13.2 or newer (torch 2.15). Offers go within minutes: have two or three ready.
4. **Set up** (about a minute): `$R send frc-rematch-1 $W/kit:kit $W/season/m1/seeds:seeds $W/season/m1.json:lanes.json`, then
   `$R ssh frc-rematch-1 "bash /root/fvs/kit/setup.sh"`. Read its first line: a power limit far below the card's default means a slow host
   (a 4090 held at 300 of 450 W was only 1.3 times as fast as a 5070 Ti). Destroy it and take another.
5. **Run:** `$R ssh frc-rematch-1 "cd /root/fvs && venv/bin/python kit/make_roots.py lanes.json lanes && (nohup venv/bin/python kit/run_lanes.py lanes --parallel 4 > lanes.out 2>&1 < /dev/null &)"`.
   Four lanes for a 16 GB card and 32 GB of memory, five for a 24 GB card.
6. **Videos:** `$R videos frc-rematch-1 $W/season/m1.json --streams 8`, at the same time. A lane starts when all its videos have arrived. The command can be repeated; it sends
   only what is missing.
7. **Look:** `$R ssh frc-rematch-1 "cat /root/fvs/lanes/run.log; tail -n 1 /root/fvs/lanes/usage.csv"`. `lanes/DONE` appears at the end and names every match that was left out, with the reason.
8. **Bring back:** `$R bring frc-rematch-1 lanes $W/results/m1 --no-pictures`. Every file is compared by sha256. The exports are in `<lane>/staged/`, everything a later run
   needs again (detections, alliance views, fits, reads, photo store) in `<lane>/data/`. Do it after every few events, not only at the end.
9. **Destroy:** `$R destroy frc-rematch-1`. It checks that the machine is gone. At the end `vastai show instances` must show none of ours.

`compare.py` compares two runs of the same matches (see its first lines).

## When something breaks

- **The connection or the Mac goes away:** the run goes on. Only the guard lives on the Mac.
- **The run is stopped or the machine restarts:** the same `run_lanes.py` command again. Each lane goes on at the stage it had reached.
- **The machine is lost:** rent another one, do steps 4 and 6, send back what was brought home (`$R send frc-rematch-2 $W/results/m1:lanes`), then step 5. What is there
  counts as done. Tried: a run killed in the middle of the reader on one machine was finished on another; the match came out the same as without the break.
- **The card runs full** ("the card is full" in a match's log): normal with several lanes. `FRC_GPU_SHARED=1`, set by `make_roots.py`, makes a step give its memory back and wait
  for room. Without it, four lanes on 16 GB failed within minutes. A lane that still loses a match to a full card is run again by itself, twice at most.
- **A stage hangs** (no error, it only never ends): `FRC_STAGE_LIMIT=4`, set by `make_roots.py`, stops a stage at four times its usual time,
  at least ten minutes (GPU stages eight minutes more, the longest wait for room on the card). It is recorded as failed ("over its time limit"),
  the lane goes on, and the match is tried once more before it is left out. Limits: `src/frc_vision_scout/stage_limit.py`.
- **A match is left out:** `run_lanes.py` writes the reason into `run.log` and `DONE`; the rules are the queue's own.

## What is kept, so that the video is not needed again

`bring` takes everything a match leaves but the pictures: detections of the field view and the alliance views, camera fits, the reader's scores for every crop (`identity/*.npz`), the
matcher's answers and embeddings (`matcher/`), headings looks, the tracker's colour features, tracks, launches, fuel. With `FRC_KEEP_SIGHTINGS=1`, set by `make_roots.py`, also the
field camera's ball sightings (`shots/ball_sightings.npz`) and, when the shot counter ran, those of the alliance views (`shots/view_ball_sightings.npz`: the balls and the masks, all the
counter ever takes from the video). In the split layout the field picture's own yellow is kept beside them (`shots/field_ball_sightings.npz`, with the place of the title banner),
from the same pass over the video: passes are counted from it (experiment 94, part 4), so they can be added later without the video. It costs about **30 s of processor time a match** (14 to
18 s of waiting with two processes, two matches on a crowded PC); cutting the yellow into balls, 2.5 to 3 minutes of processor time, waits until the passes are counted.

About **8 MB a match** compressed without the sightings, 18 GB for 2,300 matches (measured on eleven matches). The alliance views' file is 6 to 12 MB, the field picture's 9 to 13 MB
(two matches), so plan **32 MB a match, 74 GB** if every match had the split layout.

- **Tracker, shots, fuel and export then run without the video:** `batch run --identity --from track` in a folder with the kept files, no graphics card
  needed. The frame rate comes from `status.json`. A North Bay match (split layout, shot counter on) gave the same `frames.json`
  in 70 s instead of 5 minutes.
- **Not possible without the video:** another detector, another reader or matcher network, new camera fits. Robot pictures for a new network would cost 45 MB a match
  (`python -m frc_vision_scout.headings --only cut --crops <folder>`).

## Quality check

`quality_check.py measure <staged folder> --data <lanes folder> --out measures.csv`, then `quality_check.py list measures.csv --limits experiments/vast_rematch/quality_limits.json`. It lists the
matches worth a look, the worst first, with the reasons in words: missing files, a wrong record length, few robots in sight, many unknown names, robots missing or too many of one
colour, robots faster than 20 ft/s or off the field, two partners on one spot, few launches for the balls scored, balls without a source, a score bar far from the official count, empty
shift readings, a camera fit that does not suit the robots.

Fixed limits stand for what cannot be; the others are the worst 2 % (names: 4 %) of the 2,037 matches on the site on 22 December 2026, per kind of broadcast. On those matches it lists 388: 71 are Cabarrus with its known
empty shift readings (corrected since), the others are about one in six. It finds the robots known to be absent at Niagara in qm11 and qm17 by itself. A listed match is not wrong, and an unlisted
one is not proven right.

## The all-together test

`together.py`: 32 matches from every kind of broadcast (`together_matches.json`; nine hard ones chosen, the others drawn), run with two versions of the code beside each other and compared with
the site. `make_kit.sh $W/kit main`, `make_kit.sh $W/kit <branch> code_new`, `together.py lanes`, steps 3 to 9, `together.py report`.

## How equal

Ten matches that the PC had made with the same code, settings and photo store, against an RTX 4090; seven of them also against an RTX 5070 Ti:

| | 4090 (10 matches) | 5070 Ti (7 matches) |
|---|---|---|
| Robot more than 0.3 m (1 ft) elsewhere | 0.12 % of robot time | 0.92 % |
| the same while both runs see the robot | 0.01 % | 0.03 % |
| Another name grade | 0.05 % | 0.79 % |
| Balls credited to another robot | 5 of 4,738 | 8 of 2,490 |
| Launches | at most 1 a match more or fewer | the same |
| Detections found again | over 99.9 %, typical shift 0 px | the same |
| Headings (two matches) | none over 15 degrees apart | none |

- Score bars read again from the videos: 11 of 11 files byte-identical. Camera decisions: 6 of 6 the same.
- The same card gives the same files again, bit for bit (four matches). Cards differ in the last digits, so now and then a robot that nobody sees is guessed elsewhere. Nearly all of the 5070 Ti's
  0.92 % is one stretch of 24 s in 2026onwel_qm31, unseen in both runs; the 4090 has it as the PC does.
- Matches without alliance views from Humber and Durham had no PC run to compare with. Their detections equal those of 15 December (another NVIDIA card), and both cards agree on them.

**What does change results is the photo store.** The same match with and without the photos of earlier events: 72 against 52 % confirmed (2026oncmp1_qm81). So events must run whole, in order, with `library.npz` and
the TBA event files of the earlier events in place (the kit has both).

## Time and cost

Measured on 22 December 2026, detection to export with alliance views and headings:

| | Home PC, queue | RTX 5070 Ti, Core Ultra 7 265F, 4 lanes | RTX 4090 held at 300 W, 5 lanes |
|---|---|---|---|
| Seconds a match, eleven mixed matches | 142 | 92 | 71 |
| Seconds a match, twelve matches, ten with alliance views | | 99 | |
| Price with disk | | $0.241 an hour | $0.471 an hour |
| Dollars a match | | 0.006 to 0.007 | 0.009 |
| GPU busy, processor cores in use | | 84 to 88 %, 7 to 8 of 20 | 87 %, 12 of 32 |

- One match alone takes 187 s, as long as on the PC, with the card 40 % busy. The bumper reader is what fills the card, so the price per unit of GPU speed decides and the processor hardly matters.
  Best value now: RTX 5070 Ti or 4070 Ti Super ($0.19 to 0.27); a 4080 Super or 5080 below $0.30 should be as good (not measured).
- Upload: 97 MB a match, 223 GB in all. Measured 180 Mbit/s with 4 streams, 190 to 500 with 8, to one machine. Several machines share the line at home (820 Mbit/s at best): one to three hours, while the first events run.
  Results back: 18 to 74 GB. Traffic costs $3 to $20 per TB depending on the host: take one below $10.
- **An event is one lane, and a lane alone needs 3 to 6.5 minutes a match.** A Houston division of 139 matches takes about 13 to 15 hours beside three other lanes. So five machines need about 13 to 15 hours, and eight
  about 9 to 10 (reckoned, not tried). A division could only be split if its second half took its photos from an earlier run.
- These are today's stages. The new parts (all views in the tracker, side views, the new shot counter) will add time; the all-together test measures how much.

## What can go wrong

- Offers vanish while you choose, and a listed place can be slow: check the first lines of `setup.sh` and the first match's times.
- The guards run on the Mac: it has to stay on.
- Workers of a killed run stay behind and hold memory (3 GB each) and the card. `run_lanes.py` ends them when it starts; do not start lanes by hand beside it.
- A match whose alliance camera has no fit of its own borrows one from its event. `FRC_VIEWS_CAMERA_POOL` points to earlier fits when only a few matches of an event are run.
- The season queue on the PC must not run the same events at the same time: both would write their packs to the same place.
