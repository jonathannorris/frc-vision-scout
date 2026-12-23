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
| PC | `ctl` | `check`, `go <events>`, `status`, `pause`, `resume`, `stop`, `try` |

**Start:** `ssh steammachine '~/frc-rematch/ctl go 2026onosh 2026onham'` (events in this order; or `go plan.json`, a list of queue entries).
It runs the check first and starts nothing when a point fails.

`ctl try <match> ...` runs single matches in `~/frc-rematch/try`, with the same code, models and seeds, away from the run's own results.
