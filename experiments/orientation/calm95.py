"""calm95: experiment 95 waits (inside its one process) while the PC is busy: load 11 or more, under 3 GB of memory available, or a game running"""
import os, subprocess, time
_t = [0.]
def calm(every=5.):
    if time.time() - _t[0] < every: return
    while True:
        a = int(next(l for l in open("/proc/meminfo") if l.startswith("MemAvailable")).split()[1]) / 1e6
        g = any("SteamLaunch" in l or ("reaper" in l and "AppId" in l) for l in subprocess.run(["ps", "-eo", "args"], capture_output=True, text=True).stdout.splitlines())
        if os.getloadavg()[0] < 11 and a > 3 and not g: break
        time.sleep(15)
    _t[0] = time.time()
