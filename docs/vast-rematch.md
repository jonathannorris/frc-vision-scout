# Matching events on rented machines

How to run the full pipeline for whole events on Vast.ai machines with NVIDIA cards, with the same code and settings as the
[season queue](season-queue.md) on the home PC. Scripts: `experiments/vast_rematch/`. Tried on 22 December 2026 (experiment 101).
Renting rules (budget first, verified on-demand hosts, a guard, destroy and never stop): the `vast-gpu` skill.

## In short

- The machine runs `season_queue.py` itself, once per event ("lane"), several lanes at the same time. No PC-only code is involved: the lock's place,
  the kernel log, the game check and the load limits are settings of `queue.json`, and `make_roots.py` sets them.
- **Same results as the PC**, apart from rounding: see [How equal](#how-equal).
- **Cost:** 107 s and about $0.008 a match on an RTX 5070 Ti with four lanes, everything read afresh: score bars, side views, scoring attempts, robot angles (code of 23 December 2026).
  A machine does about 330 matches in 10 hours for $3 with traffic.
- **These figures are from before the small bumper reader** (25 Dec 2026). The kit does not carry its file yet, so a rented machine would read with the large text model.
  To use the small one, its file has to be added at `data/work/models/small_bumper_reader.pt`. No run has been timed that way.
- The home PC takes a share at the same time, one event after another (`experiments/pc_rematch/`).
- Nothing secret goes there: no API key, no NAS or GitHub login. The machine downloads only public packages and two public Hugging Face models
  (pinned, compared by sha256). TBA data comes from the cache files.

## Step by step

`W` is a work folder on the Mac's big disk, `R` stands for `python3 experiments/vast_rematch/remote.py --work $W`. `FVS_PC`, `FVS_WORK` and `FRC_SHARE_DIR` name the PC, the work folder and the NAS share
([defaults](../experiments/pc_rematch/README.md)).

0. **Inputs that must exist.** The list is that of the re-match of 23 Dec 2026, which is done. On 27 Dec 2026 match data from before 23 December moved from the NAS to a private archive in the cloud,
   so look there for what is missing. On the NAS under `FRC Match Tracker Data`: `rerun_20261215/out` (score bars and checked fits of all Ontario
   matches; the PC's `seed_v4` consists of links into it), `cmp2026_run_20261215/out` (the same for the Houston divisions and Einstein), `exp91_season_queue_20261221` (`inputs`
   and `packs`: Central Valley, Cabarrus, Half Moon Bay, Pinnacles), `pc_experiments_20261222` (photo stores of North Bay and Waterloo), and, beside that folder,
   `FRC 2026 Match Videos` (the videos, Houston's divisions and Einstein included). On the PC: `~/frc-season-queue` (`seed_v4`, `seed_v5`, `new/prep/data/out`, `models`, `data/work/models`, `code/data/tba`).
   **Not in the queue's list yet:** the Houston events and new venues. They need an entry in `queue.json` with `seed_from` before `make_lanes.py` can deal them out.
1. **Kit** (once per code version, about 340 MB): `experiments/vast_rematch/make_kit.sh $W/kit main`. Code of that commit, TBA files, detectors, matcher, reader
   adapter, headings, photo library. It takes the models from the PC (read only) and refuses to go on when it finds a key.
2. **Lanes and inputs:** copy the PC's `~/frc-season-queue/queue.json` here, then
   `python3 experiments/vast_rematch/make_lanes.py --queue queue.json --machines 5 --to $W/season --seeds [--entries a,b]`. It writes one lanes file per machine
   (`m1.json` ...) and copies each match's score bar and checked camera fit (0.7 MB a match). An event always stays whole on one machine: a match is
   compared with the photos of the matches before it. A new venue needs its camera fits made and looked at first (season-queue.md, "A new venue").
   **A re-match that uses no older results** (the owner's rule of 22 December 2026): `"seed_until": "cameras"` in the event's entry takes only the match entry, the checked camera
   fit with its landmarks and what was entered by hand; score bars, detections, reads, names and photos are all new. Put an empty photo library into the kit:
   `make_base.py none $W/kit/models/base_library`, then write the kit's `MANIFEST.sha256` again.
3. **Rent:** `$R offers --gpus "RTX 5070 Ti,RTX 4070S Ti,RTX 4080S,RTX 5080"`, then `$R rent frc-rematch-1 <offer> --minutes 600 --disk 120`.
   The guard that destroys the machine starts at once; it needs the Mac switched on. Take at least 16 threads of a fast processor, 32 GB of memory and a driver
   with CUDA 13.2 or newer (torch 2.15). Offers go within minutes: have two or three ready.
4. **Set up** (about a minute): `$R send frc-rematch-1 $W/kit:kit $W/season/m1/seeds:seeds $W/season/m1.json:lanes.json`, then
   `$R ssh frc-rematch-1 "bash /root/fvs/kit/setup.sh"`. Read its first line: a power limit far below the card's default means a slow host
   (a 4090 held at 300 of 450 W was only 1.3 times as fast as a 5070 Ti). Destroy it and take another.
5. **Run:** `$R ssh frc-rematch-1 "cd /root/fvs && venv/bin/python kit/make_roots.py lanes.json lanes && (nohup venv/bin/python kit/run_lanes.py lanes --parallel 4 > lanes.out 2>&1 < /dev/null &)"`.
   **Four lanes** for a 16 GB card and 32 GB of memory (peak 15.7 GB of memory with four lanes). A reader takes up to 2.7 GB of the card, a matcher step 4.2 GB; a lane's card process holds about 4 GB of memory. With the code before
   23 December five lanes filled both the card and the memory: steps were stopped and begun again for want of memory, and
   one lane finished nothing in 47 minutes without any failure being reported. With the code of 23 December and the lanes
   taking turns for the matcher step (tried only, not in the code) five fit, 19.7 GB of memory and 14.4 GB of the card, but were not faster: 10 matches in the time four lanes took for 16.
   When a lane's events are finished, `run_lanes.py` names the first 12 matches of each again with the event's own photos (`first_matches.py`, `--first 0` = not), see [The start of an event](#the-start-of-an-event).
6. **Videos:** `$R videos frc-rematch-1 $W/season/m1.json --streams 8`, at the same time. A lane starts when all its videos have arrived. The command can be repeated; it sends
   only what is missing.
7. **Look:** `$R ssh frc-rematch-1 "cat /root/fvs/lanes/run.log; tail -n 1 /root/fvs/lanes/usage.csv"`. `lanes/DONE` appears at the end and names every match that was left out, with the reason.
8. **Bring back:** `python3 experiments/vast_rematch/bring_events.py --work $W frc-rematch-1 /root/fvs/lanes <home folder> --watch --snap 30`, started with the lanes. Every event comes home once, whole, when
   its lane has ended, compared by sha256; until then a safety copy of the unfinished lanes is renewed every 30 minutes, and what it holds unchanged is not sent again. It reports matches left out, halted lanes, and lanes that lose work without
   failing (memory short, card full). `$R bring` still takes a single folder.
   Then `check_event.py <home folder>/<event>/staged/<event> --site data/dashboard --data <home folder>/<event>/data/out`: faults (do not publish) and things to look at. "The video may show a play that was replayed" means: look at the results screen at the end of the video; if it fits our bar and not the official result, add the match to `src/frc_vision_scout/replayed_plays.json`.
   When only the fuel stage changed, `refuel.py <queue folder> --code <src>` repeats it and the export for finished matches, without videos or a graphics card.
   With `--count` it counts the scoring attempts again first, from the kept sightings (about 30 s a match on the Mac; on the home PC 4.3 s with
   `--at-once 6`), and with `--videos <folder>` it finds the balls again where those cannot be used. A game or a file `PAUSE` in the queue folder stops it until that is over. For an event brought home from a rented machine add
   `--python <this machine's Python> --models <data/work/models>`.
9. **Destroy:** `$R destroy frc-rematch-1`. It checks that the machine is gone. At the end `vastai show instances` must show none of ours.

`compare.py` compares two runs of the same matches (see its first lines).

## Fast or cheap: one division per machine

Four lanes a machine is the cheapest way. For the earliest end, one event gets a machine of its own (eight Houston divisions on 23 December 2026, 1,062 matches):

1. **Prepare while the videos arrive:** `prep.py <lane> --procs 4 --stream 4` makes score bars and detections with several processes. They depend on their match alone, so the result is the queue's own, byte for
   byte. 25 to 60 s a match with three or four processes. Then `prep.py <lane>` again without `--stream`, and `run_lanes.py`.
2. **Naming is one lane, in playing order,** whatever the machine: 55 to 165 s a match, with `FRC_READ_AHEAD=2` (set by `make_roots.py`). A match can only be named when the photos of the one before are in the store, and
   in between the tracker calculates on **one processor core**. So the speed of a single core decides (Ryzen 7000 and 9000), then the card; more cores do nothing. Matches with few readable numbers take longest.
   (Before the tracker's slowest loops ran in Blood; with them the tracker step is about half as long.)
3. **Measure the line before you rent** for good: the videos of a division are 16 GB, its results 4 to 8 GB. One host sent 2.6 to 5 MB/s, half an hour for a division. With `--snap`, `bring_events.py` takes from the safety copy
   what is already there, and only the rest crosses the line.
4. **Prices:** always with the disk (`vastai search offers --storage 70`). On two cheap offers the disk alone cost more than the machine.

### What the home PC's trials of 24 December 2026 carry over

On the PC (one card, 16 threads, 16 GB) the queue got a second process on the card. A match needs about 97 s of that card alone: 42 detecting, 45 reading the bumper numbers, 10 matching; every finished step is counted
with its share. All one-camera matches of one event (2026micmp3), groups of ten:

| on the card | detected / read / matched in the group's time | matches' worth of card work an hour |
|---|---|---|
| one stream | 10 / 10 / 10 in 20 min | 30 |
| detection of later matches beside naming | 16 / 10 / 10 and 15 / 10 / 10 in 16 min | 48 and 45 |
| reading of later matches beside naming | see [season-queue.md](season-queue.md) | 42 while both were reading |

Side by side both are slower (reading 66 s instead of 45, detecting 60 instead of 42), together they do 1.2 to 1.3 times the work of one. Two readings at once gain almost nothing.

- **In `make_roots.py` for every lane:** the allocator settings and `FRC_READ_AHEAD=2` (45 s instead of 56 from match to match in the naming of one-camera events, same files byte for byte). The load and the heat never
  stopped a lane there (`load_max`, `max_temp_c`).
- **Not switched on for lanes:** `"beside": true`. Four lanes on a card already do what it does on the PC: while one names, another detects; with four lanes the card was busy 82 % of the time and 88 of the 107 s a match were
  its own work. It takes about 3 GB of memory and 1.5 to 3 GB of the card for each lane that has it. Use it where **one lane** has a machine to itself (one division per machine) and more than 5 GB of memory stay free: there
  expect the PC's gain, not more.
- **Try it on the first machine before renting others:** the same lanes for 15 minutes each with 4, 5 and 6 lanes, then 4 lanes of which one has `"beside": true` in its `queue`. Compare seconds per match and cost per match
  (`usage.csv`, the finished steps in each lane's `logs/steps.log`), and the lowest free memory. Five lanes were tried on 23 December without the allocator settings and were not faster; with them more memory stays free, the
  card stays the limit.

**Acceptances of the robots check** do not come with `"seed_until": "cameras"`: a camera fit that someone accepted although the check refuses it is refused again, and its matches are left out (73 at Houston). Put the
accepted `calibration_robot_check.json` beside the fit in the seeds first.

**Moving a lane** to another machine worked four times, also in the middle of naming: `PAUSE` file, end its programs, copy the lane's folder, compare every file by sha256, `make_roots.py` there, copy the files in, `run_lanes.py`
or `add_lanes.py`. Send the videos and a first copy while it still works.

### After an event is home

- `partner_reads.py <event folder>`, before the event is staged: runs of clear bumper reads of one partner's number on the track that carries another partner's name (names swapped for a part of the match). Such a match is left out until it is named again. A run is no hit when the partner's own track has clear reads of its own number between them: then the number was misread. Reads alone are not proof: look at the pictures before calling it a swap.
- `check_event.py` (faults), then `not_on_field.py <event folder>`: robots in sight for a small part of the match whose number was never read, and those marked absent by the tracker alone. At Waterloo three such robots had never
  been on the field and had numbers. Two agents look at stills of each; see [pipeline.md](pipeline.md#checking-a-possible-no-show-on-stills).
- `python -m frc_vision_scout.standstill` and `python -m frc_vision_scout.fuel_range` with the event's `data/out`; the matches they name are repeated with `refuel.py --matches`.

## When something breaks

- **The connection or the Mac goes away:** the run goes on. Only the guard lives on the Mac.
- **The run is stopped or the machine restarts:** the same `run_lanes.py` command again. Each lane goes on at the stage it had reached.
- **The machine is lost:** rent another one, do steps 4 and 6, send back what was brought home (`$R send frc-rematch-2 $W/results/m1:lanes`), then step 5. What is there
  counts as done. Tried: a run killed in the middle of the reader on one machine was finished on another; the match came out the same as without the break.
- **A machine calculates wrongly:** sign: a step ends with a native crash ("a CPU worker process died") although memory is free, and does not repeat on the same input. Test: run that step five times on the same
  input. On a host with a Core Ultra 9 285K the tracker crashed once in five times, on nine other machines never (23 December 2026). Do not go on there: move the lane, avoid the host, and compare what it made with a sound
  machine before it is used: processor steps (score bars, ball sightings, tracker, fuel) must be equal, a few whole matches from the video may differ in the last digits only. There it was all sound but for the crashes.
- **The card runs full** ("the card is full" in a match's log): should no longer happen with four lanes on 16 GB (none in 40 matches on 23 December 2026; before that 7 to 17 times in
  eight). It costs time, because the step starts again, and it can change a read: of two runs of one match, the one that was started again had one accepted read more. `FRC_GPU_SHARED=1`,
  set by `make_roots.py`, makes a step give its memory back and wait for room. A lane that still loses a match to a full card is run again by itself, twice at most.
- **A stage hangs** (no error, it only never ends): `FRC_STAGE_LIMIT=4`, set by `make_roots.py`, stops a stage at four times its usual time,
  at least ten minutes (GPU stages eight minutes more, the longest wait for room on the card). It is recorded as failed ("over its time limit"),
  the lane goes on, and the match is tried once more before it is left out. Limits: `src/frc_vision_scout/stage_limit.py`.
- **The memory runs short** ("stopped to give way (only ... GB of memory available)" in a lane's `daemon.out`): too many lanes, or the reader started again many times on a full card. Put a file `PAUSE` into the lane's
  folder and take it away again: its processes end and give their memory back, finished stages stay.
- **A match is left out:** `run_lanes.py` writes the reason into `run.log` and `DONE`; the rules are the queue's own.

## What is kept, so that the video is not needed again

`bring` takes everything a match leaves but the pictures: detections of the field view and the alliance views, camera fits, the reader's scores for every crop (`identity/*.npz`), the
matcher's answers and embeddings (`matcher/`), headings looks, the tracker's colour features, tracks, launches, fuel. With `FRC_KEEP_SIGHTINGS=1`, set by `make_roots.py`, also the
field camera's ball sightings (`shots/ball_sightings.npz`) and, when the shot counter ran, those of the alliance views (`shots/view_ball_sightings.npz`: the balls and the masks, all the
counter ever takes from the video). In a layout with one camera, counted or not, they are those of the whole camera picture (`shots/field_ball_sightings.npz`, since 24 Dec 2026 for every layout: a later counter then needs no video; about 30 MB a match). In the split layout the field picture's own yellow is kept beside them (`shots/field_ball_sightings.npz`, with the place of the title banner),
from the same pass over the video: passes are counted from it (experiment 94, part 4), so they can be added later without the video. It costs about **30 s of processor time a match** (14 to
18 s of waiting with two processes, two matches on a crowded PC); cutting the yellow into balls, 2.5 to 3 minutes of processor time, waits until the passes are counted.
`FRC_KEEP_FIELD_SIGHTINGS=0` leaves this file out where passes are off; they can then only be added with the video.

Kept sightings count only with the settings, the layout and the frames they were made with. If they do not fit and the video is gone, the stage stops with an error
that names the file (since 27 Dec 2026; before, it went on without a single picture and counted no scoring attempts).

**About 20 MB a match without the sightings and 15 to 36 MB of sightings** (split layout 25, California and Houston 30 to 36, Cabarrus 3), measured on 32 matches: 35 to 55 MB a match on the disk at home.

- **Tracker, shots, fuel and export then run without the video:** `batch run --identity --from track` in a folder with the kept files, no graphics card
  needed. The frame rate comes from `status.json`. Tried on five matches (North Bay, Durham, Half Moon Bay, Pinnacles, Einstein): the same `frames.json`, in 38 to 151 s.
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

**What does change results is the photo store**, see the next section.

## The start of an event

The tracker uses the matcher's names only when every team of the match has a photo from another match. In the first matches of an event that is not so, and only the bumper reader names the robots. After about ten
matches the photos suffice: 16 later matches named again with the photos of the whole event stayed the same within a point, but for two.

So the first 12 matches of every event are named again when the event is finished, with the photos of all its other matches (`FRC_MATCHER_WHOLE_EVENT=1`). It needs no video and no graphics card, half a minute to two minutes
a match. Confirmed names, first eight matches: Cabarrus 42 to 61 %, Niagara 74 to 85 %. Since the evening of 23 December 2026 the same pass also takes every later match whose photo matcher was dropped because a team had
no photo: 54 such matches of the season went from 56 to 74 % confirmed on average, 53 better and one the same. Photos of other events on top changed nothing at Cabarrus. **So events do not have to wait for each other**, and one event stays
one lane, in playing order.

## Time and cost

Measured on 22 December 2026 with the older code (0c9882a), detection to export with alliance views and headings:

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
  Traffic costs $3 to $20 per TB depending on the host: take one below $10.
- **An event is one lane.** With four lanes a lane needs about 7 minutes a match: an event of 81 matches takes about 9.5 hours. Give the long events lanes of their own, or to the home PC, which works on one event
  at a time with the whole machine.
- **The code of 23 December 2026** (score bars read afresh, side views, scoring attempts, one pass over the video): 32 mixed matches in 3,421 s with four lanes, 107 s a match, on a 5070 Ti with a Ryzen 7 7700 (experiment 105).
  The card was 82 % busy and nearly all eight cores: take a processor with 12 or more cores at the same price.
- **The season of 23 December 2026:** 1,738 matches on up to ten machines at once, 02:35 to 17:20; the home PC did the other 299 beside them. About $22 for the machines, counted by the watcher
  ($4.9 of credit until 09:55, $17.6 from then to 17:20), with traffic, tests and a repeated division: 1.3 cents a match, more than the 0.8 of a machine with four lanes, because one division per
  machine buys time with money.
- Score bars alone: 13 s a match with seven workers (71 matches). 103 of 103 from five events, read afresh, equal the stored ones byte for byte.

### What the speed work changed (experiment 105, 23 December 2026)

The same eight matches (five layouts), four lanes, the same RTX 5070 Ti, from the camera fits only; tracks, exports, counters, accepted reads and names are the same
([what was done](pipeline.md#one-pass-over-the-video-and-other-time-savers-experiment-105-23-dec-2026)):

| | Before (main 177fe1f) | After, without the faster counter of experiment 94 |
|---|---|---|
| Processor time | 9,642 s | 6,263 s |
| Card full, step started again | 7 times | never |

One match alone, score bar and camera fit given, Ryzen 7 7700, in seconds (before: main f8878fa; after: main d1fd3c2, with the faster counter):

| | Waiting | Processor | Card |
|---|---|---|---|
| Ontario split | 307 -> 238 | 771 -> 488 | 103 -> 100 |
| Houston | 383 -> 257 | 942 -> 596 | 95 -> 89 |
| California | 320 -> 216 | 824 -> 519 | 79 -> 72 |
| Durham, large bar | 181 -> 216 | 424 -> 391 | 103 -> 111 |
| One camera (Cabarrus) | 130 -> 111 | 491 -> 262 | 45 -> 41 |

Durham's matches with the large bar got their alliance views and the count of scoring attempts in between; that is the longer time.

- The card sets the pace: 88 s of card time a match with four lanes, most of it the bumper reader, which already uses it near its limit. A bigger card at twice the price does not pay (a 4090 was 1.3 times as fast), and
  several lanes on the card at the same moment (NVIDIA's MPS) gained nothing.
- 959 matches at 107 s are about 29 machine-hours.


## What can go wrong

- Offers vanish while you choose, and a listed place can be slow: check the first lines of `setup.sh` and the first match's times.
- The guards run on the Mac: it has to stay on.
- Workers of a killed run stay behind and hold memory (3 GB each) and the card. `run_lanes.py` ends them when it starts; do not start lanes by hand beside it.
- A match whose alliance camera has no fit of its own borrows one from its event. `FRC_VIEWS_CAMERA_POOL` points to earlier fits when only a few matches of an event are run.
- The season queue on the PC must not run the same events at the same time: both would write their packs to the same place.
