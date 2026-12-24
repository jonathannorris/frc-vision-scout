"""Apply the shots stage's own-zone rule to an already processed match from its tables (no video, no fits).

    python -m frc_vision_scout.shots_relabel --match 2026oncmp2_qm75            # shots tables only
    python -m frc_vision_scout.shots_relabel --match 2026oncmp2_qm75 --fuel     # and the fuel stage after it

The shots stage keeps no fit results on disk, so its classification cannot be re-run without decoding the video.
The own-zone rule (shots.own_zone_rule) is applied to the FINAL launch table and needs only that table and the
tracked robot positions, so applying it to a stored launches.csv gives the table a full re-run would give
(the rest of the stage does not read `target`). Launches after the last match frame are dropped, as shots.detect_launches
drops them (match_window.py's rule). Reads data/out/<match>/launches.csv, tracks.csv,
overlay_summary.json and shots_report.json; writes launches.csv (with target_fit / target_rule), shooting.csv,
shots_summary.csv and shots_report.json through shots.write_outputs, the same code as shots.run. The report keeps
the old detection_stats, frames, runtime_s and peak_rss_mb and gains a `relabel` record. The frame rate comes from
the old report (parameters.FPS), so the video is not opened. With --fuel the fuel stage (fuel.run) follows.
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from fractions import Fraction

import pandas as pd

from ... import config as cfg
from . import shots as S
from ...config import DEFAULT_MATCH_ID, out_dir
from ...track import load_tracks


def fps_from_report(match_id: str) -> Fraction:
    """The analysis frame rate the shots stage recorded (shots_report.json parameters.FPS); sets config's cache so
    no later stage of this process opens the video for it."""
    rep = json.loads((out_dir(match_id) / "shots_report.json").read_text())
    fps = rep.get("parameters", {}).get("FPS")
    if not fps:
        raise RuntimeError(f"{match_id}: shots_report.json has no parameters.FPS")
    fr = Fraction(fps).limit_denominator(1001)
    if float(fr) != float(fps):
        raise RuntimeError(f"{match_id}: frame rate {fps} is not a ratio with denominator <= 1001")
    cfg._FPS_CACHE[match_id] = fr
    cfg.use_match(match_id)
    return fr


def read_launch_table(match_id: str) -> pd.DataFrame:
    """launches.csv as the shots stage holds it in memory: LAUNCH_COLS order, team as a nullable integer."""
    L = pd.read_csv(out_dir(match_id) / "launches.csv")
    L["team"] = L["team"].astype("Int64")
    for c in S.LAUNCH_COLS:
        if c not in L.columns and c not in ("target_fit", "target_rule"):
            raise RuntimeError(f"{match_id}: launches.csv has no column {c}")
    return L


def relabel(match_id: str, verify: bool = True) -> dict:
    fps_from_report(match_id)
    od = out_dir(match_id)
    old = json.loads((od / "shots_report.json").read_text())
    tracks = load_tracks(match_id)
    rob = S.RobotTable(tracks)
    L0 = read_launch_table(match_id)
    # the match window, as shots.detect_launches applies it: no launch after the last match frame
    ev = json.loads((od / "overlay_summary.json").read_text())["events"]
    last = S.track_window(ev, S.video_frames(match_id))[1]
    n_late = int((L0.launch_frame > last).sum())
    L0 = L0[L0.launch_frame <= last].reset_index(drop=True)
    L0 = S.drop_stall_launches(match_id, L0, {})   # broadcast stalls (stalls.py), as detect_launches drops them
    L = S.own_zone_rule(L0, rob)[S.LAUNCH_COLS]
    rep = S.write_outputs(match_id, L, old.get("detection_stats", {}), tracks, rob,
                          frames=old.get("frames", [rob.f0, rob.f1]), verify=verify)
    rep["runtime_s"] = old.get("runtime_s")
    rep["peak_rss_mb"] = old.get("peak_rss_mb")
    changed = L.target != L0.target
    rep["relabel"] = dict(method="own_zone_rule", at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
                          launches_changed=int(changed.sum()), after_buzzer_launches_dropped=n_late,
                          note="launch table relabelled from the stored launches.csv (shots_relabel.py); "
                               "detection_stats, frames, runtime_s and peak_rss_mb are the original run's")
    (od / "shots_report.json").write_text(json.dumps(rep, indent=2, default=S._json_default))
    return rep


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--match", default=DEFAULT_MATCH_ID)
    ap.add_argument("--fuel", action="store_true", help="run the fuel stage afterwards")
    a = ap.parse_args()
    rep = relabel(a.match)
    print(f"relabel {a.match}: {rep['relabel']['launches_changed']} launches changed; {rep['launches']['by_target']}",
          flush=True)
    if a.fuel:
        from . import fuel as F

        F.run(a.match)


if __name__ == "__main__":
    main()
