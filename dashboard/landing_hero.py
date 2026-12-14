"""Write the small data file behind the landing page's animated field (dashboard/img/landing/hero-match.json).

    python3 dashboard/landing_hero.py [--match 2026oncmp2_qm75]

Reads one published match from data/dashboard (frames.json, meta.json) and field.json, and keeps only what the
landing page draws: the field outline, six robot tracks at 5 samples a second (centimetres, with the
detected / estimated flag and speed), the frames of launches the software assigned to a robot, and the score bar's
clock and scores. Standard library only. Re-run it after the match is exported again, then commit the file.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "dashboard"
OUT = ROOT / "dashboard" / "img" / "landing" / "hero-match.json"
STEP = 6  # frames between samples (30 fps video -> 5 samples a second)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--match", default="2026oncmp2_qm75")
    a = ap.parse_args()
    field = json.loads((DATA / "field.json").read_text())
    index = json.loads((DATA / "index.json").read_text())
    frames = json.loads((DATA / a.match / "frames.json").read_text())
    meta = json.loads((DATA / a.match / "meta.json").read_text())
    entry = next(m for m in index["matches"] if m["id"] == a.match)
    event = index["events"].get(meta.get("event_key"), {})

    f0 = int(frames["tracks_f0"])
    f_end = min(int(meta["events"]["match_end"]), int(frames["tracks_f1"]))
    idx = list(range(0, f_end - f0 + 1, STEP))
    cm = lambda v: None if v is None else int(round(v * 100))
    tracks = {}
    for slot, t in frames["tracks"].items():
        tracks[slot] = {
            "team": str(meta["robots"][slot]["team"]),
            "alliance": meta["robots"][slot]["alliance"],
            "x": [cm(t["x"][i]) for i in idx],
            "y": [cm(t["y"][i]) for i in idx],
            "sp": [None if t["sp"][i] is None else round(t["sp"][i], 1) for i in idx],  # metres a second
            "status": "".join(t["status"][i] for i in idx),  # d = detected, c = estimated (robot hidden)
        }
    fields = frames["launches"]["fields"]
    col = {name: fields.index(name) for name in ("launch_frame", "slot", "target")}
    launches = [[r[col["launch_frame"]], r[col["slot"]], 1 if r[col["target"]] == "own_hub" else 0]
                for r in frames["launches"]["rows"]
                if r[col["slot"]] and f0 <= r[col["launch_frame"]] <= f_end]
    ov = frames["overlay"]
    clip = lambda rows: [r for r in rows if r[0] <= f_end + 30]
    out = {
        "match": a.match,
        "label": entry.get("tba_label") or a.match,
        "event": event.get("name") or meta.get("event_key"),
        "exported_at": meta.get("exported_at"),
        "fps": frames["fps"], "f0": f0, "step": STEP, "f_end": f_end,
        "events": meta["events"],
        "final": {k: meta["final"][k] for k in ("red_score", "blue_score", "red_fuel", "blue_fuel")},
        "field": {
            "length": field["length"], "width": field["width"], "center_x": field["center_x"],
            "zone_bounds": field["zone_bounds"], "hub": field["hub"],
            "elements": [{"kind": e["kind"], "alliance": e["alliance"], "poly": e["poly"]} for e in field["elements"]],
            "slot_color": field["style"]["slot_color"], "shapes": field["style"]["shapes"],
        },
        "tracks": tracks,
        "launches": launches,
        "overlay": {k: clip(ov[k]) for k in ("timer_s", "red_score", "blue_score", "phase")},
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, separators=(",", ":")) + "\n")
    print(f"{OUT.relative_to(ROOT)}: {OUT.stat().st_size / 1024:.0f} KB, {len(idx)} samples per robot, "
          f"{len(launches)} launches")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
