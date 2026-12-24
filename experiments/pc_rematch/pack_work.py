"""pack_work.py <event> ...: on the PC, in ~/frc-rematch. data/work of events that are finished, home and released goes into one tar per event on the NAS (pictures included, which bring.sh leaves out), is read back past
the cache, compared by sha256 and by its list of files, and only then removed here. data/out, staged/ and the photo libraries stay. About 40 MB/s at most, so that the run's own reading goes on. Never overwrites a tar."""
import hashlib, json, os, shutil, subprocess, sys, tarfile, time, mmap
from pathlib import Path
R = Path.home() / "frc-rematch"; N = Path.home() / "nas/Backup/FRC Match Tracker Data/exp91_season_queue_20261221/pc_work_20261224"; N.mkdir(exist_ok=True); done = json.loads((R / "state.json").read_text())["events_done"]
for e in sys.argv[1:]:
    assert e in done, e; D = sorted(d for d in (R / "data/work").glob(e + "_*") if d.is_dir() and not d.is_symlink()); t = N / f"{e}_work.tar"; assert D and not t.exists(), (e, len(D), t)
    assert not any(p.is_symlink() for d in D for p in d.rglob("*")), "a link inside"
    F = sorted((str(p.relative_to(R / "data/work")), p.stat().st_size, p.stat().st_mtime_ns) for d in D for p in d.rglob("*") if p.is_file()); h = hashlib.sha256(); n = 0; t0 = time.time(); part = t.with_suffix(".part")
    p = subprocess.Popen(["tar", "cf", "-", "-C", str(R / "data/work"), *[d.name for d in D]], stdout=subprocess.PIPE)
    with open(part, "wb") as fh:
        while b := p.stdout.read(4 << 20):
            h.update(b); fh.write(b); n += len(b); time.sleep(max(0, n / 40e6 - (time.time() - t0)))
        fh.flush(); os.fsync(fh.fileno())
    assert p.wait() == 0, "tar failed"; h2 = hashlib.sha256(); fd = os.open(part, os.O_RDONLY | os.O_DIRECT); m = mmap.mmap(-1, 4 << 20)
    with os.fdopen(fd, "rb", 0) as fh:
        while k := fh.readinto(m): h2.update(m[:k])
    assert h.digest() == h2.digest(), "read back differs"
    with tarfile.open(part) as tf: L = sorted((x.name, x.size) for x in tf if x.isfile())
    assert L == [f[:2] for f in F], "list of files differs"
    assert F == sorted((str(p.relative_to(R / "data/work")), p.stat().st_size, p.stat().st_mtime_ns) for d in D for p in d.rglob("*") if p.is_file()), "changed meanwhile"
    part.rename(t); t.with_suffix(".sha256").write_text(f"{h.hexdigest()}  {t.name}\n")
    for d in D: shutil.rmtree(d)
    print(time.strftime("%T"), e, len(D), "matches", len(F), "files", round(n / 1e9, 2), "GB on the NAS, read back the same, removed here", flush=True)
