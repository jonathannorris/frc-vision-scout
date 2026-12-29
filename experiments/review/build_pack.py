"""Experiment 57: data pack for the robot ID review page (index.html, style.css, app.js beside this file).

Builds, from experiment 56's files (read only):
    <out>/cases.json      one record per disputed stretch (218), in review order, one record per line
    <out>/teams.json      one record per team of an alliance that has a case, with its reference photos
    <out>/cases/<id>.jpg  one sheet per case: its crops in a grid of CELL px squares, then one wide field frame
    <out>/teams/<n>.jpg   one sheet per team: its reference photos in a grid of TCELL px squares

    python build_pack.py plan  [--out DIR]   choose frames and photos only, print counts (light; Mac or PC)
    python build_pack.py build [--out DIR] [--workers 4] [--only MATCH ...]
                                             decode the videos and cut everything (processor heavy: the PC)

Where things come from
- Cases: exp56 tables/differences.csv. The two sides build their own tracks; they are paired per frame by field
  position exactly as exp56's score56.py did (its tables/pairs_<match>.csv.gz, Hungarian, <= 0.75 m). Crops are cut
  around the bumper side's box at frames where the pair disagrees; the visual side's box at the same frame is drawn
  too when it is clearly somewhere else (IoU < 0.3 or centres more than 0.6 box apart).
- Crops are cut from the field window (shrunk to canonical size for a tall field) and
  scaled to CELL px. Frames are read sequentially (never seeked), analysis frame i = file frame i * k.
- Team photos: the site's photo library (exp56 site_library, approved by Claude agents, none by a person), without
  photos from the 26 test matches; then, for Daly teams and teams with few library photos, crops cut from the
  store seed records (exp56 store_seed: bumper reads in other matches of the same event, checked by nobody).

Case ids are <match>_<slot>_<frame_start>: stable across rebuilds, so saved answers stay on the same cases.
"""
from __future__ import annotations

import argparse
import glob
import gzip
import json
import math
import os
import re
import sys
import time
from multiprocessing import Pool

import numpy as np
import pandas as pd

CELL = 360            # case crop cell (px)
TCELL = 256           # team photo cell (px)
CASE_COLS = 3
TEAM_COLS = 4
WIDE_W = 1080         # wide frame width on the sheet (= CASE_COLS * CELL)
Q_CROP = 84
Q_TEAM = 84
MAX_PHOTOS = 12
MIN_LIB = 8           # teams with fewer usable library photos get seed crops too
FIELD_ROWS = 540
FIELD_W = 1920
IN_TOL = 0.05        # s: a crop within one analysis frame of the start or end counts as in match time
MIN_IN_MATCH_S = 1.0  # s: a stretch that crosses the start or the final buzzer needs this much inside the match (page "g")


def nas_root() -> str:
    for p in (os.environ.get("FRC_SHARE_DIR"), os.path.expanduser("~/nas/Backup")):
        if p and os.path.isdir(os.path.join(p, "FRC Match Tracker Data")):
            return p
    sys.exit("NAS not mounted (FRC_SHARE_DIR names its folder)")


ROOT = nas_root()
DATA = f"{ROOT}/FRC Match Tracker Data"
X56 = f"{DATA}/exp56_matcher_v2_20261218"
X57 = f"{DATA}/exp57_review_ui_20261218"
VIDEO_URL = "https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_{m}_compare_1080p.mp4"
EVENT_NAME = {"2026oncmp2": "Ontario provincial championship", "2026dal": "Championship, Daly division"}
SEED_MODEL = "v2_a__ckpt_step001000_raw__eeed43b1d7c0"


def local(p: str) -> str:
    """A path written on the PC or the Mac (the NAS share, "Backup", in its place there) as a path on this machine."""
    return re.sub(r"^(/home/[^/]+/nas|/Volumes)/Backup(?=/|$)", lambda _: ROOT, p)


def match_label(m: str) -> str:
    short = m.split("_", 1)[1]
    if short.startswith("qm"):
        return f"Qualification {short[2:]}"
    if short.startswith("sf"):
        return f"Playoff match {short[2:].split('m')[0]}"
    if short.startswith("f"):
        return f"Final {short.split('m')[-1]}"
    return short


def load_tracks(path: str) -> pd.DataFrame:
    T = pd.read_csv(path, usecols=["frame", "t", "slot", "team", "alliance", "x_m", "y_m", "u_px", "v_px",
                                   "x0", "y0", "x1", "y1"], low_memory=False)
    T["team"] = T.team.fillna(0).astype(int)
    return T


def box_of(row) -> tuple[float, float, float, float]:
    if pd.isna(row.x0):
        return (row.u_px - 30.0, row.v_px - 50.0, row.u_px + 30.0, row.v_px)
    return (float(row.x0), float(row.y0), float(row.x1), float(row.y1))


def iou(a, b) -> float:
    ix = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    ua = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / ua if ua > 0 else 0.0


def far_apart(a, b) -> bool:
    ca = ((a[0] + a[2]) / 2, (a[1] + a[3]) / 2)
    cb = ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2)
    size = max(a[2] - a[0], a[3] - a[1], 1.0)
    return iou(a, b) < 0.3 or math.hypot(ca[0] - cb[0], ca[1] - cb[1]) > 0.6 * size


def square_around(boxes, min_side=120, max_side=520, factor=2.0):
    """Square window (canonical px) holding the boxes plus about half a robot around them, inside the field view."""
    x0 = min(b[0] for b in boxes); y0 = min(b[1] for b in boxes)
    x1 = max(b[2] for b in boxes); y1 = max(b[3] for b in boxes)
    main = boxes[0]
    side = max(factor * max(main[2] - main[0], main[3] - main[1]), 1.25 * max(x1 - x0, y1 - y0), min_side)
    side = int(round(min(side, max_side, FIELD_ROWS)))
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    sx = int(round(min(max(cx - side / 2, 0), FIELD_W - side)))
    sy = int(round(min(max(cy - side / 2, 0), FIELD_ROWS - side)))
    return sx, sy, side


# --------------------------------------------------------------------------------------------------- case planning

def plan_cases() -> list[dict]:
    D = pd.read_csv(f"{X56}/tables/differences.csv")
    D["row"] = range(len(D))
    man = pd.read_csv(f"{X56}/tables/manifest.csv").set_index("match")
    cases = []
    for m, G in D.groupby("match", sort=False):
        meta = json.load(open(f"{X56}/out_bumper/dashboard/{m}/meta.json"))
        mj = json.load(open(f"{X56}/out_bumper/{m}/match.json"))
        ev = meta["events_t"]
        t_start, t_end = float(ev["match_start"]), float(ev["match_end"])
        B = load_tracks(f"{X56}/out_bumper/{m}/tracks.csv")
        V = load_tracks(f"{X56}/out_visual/{m}/tracks.csv")
        P = pd.read_csv(f"{X56}/tables/pairs_{m}.csv.gz")
        Bi = B.set_index(["frame", "slot"]).sort_index()
        Vi = V.set_index(["frame", "slot"]).sort_index()
        vpath = man.loc[m, "video_mac"] if os.path.exists(str(man.loc[m, "video_mac"])) else local(man.loc[m, "video_pc"])
        for _, r in G.iterrows():
            if not bool(r.in_match_time):
                continue                     # match time only (page version "f" on): no stretch outside match time
            cid = f"{m}_{r.slot}_{int(r.frame_start)}"
            s0, s1 = max(float(r.match_s_start), 0.0), min(float(r.match_s_end), t_end - t_start)
            if (s0, s1) != (float(r.match_s_start), float(r.match_s_end)) and s1 - s0 < MIN_IN_MATCH_S:
                continue                     # page "g": under 1 s left once cut at the buzzer (or the start): nothing to judge
            bad = P[(P.slot_a == r.slot) & (P.frame >= r.frame_start) & (P.frame <= r.frame_end)
                    & (P.team_a != P.team_b)
                    & (P.t >= t_start - IN_TOL) & (P.t <= t_end + IN_TOL)].sort_values("frame")   # and no frame outside it
            if bad.empty:
                continue
            frames = bad[["frame", "t", "slot_b"]].to_numpy().tolist()
            n = 4 if r.seconds < 2 else (5 if r.seconds < 8 else 6)
            n = min(n, len(frames))
            pick = sorted(set(int(round(x)) for x in np.linspace(0, len(frames) - 1, n))) if frames else []
            crops = []
            for j in pick:
                f, t, sb = int(frames[j][0]), float(frames[j][1]), frames[j][2]
                try:
                    brow = Bi.loc[(f, r.slot)]
                except KeyError:
                    continue
                if isinstance(brow, pd.DataFrame):
                    brow = brow.iloc[0]
                bb = box_of(brow)
                vb, differs = None, False
                try:
                    vrow = Vi.loc[(f, sb)]
                    if isinstance(vrow, pd.DataFrame):
                        vrow = vrow.iloc[0]
                    vb = box_of(vrow)
                    differs = far_apart(bb, vb)
                except KeyError:
                    pass
                boxes = [bb] + ([vb] if differs and vb is not None else [])
                sx, sy, side = square_around(boxes)
                if differs and vb is not None and side >= 520:     # too far for one crop: keep the robot's own crop
                    sx, sy, side = square_around([bb])
                crops.append(dict(frame=f, video_s=round(t, 2), match_s=round(t - t_start, 2),
                                  in_match=bool(t_start - IN_TOL <= t <= t_end + IN_TOL), box=[round(v, 1) for v in bb],
                                  vbox=[round(v, 1) for v in vb] if (differs and vb is not None) else None,
                                  boxes_differ=bool(differs), win=[sx, sy, side]))
            wide = crops[len(crops) // 2] if crops else None
            cases.append(dict(
                id=cid, row=int(r.row), match=m, event=m.split("_")[0], event_name=EVENT_NAME[m.split("_")[0]],
                match_label=match_label(m), alliance=r.alliance, slot=r.slot, visual_slot=r.visual_slot,
                bumper_team=None if str(r.bumper_team) == "unnamed" else int(r.bumper_team),
                visual_team=None if str(r.visual_team) == "unnamed" else int(r.visual_team),
                teams=[int(x) for x in meta["teams_schedule"][r.alliance]],
                seconds=float(r.seconds), video_s_start=float(r.video_s_start), video_s_end=float(r.video_s_end),
                match_s_start=float(r.match_s_start), match_s_end=float(r.match_s_end),
                frame_start=int(r.frame_start), frame_end=int(r.frame_end), in_match_time=bool(r.in_match_time),
                agent=dict(judged_right=r.judged_right, certainty=r.certainty,
                           note="" if pd.isna(r.note) else str(r.note), by=r.judged_by),
                video_url=VIDEO_URL.format(m=m) + f"#t={max(0.0, float(r.video_s_start) - 1.0):.1f}",
                _video=vpath, _spec=mj.get("broadcast") or {}, _step=mj.get("video_frame_step"),
                _crops=crops, _wide=wide))
    return order_cases(cases)


def order_cases(cases: list[dict]) -> list[dict]:
    """The stretches no agent could settle first, then the settled ones (only stretches in match time are planned).
    Inside each group a match's cases stay together, matches with the longest stretch first, cases longest first."""
    def group(c):
        return 0 if c["agent"]["judged_right"] == "cannot_tell" else 1
    out = []
    for g in (0, 1):
        cs = [c for c in cases if group(c) == g]
        by_m = {}
        for c in cs:
            by_m.setdefault(c["match"], []).append(c)
        ms = sorted(by_m, key=lambda m: (-max(c["seconds"] for c in by_m[m]), m))
        for m in ms:
            out += sorted(by_m[m], key=lambda c: (-c["seconds"], c["frame_start"]))
    names = {0: "unsettled", 1: "settled_by_agent"}
    for i, c in enumerate(out):
        c["order"] = i + 1
        c["group"] = names[group(c)]
    return out


# --------------------------------------------------------------------------------------------------- team planning

TEST_MATCHES = None


def test_matches() -> set[str]:
    global TEST_MATCHES
    if TEST_MATCHES is None:
        TEST_MATCHES = set(pd.read_csv(f"{X56}/tables/manifest.csv").match)
    return TEST_MATCHES


def library_photos() -> dict[int, list[dict]]:
    lib: dict[int, list[dict]] = {}
    for f in sorted(glob.glob(f"{X56}/site_library/*.json")):
        if f.endswith("index.json"):
            continue
        j = json.load(open(f))
        for t in j["teams"]:
            for p in t["photos"]:
                if p.get("match") in test_matches():
                    continue           # never show a photo cut from a match under review
                if p.get("status") != "approved":
                    continue
                path = f"{X56}/site_library/{p['img']}"
                if not os.path.exists(path):
                    continue
                lib.setdefault(int(t["team"]), []).append(dict(
                    kind="site", path=path, event=j["event"], match=p.get("match"), w=int(p.get("w") or 0),
                    label="site library, checked by Claude"))
    return lib


def seed_records(event: str) -> pd.DataFrame:
    rows = []
    for f in sorted(glob.glob(f"{X56}/store_seed/{event}/{SEED_MODEL}/matches/*.csv.gz")):
        S = pd.read_csv(f)
        meta = json.load(open(f[:-7] + ".json"))
        S["seeded_from"] = local(meta["seeded_from"])
        rows.append(S)
    S = pd.concat(rows, ignore_index=True)
    return S[~S.match.isin(test_matches())]


def video_of(m: str, seeded_from: str) -> str | None:
    ev = m.split("_")[0]
    for f in sorted(glob.glob(f"{ROOT}/FRC 2026 Match Videos/{ev} - */{m}.*")):
        if f.endswith((".mp4", ".webm", ".mkv", ".mov")):
            return f
    return None


def plan_teams(cases: list[dict]) -> list[dict]:
    need: dict[int, str] = {}
    for c in cases:
        for t in c["teams"]:
            need.setdefault(t, c["event"])
    lib = library_photos()
    # 1. library photos per team, and how many seed crops each team still wants
    plan = {}
    for team, ev in sorted(need.items()):
        L = sorted(lib.get(team, []), key=lambda p: (p["event"] != ev, -p["w"], p["path"]))
        per_m: dict[str, int] = {}
        chosen = []
        for p in L:     # at most 3 photos per match so the scroller is not twelve near-identical frames
            if per_m.get(p["match"], 0) >= 3:
                continue
            per_m[p["match"]] = per_m.get(p["match"], 0) + 1
            chosen.append(p)
        if ev == "2026dal":
            chosen = chosen[:4]          # Ontario library photos of a Championship robot: a few, labelled
            want = MAX_PHOTOS - len(chosen)
        else:
            chosen = chosen[:MAX_PHOTOS]
            want = MAX_PHOTOS - len(chosen) if len(chosen) < MIN_LIB else 0
        plan[team] = dict(ev=ev, chosen=chosen, want=want)
    # 2. seed candidates, reading each seeded match's tracks once
    cand: dict[int, list] = {}
    for ev in sorted(set(need.values())):
        teams_ev = [t for t, p in plan.items() if p["ev"] == ev and p["want"]]
        if not teams_ev:
            continue
        S = seed_records(ev)
        S = S[S.team.isin(teams_ev)]
        for m, g in S.groupby("match"):
            src = g.seeded_from.iloc[0]
            vid = video_of(m, src)
            if vid is None:
                continue
            try:
                T = load_tracks(f"{src}/tracks.csv")
                mj = json.load(open(f"{src}/match.json"))
            except OSError:
                continue
            T = T[T.frame.isin(set(g.frame))]
            byf = {f: x for f, x in T.groupby("frame")}
            for _, s in g.iterrows():
                fr = byf.get(s.frame)
                if fr is None:
                    continue
                me = fr[fr.slot == s.slot0]
                if me.empty or pd.isna(me.x0.iloc[0]):
                    continue
                others = fr[fr.slot != s.slot0]
                gap = float(np.min(np.hypot(others.x_m - s.x_m, others.y_m - s.y_m))) if len(others) else 9.0
                if gap < 1.2:
                    continue            # another robot too close: the crop would show two
                bb = box_of(me.iloc[0])
                cand.setdefault(int(s.team), []).append(dict(
                    kind="seed", match=m, frame=int(s.frame), box=list(bb), gap=gap,
                    area=(bb[2] - bb[0]) * (bb[3] - bb[1]), event=ev, video=vid,
                    spec=mj.get("broadcast") or {}, step=mj.get("video_frame_step"),
                    label="from bumper reads in other matches, unchecked"))
    # 3. the largest boxes, spread over the matches (an even share each) and at least 3 s apart in one match
    teams = []
    for team, p in plan.items():
        seed = []
        per_m: dict[str, list] = {}
        C = cand.get(team, [])
        cap = max(2, math.ceil(p["want"] / max(1, len({c["match"] for c in C}))))
        for c in sorted(C, key=lambda c: -c["area"]):
            if len(seed) >= p["want"]:
                break
            got = per_m.setdefault(c["match"], [])
            if len(got) >= cap or any(abs(c["frame"] - f) < 90 for f in got):
                continue
            got.append(c["frame"])
            seed.append(c)
        photos = (seed + p["chosen"]) if p["ev"] == "2026dal" else (p["chosen"] + seed)
        teams.append(dict(team=team, event=p["ev"], _photos=photos[:MAX_PHOTOS]))
    return teams


# --------------------------------------------------------------------------------------------------- image work

def frame_step(video: str, step) -> int:
    import cv2
    if step:
        return int(step)
    cap = cv2.VideoCapture(video)
    fps = cap.get(cv2.CAP_PROP_FPS)
    cap.release()
    return 1 if fps <= 45.0 else max(1, round(fps / 30.0))


def read_frames(video: str, step, frames: list[int]) -> dict[int, np.ndarray]:
    """Analysis frames -> decoded file frames, reading sequentially (as the pipeline's iter_frames does)."""
    import cv2
    k = frame_step(video, step)
    want = sorted(set(int(f) * k for f in frames))
    out = {}
    cap = cv2.VideoCapture(video)
    i, w = 0, 0
    while w < len(want):
        if not cap.grab():
            break
        if i == want[w]:
            ok, img = cap.retrieve()
            if ok:
                out[i // k] = img
            w += 1
        i += 1
    cap.release()
    return out


def field_window(img: np.ndarray, spec: dict) -> np.ndarray:
    if spec.get("field_tall"):
        from frc_vision_scout.layout import normalise, spec_from

        return normalise(img, spec_from(spec))[:FIELD_ROWS]
    y0 = int(spec.get("field_y0", 0) or 0)
    return img[y0:y0 + FIELD_ROWS, :FIELD_W]


def brackets(img, box, scale, off, col, thick=2):
    """Corner brackets just outside a box (canonical px -> this image via scale and offset)."""
    import cv2
    x0 = int((box[0] - off[0]) * scale) - 4; y0 = int((box[1] - off[1]) * scale) - 4
    x1 = int((box[2] - off[0]) * scale) + 4; y1 = int((box[3] - off[1]) * scale) + 4
    L = max(8, int(0.28 * min(x1 - x0, y1 - y0)))
    for (ax, ay, dx, dy) in ((x0, y0, 1, 1), (x1, y0, -1, 1), (x0, y1, 1, -1), (x1, y1, -1, -1)):
        for c, t in (((0, 0, 0), thick + 2), (col, thick)):
            cv2.line(img, (ax, ay), (ax + dx * L, ay), c, t, cv2.LINE_AA)
            cv2.line(img, (ax, ay), (ax, ay + dy * L), c, t, cv2.LINE_AA)


ROBOT_COL = (255, 255, 255)      # the robot in question (bumper side's box): white brackets
VIS_COL = (255, 120, 255)        # the visual side's box when it is elsewhere: pink brackets


def cut_case_sheet(c: dict, frames: dict[int, np.ndarray], out_dir: str) -> dict:
    import cv2
    spec = c["_spec"]
    cells, meta = [], []
    for cr in c["_crops"]:
        img = frames.get(cr["frame"])
        if img is None:
            continue
        fw = field_window(img, spec)
        sx, sy, side = cr["win"]
        sub = fw[sy:sy + side, sx:sx + side]
        if sub.shape[0] != side or sub.shape[1] != side:
            continue
        interp = cv2.INTER_CUBIC if side < CELL else cv2.INTER_AREA
        z = cv2.resize(sub, (CELL, CELL), interpolation=interp)
        sc = CELL / side
        if cr["vbox"]:
            brackets(z, cr["vbox"], sc, (sx, sy), VIS_COL)
        brackets(z, cr["box"], sc, (sx, sy), ROBOT_COL)
        cells.append(z)
        meta.append(dict(frame=cr["frame"], video_s=cr["video_s"], match_s=cr["match_s"], in_match=cr["in_match"],
                         boxes_differ=cr["boxes_differ"], native_px=side))
    wide_meta = None
    rows = math.ceil(len(cells) / CASE_COLS)
    wide_h = int(round(WIDE_W * FIELD_ROWS / FIELD_W))
    sheet = np.full((rows * CELL + wide_h, CASE_COLS * CELL, 3), 24, np.uint8)
    for i, z in enumerate(cells):
        r, q = divmod(i, CASE_COLS)
        sheet[r * CELL:(r + 1) * CELL, q * CELL:(q + 1) * CELL] = z
        meta[i].update(x=q * CELL, y=r * CELL, w=CELL, h=CELL)
    wc = c["_wide"]
    if wc is not None and frames.get(wc["frame"]) is not None:
        fw = field_window(frames[wc["frame"]], spec).copy()
        sc = WIDE_W / FIELD_W
        wimg = cv2.resize(fw, (WIDE_W, wide_h), interpolation=cv2.INTER_AREA)
        if wc["vbox"]:
            brackets(wimg, wc["vbox"], sc, (0, 0), VIS_COL, 2)
        brackets(wimg, wc["box"], sc, (0, 0), ROBOT_COL, 2)
        # a ring around the robot so it is easy to find on a phone-sized frame
        bx = ((wc["box"][0] + wc["box"][2]) / 2 * sc, (wc["box"][1] + wc["box"][3]) / 2 * sc)
        rad = int(max(wc["box"][2] - wc["box"][0], wc["box"][3] - wc["box"][1]) * sc * 1.3 + 14)
        cv2.circle(wimg, (int(bx[0]), int(bx[1])), rad, (0, 0, 0), 4, cv2.LINE_AA)
        cv2.circle(wimg, (int(bx[0]), int(bx[1])), rad, (0, 230, 255), 2, cv2.LINE_AA)
        y = rows * CELL
        sheet[y:y + wide_h] = wimg
        wide_meta = dict(x=0, y=y, w=WIDE_W, h=wide_h, frame=wc["frame"], video_s=wc["video_s"],
                         match_s=wc["match_s"], in_match=wc["in_match"], boxes_differ=wc["boxes_differ"])
    else:
        sheet = sheet[:rows * CELL]
    if not cells:
        return dict(sheet=None, crops=[], wide=None, sheet_w=0, sheet_h=0)
    name = f"cases/{c['id']}.jpg"
    cv2.imwrite(os.path.join(out_dir, name), sheet, [cv2.IMWRITE_JPEG_QUALITY, Q_CROP, cv2.IMWRITE_JPEG_OPTIMIZE, 1])
    return dict(sheet=name, crops=meta, wide=wide_meta, sheet_w=int(sheet.shape[1]), sheet_h=int(sheet.shape[0]))


def seed_cell(p: dict, img: np.ndarray) -> np.ndarray | None:
    import cv2
    fw = field_window(img, p["spec"])
    b = p["box"]
    side = int(round(max(1.5 * max(b[2] - b[0], b[3] - b[1]), 64)))
    side = min(side, FIELD_ROWS)
    cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
    sx = int(round(min(max(cx - side / 2, 0), FIELD_W - side)))
    sy = int(round(min(max(cy - side / 2, 0), FIELD_ROWS - side)))
    sub = fw[sy:sy + side, sx:sx + side]
    if sub.shape[:2] != (side, side):
        return None
    return cv2.resize(sub, (TCELL, TCELL), interpolation=cv2.INTER_CUBIC if side < TCELL else cv2.INTER_AREA)


def job_match(args):
    """Worker: one video. Cuts every case sheet of a test match and every seed photo from that video."""
    video, step, case_list, seed_list, out_dir = args
    t0 = time.time()
    frames_needed = [cr["frame"] for c in case_list for cr in c["_crops"]] + [p["frame"] for p in seed_list]
    frames = read_frames(video, step, frames_needed)
    res_cases = {c["id"]: cut_case_sheet(c, frames, out_dir) for c in case_list}
    res_seeds = {}
    for p in seed_list:
        img = frames.get(p["frame"])
        if img is not None:
            z = seed_cell(p, img)
            if z is not None:
                res_seeds[(p["match"], p["frame"], tuple(p["box"]))] = z
    print(f"{os.path.basename(video)}: {len(case_list)} cases, {len(res_seeds)}/{len(seed_list)} seed photos, "
          f"{time.time() - t0:.0f} s", flush=True)
    return res_cases, res_seeds


def team_sheet(t: dict, seeds: dict, out_dir: str) -> dict:
    import cv2
    cells, meta = [], []
    for p in t["_photos"]:
        if p["kind"] == "site":
            img = cv2.imread(p["path"])
            if img is None:
                continue
            h, w = img.shape[:2]
            s = min(h, w)
            img = img[(h - s) // 2:(h - s) // 2 + s, (w - s) // 2:(w - s) // 2 + s]
            z = cv2.resize(img, (TCELL, TCELL), interpolation=cv2.INTER_CUBIC if s < TCELL else cv2.INTER_AREA)
            native = s
        else:
            z = seeds.get((p["match"], p["frame"], tuple(p["box"])))
            if z is None:
                continue
            native = int(round(max(1.5 * max(p["box"][2] - p["box"][0], p["box"][3] - p["box"][1]), 64)))
        cells.append(z)
        meta.append(dict(source=p["kind"], label=p["label"], event=p["event"], match=p["match"], native_px=native))
    if not cells:
        return dict(team=t["team"], event=t["event"], sheet=None, photos=[])
    rows = math.ceil(len(cells) / TEAM_COLS)
    cols = min(TEAM_COLS, len(cells))
    sheet = np.full((rows * TCELL, cols * TCELL, 3), 24, np.uint8)
    for i, z in enumerate(cells):
        r, q = divmod(i, TEAM_COLS)
        sheet[r * TCELL:(r + 1) * TCELL, q * TCELL:(q + 1) * TCELL] = z
        meta[i].update(x=q * TCELL, y=r * TCELL, w=TCELL, h=TCELL)
    name = f"teams/{t['team']}.jpg"
    cv2.imwrite(os.path.join(out_dir, name), sheet, [cv2.IMWRITE_JPEG_QUALITY, Q_TEAM, cv2.IMWRITE_JPEG_OPTIMIZE, 1])
    return dict(team=t["team"], event=t["event"], sheet=name, sheet_w=int(sheet.shape[1]),
                sheet_h=int(sheet.shape[0]), photos=meta)


def write_lines(path: str, recs: list[dict]):
    with open(path, "w") as f:
        f.write("[\n" + ",\n".join(json.dumps(r, separators=(",", ":")) for r in recs) + "\n]\n")


def attach_auto(out_cases: list[dict], table: str) -> int:
    """Copy the photo filter's software verdict (tables/photo_filter.csv, from data/work/exp57.../f2_filter.py) onto
    each crop as crop["auto"]; crops, frames and order are not changed. Returns how many crops got one."""
    if not os.path.exists(table):
        return 0
    t = pd.read_csv(table)
    by = {(r.case_id, int(r.frame)): r for r in t.itertuples()}
    n = 0
    for c in out_cases:
        for x in c.get("crops") or []:
            r = by.get((c["id"], int(x["frame"])))
            if r is None or not isinstance(r.verdict, str) or not r.verdict:
                continue
            x["auto"] = dict(verdict=r.verdict, p=round(float(r.p), 3), hide=str(r.hidden) == "yes",
                             by="gemini-decision-2")
            n += 1
    return n


def drop_all_flagged(out_cases: list[dict]) -> list[dict]:
    """Page "g": a case needs at least one photo the software filter does not flag (crop.auto.hide). Cases whose every
    photo is flagged are left out and the rest renumbered in the same order. Owner answers are not known here: in the
    live pack (data/work/exp57.../f4_set_aside.py) such cases the owner already answered or marked stay in the queue."""
    keep, gone = [], []
    for c in out_cases:
        cr = c.get("crops") or []
        (gone if cr and all((x.get("auto") or {}).get("hide") is True for x in cr) else keep).append(c)
    for i, c in enumerate(keep):
        c["order"] = i + 1
    if gone:
        print("left out, software found no robot in any photo:", [c["id"] for c in gone], flush=True)
    return keep


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["plan", "build"])
    ap.add_argument("--out", default=f"{X57}/pack")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--only", nargs="*", default=None, help="test matches to cut (cases of others are left out)")
    ap.add_argument("--no-teams", action="store_true")
    a = ap.parse_args()
    cases = plan_cases()
    if a.only:
        cases = [c for c in cases if c["match"] in a.only]
    teams = [] if a.no_teams else plan_teams(cases)
    groups = pd.Series([c["group"] for c in cases]).value_counts().to_dict()
    n_photos = {t["team"]: len(t["_photos"]) for t in teams}
    print(f"{len(cases)} cases {groups}; crops {sum(len(c['_crops']) for c in cases)}; "
          f"{len(teams)} teams, with photos {sum(1 for v in n_photos.values() if v)}, none "
          f"{[k for k, v in n_photos.items() if not v]}", flush=True)
    if a.cmd == "plan":
        for t in teams:
            k = pd.Series([p["kind"] for p in t["_photos"]]).value_counts().to_dict()
            print(t["team"], t["event"], k)
        return
    os.makedirs(f"{a.out}/cases", exist_ok=True)
    os.makedirs(f"{a.out}/teams", exist_ok=True)
    jobs: dict[str, list] = {}
    for c in cases:
        j = jobs.setdefault(c["_video"], [c["_step"], [], []])
        j[1].append(c)
    for t in teams:
        for p in t["_photos"]:
            if p["kind"] == "seed":
                j = jobs.setdefault(p["video"], [p["step"], [], []])
                j[2].append(p)
    order = sorted(jobs, key=lambda v: -(len(jobs[v][1]) * 6 + len(jobs[v][2])))
    args = [(v, jobs[v][0], jobs[v][1], jobs[v][2], a.out) for v in order]
    res_cases, res_seeds = {}, {}
    with Pool(a.workers) as pool:
        for rc, rs in pool.imap_unordered(job_match, args):
            res_cases.update(rc)
            res_seeds.update(rs)
    out_cases = []
    for c in cases:
        r = res_cases.get(c["id"], dict(sheet=None, crops=[], wide=None))
        rec = {k: v for k, v in c.items() if not k.startswith("_")}
        rec.update(r)
        rec["visual_box_elsewhere"] = sum(1 for x in r["crops"] if x["boxes_differ"])
        out_cases.append(rec)
    n_auto = attach_auto(out_cases, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "data", "work",
                                                 "exp57_review_ui_20261218", "tables", "photo_filter.csv"))
    print("software photo verdicts attached:", n_auto, flush=True)
    out_cases = drop_all_flagged(out_cases)
    out_teams = [team_sheet(t, res_seeds, a.out) for t in teams]
    write_lines(f"{a.out}/cases.json", out_cases)
    write_lines(f"{a.out}/teams.json", out_teams)
    print("wrote", len(out_cases), "cases,", sum(1 for c in out_cases if c["sheet"]), "with sheets;",
          len(out_teams), "teams,", sum(1 for t in out_teams if t["sheet"]), "with photos", flush=True)


if __name__ == "__main__":
    main()
