"""r2_manifest.py: on the Mac. videos_r2_2026/manifest_all.csv in the format of the other video folder (batch prepare reads it), for every event folder there, from the downloader's records (lists/season_<event>.json)
and the folder's own manifest.csv. Only videos that are there. Written new each time."""
import csv, json, os, re
from pathlib import Path
L = Path(__file__).resolve().parent.parent / "lists"; D = Path(os.environ.get("FRC_SHARE_DIR") or Path.home() / "nas/Backup") / "FRC Match Tracker Data/videos_r2_2026"; H = "event_key match_key comp_level set_number match_number youtube_id youtube_title upload_date file_name bytes duration_s fps resolution status".split(); rows = []
for d in sorted(D.glob("20* - *")):
    ev = d.name.split(" - ")[0]; rec = {v["key"]: v for v in json.loads((L / f"season_{ev}.json").read_text())["verified"]}; own = {r["file"]: r for r in csv.DictReader(open(d / "manifest.csv"))}
    for f in sorted(own, key=lambda f: (len(f), f)):
        m = f.rsplit(".", 1)[0]; r, o = rec.get(m) or {}, own[f]; q = re.match(r"20\w+?_(qm|sf|f|qf|ef)(\d+)(?:m(\d+))?$", m)
        if not q or not (d / f).exists(): print("left out", f); continue
        lv, a, b = q.groups(); title = (r.get("description") or "").split("\n")[0]
        rows.append([ev, m, lv, 1 if lv == "qm" else a, a if lv == "qm" else b, r.get("youtube_id", ""), title, r.get("upload_date", ""), f, o["bytes"], o["seconds"], o["fps"], f"{o['width']}x{o['height']}", "done"])
t = D / ".manifest_all.csv.new"
with open(t, "w", newline="") as fh: w = csv.writer(fh); w.writerow(H); w.writerows(rows)
os.replace(t, D / "manifest_all.csv"); print(len(rows), "videos of", len({r[0] for r in rows}), "events")
