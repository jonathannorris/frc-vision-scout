# Season queue

Runs the batch pipeline over whole events, one at a time, as a background job on the SteamOS PC. Games and other jobs
always come first. Code: `src/frc_vision_scout/season_queue.py`; tests: `tests/test_season_queue.py`.

The same program runs whole events on rented machines: [vast-rematch.md](vast-rematch.md). The full re-match of the site's matches has a folder of
its own on the PC, `~/frc-rematch`: [experiments/pc_rematch](../experiments/pc_rematch/README.md).

## For other sessions on the PC

It lives in `~/frc-season-queue` and runs as the user unit `frc-season-queue`.

| To | Do |
|---|---|
| see what it does | `~/frc-season-queue/ctl status` |
| pause it | `~/frc-season-queue/ctl pause "why"`, or `touch ~/frc-season-queue/PAUSE` |
| let it go on | `~/frc-season-queue/ctl resume`, or `rm ~/frc-season-queue/PAUSE` |
| stop it (until the next login or `ctl start`) | `~/frc-season-queue/ctl stop` |
| keep it off after a reboot too | `systemctl --user disable --now frc-season-queue` |

You usually need none of these:
- **Taking the GPU lock** (`mkdir ~/frc-cmp-lock`) pauses it as well, its CPU steps too. If the queue holds the lock
  itself, wait (10 minutes at most) or use `pause`, which frees it within about 6 seconds.
  If other jobs pass the lock on so fast that the CPU half of a group is cut off twice in six hours, it runs inside the queue's own hold,
  right after the reads, until six hours after that.
- **A game** (`SteamLaunch` or `reaper ... AppId` in the process list) stops it within about 6 seconds.
- It also waits while the NAS is away or `/home` has less than 30 GB free.
- **Other jobs** do not stop it: it uses its own share (2 tracker passes, about 5 threads). Its CPU steps only stand still when the whole PC is strained:
  load over 18, less than 2.5 GB of memory available, or the processor over 90 C (`load_max`, `min_mem_gb`, `max_temp_c` in `queue.json`).

It goes on by itself when the reason is gone. A pause costs at most the stage that was running (up to about 80 seconds of work a match).

When the videos of an event cannot be listed (`batch prepare` ends with an error, or finds no video of an event without a `matches` list) the queue stops with that error
instead of leaving matches out, and the service tries again after five minutes.

**`HALTED` in the status** means a GPU reset, hang or HIP error was seen, in a step's output, in the driver's log or as the error in a match's record. It does not start again until
`~/frc-season-queue/HALTED` is removed. Look at `journalctl -k` first.

## What it runs

`queue.json` lists the events in order. For each event:
1. **seed:** match.json, score bar, camera fit and detections are copied from `seed_from` when they exist there. Matches
   without them get `batch prepare` and the batch's stages up to `detect`.
2. **views:** the alliance-camera pass of every match (GPU). It comes first because a match may borrow a camera fit
   from any other match of its event. Since 23 Dec 2026 matches the queue detects itself have it from the detector's own pass over the video
   (`"one_pass"`, on by default, [pipeline.md](pipeline.md#one-pass-over-the-video-and-other-time-savers-experiment-105-23-dec-2026)); this step is then only for the others.
3. **reads:** `identify`, `track_noreads`, `match` (GPU), a few matches per lock hold.
4. **final:** `match_decide` to `trim` (CPU, 2 workers), in schedule order, while the GPU rests.
5. **staged:** finished matches appear in `staged/<event>/<match>/`. Nothing is installed or published.
6. **pack** (`"pack": true`): the working folders of the entry's matches become `packs/<event>.tar.gz` after `tar` has compared every file, and
   a compared copy goes to `packs_to` on the NAS (never over an existing one). `"keep_folders": true` keeps the folders on the
   PC too. Turn it on for every event whose videos will be deleted: detections, bar readings and camera fits cannot be made again.

### A new venue

Do its camera fits beforehand, outside the queue, so somebody can look at them:
1. `batch prepare`, then `batch run --identity --until calibration --max-auto-calibrations 90` in a data folder of its own (CPU).
2. Look at the overlay of the event's first fit. If only a tag or two could be read the fit can be badly wrong (2026nccab:
   camera 18 m up); write the tags' pixel centres to `out/<match>/landmark_picks.json` and fit again.
   A small rms is not enough: without the centre line or a tag nothing holds the fit sideways (four matches of 2026nccab were
   8-13 px off with rms 0.4). Look at the centre line and the tags in every overlay, enlarged.
3. `batch approve-calibration <match> --by "who looked"`. Every other match then keeps that camera position and only aims and zooms.
4. In `queue.json`: `"seed_from": "<that out folder>", "seed_until": "calibration"`. The queue detects the robots itself and leaves
   out a match whose fit puts them where robots cannot be.
   `"seed_until": "cameras"` takes less: the match entry, the camera fit with its landmarks and what was entered by hand (no-shows, bumper
   numbers, frames of another camera in `other_camera.json`), and nothing an earlier run computed. The queue then reads the score bars itself, `bars_group` (24) matches at a time, and detects the robots of each group before it reads on. Without
   `library_from` the event also builds its photo store afresh.

An event set up this way is passed over until each of its fits has been looked at (step 3); the queue does the next one and
comes back to it by itself.

**Side views.** An event on Houston's screen (`cmp2026`, two low views under the field) is also passed over, with "side views not
measured" in the log, until its entry says where they are: `"side_place": {"rows": [752, 1080], "centre": {"blue": 920, "red":
840}}` ([how to measure it](pipeline.md#side-views-of-the-houston-and-california-layout-frc_side_views-on-by-default)), written into every
match before it is detected, or `"env": {"FRC_SIDE_VIEWS": "off"}`. The centre row differs from event to event, and the layout
alone would use Central Valley's. `side_place` in the matches' own `match.json` counts too. If the screen is only recognised while the queue reads
the videos, the queue pauses before the first detection. Matches detected earlier are left as they are.

**One way of reading the screen per event.** The queue notes at an event's beginning which known layout each kind of screen in it is taken for, since that decides the detector's weights and whether
scoring attempts are counted. If newer code takes the same `match.json` for another layout, or would find the robots with other weights than the event's finished matches were found with, the queue
writes `PAUSE` with the event's name instead of making the rest differently. Put the old code back until the event is through its second pass, or give the event a new `run` and do it whole.

### A second pass over some matches

For matches worth doing again with newer code, for example with a better alliance-camera fit, while detections, score bar and field
camera are reused:

```json
{"event": "2026onwel", "run": "2026onwel-views", "matches": ["2026onwel_qm31"], "seed_from": "<stored out folder>",
 "library_from": "<photo store of the first run>", "env": {"FRC_VIEWS_CAMERA_POOL": "<first run's view_cameras.json files>"}, "pack": true}
```

- Results go to `staged/<run>/` and `packs/<run>.tar.gz`; the first run's stay as they are.
- **The photo store matters.** A match is compared with photos from the matches before it. Without the first run's store only the few
  matches of this pass would count, and names would get worse. The store is `<root>/<event>/<model>/matches/`; it is copied when the
  queue has none for the event. Check it against the first run: `identity_library.Library(...).version()` must give the
  `library` record of each match's stored `matcher/decision.json`.
- `FRC_VIEWS_CAMERA_POOL` is where a match without an own camera borrows one from; by default that is only this pass's matches.
- The first pass's `out/` and `work/` folders must be packed and gone, else the queue stops with an error.

### Robots in boxes of the wrong colour

Run `box_colours.py --dry` over every event after its first pass (three minutes on the processor; docs/pipeline.md, "Boxes with the wrong alliance colour"). Where it finds matches,
`experiments/pc_rematch/box_colours.sh <event>` repairs them in a folder of its own beside the queue and puts them back when they are whole. Look at a drawn sample of the pieces first
(`experiments/pc_rematch/colour_sheet.py`). For an event that is live and archived: unpack those matches and the photo store, then `box_colours.sh <event> from <folder>`.

`experiments/pc_rematch/colour_check.py <data/out> <event>` names teams seen much less in one alliance colour than in the other. Run it on every event before it goes out; it needs no card
and no video. A team it names is not always a colour fault: one end of the field can be harder to see, or the robot stood hidden in a single match, which it lists as "below half".

### Weak reads for matches read earlier

New runs count weak bumper crops that agree by themselves, at the start of the `track` stage
([identity.md](identity.md#weak-reads-that-agree-experiment-111-24-dec-2026)). A second pass that runs `track` again does so too, from the stored scores and
without the card. What it does not do by itself is give that second pass the new photos, because the photos are compared before `track`. So, before the pass:

```sh
export FRC_OUT_DIR=<root>/data/out FRC_WORK_DIR=<root>/data/work
python -m frc_vision_scout.identity_weak --match 2026mrcmp_qm1,2026mrcmp_qm2 --dry      # what it would name; writes nothing
python -m frc_vision_scout.identity_weak --match 2026mrcmp_qm1,2026mrcmp_qm2 --photos   # reads, and photos beside them
```

- Under a second a match. It needs `auto_reads.json`, `auto_read_scores.csv` and `matcher/track_noreads/`, for the photos also `matcher/emb.npz`, `decision.json` and the match's
  record in the event's store.
- `--photos` only adds photos of teams the match has none of, and only where the robot carries that team's name already. Photos taken beside
  numbers entered by hand stay.
- Running it twice changes nothing more; `--rule 0` takes the reads back, not the photos.

### Numbers the reader never reads

Do this once 20 to 30 matches of an event are named. It pays most where the picture is weak or has one camera: at Mid-Atlantic 36 of 66 teams had no photo after 30 matches.
The tools are in `experiments/pc_rematch/`.

1. `never_read.py` lists the teams without an accepted number.
2. `eye_tracks.py` makes one picture file per robot-track of these teams, two matches a team, under a random id. The key goes to a folder of its own.
3. Two readers look at them independently. Neither gets the key or a list of teams. Each answers per file: the number; certain, likely or cannot tell; in which pictures it is
   readable; which other digits are possible; whether all pictures show the same robot. The first reader's answers are written down before anybody opens the key.
4. `eye_agree.py` picks what is entered: (a) both certain, same number, a team of the alliance; (b) the first certain, the second likely with the same number, and no alternative the
   second names is another team of the match. Only pictures both name. Where the two differ, nothing is entered, except by these rules:
   - (c) By elimination among three: the team lies, digit by digit, within what both readers leave open; no other team of the alliance lies within what either leaves open, and each
     differs from the team in two digits or more, or in length; two files of different matches agree.
   - (d) Both readers name the same whole number first, it is a team of the alliance, and no alternative of either is another team of the match: one match is enough.
   - A main-session look at the pictures can enter a file that only one reader's digits allow, if no other team of the alliance fits. Each entry says by which rule it came in.
   - **"Certain" means certain of the shape, the alliance decides the rest.** At Israel one reader was certain of 7716 in two files. No such team was there: it was 3316, whose 3 is flat
     on top and open to the left. The other reader had left both open.
   - Look-alike files influence a reader. The question asks to read each file for itself.
5. `hand_reads.py` enters them where they were read, whatever name the path had there, and takes the photos. The records say who read them; two agents are not a person.
6. Then the second pass, with a list of every path that changed its name.

For small or blurred pictures `eye_tracks.py digits=1 per=12` picks the moments with white marks of a digit's size on the bumper. At Israel, whose videos are only 1280 x 720, the choice by
the reader's score or by sharpness gave nothing readable; with `digits=1` 8 of 11 teams got a number in two rounds (24 Dec 2026).

At Mid-Atlantic 28 of the 36 teams got a number this way. A team without one stays without; a second round with other matches comes before the second pass.

### Numbers from the side views

Where a broadcast shows the two side cameras, read them before the second pass. They stand low and near, so a number the main picture never shows is often plain there. A side view also
shows where a path carries the wrong name, which more numbers from the main picture do not.

1. Take only moments with **one** robot of the colour at that camera's end while the other two are seen elsewhere, more than 6.5 m away. Then there is no doubt which path it is.
2. Pick the legible ones: three or four a team, from two matches or more, first for the teams never or hardly read, and every moment that speaks against the path's name.
3. Write down your own answers and the key. Then make a folder in two parts under random ids: the numbers, and which lettered robot of the main picture it is. A fresh reader for each
   part, neither sees the other part or the key.
4. Enter a moment when the robot is the same, the number is the same, and no other reading the reader left open is another team of the alliance.
5. One second pass over the event, then look again at the moments that spoke against a name.

| Event (25 Dec 2026) | Moments | Same robot | Same number | Not readable | Against ours |
|---|---|---|---|---|---|
| Israel | 48 | 48 | 42 | 6, one of them entered by elimination | 0 |
| Indiana | 70 | 70 | 67 | 3 | 0 |

At Israel the second pass after it took the confirmed names from 73 to 77 %, 4744 from none to 85 %, and put right two matches with swapped names. At Indiana 13 of the 70 moments spoke
against the path's name. The sets are easy ones, with no close neighbours: they show that these entries are right, not that the side views can tell robots apart in a crowd.

**Names by elimination.** Where both partners are confirmed at the same moments, the third robot is the team never read. Cut out those moments in two matches or more, and let two fresh
readers sort the pictures by robot, without numbers or team names. What both are certain of goes in, marked as found by elimination. At Indiana both made the same six groups from 20
pictures, and they were the six teams. The side views later backed 9 of the 18 entries and spoke against none, 9491 included, whose number both readers had taken for 6401 in the main picture.

### Videos that are here already

`"singles": {"folder": ..., "why": ..., "files": [{"file": "2026onwel_sf13m1__replay", "id": <YouTube id>, "name": ...}]}` in `queue_page.json` adds a list of single videos to fetch into a folder of their own,
for example the second video of a match.

`"skip": {"2026arc": ["2026arc_qm2", ...]}` in `queue_page.json` adds a section behind the download lists that names the videos of an event to download
that are on the NAS elsewhere. The two lists above it keep their form, so the downloading program may ignore it and fetch whole events.

### A longer pause

`ctl pause "why"` lasts through reboots. With `"paused": "<sentence>"` in `queue_page.json` the progress page shows that sentence for as long; `ctl page` writes the
page at once, also after an edit of its lists. `ctl resume` goes on where it stopped.

### Holding events back

`"hold": {"after": "2026capin", "hours": 3, "go": "GO"}` in `queue.json` keeps everything listed behind that entry waiting until the file
`~/frc-season-queue/GO` exists or the hours have passed. Entries with `"ahead": true` get their detection and alliance-view pass meanwhile.

`"hold": "GO_xyz"` in an entry holds back that entry alone until the file `~/frc-season-queue/GO_xyz` exists; the entries behind it go on.

`"overlap": true` runs reading and tracking overlapped in one GPU step (`both()`): the tracks, balls and export of one match while the reader is on the next. Same
results, about a third faster.

`"beside": true` puts a second process on the card while a group is named: the detector's pass of the matches that come next (with `"overlap"` only). An entry with
`"one_camera": true` (no alliance views, so no match waits for another's view fit) then goes group by group, each detected while the one before is named; behind any
entry the next one is detected in advance. It starts with `beside_start_mb` of memory available, is stopped first when less than `beside_min_mb` are left (after four
times within an hour it stays off until the first of them is an hour old) or the card's hottest spot is over `beside_max_card_c`, and goes with everything else for a game, a pause or another job's lock. A busy processor is no reason: side jobs are what stands still then
(`experiments/pc_rematch/side_keeper.py`), and every stop throws away the match being detected. Its output is in `logs/steps_beside.log`.
`"nice"` (10) is the priority of the queue's steps, `"beside_nice"` (12) that of the second process: where both want the processor, the smaller number goes first.

With nothing left to detect, the second process reads the bumper numbers of the next group (`"beside_read"`: from so many waiting matches on, 0 switches it off). The reading takes
nothing but the detections; matcher, names and tracks follow in playing order as before. Only for `"one_camera": true`: with alliance views the reading needs a tracker pass in the
middle. When the group's own turn comes, the reading stops and the names step reads the rest. Detections come first because they share the card better: on 24 Dec 2026 detection beside
naming did 45 to 48 matches' worth of card work an hour, one stream alone 30.

`<root>/tune.json` changes settings between two groups without a restart, for example `{"workers": 3, "threads_per_worker": 4, "beside": true}`; `"env"` is merged. After a restart the file counts again, changed or not.

### One detector per event

The queue notes the detector files an entry starts with. If one of them changes before the entry is detected, it pauses and says so: put the file back, or
start the event again. Files named `..._v3.pt` and the like are only kept copies and do not count. A full second run ("run" without "library_from") builds its own photo store.

`"pack_direct": true` writes the packs straight into `packs_to` and compares them there: no room for a second copy on the disk is needed.

### The progress page

After each batch of matches the queue rewrites one file on the NAS, `QUEUE.md` in the video folder. **Another program reads its
first two sections and downloads what "Download now" lists**, so their line format is fixed (`season_page.line`).
Edit `~/frc-season-queue/queue_page.json`, never the page: `download_now` and `later` (ranked events), `site` (set an event to
`"new"` once it is published), `names`, `notes`. It is read again at each rewrite; no restart needed. The top of `later` moves up
while events waiting plus events being downloaded are three or fewer; an event leaves both lists when it is in `queue.json`.

`"progress": false` leaves the table out: the download lists and the notes only, when the progress is on another page.
For a run that downloads nothing, `"downloads": false` and a `"title"` in `queue_page.json` give a page with the progress only. Give it a
`path` of its own, never the one the downloading program reads.

To add an event, append it to `events` in `queue.json` and restart the unit. Its videos must be in the NAS video tree and in
`manifest_all.csv`; its TBA files in `code/data/tba`. The queue downloads nothing.

## When something ends early

- The stage that was cut off is run again; finished ones are kept. A stop or a pause is never counted as a failed try.
- A GPU hold that runs out of time goes on in the next one. If not one stage finished in a whole hold, the queue halts.
- One stage has no time limit of its own here; `"FRC_STAGE_LIMIT": 4` under `env` in `queue.json` gives it one
  (on by default on rented machines, `docs/vast-rematch.md`).
- A match that fails twice in the same phase is left out and listed in `ctl status` (`state.json`, `left_out`).
- A match whose recording lacks more than 10 s is finished like any other, but the log and `ctl status` name it ("look at ...", `state.json` `looks`), so that the decision to keep
  it does not wait for the event's end.
- If the daemon is killed, `... season_queue --root <root> unlock` gives back its GPU lock (never someone else's). The unit does this itself.

## Where the time went

`python -m frc_vision_scout.timing <event> --root <root>` shows an event's stages and their parts, its real time with the pauses, and what the queue did around the matches
([pipeline.md](pipeline.md#where-the-time-goes) explains the numbers). `--compare` puts another event, folder or saved file beside it.

- When an entry is finished its summary is written to `<root>/timing/<entry>.json`, before its folders are packed, and the table goes into `logs/queue.log`. The file is never removed: it is how
  a later run is compared with this one (when an entry is run again, the older file gets the time it was finished into its name). The command reads it when the folders are gone.
- `queue.spent` in it is the daemon's own time, in seconds and how often: `step: ...` (each kind of step, the start of its processes and the loading of the networks included),
  `paused: game` (`pause`, `lock`, `load`, `disk`, `nas`), `pause between GPU holds`, `standing still, the PC strained`, `copying the inputs`, `writing to the disk`,
  `waiting for the score bars` and `waiting for the detector beside`. These follow one another; `whole_s` is the entry's time while the daemon ran, and what is missing
  between the two is small work of the daemon. `beside: ...` ran at the same time and is not part of it. While an entry runs its numbers are in `state.json` under `timing`.
- `logs/queue.log` has one line per finished match: its work, its real time, the biggest stages and how long it waited.

## Settings worth knowing

- **At a change of event the card does not wait.** Matches whose score bar and camera fit are ready are detected at once; the other score bars are
  read beside that (`bars_beside`, log `logs/steps_bars.log`), and each detection run takes all that are ready when it starts, because loading the detector costs about ten seconds a run. With
  `"bars_beside": false` they are read `bars_group` (two) at a time before each run, as they are where the event still fits its cameras. The pack of
  a finished entry with `"keep_folders": true` is made beside the next entry (`pack_beside`, log `logs/pack.log`). The entry counts as finished before that. **Change nothing in its folders until
  it is listed under `packed` in `state.json`**, or the pack fails the comparison and is thrown away; a second pass has to wait for it.
- **`"FRC_KEEP_CROPS": 1`** under `env`: the reader's crops come from the detector's pass (about 5 of 92 seconds a match saved, 24 Dec 2026). They lie on the disk until the match is read, 80 to 130 MB each.
  The matcher's pictures come from there too (about 20 MB a match).
  `crops_max` (60) limits how many. Past that no group is detected beside the names until enough matches are read. A group whose turn has come is then
  detected without keeping them, and the reader takes them from the video as before (about 14 s a match more, 25 Dec 2026).

- The view pass needs `FRC_DETECT_DEVICE` set: unset means CPU on a PC (about 127 s a match instead of 15). The queue sets it.
- On by default in the code since 22 Dec 2026, so `env` need not name them: alliance views in the tracker (`FRC_VIEWS_TRACKER`), fuel from
  the counted scoring attempts (`FRC_FUEL_FROM_VIEWS`) and robot headings (`FRC_HEADINGS`); `0` turns one off. Headings need
  `headings_r102.pt` and the `team_fronts.json` made for it in the queue's `data/work/models/headings/`; without them each match
  says so and has no angle.
- The bumper reader's adapter and end views are opt-in in the code (`FRC_IDENTITY_ADAPTER`, `FRC_IDENTITY_ENDVIEW`); they are
  set in `queue.json`.
- A layout with detector weights of its own (`detect.LAYOUT_WEIGHTS`, today Houston's and Half Moon Bay's) needs that file in
  `data/work/models/`. The queue sets `FRC_DETECT_LAYOUT_WEIGHTS=require`, so a missing file stops it with an error.
- `"FRC_READ_AHEAD": 2` under `env`, with `"overlap": true`: the card reads the next matches' main view while a match is in its tracker passes. For one lane
  alone on a card (the PC): 100 s from match to match instead of 143 (2026oncmp1, 23 Dec 2026), same results (two matches with and without). Several lanes on one card fill those gaps
  already. Only the reading runs ahead: decisions and the photo store keep the schedule order (`tests/test_read_ahead.py`).
  In layouts without alliance views (one camera: Hemlock, Mid-Atlantic) the early read is the whole reading, and the final track follows the decision at once.
- If the matcher's files are missing, the batch would name every match by the reader alone. The queue stops with an error instead.
