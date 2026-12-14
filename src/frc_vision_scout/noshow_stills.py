"""Stills for checking a possible no-show by eye (track_noshow.py flags an alliance "possible_no_show").

    python -m frc_vision_scout.noshow_stills <match> <red|blue> [--out DIR] [--spread 3] [--peaks 2] [--quality 88]

For one alliance of one match it cuts a small set of full-size video frames (1920x1080, the whole broadcast frame:
the wide field view on top and the two hub views below) at well-chosen moments and draws on them what the software
saw, so a person or a Claude agent can say whether all three robots of that colour were on the field:

  start      half a second after match start: robots stand on their starting lines, rarely hidden
  peak       the frames where the most robots of that colour are detected (two at least 8 s apart); if the
             detector ever saw three together, these show it
  spread     evenly through the match (quarter points by default), each moved within +-2 s to the frame with
             the most detections of that colour
  end        two seconds before the end of the match (endgame: robots go to the tower)

Drawn on each frame (top view only): every detection of the alliance's colour with confidence >= 0.30 (thin circle
and a number), and the three tracked robots of the alliance (box when detected in that frame, cross when the
position is estimated), labelled with slot, team and how the team was named (read / not read). A banner gives the
match, alliance, time since match start, frame and the number of detections of that colour. Bumper numbers are not
enlarged: the frames are full size so the numbers can be read where the video allows.

Reads data/out/<match>/ (tracks.csv, detections.csv, overlay_summary.json, identities.json) and the match video
(config.video_path: data/videos or the read-only archive named by FRC_NAS_DIR). Each frame is decoded on its own with
ffmpeg (accurate seek; no whole-video decoding). Writes JPEGs and <match>_<alliance>_stills.json (the frames, why
each was chosen, detection counts, slots and teams) into --out (default data/work/<match>/noshow_stills/).

The routine for judging the stills and recording the result is in docs/pipeline.md ("Checking a possible no-show
on stills").
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

COUNT_CONF = 0.30     # as track_noshow.COUNT_CONF: a detection that counts as a robot seen
START_OFFSET_S = 0.5
END_OFFSET_S = 2.0
PEAK_MIN_GAP_S = 8.0
SPREAD_WINDOW_S = 2.0


def pick_frames(count: dict, m_start: int, m_end: int, fps: float, n_spread: int = 3, n_peak: int = 2,
                min_gap_s: float = PEAK_MIN_GAP_S) -> list[tuple[int, str]]:
    """[(frame, reason)] sorted by frame. count: {frame: detections of the alliance's colour with confidence >=
    COUNT_CONF} (frames without detections may be missing). Reasons: start, peak, spread, end. Frames closer than
    1 s to one already chosen are skipped (except start and end, which are always kept)."""
    c = lambda f: int(count.get(f, 0))  # noqa: E731
    out: list[tuple[int, str]] = []

    def far(f, gap_s):
        return all(abs(f - g) >= gap_s * fps for g, _ in out)

    start = min(m_end, m_start + int(round(START_OFFSET_S * fps)))
    end = max(m_start, m_end - int(round(END_OFFSET_S * fps)))
    out.append((start, "start"))
    # peaks: most detections, earliest first among ties, at least min_gap_s apart (and away from start)
    inside = sorted((f for f in count if m_start <= f <= m_end), key=lambda f: (-c(f), f))
    peaks = 0
    for f in inside:
        if peaks >= n_peak or c(f) == 0:
            break
        if far(f, min_gap_s):
            out.append((f, "peak"))
            peaks += 1
    for i in range(n_spread):
        target = m_start + int(round((i + 1) * (m_end - m_start) / (n_spread + 1)))
        w = int(round(SPREAD_WINDOW_S * fps))
        cand = sorted(range(max(m_start, target - w), min(m_end, target + w) + 1), key=lambda f: (-c(f), abs(f - target)))
        f = next((f for f in cand if far(f, 1.0)), None)
        if f is not None:
            out.append((f, "spread"))
    out = [x for x in out if x[1] == "start" or abs(x[0] - end) >= fps] + [(end, "end")]
    return sorted(set(out))


def grab(video: Path, t: float, w: int = 1920, h: int = 1080):
    """one decoded frame at time t (seconds) as a BGR array; ffmpeg seeks to the keyframe and decodes forward"""
    import numpy as np

    cmd = ["ffmpeg", "-v", "error", "-threads", "1", "-ss", f"{t:.3f}", "-i", str(video), "-frames:v", "1",
           "-vf", f"scale={w}:{h}", "-f", "rawvideo", "-pix_fmt", "bgr24", "-"]
    b = subprocess.run(cmd, capture_output=True, check=True).stdout
    if len(b) < w * h * 3:
        raise RuntimeError(f"no frame decoded at {t:.3f} s")
    return np.frombuffer(b[: w * h * 3], np.uint8).reshape(h, w, 3).copy()


def _ids(out: Path) -> dict:
    try:
        return json.loads((out / "identities.json").read_text())
    except (OSError, json.JSONDecodeError):
        return {}


def make_stills(match_id: str, alliance: str, dest: Path | None = None, n_spread: int = 3, n_peak: int = 2,
                quality: int = 88) -> dict:
    import cv2
    import pandas as pd

    from . import config as cfg

    od = cfg.out_dir(match_id)
    dest = Path(dest) if dest else cfg.work_dir(match_id) / "noshow_stills"
    dest.mkdir(parents=True, exist_ok=True)
    ev = json.loads((od / "overlay_summary.json").read_text())["events"]
    m_start, m_end = int(ev["match_start"]), int(ev["match_end"])
    tr = pd.read_csv(od / "tracks.csv")
    tr = tr[tr.alliance == alliance]
    tt = tr[tr.t > 0]
    fps = float((tt.frame / tt.t).median())
    det = pd.read_csv(od / "detections.csv")
    det = det[(det.alliance == alliance) & (det.conf >= COUNT_CONF)]
    count = det.groupby("frame").size().to_dict()
    picks = pick_frames(count, m_start, m_end, fps, n_spread=n_spread, n_peak=n_peak)
    ids = _ids(od)
    slots = sorted(tr.slot.unique())
    named = {s: (ids.get(s) or {}) for s in slots}
    video = cfg.video_path(match_id)
    col = (60, 60, 255) if alliance == "red" else (255, 150, 40)
    font = cv2.FONT_HERSHEY_SIMPLEX
    manifest = {"match": match_id, "alliance": alliance, "fps": round(fps, 4), "match_start": m_start,
                "match_end": m_end, "video": video.name, "count_conf": COUNT_CONF,
                "max_detections_of_colour": int(max(count.values(), default=0)),
                "frames_with_three_or_more": int(sum(1 for f, k in count.items() if m_start <= f <= m_end and k >= 3)),
                "slots": {s: {"team": named[s].get("team"), "method": named[s].get("method"),
                              "doubtful": bool(named[s].get("doubtful")), "absent": bool(named[s].get("absent"))}
                          for s in slots},
                "stills": []}
    for k, (f, why) in enumerate(picks, 1):
        t = f / fps
        img = grab(video, t)
        dd = det[det.frame == f].sort_values("x0")
        for j, r in enumerate(dd.itertuples(), 1):
            cx, cy = int((r.x0 + r.x1) / 2), int((r.y0 + r.y1) / 2)
            rad = int(max(r.x1 - r.x0, r.y1 - r.y0) * 0.75) + 6
            cv2.circle(img, (cx, cy), rad, (255, 255, 255), 1, cv2.LINE_AA)
            cv2.putText(img, str(j), (cx + rad - 4, cy - rad + 4), font, 0.5, (255, 255, 255), 1, cv2.LINE_AA)
        for s in slots:
            row = tr[(tr.slot == s) & (tr.frame == f)]
            if row.empty or str(row.status.iloc[0]) == "absent":
                continue
            r = row.iloc[0]
            nm = named[s]
            how = ("read" if nm.get("method") in ("bumper_read", "auto_read", "override") else "not read")
            lab = f"{s} {nm.get('team') or '?'} ({how})"
            if r.status == "detected" and pd.notna(r.x0):
                cv2.rectangle(img, (int(r.x0), int(r.y0)), (int(r.x1), int(r.y1)), col, 2)
                p = (int(r.x0), max(12, int(r.y0) - 4))
            elif pd.notna(r.u_px):
                u, v = int(r.u_px), int(r.v_px)
                cv2.drawMarker(img, (u, v), col, cv2.MARKER_TILTED_CROSS, 16, 2)
                lab += " est."
                p = (u + 8, max(12, v - 8))
            else:
                continue
            cv2.putText(img, lab, p, font, 0.45, (0, 0, 0), 3, cv2.LINE_AA)
            cv2.putText(img, lab, p, font, 0.45, col, 1, cv2.LINE_AA)
        banner = (f"{match_id} {alliance}  t={t - m_start / fps:+.1f} s from match start  frame {f}  ({why})  "
                  f"{alliance} detections >= {COUNT_CONF:.2f}: {len(dd)}")
        cv2.rectangle(img, (0, 0), (1920, 26), (0, 0, 0), -1)
        cv2.putText(img, banner, (8, 18), font, 0.55, (255, 255, 255), 1, cv2.LINE_AA)
        name = f"{match_id}_{alliance}_{k}_{why}.jpg"
        cv2.imwrite(str(dest / name), img, [cv2.IMWRITE_JPEG_QUALITY, quality])
        manifest["stills"].append({"file": name, "frame": int(f), "t_from_start_s": round(t - m_start / fps, 2),
                                   "reason": why, "detections_of_colour": int(len(dd))})
    (dest / f"{match_id}_{alliance}_stills.json").write_text(json.dumps(manifest, indent=1))
    return manifest


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Full-size stills for checking a possible no-show by eye")
    ap.add_argument("match")
    ap.add_argument("alliance", choices=("red", "blue"))
    ap.add_argument("--out", type=Path, default=None)
    ap.add_argument("--spread", type=int, default=3)
    ap.add_argument("--peaks", type=int, default=2)
    ap.add_argument("--quality", type=int, default=88)
    a = ap.parse_args(argv)
    m = make_stills(a.match, a.alliance, a.out, a.spread, a.peaks, a.quality)
    print(json.dumps({k: m[k] for k in ("match", "alliance", "max_detections_of_colour", "frames_with_three_or_more")}
                     | {"stills": [s["file"] for s in m["stills"]]}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
