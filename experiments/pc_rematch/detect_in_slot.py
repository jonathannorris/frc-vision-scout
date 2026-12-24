"""detect_in_slot.py <event> <stop file>: on the PC, while the queue is paused and another experiment holds the card's lock and has agreed to it: the detections of a coming event beside that work, as the queue's second stream makes them.
Works while <stop file> does not exist; ~/frc-past/ALONE (the other's word) ends the running match's process within a second and holds it off. Starts with 5 GB available, stops under 1.8 GB, for a game, for a card error. No lock is taken."""
import os, signal, subprocess, sys, time
from pathlib import Path
A = Path.home() / "frc-rematch"; ALONE = Path.home() / "frc-past/ALONE"; sys.path.insert(0, str(A / "code/src"))
from frc_vision_scout import season_queue as SQ  # noqa: E402
from frc_vision_scout.identity_library import order_key  # noqa: E402
ev, end = sys.argv[1], Path(sys.argv[2]).expanduser(); q = SQ.Queue(A); q.save = lambda **k: None; q.ev = next(e for e in q.cfg["events"] if (e.get("run") or e["event"]) == ev); q.seed(q.ev); t0 = time.strftime("%Y-%m-%d %H:%M:%S")
say = lambda *a: print(time.strftime("%T"), *a, flush=True); mb = lambda: SQ.mem_available_gb() * 1024; todo = lambda: [m for m in sorted(q.matches(q.ev), key=order_key) if q.ok(m, "overlay", "calibration") and not q.ok(m, "detect")]


def why():
    if end.exists(): return "the slot is over"
    if ALONE.exists(): return "the other work wants the card alone"
    if SQ.game_running(q.cfg["game_pattern"]): return "a game"
    if mb() < 1800: return f"{mb():.0f} MB available"
    k = subprocess.run(["journalctl", "-k", "--since", t0, "--no-pager"], capture_output=True, text=True).stdout
    if any(x in k for x in ("GPU reset", "VRAM is lost", "MES failed")): return "card error"


wait = 0.0
while not end.exists():
    w = why()
    if w == "card error": say("card error: ends"); break
    if w or mb() < 5000 or time.time() < wait or not (ms := todo()[:6]): time.sleep(3); continue
    say("detect", ms[0], len(ms), f"{mb():.0f} MB available"); e = q.env(True, {"FRC_ONE_PASS": "1" if q.cfg["one_pass"] else "0"})
    p = subprocess.Popen(["nice", "-n", "12", *q.batch("run", "--identity", "--until", "detect", "--workers", "1", "--detect-device", "cuda:0", "--matches", *ms)], env=e, cwd=A, start_new_session=True, stdout=open(A / "logs/steps_beside.log", "a"), stderr=subprocess.STDOUT)
    while p.poll() is None:
        time.sleep(0.5)
        if w := why():
            say("stopped:", w); os.killpg(p.pid, signal.SIGTERM); time.sleep(1)
            try: os.killpg(p.pid, signal.SIGKILL)
            except ProcessLookupError: pass
            p.wait(); wait = time.time() + (120 if "MB" in w else 0); break
    say(sum(q.ok(m, "detect") for m in ms), "of", len(ms), "detected")
say("ends;", len([m for m in q.matches(q.ev) if q.ok(m, "detect")]), "matches of", ev, "are detected")
