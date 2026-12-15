"""Draw what the pipeline recorded for a match on top of the match's own video (2D, no render).

Input is the dashboard export of one match (frames.json and meta.json from data/dashboard/<match>/) and the broadcast
video. Nothing is measured here: every mark is a number the export already holds, drawn where the export says it is.

By default only what shows whether the robots are tracked right is drawn (the owner's choice, 14 December 2026):
the robots. --launches and --table add the other two.

  robots      the tracked box in the alliance's colour: solid where the detector saw the robot in that frame, dashed
              where the tracker carried the position over a gap. A dot at the tracked point, the team number and the
              speed in ft/s above the box, and the last 1.5 s of the track behind it. Robots with no position in a
              frame are named in the corner. The box's size and its place round the tracked point are averaged
              over SMOOTH frames each side so it does not jump from frame to frame, and a dashed box takes its size
              from the detections either side of the gap; --raw-boxes draws each box exactly as exported (and a
              fixed-size stand-in where there is none). The dot and the trail are never smoothed here.
  launches    (--launches) when a robot is shooting or passing. A robot gets a second frame round its box and a word
              beside its label: SHOOTING (yellow) for a launch at its own hub, PASSING (green) for a pass, LAUNCHING
              (grey) where the export has no target. It is marked from the first to the last frame of each launch the
              export gave to it plus HOLD frames, and wherever the export's own shooting flag is set (inside a
              detected burst), where the word comes from the nearest of its launches in that burst.
              Each detected launch is also a line from where it was first seen to where it was last seen, growing
              over the launch's frames and fading after, in the same three colours. Solid with the team number when
              the export gave it to a robot; dashed when it gave it to none (two robots as likely, a human-player
              throw, a robot with no detection).
  table       under the field view, one cell per robot: fuel estimate so far with its stated range, hub launches given
              to it so far and the match's confidence grade; and one cell per alliance: the bar's fuel counter split
              into robots, human player and unattributed.

Needs only numpy and Pillow, and ffmpeg for video, so it runs on a rented machine as it is:

  data_overlay.py --data <folder with frames.json, meta.json> --video <match.mp4> --stills 620,2100,3560 --out <folder>
  data_overlay.py --data <folder> --video <match.mp4> --out-video overlay.mp4 [--small overlay_720p.mp4]

Whole videos are not for the Mac (it must not decode whole matches): stills there, the video elsewhere.
"""
from __future__ import annotations

import argparse
import csv
import json
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

W, H = 1920, 1080
FT = 3.28084
COL = dict(red=(255, 70, 70), blue=(60, 160, 255))
SLOTS = ("R1", "R2", "R3", "B1", "B2", "B3")
TRAIL = 45                      # frames of track drawn behind a robot
FADE = 12                       # frames a launch stays after it ends
SMOOTH = 7                      # frames each side a box's size and offset are averaged over (triangle weights)
HOLD = 8                        # frames a robot stays marked after one of its launches was last seen
KIND = dict(own_hub="hub", **{"pass": "pass"})          # anything else: target unknown
KCOL = dict(hub=(255, 221, 0), **{"pass": (40, 225, 120)}, unknown=(222, 226, 234))
KWORD = dict(hub="SHOOTING", **{"pass": "PASSING"}, unknown="LAUNCHING")
STRIP_Y, STRIP_H = 546, 84      # the table, over the top of the two hub views
HERE = Path(__file__).resolve().parent


def font(size: int, bold: bool = True):
    names = ["DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"]
    places = [HERE, HERE / "fonts", Path("/usr/share/fonts/truetype/dejavu"), Path("/usr/share/fonts/TTF")]
    try:
        import matplotlib
        places.append(Path(matplotlib.get_data_path()) / "fonts" / "ttf")
    except Exception:
        pass
    for p in places:
        for n in names:
            if (p / n).exists():
                return ImageFont.truetype(str(p / n), size)
    return ImageFont.load_default(size)


def at(series, frame):
    """Value of a [[frame, value], ...] step series at a frame."""
    val = None
    for f, v in series or []:
        if f > frame:
            break
        val = v
    return val


class Match:
    def __init__(self, folder: Path, smooth: bool = True, corrected: Path | None = None):
        self.fr = json.loads((folder / "frames.json").read_text())
        self.meta = json.loads((folder / "meta.json").read_text())
        self.corrected = self._take_corrected(corrected) if corrected else None
        self.f0 = int(self.fr["tracks_f0"])
        self.n = int(self.fr["frames"])
        self.fps = float(self.fr["fps"])
        self.robots = {s: self.meta["robots"][s] for s in SLOTS if s in self.meta.get("robots", {})}
        fields = self.fr["launches"]["fields"]
        self.launches = [dict(zip(fields, r)) for r in self.fr["launches"]["rows"]]
        self.launches.sort(key=lambda r: r["launch_frame"])
        self.grade = {r["slot"]: r.get("confidence") for r in self.meta.get("tables", {}).get("scouting_summary", [])}
        self.hub_launches = {s: sorted(r["launch_frame"] for r in self.launches if r["slot"] == s and r["target"] == "own_hub")
                             for s in SLOTS}
        self.ev = self.meta.get("events", {})
        self.id = self.meta.get("id", folder.name)
        self.act = {s: self._activity(s) for s in SLOTS}
        self.box = {s: self._smooth_boxes(s) for s in self.robots} if smooth else {}

    def _take_corrected(self, folder: Path) -> dict:
        """Replace each launch's target, and the shooting marks, by those of a corrected launches.csv / shooting.csv
        of the same pipeline run (the own-zone pass rule of 15 December). Every launch must be found in the table by
        its launch frame and start point, and the export's target must be the table's target_fit (an export from before the
        rule) or its target (an export that already has it): otherwise stop."""
        L = self.fr["launches"]
        fi = {k: i for i, k in enumerate(L["fields"])}
        key = lambda f, u, v: (int(f), round(float(u)), round(float(v)))
        with open(folder / "launches.csv", newline="") as fh:
            table = {key(r["launch_frame"], r["u0"], r["v0"]): r for r in csv.DictReader(fh)}
        if len(table) != len(L["rows"]):
            raise SystemExit(f"corrected table has {len(table)} launches, the export {len(L['rows'])}")
        changed = 0
        for row in L["rows"]:
            r = table.get(key(row[fi["launch_frame"]], row[fi["u0"]], row[fi["v0"]]))
            if r is None or row[fi["target"]] not in (r.get("target_fit", r["target"]), r["target"]):
                raise SystemExit(f"launch at frame {row[fi['launch_frame']]} does not match the corrected table")
            changed += r["target"] != row[fi["target"]]
            row[fi["target"]] = r["target"]
        marks = 0
        sh = folder / "shooting.csv"
        if sh.exists() and "shooting" in self.fr:
            n = int(self.fr["frames"])
            new = {s: ["0"] * n for s in self.fr["shooting"]}
            with open(sh, newline="") as fh:
                for r in csv.DictReader(fh):
                    f = int(r["frame"])
                    if r["shooting"] == "True" and r["slot"] in new and 0 <= f < n:
                        new[r["slot"]][f] = "1"
            for s, old in self.fr["shooting"].items():
                diff = sum(1 for x, y in zip(old, new[s]) if (x == "1") != (y == "1"))
                marks += diff
                if diff:
                    self.fr["shooting"][s] = "".join(new[s])
        return dict(launches_changed=changed, shooting_frames_changed=marks)

    def _smooth_boxes(self, slot):
        """Box corners per track frame as offsets from the tracked point, gaps filled from the detections either side,
        then averaged over SMOOTH frames each side. None when the robot has no box anywhere."""
        t = self.fr["tracks"].get(slot)
        if t is None:
            return None
        num = lambda k: np.array([np.nan if x is None else x for x in t[k]], float)
        u, v = num("u"), num("v")
        off = np.stack([num("b0") - u, num("b1") - v, num("b2") - u, num("b3") - v])
        ok = ~np.isnan(off).any(axis=0)
        if not ok.any():
            return None
        idx = np.arange(off.shape[1])
        w = np.concatenate([np.arange(1, SMOOTH + 2), np.arange(SMOOTH, 0, -1)]).astype(float)
        out = np.empty_like(off)
        for k in range(4):
            filled = np.interp(idx, idx[ok], off[k, ok])
            out[k] = np.convolve(np.pad(filled, SMOOTH, mode="edge"), w / w.sum(), mode="valid")
        return out

    def _activity(self, slot):
        """Per frame: None, or "hub" / "pass" / "unknown" while the export has this robot launching."""
        a = [None] * self.n
        mine = [L for L in self.launches if L["slot"] == slot]
        flag = self.fr.get("shooting", {}).get(slot, "")
        i = 0
        while i < len(flag):                      # the export's bursts: the word of the nearest launch in the burst
            if flag[i] != "1":
                i += 1
                continue
            j = i
            while j + 1 < len(flag) and flag[j + 1] == "1":
                j += 1
            inside = [L for L in mine if i <= L["launch_frame"] <= j]
            for f in range(i, min(j, self.n - 1) + 1):
                near = min(inside, key=lambda L: abs(L["launch_frame"] - f), default=None)
                a[f] = KIND.get(near["target"], "unknown") if near else "unknown"
            i = j + 1
        for L in mine:                            # each launch's own frames say what it was, over the burst's guess
            for f in range(max(0, L["launch_frame"]), min(self.n - 1, L["end_frame"] + HOLD) + 1):
                a[f] = KIND.get(L["target"], "unknown")
        return a

    def track(self, slot, frame):
        t = self.fr["tracks"].get(slot)
        i = frame - self.f0
        if t is None or i < 0 or i >= len(t["u"]) or t["u"][i] is None:
            return None
        box = [t[k][i] for k in ("b0", "b1", "b2", "b3")]
        sm = self.box.get(slot)
        if sm is not None:
            o = sm[:, i]
            box = [t["u"][i] + o[0], t["v"][i] + o[1], t["u"][i] + o[2], t["v"][i] + o[3]]
        return dict(u=t["u"][i], v=t["v"][i], box=box, sp=t["sp"][i], seen=t["status"][i] == "d" and t["b0"][i] is not None)

    def period(self, frame):
        e = self.ev
        if not e or frame < e.get("match_start", 0):
            return "before the match"
        if frame < e.get("auto_end", 0):
            return "autonomous"
        if frame < e.get("teleop_start", 0):
            return "between periods"
        if frame <= e.get("match_end", 10 ** 9):
            return "teleop"
        return "after the match"


def dashed_box(d, box, colour, width, dash=9):
    x0, y0, x1, y1 = box
    for (ax, ay, bx, by) in ((x0, y0, x1, y0), (x1, y0, x1, y1), (x1, y1, x0, y1), (x0, y1, x0, y0)):
        n = max(1, int(np.hypot(bx - ax, by - ay) // dash))
        for k in range(0, n, 2):
            a, b = k / n, min(1.0, (k + 1) / n)
            d.line((ax + (bx - ax) * a, ay + (by - ay) * a, ax + (bx - ax) * b, ay + (by - ay) * b), fill=colour, width=width)


def dashed_line(d, p, q, colour, width, dash=10):
    n = max(1, int(np.hypot(q[0] - p[0], q[1] - p[1]) // dash))
    for k in range(0, n, 2):
        a, b = k / n, min(1.0, (k + 1) / n)
        d.line((p[0] + (q[0] - p[0]) * a, p[1] + (q[1] - p[1]) * a, p[0] + (q[0] - p[0]) * b, p[1] + (q[1] - p[1]) * b),
               fill=colour, width=width)


def chip(d, xy, text, f, fill, ink=(255, 255, 255), pad=(6, 3), anchor="lb"):
    """Text on a filled rounded box; anchor lb: xy is the box's left bottom, mb: middle bottom."""
    w, h = d.textlength(text, font=f), f.size
    bw, bh = w + 2 * pad[0], h + 2 * pad[1]
    x = xy[0] - (bw / 2 if anchor[0] == "m" else 0)
    y = xy[1] - bh
    x = min(max(2, x), W - bw - 2)
    y = max(2, y)
    d.rounded_rectangle((x, y, x + bw, y + bh), radius=5, fill=fill)
    d.text((x + pad[0], y + pad[1] - 1), text, font=f, fill=ink)
    return x, y, x + bw, y + bh


def draw(img: Image.Image, m: Match, frame: int, F: dict, launches: bool = False, table: bool = False) -> None:
    d = ImageDraw.Draw(img, "RGBA")
    # ---- trails, then launches, then boxes and labels on top
    for s, r in m.robots.items():
        c = COL[r["alliance"]]
        pts = [(k, m.track(s, k)) for k in range(max(m.f0, frame - TRAIL), frame + 1)]
        pts = [(k, (p["u"], p["v"])) for k, p in pts if p]
        for (ka, a), (kb, b) in zip(pts, pts[1:]):
            d.line((*a, *b), fill=c + (int(40 + 170 * (kb - (frame - TRAIL)) / TRAIL),), width=3)
    newest = {}
    for L in m.launches:
        if L["launch_frame"] > frame:
            break
        if L["slot"] and frame <= L["end_frame"]:
            newest[L["slot"]] = L["launch_frame"]
    for L in (m.launches if launches else []):
        f0, f1 = L["launch_frame"], L["end_frame"]
        if f0 > frame:
            break
        if frame > f1 + FADE or None in (L["u0"], L["v0"], L["u1"], L["v1"]):
            continue
        p = min(1.0, (frame - f0 + 1) / max(1, f1 - f0))
        a = 255 if frame <= f1 else int(255 * (1 - (frame - f1) / FADE))
        owner = L["slot"] if L["slot"] in m.robots else None
        c = KCOL[KIND.get(L["target"], "unknown")] + (a if owner else a * 3 // 4,)
        p0, p1 = (L["u0"], L["v0"]), (L["u0"] + (L["u1"] - L["u0"]) * p, L["v0"] + (L["v1"] - L["v0"]) * p)
        d.line((*p0, *p1), fill=(0, 0, 0, a // 2), width=6 if owner else 4)
        (d.line((*p0, *p1), fill=c, width=3) if owner else dashed_line(d, p0, p1, c, 2))
        r = 6 if owner else 4
        d.ellipse((p1[0] - r, p1[1] - r, p1[0] + r, p1[1] + r), fill=c, outline=(0, 0, 0, a))
        if owner and frame <= f1 and newest.get(owner) == f0 and not newest.pop(owner) is None:
            chip(d, (p0[0], p0[1] - 8), str(m.robots[owner]["team"]), F["tiny"], COL[m.robots[owner]["alliance"]] + (220,),
                 pad=(4, 2), anchor="mb")
    placed = []
    order = sorted(((m.track(s, frame), s) for s in m.robots), key=lambda q: (q[0] is None, q[0]["v"] if q[0] else 0))
    for t, s in order:
        r = m.robots[s]
        if not t:
            continue
        c = COL[r["alliance"]]
        if None in t["box"]:                      # raw boxes: none while the position is carried over a gap, so a stand-in
            t["box"], t["seen"] = [t["u"] - 34, t["v"] - 40, t["u"] + 34, t["v"] + 12], False
        x0, y0, x1, y1 = t["box"]
        kind = m.act[s][frame] if launches and 0 <= frame < m.n else None
        if kind:                                  # a second frame round the box while it launches
            d.rectangle((x0 - 7, y0 - 7, x1 + 7, y1 + 7), outline=(0, 0, 0, 200), width=7)
            d.rectangle((x0 - 6, y0 - 6, x1 + 6, y1 + 6), outline=KCOL[kind] + (255,), width=4)
        if t["seen"]:
            d.rectangle((x0 - 1, y0 - 1, x1 + 1, y1 + 1), outline=(0, 0, 0, 150), width=5)
            d.rectangle((x0, y0, x1, y1), outline=c + (255,), width=3)
        else:
            dashed_box(d, (x0, y0, x1, y1), c + (230,), 3)
        d.ellipse((t["u"] - 5, t["v"] - 5, t["u"] + 5, t["v"] + 5), fill=c + (255,), outline=(255, 255, 255, 255), width=2)
        sp = "" if t["sp"] is None else f"{t['sp'] * FT:.0f} ft/s"
        text = f"{r['team']}  {sp}".strip()
        lw = d.textlength(text, font=F["label"]) + 12
        tw = lw + (d.textlength(KWORD[kind], font=F["small"]) + 14 if kind else 0)
        cx = (x0 + x1) / 2
        up = 11 if kind else 5
        spots = [y0 - up, y1 + up + 29] + [y0 - 5 - 30 * k for k in range(1, 5)]      # above, below, then further up
        lx = min(max(2, cx - tw / 2), W - tw - 2)
        for k, by in enumerate(spots):            # a label that would sit on another goes to the next free spot
            box = (lx, by - 28, lx + tw, by)
            if by - 28 >= 2 and not any(box[0] < q[2] and q[0] < box[2] and box[1] < q[3] and q[1] < box[3] for q in placed):
                break
        if k > 1:                                 # moved away from its box: tie it back with a line
            d.line((cx, by, cx, y0), fill=c + (255,), width=2)
        chip(d, (lx, by), text, F["label"], c + (225,))
        if kind:
            chip(d, (lx + lw + 2, by), KWORD[kind], F["small"], KCOL[kind] + (245,), ink=(0, 0, 0), pad=(6, 5))
        placed.append(box)
    # ---- the table under the field view: [alliance][robot][robot][robot] for red, then for blue
    for side, (al, x_lo, x_hi) in enumerate((("red", 0, 956), ("blue", 964, W)) if table else ()):
        slots = [s for s in m.robots if m.robots[s]["alliance"] == al]
        cw = (x_hi - x_lo) / (len(slots) + 1)
        c = COL[al]
        for k, key in enumerate([al] + slots):
            x = x_lo + k * cw
            d.rectangle((x + 2, STRIP_Y, x + cw - 2, STRIP_Y + STRIP_H), fill=(12, 14, 18, 205), outline=c + (255,), width=2)
            if key == al:
                v = at(m.fr["alliance_fuel"].get(al), frame)
                d.text((x + 12, STRIP_Y + 6), al.upper(), font=F["team"], fill=c + (255,))
                if v:
                    d.text((x + cw - 12, STRIP_Y + 6), f"{v[0]}", font=F["team"], fill=(255, 255, 255, 255), anchor="ra")
                    d.text((x + 12, STRIP_Y + 46), f"robots {v[1]} · human {v[2]}", font=F["cell"], fill=(215, 220, 228, 255))
                    d.text((x + 12, STRIP_Y + 66), f"unassigned {v[3]} · bar count", font=F["fine"],
                           fill=(160, 168, 180, 255))
                continue
            r, v = m.robots[key], at(m.fr["fuel"].get(key), frame)
            d.text((x + 12, STRIP_Y + 6), str(r["team"]), font=F["team"], fill=(255, 255, 255, 255))
            g = m.grade.get(key)
            if g and g != "-":
                d.text((x + cw - 12, STRIP_Y + 12), f"grade {g}", font=F["cell"], fill=(160, 168, 180, 255), anchor="ra")
            n_l = sum(1 for f in m.hub_launches[key] if f <= frame)
            if v:
                d.text((x + 12, STRIP_Y + 46), f"≈ {v[0]} fuel  ({v[1]}–{v[2]})", font=F["cell"], fill=(255, 221, 0, 255))
            d.text((x + 12, STRIP_Y + 66), f"{n_l} hub launches seen", font=F["fine"], fill=(160, 168, 180, 255))
    # ---- what this is, top left
    t = (frame - m.ev.get("match_start", 0)) / m.fps
    lost = [str(m.robots[s]["team"]) for s in m.robots if m.track(s, frame) is None] if m.f0 <= frame < m.f0 + len(
        m.fr["tracks"][next(iter(m.robots))]["u"]) else []
    y_lost = 82 if launches else 65
    d.rectangle((6, 6, 388, y_lost + (21 if lost else 1)), fill=(12, 14, 18, 190))
    if lost:
        d.text((14, y_lost), "no position: " + ", ".join(lost), font=F["fine"], fill=(255, 221, 0, 255))
    if launches:
        x = 14
        for word, col in (("shooting at hub", KCOL["hub"]), ("passing", KCOL["pass"]), ("target unknown", KCOL["unknown"])):
            d.rectangle((x, 68, x + 10, 78), fill=col + (255,))
            d.text((x + 15, 65), word, font=F["fine"], fill=(215, 220, 228, 255))
            x += 15 + d.textlength(word, font=F["fine"]) + 14
    d.text((14, 10), f"Vision Scout data · {m.id}", font=F["cell"], fill=(255, 255, 255, 255))
    d.text((14, 30), f"frame {frame} · {m.period(frame)}" + (f" · {t:.1f} s" if 0 <= t else ""), font=F["fine"],
           fill=(215, 220, 228, 255))
    d.text((14, 47), "solid box seen · dashed estimated · dot tracked point", font=F["fine"], fill=(160, 168, 180, 255))


def fonts() -> dict:
    return dict(label=font(20), small=font(16), tiny=font(14), team=font(30), cell=font(17, False), fine=font(14, False))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True, help="folder with the match's frames.json and meta.json")
    ap.add_argument("--video", required=True)
    ap.add_argument("--stills", default="", help="comma-separated frame numbers: write one picture each, no video")
    ap.add_argument("--out", default=".", help="folder for the stills")
    ap.add_argument("--out-video", default="")
    ap.add_argument("--launches", action="store_true", help="also mark robots while they shoot or pass, and draw the detected launches")
    ap.add_argument("--corrected", default="", help="folder with a corrected launches.csv (and shooting.csv) of the same run: "
                    "take each launch's target and the shooting marks from it instead of the export")
    ap.add_argument("--raw-boxes", action="store_true", help="draw each box exactly as exported, with no smoothing")
    ap.add_argument("--table", action="store_true", help="also draw the fuel table under the field view")
    ap.add_argument("--small", default="", help="also a 1280 x 720 copy at a bit rate that stays under 30 MB for a match")
    a = ap.parse_args()
    m, F = Match(Path(a.data), smooth=not a.raw_boxes, corrected=Path(a.corrected) if a.corrected else None), fonts()
    if m.corrected:
        print("corrected labels:", m.corrected, flush=True)
    if a.stills:
        out = Path(a.out)
        out.mkdir(parents=True, exist_ok=True)
        # the video's first frame need not be at time 0: seek to half a frame before frame f's own time, so the frame that
        # comes out is the one the pipeline (OpenCV, counting decoded frames) calls f
        t0 = float(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=start_time",
                                   "-of", "csv=p=0", a.video], capture_output=True, text=True).stdout.strip() or 0)
        for f in [int(x) for x in a.stills.split(",")]:
            raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-ss", f"{max(0.0, t0 + (f - 0.5) / m.fps):.4f}", "-i", a.video, "-frames:v", "1",
                                  "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
            img = Image.frombuffer("RGB", (W, H), raw, "raw", "RGB", 0, 1).copy()
            draw(img, m, f, F, a.launches, a.table)
            img.save(out / f"overlay_{f:05d}.png")
            print("wrote", out / f"overlay_{f:05d}.png")
        return
    fps = str(int(round(m.fps)))
    # passthrough: one picture per decoded frame, as OpenCV counts them. Without it ffmpeg repeats the first frame when
    # the video starts after time 0, and every mark is then drawn one frame early
    dec = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-i", a.video, "-fps_mode", "passthrough", "-f", "rawvideo",
                            "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
    base = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-framerate", fps,
            "-i", "-", "-i", a.video, "-map", "0:v", "-map", "1:a?", "-shortest"]
    encs = [subprocess.Popen(base + ["-c:v", "libx264", "-crf", "21", "-pix_fmt", "yuv420p", "-c:a", "copy", a.out_video],
                             stdin=subprocess.PIPE)]
    if a.small:
        encs.append(subprocess.Popen(base + ["-vf", "scale=1280:720:flags=area", "-c:v", "libx264", "-b:v", "950k", "-maxrate",
                                             "1400k", "-bufsize", "2800k", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "64k",
                                             a.small], stdin=subprocess.PIPE))
    n = 0
    while True:
        raw = dec.stdout.read(W * H * 3)
        if len(raw) < W * H * 3:
            break
        img = Image.frombuffer("RGB", (W, H), raw, "raw", "RGB", 0, 1).copy()
        draw(img, m, n, F, a.launches, a.table)
        b = img.tobytes()
        for e in encs:
            e.stdin.write(b)
        n += 1
        if n % 500 == 0:
            print(n, "frames", flush=True)
    for e in encs:
        e.stdin.close()
        e.wait()
    print(f"{n} frames -> {a.out_video}" + (f" and {a.small}" if a.small else ""))


if __name__ == "__main__":
    main()
