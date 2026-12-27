# The home PC's share of a full re-match

A run of whole events with nothing taken from earlier runs but the match entries, the approved camera fits with their landmarks and what
was entered by hand. The program is the [season queue](../../docs/season-queue.md); this folder only sets up a second, separate one on the PC in
`~/frc-rematch`. It shares the graphics card lock with every other job there and never touches `~/frc-season-queue`.

| Where | File | Does |
|---|---|---|
| Mac | `push_code.sh <commit>` | code of that commit, TBA files and these tools to the PC; refuses while the run is going |
| Mac | `push_models.sh` | hashes of the models on the Mac, copies on the PC, comparison |
| PC | `tools/make_seeds.py` | `seeds/<event>/<match>/`: match entry, camera fit, landmarks, hand entries |
| PC | `tools/make_queue.py` | `queue.json` and `queue_page.json` from the events to run |
| PC | `tools/check.py` | everything that has to be right before the start |
| PC | `ctl` | `check`, `go <events>`, `status`, `pause`, `resume`, `stop`, `start`, `try` |
| Mac | `bring.sh <event>` | the matches finished so far (`whole`: a finished event with all its files), compared by sha256, to `work/rematch_20261223/<event>` |

Settings on the Mac (environment variables; the PC needs none, its places are in its home folder):

| Variable | Names | Default |
|---|---|---|
| `FVS_PC` | the PC, as in the ssh settings | `frc-pc` |
| `FVS_PROJECT` | the checkout that holds `data/tba` | the one the script is in |
| `FVS_WORK` | the work folder with the experiments' folders and `models/` | `data/work` of that checkout |
| `FRC_SHARE_DIR` | the NAS share that holds `FRC <year> Match Videos` and `FRC Match Tracker Data` | `~/nas/Backup` |

`plan_provincials.json` is the plan of 23 December 2026: North Bay, then the provincials with North Bay's photos of this run (`photos.sh` makes that library and lets them start).

**Which event next:** the best picture first (rule since 23 Dec 2026). Each new event gets one line when it arrives: picture size and frames a second, share of the floor in the picture and the camera's height (`fit_check.py`),
people or things in front, side views. An event with much of the floor missing runs ten matches first; names, unseen share and robots cut off are looked at before the rest.

**A new camera:** `fit_check.py` on the event's first fit before it is approved ([why](../../docs/pipeline.md)). An event with side views: `side_row.py tags` before its first match, `side_row.py field` after the first ten ([why and what then](../../docs/pipeline.md)).

**Start,** on the PC: `~/frc-rematch/ctl go 2026onosh 2026onham` (events in this order; or `go plan.json`, a list of queue entries).
It runs the check first and starts nothing when a point fails.

**Stop:** `ctl stop` ends everything of the run within seconds and keeps it off, also after a reboot. Finished matches stay in `staged/`; `ctl start` goes on with the
stage that was cut off.

**The first matches again:** `push_code.sh <commit> first`, then `ctl first <event>` once the event is finished: its first 12 matches are named again with the event's
own photos (`first_matches.py`, beside the run). Bring the event home (`whole`) only after that.

**Robots that were never on the field:** once an event is finished, look at every slot seen in less than 35 % of the match whose number was not read from
the bumper (`method` in `identities.json` other than `auto_read`): stills of both colours with `noshow_stills`, two agents who do not know each other's answer
([the rule](../../docs/pipeline.md)). Where both are certain, `tools/absent.py ~/frc-rematch entries.json` enters it and runs the match again from the tracker on
(no video, no card; `--try` works it out and replaces nothing); the version before stays in `absent/before`. Bring those matches home again.

**Photos:** the matcher starts with an empty library (`models/base_empty`); each event builds its own store. A folder `models/base_run*` made by
`make_base.py` from this run's stores may be named in the plan (`FRC_MATCHER_BASE_LIBRARY`); the check accepts no other.

`ctl try <match> ...` runs single matches in `~/frc-rematch/try`, with the same code, models and seeds, away from the run's own results.

**No second pass over one-camera matches** (Durham qm21-34 and qm36-43, all of Asheville): it lowered the confirmed names there, see docs/pipeline.md, "Open question: more photos can
lower the confirmed share". Exception (coordinator, 23 Dec 2026): matches named without any photo get it (`first.sh <event> 0`), and keep the first version wherever the second is not better. `undo_second.py <run> [match ...]` takes such a pass back: it works the first version out again and puts it in place only when the export equals the saved one.
`lost_look.py` makes the enlarged pictures of the stretches that lost "confirmed" (written for Durham's run).

## Looking at a possible no-show

On the PC, in `~/frc-rematch`, side jobs frozen meanwhile. In this order:

1. `noshow_list.py <run>`: the robots to look at.
2. `three_seen.py <event> <qm:colour> ... [out=<folder>]`: how often three robots of that colour were detected at once, and pictures of the longest such moments. At San Francisco complete
   alliances had 1,200 to 2,500 such frames and the open ones 0 to 116. Look at those moments: they were a referee's head, one robot split by a pole, or a robot of the other colour whose bumper
   the guardrail hides. It cannot tell an absent robot from one that stands hidden all match.
3. `side_median.py <event> <out.jpg> <qm,qm...>`: the side views as the median over the match; a robot that stands still stays in the picture. Without it, two robots standing in a trench were
   called missing at Central Valley.
4. `hub_look.py` and `moments.py <event> <folder> <qm:colour> ...`: the lane behind the hub, and eight whole frames.

Write down your own answer with the time, then give a second agent the pictures of 3 and 4 only, some complete alliances mixed in, without your answer and without 2. Enter with `absent.py` only
what is certain on both sides; the rest is `doubtful`.
