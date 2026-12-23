"""The overlay videos' speed changes of experiment 77 (20 December 2026) give exactly the same pictures as before.

data_overlay.py: the Draw class (memos of text widths, text bitmaps and line inks) against Pillow's ImageDraw; the
trail and launch-line drawing against the code they replaced (copied below as it was on main), on a made-up match with
gaps longer than a second, robots seen only in an alliance camera and graded names; painting in place in an rgb0
buffer; and the threaded decode / paint / encode loop against the one-thread loop, frame by frame (ffmpeg framemd5).
render.py: the trail drawing, label placement and whole-window trail points against the code they replaced, reused
frame buffers and the pre-filled bottom half against a fresh frame, and the threaded render_video against the
one-thread loop. Every comparison is exact (no tolerance). Whole matches were compared on the PC (experiment 77).
"""
from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np
import pandas as pd
from PIL import Image, ImageDraw

from frc_vision_scout import render as R

ROOT = Path(__file__).resolve().parents[1]
SYNTH = ROOT / "experiments" / "synthetic"
if str(SYNTH) not in sys.path:
    sys.path.insert(0, str(SYNTH))
import data_overlay as DO  # noqa: E402

HAVE_FFMPEG = shutil.which("ffmpeg") is not None


# ---------------------------------------------------------------------------------------------- data_overlay.py
def _ref_draw_trail(d, m, s, frame):
    """draw_trail as on main before experiment 77."""
    c = DO.COL[m.robots[s]["alliance"]]
    first = max(m.f0, frame - DO.TRAIL)
    if m.coast is not None:
        if m.unseen(s, frame):
            return
        back = next((j for j in range(frame - 1, first - 1, -1) if m.unseen(s, j)), None)
        if back is not None:
            first = back + 1
    pts = [(k, m.track(s, k)) for k in range(first, frame + 1)]
    pts = [(k, (p["u"], p["v"])) for k, p in pts if p]
    for (ka, a), (kb, b) in zip(pts, pts[1:]):
        if m.pos and (m.in_view(s, ka) or m.in_view(s, kb)):
            continue
        d.line((*a, *b), fill=c + (int(40 + 170 * (kb - (frame - DO.TRAIL)) / DO.TRAIL),), width=3)


def _ref_draw_launch_lines(d, m, frame, F, launches):
    """draw_launch_lines as on main before experiment 77."""
    newest = {}
    for L in m.launches:
        if L["launch_frame"] > frame:
            break
        if L["slot"] and frame <= L["end_frame"] and not m.unseen(L["slot"], L["launch_frame"]):
            newest[L["slot"]] = L["launch_frame"]
    for L in (m.launches if launches else []):
        f0, f1 = L["launch_frame"], L["end_frame"]
        if f0 > frame:
            break
        if frame > f1 + DO.FADE or None in (L["u0"], L["v0"], L["u1"], L["v1"]):
            continue
        p = min(1.0, (frame - f0 + 1) / max(1, f1 - f0))
        a = 255 if frame <= f1 else int(255 * (1 - (frame - f1) / DO.FADE))
        owner = L["slot"] if L["slot"] in m.robots else None
        if owner and m.unseen(owner, f0):
            owner = None
        c = DO.KCOL[DO.KIND.get(L["target"], "unknown")] + (a if owner else a * 3 // 4,)
        p0, p1 = (L["u0"], L["v0"]), (L["u0"] + (L["u1"] - L["u0"]) * p, L["v0"] + (L["v1"] - L["v0"]) * p)
        d.line((*p0, *p1), fill=(0, 0, 0, a // 2), width=6 if owner else 4)
        (d.line((*p0, *p1), fill=c, width=3) if owner else DO.dashed_line(d, p0, p1, c, 2))
        r = 6 if owner else 4
        d.ellipse((p1[0] - r, p1[1] - r, p1[0] + r, p1[1] + r), fill=c, outline=(0, 0, 0, a))
        if owner and frame <= f1 and newest.get(owner) == f0 and not newest.pop(owner) is None:
            lab, st = m.label(owner, frame)
            DO.name_chip(d, (p0[0], p0[1] - 8), lab, F["tiny"], DO.COL[m.robots[owner]["alliance"]], st, alpha=220,
                         pad=(4, 2), anchor="mb")


N_FRAMES, F0 = 150, 4


def _export(folder: Path, shift: float = 0.0, views: bool = True, swap=False) -> Path:
    """A made-up match export: six robots moving, each with a gap longer than a second (not seen), a short gap
    (estimated), "v" frames seen only in an alliance camera with their boxes, graded names, shooting flags and
    launches (owned, owned by a robot not seen, unowned, one with no end point)."""
    folder.mkdir(parents=True, exist_ok=True)
    n = N_FRAMES - F0
    tracks, shooting, fuel = {}, {}, {}
    rng = np.random.default_rng(5)
    for j, s in enumerate(DO.SLOTS):
        u = [150.0 + 280 * j + 2.3 * k + shift + 0.37 * rng.random() for k in range(n)]
        v = [140.0 + 90 * (j % 3) + 0.7 * k + 0.29 * rng.random() for k in range(n)]
        st = ["d"] * n
        for k in range(30 + 7 * j, 30 + 7 * j + 38):        # a gap of 38 frames: not seen
            st[k] = "c"
        for k in range(95, 101):                            # a short gap: estimated
            st[k] = "c"
        none = {12 + j}                                     # no position at all
        ps = list(st)
        for k in range(110 + j, 120 + j):                  # seen only in an alliance camera
            ps[k] = "v"
            st[k] = "c"
        for k in none:
            st[k] = ps[k] = "-"
        uu = [None if k in none else round(u[k], 3) for k in range(n)]
        vv = [None if k in none else round(v[k], 3) for k in range(n)]
        box = lambda k, du, dv: None if k in none or st[k] != "d" else round((u if du else v)[k] + dv, 3)
        t = dict(u=uu, v=vv, x=[None if k in none else round(1.0 + 0.8 * j + 0.01 * k + shift / 100, 4) for k in range(n)],
                 y=[None if k in none else round(1.0 + 1.9 * (j % 3) + 0.004 * k, 4) for k in range(n)],
                 sp=[None if k in none else round(0.3 + 0.05 * j + 0.01 * (k % 9), 3) for k in range(n)],
                 b0=[box(k, 1, -34) for k in range(n)], b1=[box(k, 0, -41) for k in range(n)],
                 b2=[box(k, 1, 33) for k in range(n)], b3=[box(k, 0, 11) for k in range(n)],
                 status="".join(st), id_state="".join("UPC-"[(k // 9 + j) % 4] for k in range(n)))
        if views:
            vi = [k for k in range(n) if ps[k] == "v"]
            t.update(pos_state="".join(ps), pos_view=("r" if s[0] == "R" else "b") * len(vi),
                     pos_vbox=[[300 + 40 * j, 700 + k % 5, 360 + 40 * j, 760 + k % 5] for k in vi])
        tracks[s] = t
        shooting[s] = "".join("1" if 60 <= k < 75 + j else "0" for k in range(N_FRAMES))
        fuel[s] = [[20, [1, 0, 2]], [80, [3, 2, 5]]]
    if swap:
        for key in ("u", "v", "x", "y", "sp", "b0", "b1", "b2", "b3"):
            a, b = tracks["B2"][key], tracks["B3"][key]
            a[18:30], b[18:30] = b[18:30], a[18:30]
    rows = [[50, 70, "R1", "own_hub", 300.0, 200.0, 420.0, 80.0], [52, 66, "", "pass", 900.0, 300.0, 1000.0, 120.0],
            [40, 58, "B1", "pass", 1100.0, 250.0, 1200.0, 140.0],      # B1 not seen at frame 40 -> drawn unowned
            [61, 64, "R2", "unknown", 600.0, 260.0, None, None], [62, 90, "R2", "own_hub", 610.0, 255.0, 700.0, 90.0],
            [63, 72, "B3", "own_hub", 1500.0, 240.0, 1560.0, 70.0]]
    fr = dict(id="test_qm1", frames=N_FRAMES, fps=30.0, tracks_f0=F0, tracks=tracks, shooting=shooting, fuel=fuel,
              alliance_fuel={"red": [[10, [10, 8, 2, 0]]], "blue": [[10, [8, 6, 2, 0]]]},
              launches=dict(fields=["launch_frame", "end_frame", "slot", "target", "u0", "v0", "u1", "v1"], rows=rows))
    meta = dict(id="test_qm1", field_view=[0, 0, 1920, 540], alliance_views=dict(vbox_frame=[1920, 1080]),
                events=dict(match_start=6, auto_end=40, teleop_start=45, match_end=140),
                robots={s: dict(team=[610, 2056, 1114, 4946, 2200, 1241][j], alliance="red" if s[0] == "R" else "blue")
                        for j, s in enumerate(DO.SLOTS)},
                tables=dict(scouting_summary=[dict(slot=s, confidence="B") for s in DO.SLOTS]))
    (folder / "frames.json").write_text(json.dumps(fr))
    (folder / "meta.json").write_text(json.dumps(meta))
    return folder


def _paint_both(monkeypatch, paint):
    """paint(img) with the code as it was (plain ImageDraw, the old trail and launch-line code), then as it is."""
    bg = np.random.default_rng(3).integers(0, 256, (DO.H, DO.W, 3), np.uint8)
    ref, new = Image.fromarray(bg.copy()), Image.fromarray(bg.copy())
    monkeypatch.setattr(DO, "Draw", lambda img: ImageDraw.Draw(img, "RGBA"))
    monkeypatch.setattr(DO, "draw_trail", _ref_draw_trail)
    monkeypatch.setattr(DO, "draw_launch_lines", _ref_draw_launch_lines)
    paint(ref)
    monkeypatch.undo()
    paint(new)
    return np.asarray(ref), np.asarray(new)


def test_draw_class_same_pixels_as_imagedraw():
    F = DO.fonts()
    bg = np.random.default_rng(42).integers(0, 256, (300, 600, 3), dtype=np.uint8)
    pics = []
    for make in (lambda im: ImageDraw.Draw(im, "RGBA"), DO.Draw):
        im = Image.fromarray(bg.copy(), "RGB")
        d = make(im)
        for rep in range(2):                    # the second time from the memos
            d.rectangle((10, 10, 480, 260), fill=(12, 14, 18, 205), outline=(255, 70, 70, 255), width=2)
            d.rounded_rectangle((20.3, 25.7, 210.8, 53.7), radius=5, fill=(255, 70, 70, 225))
            d.line((30.2, 180.4, 420.9, 220.1), fill=(40, 225, 120, 190), width=3)
            d.line((30.2, 190.4, 420.9, 230.1), fill=(40, 225, 120, 190), width=3, joint="curve")
            for x in (26.0, 26.5, 26.5078125, 140.99, 141.0001, -3.25):
                for y in (70.25, 70.0, 71.984375):
                    d.text((x, y), "610  14 ft/s", font=F["label"], fill=(255, 255, 255, 255))
                d.text((x, 105.5), "PASSING", font=F["small"], fill=(0, 0, 0))
                d.text((x + 200, 140.5), "≈ 3 fuel  (1–5)", font=F["cell"], fill=(255, 221, 0, 255))
                assert d.textlength("610  14 ft/s", font=F["label"]) == ImageDraw.Draw(im).textlength(
                    "610  14 ft/s", font=F["label"])
            d.text((590.5, 20), "frame 321 · teleop · 10.7 s", font=F["cell"], fill=(215, 220, 228, 255), anchor="ra")
            d.text((300.7, 290.2), "R1", font=F["tiny"], fill=(160, 168, 172, 255), anchor="mb")
            d.text((10, 280), "two\nlines", font=F["fine"], fill=(255, 255, 255, 255))
        pics.append(np.asarray(im))
    assert np.array_equal(pics[0], pics[1])


def test_trail_and_launches_same_as_before(tmp_path, monkeypatch):
    """Every frame of the made-up match, standard mode with launches and with the table, with and without the
    alliance-camera fields, the not-seen rule and graded names."""
    ex = _export(tmp_path / "a")
    F = DO.fonts()
    for kw in (dict(), dict(views=False), dict(hide_unseen=False), dict(certainty=False), dict(smooth=False)):
        m = DO.Match(ex, **kw)
        for frame in range(0, N_FRAMES, 3 if kw else 1):
            for launches, table in ((True, False), (True, True), (False, False)):
                ref, new = _paint_both(monkeypatch, lambda img: DO.draw(img, m, frame, F, launches, table))
                assert np.array_equal(ref, new), (kw, frame, launches, table)


def test_compare_mode_same_as_before(tmp_path, monkeypatch):
    a, b = _export(tmp_path / "a"), _export(tmp_path / "b", shift=0.4, swap=True)
    diffs = tmp_path / "differences.csv"
    diffs.write_text("match,slot,alliance,frame_start,frame_end,seconds,bumper_team,visual_team,judged_right,certainty,note\n"
                     "test_qm1,B2,blue,20,40,0.7,2200,1241,visual,high,a note\n")
    F = DO.fonts()
    C = DO.Compare(DO.Match(a), DO.Match(b), diffs, "test_qm1", 30.0)
    for frame in range(0, N_FRAMES, 2):
        ref, new = _paint_both(monkeypatch, lambda img: DO.draw_compare(img, C, frame, F, True))
        assert np.array_equal(ref, new), frame


def test_trail_arrays_same_as_track():
    """The lists trail_arrays makes once hold what track(), unseen() and in_view() give per frame."""
    import tempfile
    with tempfile.TemporaryDirectory() as t:
        m = DO.Match(_export(Path(t)))
        for s in DO.SLOTS:
            pts, gone, last, view = m.trail_arrays(s)
            for i in range(len(pts)):
                p = m.track(s, m.f0 + i)
                assert pts[i] == (None if p is None else (p["u"], p["v"]))
                assert gone[i] == m.unseen(s, m.f0 + i)
                assert view[i] == m.in_view(s, m.f0 + i)
                assert last[i] == max([k for k in range(i + 1) if gone[k]], default=-1)


def test_rgb0_in_place_same_as_copy(monkeypatch):
    assert DO.rgb0_inplace_ok()
    import tempfile
    with tempfile.TemporaryDirectory() as t:
        m, F = DO.Match(_export(Path(t))), DO.fonts()
        rgb = np.random.default_rng(9).integers(0, 256, (DO.H, DO.W, 3), np.uint8)
        for frame in (20, 45, 63, 112, 140):
            buf = bytearray(np.concatenate([rgb, np.full((DO.H, DO.W, 1), 255, np.uint8)], 2).tobytes())
            ref = Image.frombuffer("RGB", (DO.W, DO.H), rgb.tobytes(), "raw", "RGB", 0, 1).copy()
            DO.draw(ref, m, frame, F, True, True)
            DO.draw(DO.rgb0_image(buf), m, frame, F, True, True)
            got = np.frombuffer(bytes(buf), np.uint8).reshape(DO.H, DO.W, 4)[:, :, :3]
            assert np.array_equal(got, np.asarray(ref)), frame


def _clip(path: Path, frames: int):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                    f"testsrc2=size=1920x1080:rate=30,trim=end_frame={frames}", "-c:v", "libx264", "-preset",
                    "ultrafast", "-pix_fmt", "yuv420p", str(path)], check=True)


def test_threaded_loop_same_frames_as_one_thread(tmp_path):
    """run_frames (rgb0 and rgb24) against the one-thread loop of main: the md5 of every frame sent to the encoder."""
    if not HAVE_FFMPEG:
        return
    vid = tmp_path / "src.mp4"
    _clip(vid, 40)
    m, F = DO.Match(_export(tmp_path / "a")), DO.fonts()
    paint = lambda img, f: DO.draw(img, m, f, F, True, False)
    ref = []
    dec = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-i", str(vid), "-fps_mode", "passthrough", "-f", "rawvideo",
                            "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
    while True:                                   # the loop as it was
        raw = dec.stdout.read(DO.W * DO.H * 3)
        if len(raw) < DO.W * DO.H * 3:
            break
        img = Image.frombuffer("RGB", (DO.W, DO.H), raw, "raw", "RGB", 0, 1).copy()
        paint(img, len(ref))
        ref.append(hashlib.md5(img.tobytes()).hexdigest())
    dec.wait()
    assert len(ref) == 40
    for pix in ("rgb0", "rgb24"):
        out = tmp_path / f"{pix}.md5"
        dec = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-i", str(vid), "-fps_mode", "passthrough", "-f",
                                "rawvideo", "-pix_fmt", pix, "-"], stdout=subprocess.PIPE, bufsize=0)
        enc = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", pix, "-s",
                                f"{DO.W}x{DO.H}", "-framerate", "30", "-i", "-", "-pix_fmt", "rgb24", "-f", "framemd5",
                                str(out)], stdin=subprocess.PIPE)
        assert DO.run_frames(dec, [enc], paint, pix) == 40
        got = [ln.rsplit(",", 1)[1].strip() for ln in out.read_text().splitlines() if ln and not ln.startswith("#")]
        assert got == ref, pix


# ---------------------------------------------------------------------------------------------- render.py
def _ref_render_trail(img, pts, coasted, color, thick, roi):
    """render.draw_trail as on main before experiment 77."""
    n = len(pts)
    if n < 2:
        return
    ok = np.isfinite(pts).all(1)
    if ok.sum() < 2:
        return
    q = pts[ok]
    x0, y0, x1, y1 = roi
    x0, y0 = max(x0, int(q[:, 0].min()) - 8), max(y0, int(q[:, 1].min()) - 8)
    x1, y1 = min(x1, int(q[:, 0].max()) + 9), min(y1, int(q[:, 1].max()) + 9)
    if x1 <= x0 or y1 <= y0:
        return
    sub = img[y0:y1, x0:x1]
    off = np.array([x0, y0], float)
    for lo, hi, alpha in ((0.0, 1 / 3, 0.22), (1 / 3, 2 / 3, 0.5), (2 / 3, 1.01, 1.0)):
        segs = [k for k in range(1, n) if ok[k] and ok[k - 1] and lo <= k / (n - 1) < hi]
        if not segs:
            continue
        layer = sub.copy() if alpha < 1 else sub
        for k in segs:
            p, q = pts[k - 1] - off, pts[k] - off
            if np.hypot(*(q - p)) > 150:
                continue
            if coasted[k] or coasted[k - 1]:
                R.dashed_line(layer, p, q, color, max(1, thick - 1), dash=4, gap=4)
            else:
                cv2.line(layer, R._pt(p), R._pt(q), color, thick, cv2.LINE_AA)
        if alpha < 1:
            cv2.addWeighted(layer, alpha, sub, 1 - alpha, 0, dst=sub)


def _ref_place_labels(rects, bounds, obstacles=(), anchors=None):
    """render.place_labels as on main before experiment 77."""
    bx0, by0, bx1, by1 = bounds
    placed, out = [], []
    for i, (x, y, w, h) in enumerate(rects):
        st = h + 2
        offs = [(dx, k * st) for k in range(-4, 6) for dx in (0, -0.6 * w - 6, 0.6 * w + 6)
                if not (k > 0 and dx == 0 and k < 2)]
        if anchors is not None:
            offs.append((0, anchors[i][1] + 20 - y))
        offs.sort(key=lambda o: np.hypot(o[0], o[1] * (1.5 if o[1] > 0 else 1.0)))
        best = None
        for dx, dy in offs:
            r = (float(np.clip(x + dx, bx0, bx1 - w)), float(np.clip(y + dy, by0, by1 - h)), w, h)
            if R._free(r, placed) and R._free(r, obstacles):
                best = r
                break
        if best is None:
            for dx, dy in offs:
                r = (float(np.clip(x + dx, bx0, bx1 - w)), float(np.clip(y + dy, by0, by1 - h)), w, h)
                if R._free(r, placed):
                    best = r
                    break
        if best is None:
            best = (float(np.clip(x, bx0, bx1 - w)), float(np.clip(y, by0, by1 - h)), w, h)
        placed.append(best)
        out.append(best[:2])
    return out


def test_render_place_labels_same_as_before():
    """Random label rectangles, also at and past the bounds and wider than them (np.clip's lo > hi case)."""
    rng = np.random.default_rng(12)
    for trial in range(400):
        bounds = (0, 0, 1920, 540) if trial % 2 else (8, 560, 1050, 1040)
        n = int(rng.integers(1, 9))
        w = rng.uniform(20, 1200 if trial % 7 == 0 else 120, n)
        rects = [(float(rng.uniform(bounds[0] - 80, bounds[2] + 20)), float(rng.uniform(bounds[1] - 60, bounds[3] + 20)),
                  int(w[i]), int(rng.integers(14, 30))) for i in range(n)]
        obst = [(float(rng.uniform(bounds[0], bounds[2])), float(rng.uniform(bounds[1], bounds[3])), 32, 32)
                for _ in range(int(rng.integers(0, 7)))]
        anchors = [(r[0] + r[2] / 2, r[1] + 40) for r in rects]
        for a in (None, anchors):
            assert R.place_labels(rects, bounds, obst, a) == _ref_place_labels(rects, bounds, obst, a), trial


def _tracks(f0=100, n=150, views=True):
    rows = []
    for j, s in enumerate(R.SLOTS):
        for k in range(n):
            if k == 7 + j:
                continue                                    # a frame with no row
            coast = (k % 15) in (0, 1, 2) or 40 + 5 * j <= k < 40 + 5 * j + 36    # short gaps and one not seen
            view = views and 100 + j <= k < 110 + j
            u, v = 180.0 + j * 240.0 + 1.5 * k + 0.3 * np.sin(k), 120.0 + (j % 3) * 110.0 + 0.5 * k
            if k == 60:
                u += 400                                    # a jump: no chord
            rows.append(dict(frame=f0 + k, t=(f0 + k) / 30, slot=s, team=1000 + j, alliance="red" if s[0] == "R" else "blue",
                             x_m=2.5 + j * 2.1 + 0.03 * k, y_m=1.5 + (j % 3) * 2.0 + 0.01 * k, u_px=u, v_px=v,
                             x0=np.nan if coast else u - 35, y0=np.nan if coast else v - 45,
                             x1=np.nan if coast else u + 35, y1=np.nan if coast else v + 12,
                             speed_mps=1.5 + 0.1 * j, status="coasted" if coast or view else "detected",
                             zone="neutral_zone", pos_state="v" if view else "c" if coast else "d"))
    tr = pd.DataFrame(rows)
    return tr if views else tr.drop(columns="pos_state")


def _fuel(f0, n):
    fa = object.__new__(R.FuelArrays)
    fa.f0, fa.n = f0, n
    fa.shoot = {s: np.array([k % 7 == 0 for k in range(n)], bool) for s in R.SLOTS}
    fa.fuel = {s: np.tile(np.array([[10.0, 8.0, 12.0]]), (n, 1)) for s in R.SLOTS}
    fa.al = {al: np.tile(np.array([[25.0, 4.0, 1.0]]), (n, 1)) for al in ("red", "blue")}
    fa.false_slots = {"R2"}
    return fa


OV = dict(timer_s=75, phase="teleop", shift_num=2, shift_total=6, shift_timer_s=18, red_score=90, blue_score=84,
          red_fuel=22, red_fuel_target=100, blue_fuel=19, blue_fuel_target=100, red_arrow=True, blue_arrow=False)


def _ref_trail_slices(sa, s, sl, hide_view):
    """compose_frame's per-frame trail points as on main before experiment 77."""
    a = sa.d[s]
    pres = a["present"][sl]
    ns = a.get("not_seen")
    if ns is not None:
        pres = pres & ~ns[sl]
    uv = np.c_[a["u_px"][sl], a["v_px"][sl]]
    uv[~pres] = np.nan
    if hide_view:
        uv[a["view"][sl]] = np.nan
    xy = np.c_[a["x_m"][sl], a["y_m"][sl]]
    xy[~pres] = np.nan
    return uv, R.field_to_minimap(xy)


def _views(sa, tr):
    boxes = {s: {int(f): ("red" if s[0] == "R" else "blue", 300.0 + i, 700.0, 380.0 + i, 790.0)
                 for i, f in enumerate(tr[(tr.slot == s) & (tr.pos_state == "v")].frame)} for s in R.SLOTS}
    return R.ViewBoxes(boxes, {"red": (0, 545, 955, 1080), "blue": (965, 545, 1920, 1080)}, sa.f0, sa.n, 30.0)


def test_render_trail_points_same_as_per_frame():
    for views in (True, False):
        tr = _tracks(views=views)
        sa = R.SlotArrays(tr, 98, 252)
        for s in R.SLOTS:
            for hide in (False, True) if views else (False,):
                uv, mm = R.trail_points(sa, s, hide)
                for i in range(sa.n):
                    sl = slice(max(0, i - 60), i + 1)
                    ru, rm = _ref_trail_slices(sa, s, sl, hide)
                    assert np.array_equal(uv[sl], ru, equal_nan=True) and np.array_equal(mm[sl], rm, equal_nan=True)


def test_render_compose_same_as_before(monkeypatch):
    """compose_frame with the new trail drawing, label placement, trail points, a reused buffer and the pre-filled
    bottom half against the code as it was, on every frame; plain, graded names, fuel / shooting, views, not seen."""
    rng = np.random.default_rng(31)
    fr = rng.integers(0, 256, (1080, 1920, 3), dtype=np.uint8)
    mm = np.full((R.MM_H, R.MM_W, 3), 195, np.uint8)
    mm[::7] = 90
    bottom = R.bottom_background(mm)
    buf = np.full((R.OUT_H, R.OUT_W, 3), 7, np.uint8)
    for views in (True, False):
        tr = _tracks(views=views)
        sa = R.SlotArrays(tr, 98, 252)
        teams = R.slot_teams(tr)
        ns = R.NameStates({s: "".join("UPC-"[(k // 11 + j) % 4] for k in range(sa.n)) for j, s in enumerate(R.SLOTS)},
                          98, "test")
        vb = _views(sa, tr) if views else None
        for use_fa, use_ns in ((False, False), (True, False), (True, True)):
            fa, nm = (_fuel(98, sa.n) if use_fa else None), (ns if use_ns else None)
            for f in range(96, 254, 2):
                monkeypatch.setattr(R, "draw_trail", _ref_render_trail)
                monkeypatch.setattr(R, "place_labels", _ref_place_labels)
                monkeypatch.setattr(R, "trail_points", lambda sa_, s, hide, sl_=None: _TP(sa_, s, hide))
                ref = R.compose_frame(fr, f, sa, teams, mm, OV, fa, nm, vb)
                monkeypatch.undo()
                got = R.compose_frame(fr, f, sa, teams, mm, OV, fa, nm, vb, out=buf, bottom=bottom)
                assert got is buf and np.array_equal(ref, got), (views, use_fa, use_ns, f)


class _TP:
    """Stands in for trail_points' result in the reference: indexing by a frame's slice gives that slice's points
    worked out per frame, as before."""

    def __init__(self, sa, s, hide):
        self.sa, self.s, self.hide = sa, s, hide

    def __iter__(self):
        yield _Half(self, 0)
        yield _Half(self, 1)


class _Half:
    def __init__(self, tp, k):
        self.tp, self.k = tp, k

    def __getitem__(self, sl):
        return _ref_trail_slices(self.tp.sa, self.tp.s, sl, self.tp.hide)[self.k]


def test_render_video_threaded_same_frames(tmp_path, monkeypatch):
    """render_video (threads, reused buffers) against composing each frame in one thread: the md5 of every frame
    ffmpeg is sent."""
    if not HAVE_FFMPEG:
        return
    tr = _tracks()
    f0, f1 = 98, 160
    sa = R.SlotArrays(tr, f0, f1)
    rng = np.random.default_rng(4)
    frames = [(f, rng.integers(0, 256, (1080, 1920, 3), np.uint8)) for f in range(f0, f1 + 1)]
    mm = np.full((R.MM_H, R.MM_W, 3), 180, np.uint8)
    ns = R.NameStates({s: "C" * 20 + "P" * 20 + "U" * 30 for s in R.SLOTS}, f0, "test")
    vb = _views(sa, tr)
    ref = [hashlib.md5(R.compose_frame(fr, f, sa, R.slot_teams(tr), mm, {}, _fuel(f0, sa.n), ns, vb).tobytes()).hexdigest()
           for f, fr in frames]
    monkeypatch.setattr(R, "iter_frames", lambda m, start, stop, side_views=False: iter(frames))
    monkeypatch.setattr(R, "minimap_background", lambda: mm)
    monkeypatch.setattr(R, "overlay_rows", lambda m: {})
    fa = _fuel(f0, sa.n)
    monkeypatch.setattr(R, "FuelArrays", lambda m, a, b: fa)
    monkeypatch.setattr(R.cfg, "match_fps_fraction", lambda m: 30)
    real = subprocess.Popen
    monkeypatch.setattr(subprocess, "Popen", lambda cmd, *a, **k: real(cmd[:cmd.index("-i") + 2] + ["-f", "framemd5", cmd[-1]],
                                                                       *a, **k))
    out = tmp_path / "review.md5"
    res = R.render_video("test", tr, out, f0, f1, ns, vb)
    assert res["frames"] == len(frames)
    got = [ln.rsplit(",", 1)[1].strip() for ln in out.read_text().splitlines() if ln and not ln.startswith("#")]
    assert got == ref


# ---------------------------------------------------------------------------------------------- encoders
def test_encoder_choices():
    """auto is HEVC (hvc1, +faststart); libx264 with nothing else asked is the command used before, so its file is
    byte-identical to the old one (whole matches compared on the PC); render.py's libx264 likewise."""
    assert DO.encoder_args("libx264") == ([], ["-c:v", "libx264", "-crf", "21", "-pix_fmt", "yuv420p"])
    auto = DO.resolve_encoder("auto")
    assert auto == ("hevc_videotoolbox" if sys.platform == "darwin" and DO.encoder_works("hevc_videotoolbox") else "libx265")
    for enc in ("libx265", "hevc_videotoolbox"):
        pre, args = DO.encoder_args(enc)
        assert pre == [] and args[args.index("-c:v") + 1] == enc and args[args.index("-tag:v") + 1] == "hvc1"
        assert args[args.index("-movflags") + 1] == "+faststart"
    assert DO.encoder_args("h264_vaapi")[0] == ["-vaapi_device", DO.VAAPI_DEVICE]
    assert "hevc_vaapi" not in DO.ENCODERS
    pre, args = DO.encoder_args("libx265", threads=6)
    assert "log-level=error:pools=6" in args and args[args.index("-preset") + 1] == DO.ENC_X265_PRESET
    assert DO.encoder_args("hevc_videotoolbox", quality=55)[1][3] == "55"
    enc, pre, args = R.render_encoder_args("ffmpeg", "libx264")
    assert (enc, pre, args) == ("libx264", [], ["-c:v", "libx264", "-preset", "fast", "-crf", "23", "-threads", "4",
                                               "-pix_fmt", "yuv420p"])
    enc, pre, args = R.render_encoder_args("ffmpeg", "libx265")
    assert args[args.index("-tag:v") + 1] == "hvc1" and "log-level=error:pools=4" in args


if __name__ == "__main__":
    print("run with pytest, or data/work/exp70_low_camera_rerun_20261219/scripts/run_tests_nopytest.py")
