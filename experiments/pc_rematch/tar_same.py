"""tar_same.py <event> < lines "sha256  data/work/<match>/<file>" (the Mac's SHA256 file): on the PC. Says whether every one of those files is in the event's tar on the NAS with the same content; photos (data/work/library_match) are looked up in this folder. Reads only. Exit 0 only if all are the same."""
import hashlib, sys, tarfile
from pathlib import Path
e = sys.argv[1]; R = Path.home() / "frc-rematch"; T = Path.home() / f"nas/Backup/FRC Match Tracker Data/exp91_season_queue_20261221/pc_work_20261224/{e}_work.tar"
W = {l[66:].rstrip("\n"): l[:64] for l in sys.stdin if l[66:].startswith("data/work/")}; bad = []; lib = [p for p in W if p.startswith("data/work/library_match/")]


def sha(f):
    h = hashlib.sha256()
    while b := f.read(1 << 20): h.update(b)
    return h.hexdigest()


for p in lib:
    q = [x for x in (R / p, *(R / d / p.split("library_match/")[1] for d in ("stores", "kept_library"))) if x.exists()]
    if not any(sha(open(x, "rb")) == W[p] for x in q): bad.append(p)
left = {p[len("data/work/"):]: h for p, h in W.items() if p not in set(lib)}; same = 0
with tarfile.open(T) as t:
    for m in t:
        if m.isfile() and m.name in left: (same := same + 1) if sha(t.extractfile(m)) == left[m.name] else bad.append(m.name); left.pop(m.name)
print(e, len(W), "files:", same, "the same in the tar,", len(lib), "photo files,", len(bad), "different", bad[:5], len(left), "not in the tar", sorted(left)[:5]); sys.exit(bool(bad or left))
