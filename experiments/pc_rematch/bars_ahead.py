"""bars_ahead.py <event> [workers 4] [skip 0]: on the PC, as a unit beside the queue. Precheck and score bar (batch run --until calibration) of all matches of the running event, or of a coming one, that lack them, in playing order, so that the card always finds
matches to detect. "skip" leaves the first ones to the queue itself (its own group is at work on them). Groups of 12. A game ends it at once; a start waits for 4 GB of memory. No card. The queue skips what is there."""
import os, signal, subprocess, sys, time
from pathlib import Path
A = Path.home() / "frc-rematch"; sys.path.insert(0, str(A / "code/src"))
from frc_vision_scout import season_queue as SQ  # noqa: E402
from frc_vision_scout.identity_library import order_key  # noqa: E402
ev, w, skip = sys.argv[1], (sys.argv[2:] + ["4"])[0], int((sys.argv[3:] + ["0"])[0])
q = SQ.Queue(A); q.ev = next(e for e in q.cfg["events"] if (e.get("run") or e["event"]) == ev); left = lambda: [m for m in sorted(q.matches(q.ev), key=order_key) if not q.ok(m, "overlay", "calibration")]
q.save = lambda **k: None                       # the state file is the running queue's alone
q.seed(q.ev)                                     # an event the queue has not begun: its folders, exactly as the queue lays them out (it skips what is there)
todo = left()[skip:]; print(time.strftime("%T"), len(todo), "matches without a score bar", flush=True)
for i in range(0, len(todo), 12):
    ms = [m for m in todo[i:i + 12] if not q.ok(m, "overlay", "calibration")]
    while SQ.game_running(q.cfg["game_pattern"]) or SQ.mem_available_gb() < 4: time.sleep(5)
    if not ms: continue
    p = subprocess.Popen(["nice", "-n", "12", *q.batch("run", "--identity", "--until", "calibration", "--workers", w, "--threads-per-worker", "2", "--matches", *ms)], env=q.env(False), cwd=A, start_new_session=True)
    while p.poll() is None:
        time.sleep(1); why = "a game" if SQ.game_running(q.cfg["game_pattern"]) else "memory under 1.5 GB" if SQ.mem_available_gb() < 1.5 else None
        if why: print(time.strftime("%T"), "stopped:", why, flush=True); os.killpg(p.pid, signal.SIGKILL); sys.exit(1)
    print(time.strftime("%T"), len(ms), "through,", [m for m in ms if not q.ok(m, "overlay", "calibration")], "without", flush=True)
