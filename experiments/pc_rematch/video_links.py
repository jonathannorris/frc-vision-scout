"""video_links.py <event> ...: on the PC. A video folder of our own for events with second videos ("<match>_v2.mp4" on the NAS, sent later by the owner's downloader because the first one could not be used):
~/frc-rematch/videos_links/<event folder>/<match>.<ext> links to the _v2 file where there is one, else to the first video, so that every match keeps its plain name. Nothing on the NAS or in R2 is renamed.
manifest_all.csv beside it, with the lines of the linked files. Use it as FRC_NAS_DIR for these events."""
import csv, os, sys
from pathlib import Path
B = Path.home() / "nas/Backup/FRC Match Tracker Data/videos_r2_2026"; D = Path.home() / "frc-rematch/videos_links"; D.mkdir(exist_ok=True); man = D / "manifest_all.csv"
rows = list(csv.DictReader(open(B / "manifest_all.csv"))); old = [r for r in csv.DictReader(open(man)) if r["event_key"] not in sys.argv[1:]] if man.exists() else []
for ev in sys.argv[1:]:
    src = next(B.glob(ev + " - *")); dst = D / src.name; dst.mkdir(exist_ok=True); own = {r["file"]: r for r in csv.DictReader(open(src / "manifest.csv"))}
    for p in dst.iterdir():
        if p.is_symlink(): p.unlink()
    first = {p.stem: p for p in src.iterdir() if p.suffix in (".mp4", ".webm", ".mkv") and p.stem.startswith(ev + "_")}; use = {m: p for m, p in first.items() if not m.endswith("_v2")}; second = {m[:-3]: p for m, p in first.items() if m.endswith("_v2")}
    use.update(second); R = {r["match_key"]: r for r in rows if r["event_key"] == ev}; proto = next(iter(R.values()))
    for m, p in sorted(use.items()):
        (dst / (m + p.suffix)).symlink_to(p); r = dict(R.get(m) or {**proto, "match_key": m}); o = own[p.name]
        if m in second: r.update(file_name=m + p.suffix, bytes=o["bytes"], duration_s=o["seconds"], fps=o["fps"], youtube_id="", youtube_title="second video", **{k: f"{o['width']}x{o['height']}" for k in r if k.startswith("res")})
        old.append(r)
    print(ev, len(use), "videos,", "second ones:", sorted(second))
t = man.with_suffix(".new")
with open(t, "w", newline="") as fh: w = csv.DictWriter(fh, list(rows[0])); w.writeheader(); w.writerows(old)
os.replace(t, man)
