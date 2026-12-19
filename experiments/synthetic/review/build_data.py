"""Build data.json for the review page (index.html): one entry per comparison video (bumper reader against visual
matcher), with the disagreement stretches that video's own panel lists, numbered exactly as the panel numbers them.

The panel's numbering comes from data_overlay.py (class Compare): the rows of the differences table for the match,
sorted by (frame_start, slot) with a stable sort, numbered from 1. The same rule is used here, on the same tables the
videos were drawn from:

  real matches       experiment 56's tables/differences.csv (one table, all 26 matches)
  simulated matches  sim_differences.py's differences.csv of each job (data/work/.../sim_compare_20261218/exports/<job>/)

Frame numbers are video frames (the comparison video has one frame per export frame), so a stretch starts at
frame_start / fps seconds into the video, fps being the video's own rate (video_probe.csv; a few Championship videos
run slightly under 30 frames a second).

Inputs, all paths relative to the repository root (defaults below):
  --videos        experiments/synthetic/VIDEOS.md: titles, events, file names and sizes, and the published counts
  --real          experiment 56's differences.csv
  --sim-exports   folder holding <job>/differences.csv for the simulated jobs
  --panel-logs    one line per video: "<match or job>|compare: ...|truth: ..." as data_overlay.py printed when it drew
                  the video (the whole-match "named differently" and "wrong by truth" figures the panel shows)
  --probe         video_probe.csv: video,r_frame_rate,start_time,duration,nb_frames,bytes (ffprobe of each bucket file)

  uv run --no-sync python experiments/synthetic/review/build_data.py

Stops with a message if any count disagrees: the table's stretch count against VIDEOS.md and against the drawing
log, and every listed frame inside the video.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
from fractions import Fraction
from pathlib import Path

BASE = "https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/"
WORK = "data/work/synth_20261212"

# simulated comparison video -> experiment 64 job whose tables drew it (VIDEOS.md's main table; render 2 where redone)
SIM_JOBS = {
    "sim_2026onbar_qm46_r1_compare_1080p.mp4": "bar_qm46_v1",
    "sim_2026ontor_qm48_r1_compare_1080p.mp4": "tor_qm48_v1",
    "sim_2026onham_qm47_r2_compare_1080p.mp4": "ham_qm47_v3",
    "sim_2026onwel_qm7_r1_compare_1080p.mp4": "wel_qm7_v1",
    "sim_2026oncmp2_qm3_r1_compare_1080p.mp4": "cmp2_qm3_v1",
    "sim_2026onwin_qm61_r1_compare_1080p.mp4": "win_qm61_v1",
    "sim_2026oncmp1_qm60_r1_compare_1080p.mp4": "cmp1_qm60_v1",
    "sim_2026oncmp_f1m1_r1_compare_1080p.mp4": "cmp_f1m1_v1",
    "sim_2026onwat_qm10_r2_compare_1080p.mp4": "wat_qm10_v2",
    "sim_2026onnob_qm2_r2_compare_1080p.mp4": "nob_qm2_v3",
    "sim_2026dal_qm45_r1_compare_1080p.mp4": "dal_qm45_v4",
    "sim_2026cmptx_sf5m1_r1_compare_1080p.mp4": "ein_sf5m1_v2",
}
EVENT_ORDER = ["Ontario provincial championship", "Championship, Daly division"]


def md_rows(text: str, heading: str) -> list[dict]:
    """The first markdown table after the heading that starts with this text, as dicts by column name."""
    lines = text.splitlines()
    i = next(n for n, ln in enumerate(lines) if ln.startswith("## " + heading))
    while not lines[i].startswith("|"):
        i += 1
    head = [c.strip() for c in lines[i].strip("|").split("|")]
    out = []
    for ln in lines[i + 2:]:
        if not ln.startswith("|"):
            break
        cells = [c.strip() for c in ln.strip().strip("|").split("|")]
        out.append(dict(zip(head, cells)))
    return out


def file_name(cell: str) -> str:
    return re.match(r"\[([^\]]+)\]", cell).group(1)


def match_sort(label: str) -> tuple:
    """Qualifications first, then playoffs and finals, by number."""
    m = re.search(r"(\d+)\s*$", label)
    level = 0 if label.startswith("Qualification") else 1 if label.startswith("Playoff") else 2
    return level, int(m.group(1)) if m else 0


def stretches(rows: list[dict], real: bool) -> list[dict]:
    rows = sorted(rows, key=lambda r: (int(r["frame_start"]), r["slot"]))       # as data_overlay.py: stable sort
    out = []
    for k, r in enumerate(rows, 1):
        s = dict(k=k, alliance=r["alliance"], slot=r["slot"], f0=int(r["frame_start"]), f1=int(r["frame_end"]),
                 s=float(r["seconds"]), bt=r["bumper_team"], vt=r["visual_team"], judged=r.get("judged_right") or "",
                 certainty=r.get("certainty") or "", note=(r.get("note") or "").strip())
        if real:
            s["vslot"] = r.get("visual_slot") or ""
            s["in_match"] = r.get("in_match_time") == "True"
        else:
            s["truth"] = r.get("truth_team") or ""
        out.append(s)
    return out


def read_csv(path: Path) -> list[dict]:
    with open(path, newline="") as fh:
        return list(csv.DictReader(fh))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--videos", default="experiments/synthetic/VIDEOS.md")
    ap.add_argument("--real", default="data/work/exp56_matcher_v2_20261218/tables/differences.csv")
    ap.add_argument("--sim-exports", default=f"{WORK}/sim_compare_20261218/exports")
    ap.add_argument("--panel-logs", default=f"{WORK}/review_ui_20261219/panel_logs.txt")
    ap.add_argument("--probe", default=f"{WORK}/review_ui_20261219/video_probe.csv")
    ap.add_argument("--out", default="experiments/synthetic/review/data.json")
    a = ap.parse_args()

    text = Path(a.videos).read_text()
    probe = {r["video"]: r for r in read_csv(Path(a.probe))}
    logs = {}
    for ln in Path(a.panel_logs).read_text().splitlines():
        key, comp, truth = (ln.split("|") + ["", ""])[:3]
        m = re.search(r"(\d+) listed stretches, ([\d.]+) robot-s", comp)
        t = re.search(r"truth ([\d.]+) robot-s \(--data side\), ([\d.]+) robot-s", truth)
        logs[key] = dict(listed=int(m.group(1)), diff_s=float(m.group(2)),
                         b_wrong=float(t.group(1)) if t else None, v_wrong=float(t.group(2)) if t else None)
    real_rows = read_csv(Path(a.real))
    problems, matches = [], []

    def video_info(name: str) -> dict:
        p = probe[name]
        fps = Fraction(p["r_frame_rate"])
        return dict(video=name, url=BASE + name, fps=[fps.numerator, fps.denominator], frames=int(p["nb_frames"]),
                    duration=float(p["duration"]), mb=round(int(p["bytes"]) / 1e6, 1))

    for r in md_rows(text, "Bumper reader against visual matcher, drawn on real match video"):
        name = file_name(r["File"])
        mid = re.match(r"overlay_(.+)_compare_1080p\.mp4", name).group(1)
        st = stretches([x for x in real_rows if x["match"] == mid], real=True)
        e = dict(key=mid, kind="real", event=r["Event"], label=r["Match"], match=mid, tag="", **video_info(name))
        lg = logs[mid]
        e.update(listed_s=round(sum(s["s"] for s in st), 1), diff_s=lg["diff_s"], stretches=st,
                 checks={w: sum(1 for s in st if s["judged"] == w) for w in ("visual", "bumper", "cannot_tell")})
        if len(st) != int(r["Stretches"]) or len(st) != lg["listed"]:
            problems.append(f"{mid}: table {len(st)}, VIDEOS.md {r['Stretches']}, drawing log {lg['listed']}")
        matches.append(e)

    for r in md_rows(text, "Simulated matches: bumper reader against visual matcher"):
        name = file_name(r["File"])
        job = SIM_JOBS[name]
        mid, tag = re.match(r"sim_(.+)_(r\w+)_compare_1080p\.mp4", name).groups()
        rows = read_csv(Path(a.sim_exports) / job / "differences.csv")
        if any(x["match"] != mid for x in rows):
            problems.append(f"{job}: differences.csv names another match than {mid}")
        st = stretches(rows, real=False)
        lg = logs[job]
        venue = re.match(r"(.+?) camera", r["Simulated match"]).group(1)
        e = dict(key=f"sim_{mid}_{tag}", kind="sim", event=f"Simulated, {venue} camera", label=r["Simulated match"],
                 match=mid, job=job, tag=tag, **video_info(name))
        e.update(listed_s=round(sum(s["s"] for s in st), 1), diff_s=lg["diff_s"], b_wrong=lg["b_wrong"],
                 v_wrong=lg["v_wrong"], stretches=st,
                 truth={w: sum(1 for s in st if s["judged"] == w) for w in ("bumper", "visual", "neither")})
        if len(st) != int(r["Listed stretches"]) or len(st) != lg["listed"]:
            problems.append(f"{job}: table {len(st)}, VIDEOS.md {r['Listed stretches']}, drawing log {lg['listed']}")
        if f"{lg['b_wrong']:.1f} s" != r["B wrong"] or f"{lg['v_wrong']:.1f} s" != r["V wrong"]:
            problems.append(f"{job}: wrong by truth {lg['b_wrong']} / {lg['v_wrong']} against VIDEOS.md "
                            f"{r['B wrong']} / {r['V wrong']}")
        matches.append(e)

    for e in matches:
        for s in e["stretches"]:
            if not 0 <= s["f0"] <= s["f1"] < e["frames"]:
                problems.append(f"{e['key']} #{s['k']}: frames {s['f0']}-{s['f1']} outside the video's {e['frames']}")
    if problems:
        raise SystemExit("not written:\n  " + "\n  ".join(problems))

    def order(e):
        ev = EVENT_ORDER.index(e["event"]) if e["event"] in EVENT_ORDER else len(EVENT_ORDER)
        return (e["kind"] != "real", ev, e["event"], match_sort(e["label"]), e["tag"])
    matches.sort(key=order)
    for i, e in enumerate(matches):
        e["order"] = i
    out = dict(note="Made by build_data.py from the comparison tables; frames are video frames.", base=BASE,
               matches=matches)
    Path(a.out).write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")) + "\n")
    n = sum(len(e["stretches"]) for e in matches)
    print(f"{a.out}: {len(matches)} videos "
          f"({sum(e['kind'] == 'real' for e in matches)} real, {sum(e['kind'] == 'sim' for e in matches)} simulated), "
          f"{n} stretches")
    for e in matches:
        extra = f" B wrong {e['b_wrong']:.1f} s, V wrong {e['v_wrong']:.1f} s" if e["kind"] == "sim" else ""
        print(f"  {e['key']:28s} {len(e['stretches']):3d} stretches {e['listed_s']:6.1f} s listed, "
              f"{e['diff_s']:6.1f} robot-s named differently{extra}")


if __name__ == "__main__":
    main()
