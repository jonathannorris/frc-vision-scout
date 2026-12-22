# Season queue

Runs the batch pipeline over whole events, one at a time, as a background job on the SteamOS PC. Games and other jobs
always come first. Code: `src/frc_vision_scout/season_queue.py`; tests: `tests/test_season_queue.py`.

## For other sessions on the PC

It lives in `/home/deck/frc-season-queue` and runs as the user unit `frc-season-queue`.

| To | Do |
|---|---|
| see what it does | `~/frc-season-queue/ctl status` |
| pause it | `~/frc-season-queue/ctl pause "why"`, or `touch ~/frc-season-queue/PAUSE` |
| let it go on | `~/frc-season-queue/ctl resume`, or `rm ~/frc-season-queue/PAUSE` |
| stop it (until the next login or `ctl start`) | `~/frc-season-queue/ctl stop` |
| keep it off after a reboot too | `systemctl --user disable --now frc-season-queue` |

You usually need none of these:
- **Taking the GPU lock** (`mkdir /home/deck/frc-cmp-lock`) pauses it as well, its CPU steps too. If the queue holds the lock
  itself, wait (10 minutes at most) or use `pause`, which frees it within about 6 seconds.
- **A game** (`SteamLaunch` or `reaper ... AppId` in the process list) stops it within about 6 seconds.
- It also waits while the load is over 10, the NAS is away or `/home` has less than 30 GB free.

It goes on by itself when the reason is gone. A pause costs at most the stage that was running (up to about 80 seconds of work a match).

**`HALTED` in the status** means a GPU reset, hang or HIP error was seen. It does not start again until
`~/frc-season-queue/HALTED` is removed. Look at `journalctl -k` first.

## What it runs

`queue.json` lists the events in order. For each event:
1. **seed:** match.json, score bar, camera fit and detections are copied from `seed_from` when they exist there. Matches
   without them get `batch prepare` and the batch's stages up to `detect`.
2. **views:** the alliance-camera pass of every match (GPU). It comes first because a match may borrow a camera fit
   from any other match of its event.
3. **reads:** `identify`, `track_noreads`, `match` (GPU), a few matches per lock hold.
4. **final:** `match_decide` to `trim` (CPU, 2 workers), in schedule order, while the GPU rests.
5. **staged:** finished matches appear in `staged/<event>/<match>/`. Nothing is installed or published.
6. **pack:** the event's working folders become `packs/<event>.tar.gz` after `tar` has compared every file.

To add an event, append it to `events` in `queue.json` and restart the unit. Its videos must be in the NAS video tree and in
`manifest_all.csv`; its TBA files in `code/data/tba`. The queue downloads nothing.

## Settings worth knowing

- The view pass needs `FRC_DETECT_DEVICE` set: unset means CPU (about 127 s a match instead of 15). The queue sets it.
- The bumper reader's adapter and end views are opt-in in the code (`FRC_IDENTITY_ADAPTER`, `FRC_IDENTITY_ENDVIEW`); they are
  set in `queue.json`.
- If the matcher's files are missing, the batch would name every match by the reader alone. The queue stops with an error instead.
