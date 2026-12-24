"""side_keeper.py: on the PC, as a unit. The queue's work comes first; side jobs (units of mine, best first in ORDER) fill what is left of the processor. Every 5 s: the PC busy over HIGH on average of 20 s, load over LOAD, or under MEM_LOW MB available:
the last one still running stands still (systemctl freeze); busy under LOW and more than MEM_OK MB: the first one standing still goes on. A game: all go on, so that each sees the game and ends by its own rule, as without this script."""
import os, subprocess, sys, time
from pathlib import Path
sys.path.insert(0, str(Path.home() / "frc-rematch/code/src")); from frc_vision_scout import season_queue as SQ  # noqa: E401,E402,E702
ORDER = sys.argv[1:] or ["frc-rematch-bars", "frc-rematch-floor", "frc-rematch-mrcmp", "frc-rematch-fitchain", "frc-rematch-micmp2", "frc-rematch-micmp1", "frc-rematch-fittx2"]; HIGH, LOW, MEM_LOW, MEM_OK, LOAD = 94, 80, 2800, 4200, 21
sc = lambda *a: subprocess.run(["systemctl", "--user", *a], capture_output=True, text=True).stdout.strip()
state = lambda: {u: sc("show", u, "-p", "FreezerState", "--value") for u in ORDER if sc("is-active", u) == "active"}


def cpu():
    v = [int(x) for x in open("/proc/stat").readline().split()[1:9]]
    return sum(v) - v[3] - v[4], sum(v)


hist, last = [cpu()], 0.0
while True:
    time.sleep(5); hist = (hist + [cpu()])[-5:]; s = state(); on = [u for u in ORDER if s.get(u) == "running"]; off = [u for u in ORDER if s.get(u) == "frozen"]
    if SQ.game_running(SQ.GAME_PATTERN):
        for u in off: sc("thaw", u); print(time.strftime("%T"), "a game:", u, "goes on, to end by itself", flush=True)
        time.sleep(30); continue
    busy = 100 * (hist[-1][0] - hist[0][0]) / max(1, hist[-1][1] - hist[0][1]); mb = SQ.mem_available_gb() * 1024
    if time.time() - last < 20: continue
    if on and (busy > HIGH or mb < MEM_LOW or os.getloadavg()[0] > LOAD): sc("freeze", on[-1]); print(time.strftime("%T"), f"{on[-1]} stands still: {busy:.0f} % busy, {mb:.0f} MB", flush=True); last = time.time()
    elif off and busy < LOW and mb > MEM_OK: sc("thaw", off[0]); print(time.strftime("%T"), f"{off[0]} goes on: {busy:.0f} % busy, {mb:.0f} MB", flush=True); last = time.time()
