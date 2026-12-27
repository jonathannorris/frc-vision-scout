"""The side views of a finished match once more, with another centre row, from what is stored (27 Dec 2026).

    python -m frc_vision_scout.side_redo read  --match <m> --readings <folder>
    python -m frc_vision_scout.side_redo apply --match <m> --readings <folder> --place '{"rows": [752, 1080], "centre": {"blue": 870, "red": 810}}'
    python -m frc_vision_scout.side_redo apply --match <m> --off            the match without side views
    python -m frc_vision_scout.side_redo undo  --match <m>

Every match before 27 Dec 2026 was read as if the side cameras' pictures had their centre in row 1002 (side_views.py); in most events it lies elsewhere
(docs/pipeline.md, "Side views elsewhere"). No graphics card is needed to put that right:
read    the tags in both views on the frames the first run looked at, kept as <folder>/<match>.json.gz. This decodes the video; the cameras for any row
        can be solved from it afterwards.
apply   in data/out and data/work of the match (work on a copy):
          view_cameras.json, view_detections.csv   the cameras for the new row, and which of the stored boxes can be robots under them
          identity/end_pose, end_crops, end_scored the reader's stored scores of the side views' crops tied to the robots again, by the reading
          auto_reads.json                          stage's own steps; the field picture's reads stay as they are
          headings/looks.npz                       where the looks from the side views stood and which way the camera looked
          match.json                               broadcast.side_place
        Then run the batch from match_decide on, as for any other change of the names.
What it cannot bring back: boxes the first run threw away under the old camera (view_detections.csv never had them), and crops it never read. `apply`
says how many crops that are.
The files of the first run are kept in data/work/<match>/side_first/. A second apply starts from them, undo puts them back.
The crops are tied to tracks made without names from the side views, as in the first run: the tracker runs once in a scratch copy of the match.
apply with the first run's own row (1002) gives the first run's reads again: the check for this step."""
from __future__ import annotations

import argparse
import gzip
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

OUT_FILES = ("match.json", "view_cameras.json", "view_detections.csv", "auto_reads.json", "auto_read_scores.csv")
WORK_FILES = ("identity/end_pose.json", "identity/end_crops.csv", "identity/end_scored.csv.gz", "headings/looks.npz")
SCORES = "identity/end_scores.npz"      # read, never changed
FIRST = "side_first"
SAME = 0.011                            # stored margins are rounded to 0.001 and the stored scores to float32


# ------------------------------------------------------------------------------------------------ the tags
def grids(match_id: str) -> dict:
    """The frames the first run looked for tags on: {"views": the view pass's, "reader": the reading stage's}."""
    from . import config as cfg, side_views as SV
    from .overlay import require_events
    from .views import CAMERAS_FILE, window

    ev, sel = require_events(match_id), json.loads((cfg.out_dir(match_id) / "auto_reads.json").read_text())["selection"]
    kept = json.loads((cfg.out_dir(match_id) / CAMERAS_FILE).read_text()).get("tag_frames")
    lo, hi = window(int(ev["match_start"]), int(ev["match_end"]))
    return {"views": kept or SV.tag_frames(lo, hi, cfg.FPS), "reader": SV.tag_frames(sel["match_start"], sel["match_end"], cfg.FPS)}


def read(match_id: str, to: Path) -> dict:
    from . import config as cfg, side_views as SV
    from .layout import match_spec
    from .video import iter_frames_selected

    cfg.use_match(match_id)
    G, tr = grids(match_id), SV.TagReader(SV.place_of(match_spec(match_id)) or SV.USUAL)
    want = set(G["views"]) | set(G["reader"])
    for i, fr in iter_frames_selected(match_id, want, start=min(want), stop=max(want) + 1, side_views=True):
        tr.add(i, fr)
    normal = tr.reads()
    doc = {"match": match_id, "grids": G, "rects": {v: list(r) for v, r in tr.at.rects.items()},
           **{k: {v: [[i, {str(t): np.asarray(q, float).tolist() for t, q in tags.items()}] for i, tags in g] for v, g in R.items()}
              for k, R in (("normal", normal), ("tolerant", tr.tolerant))}}
    to.mkdir(parents=True, exist_ok=True)
    tmp = to / f".{match_id}.tmp"
    tmp.write_bytes(gzip.compress(json.dumps(doc).encode()))
    os.replace(tmp, to / f"{match_id}.json.gz")
    return {"frames": len(want), **{v: sum(bool(t) for _, t in g) for v, g in normal.items()}}


def cameras(doc: dict, grid: str, at) -> dict:
    """side_views.place on the frames of one of the two grids."""
    from . import side_views as SV

    if {v: list(r) for v, r in at.rects.items()} != doc["rects"]:
        raise ValueError("the tags were read with the views at another place in the picture")
    on = set(doc["grids"][grid])
    R = [{v: [(i, {int(t): np.array(q) for t, q in tags.items()}) for i, tags in g if i in on] for v, g in doc[k].items()} for k in ("normal", "tolerant")]
    return SV.place(R[0], R[1], at)


# ------------------------------------------------------------------------------------------------ the first run's files
def _paths(match_id: str) -> list[tuple[Path, Path]]:
    from .config import out_dir, work_dir

    od, wd = out_dir(match_id), work_dir(match_id)
    return [(od / f, wd / FIRST / "out" / f) for f in OUT_FILES] + [(wd / f, wd / FIRST / "work" / f) for f in WORK_FILES]


def undo(match_id: str) -> bool:
    """The first run's files back in their places; False when nothing was changed yet."""
    P = _paths(match_id)
    if not P[0][1].exists():
        return False
    for now, first in P:
        now.unlink(missing_ok=True)
        if first.exists():
            now.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(first, now)
    return True


def _first(match_id: str) -> None:
    """Start from the first run's files: put back what an earlier apply left, else keep a copy of them now."""
    if undo(match_id):
        return
    for now, first in reversed(_paths(match_id)):       # match.json last: it marks the copy as complete
        if now.exists():
            first.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(now, first)


# ------------------------------------------------------------------------------------------------ the steps
def sifted(d: pd.DataFrame, cams: dict) -> pd.DataFrame:
    """Stored boxes under the new cameras: view = the camera's name, "" where the box cannot be a robot or no camera stands."""
    from . import side_views as SV

    d = d.assign(view=[SV.base(v) for v in d["view"].astype(str)])
    keep, name = SV.sift(d, cams)
    return d.assign(view=np.where(keep, name, ""))


def field_reads(sc: pd.DataFrame, doc: dict) -> list[dict]:
    """The field picture's reads, made again from their stored scores; refused when auto_reads.json does not hold them."""
    from .identity import reads_from_scores

    st = doc["settings"]
    reads = reads_from_scores(sc, float(st.get("field_read_margin", st["read_margin"])))
    key = lambda r: (r["frame"], r["team"], r["margin"], r["box"][0])      # noqa: E731
    there = {key(r) for r in doc["reads"]}
    if missing := [r for r in reads if key(r) not in there]:
        raise ValueError(f"auto_reads.json and its scores do not belong together ({len(missing)} reads missing)")
    return reads


def tying_tracks(match_id: str) -> pd.DataFrame:
    """The tracks the reading stage ties the side views' crops to (identity.pretrack_cpu): the tracker on the field picture's reads alone, before the
    matcher ran. In a scratch copy without the matcher's and the side reader's files, so the match's own tracks stay."""
    from . import config as cfg

    with tempfile.TemporaryDirectory(prefix="side_redo_", dir=cfg.work_dir(match_id)) as t:
        t = Path(t)
        shutil.copytree(cfg.out_dir(match_id), t / "out" / match_id)
        shutil.copytree(cfg.work_dir(match_id), t / "work" / match_id,
                        ignore=shutil.ignore_patterns("side_redo_*", FIRST, "matcher", "shots", "end_*", "slot_dets.json"))
        if (cfg.WORK_DIR / "models").exists():
            (t / "work/models").symlink_to((cfg.WORK_DIR / "models").resolve())
        (t / "out" / match_id / "match_reads.json").unlink(missing_ok=True)
        env = {**os.environ, "FRC_OUT_DIR": str(t / "out"), "FRC_WORK_DIR": str(t / "work")}
        r = subprocess.run([sys.executable, "-c", "import sys; from frc_vision_scout import track; track.run(sys.argv[1], sheet=False, auto_identity=True)",
                            match_id], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        if r.returncode:
            raise RuntimeError(f"{match_id}: the tracker failed in the scratch copy: {r.stdout[-600:]}")
        return pd.read_csv(t / "out" / match_id / "tracks.csv")


def retie(match_id: str, doc: dict, cams: dict, tr: pd.DataFrame) -> tuple[list, dict]:
    """The part of identity_endview.run after the reader, on the stored scores. Writes end_pose, end_crops and end_scored; returns the reads and
    the numbers for auto_reads.json."""
    from . import identity as I, identity_endview as EV
    from .config import work_dir

    wd, st, teams = work_dir(match_id, "identity"), doc["settings"], doc["teams"]
    bar, short = float(st.get("end_read_margin", st["read_margin"])), st.get("short", "")
    z, d = np.load(wd / "end_scores.npz"), pd.read_csv(wd / "end_crops.csv")
    if [int(t) for t in z["teams"]] != [int(t) for t in teams["red"] + teams["blue"]]:
        raise ValueError("end_scores.npz belongs to other teams")
    S = np.hstack([z["scores"], z["scores_splits"]]) if "scores_splits" in z else z["scores"]
    items = list(zip(z["crop"].tolist(), z["window"].tolist()))
    was = pd.read_csv(wd / "end_scored.csv.gz")
    sc = I.mark_contradicted(I.read_scores(d.drop(columns="tied", errors="ignore"), S, items, teams, bar, short))
    if len(sc) != len(was) or (sc.pred.to_numpy() != was.pred.to_numpy()).any() or np.abs(sc.margin.to_numpy() - was.margin.to_numpy()).max(initial=0) > SAME:
        raise ValueError("the stored scores do not give the stored answers: read with other rules")
    old = json.loads((wd / "end_pose.json").read_text())
    banner = next((p["banner"] for p in old.values() if "banner" in p), None)
    cams = {v: {**p, "banner": banner} for v, p in cams.items()}
    d = sifted(d, cams)
    pose = EV.settle_pose(cams, d, tr, EV.geometry(match_id)["hidden"])
    free = d[~d.index.isin(sc.index) & (d["view"] != "")]
    unread = int((EV.assign(free.reset_index(drop=True), pose, tr)["assign"] == "ok").sum())
    sc = sc.assign(view=d["view"].loc[sc.index])
    sc = sc[sc["view"] != ""]
    crop, sc = sc.index.to_numpy(), sc.reset_index(drop=True)
    sc = EV.assign(sc, pose, tr)
    sc["left_out"] = EV.side_checks(sc, crop, d, S, items, teams, pose, tr, short) if len(sc) else ""
    sc["match"] = match_id
    reads = EV.end_reads(sc, tr, bar) if len(sc) else []
    (wd / "end_pose.json").write_text(json.dumps(pose, indent=1))
    d.to_csv(wd / "end_crops.csv", index=False)
    sc.to_csv(wd / "end_scored.csv.gz", index=False)
    gone = sc.left_out[sc.margin >= bar]
    return reads, {"crops": int((d["view"] != "").sum()), "assigned_ok": int((sc["assign"] == "ok").sum()), "end_reads": len(reads),
                   "left_out": {k: int((gone == k).sum()) for k in ("partner", "graphic", "lone")}, "crops_never_read": unread,
                   "pose": {v: {k: p.get(k) for k in EV.POSE_META if k in p or k in EV.POSE_META[:4]} for v, p in pose.items()}}


def turn_looks(z: dict, old: dict, new: dict) -> dict:
    """headings/looks.npz with the looks from the side views under the new cameras: back through the old camera to the box's point in the picture, and
    down to the floor through the new one. Looks no camera can place any more go. new {}: the field camera's looks alone."""
    from . import side_views as SV
    from .headings import CAM_CODE, VIEW_RANGE_M, Z_POINT, Cam

    z, side = {k: np.asarray(v).copy() for k, v in z.items()}, {c: v for v, c in CAM_CODE.items() if v != "field"}
    keep, view = z["cam"] == CAM_CODE["field"], np.array([side.get(int(c), "") for c in z["cam"]], object)
    a, b = (SV.names_at(z["frame"], view, C) for C in (old, new))
    for n, m in {(n, m) for n, m in zip(a, b) if n and m}:
        i = np.flatnonzero((a == n) & (b == m))
        A, B = (Cam(C[k], C[k]["rect"][:2]) for C, k in ((old, n), (new, m)))
        xy = B.to_plane(A.project(np.c_[z["x"][i], z["y"][i], np.full(len(i), Z_POINT)]), Z_POINT).reshape(-1, 2)
        e = xy - B.C[:2]
        ok = np.isfinite(xy).all(1)
        ok[ok] = np.hypot(*e[ok].T) < VIEW_RANGE_M
        for k, v in (("x", xy[:, 0]), ("y", xy[:, 1]), ("az", np.degrees(np.arctan2(e[:, 1], e[:, 0])))):
            z[k][i[ok]] = v[ok]
        keep[i[ok]] = True
    return {k: v if v.ndim == 0 or k == "meta" else v[keep] for k, v in z.items()}


def _looks(match_id: str, old: dict, new: dict) -> None:
    from .config import WORK_DIR

    p = WORK_DIR / match_id / "headings/looks.npz"
    if p.exists():
        with np.load(p) as z:
            out = turn_looks(dict(z), old, new)
        tmp = p.with_name("looks.tmp.npz")
        np.savez_compressed(tmp, **out)
        os.replace(tmp, p)


def _write_reads(od: Path, doc: dict, reads: list, note: dict) -> None:
    doc.update(reads=reads, n_reads=len(reads), side_views_again=note,
               reads_per_team={str(t): sum(int(r["team"]) == int(t) for r in reads) for al in ("red", "blue") for t in doc["teams"][al]})
    (od / "auto_reads.json").write_text(json.dumps(doc, indent=1))


def apply(match_id: str, readings: Path | None, place: dict | None) -> dict:
    """place: broadcast.side_place; None = no side views. What changed, in numbers."""
    from . import config as cfg, identity_weak, side_views as SV
    from .identity import SCORES_FILE
    from .layout import match_spec
    from .views import CAMERAS_FILE, DETECTIONS_FILE, load_cameras

    cfg.use_match(match_id)
    od = cfg.out_dir(match_id)
    if not (od / CAMERAS_FILE).exists():
        return {"skipped": "the match has no side views"}
    tags = None
    if place is not None:                       # everything that can be missing is looked at before a file is touched
        tags = json.loads(gzip.decompress((Path(readings) / f"{match_id}.json.gz").read_bytes()))
        if not (cfg.work_dir(match_id) / SCORES).exists():
            return {"skipped": "the reader's scores of the side views are not there"}
    _first(match_id)
    try:
        identity_weak.apply(match_id, "0", lone_top=0.0)      # the weak reads come back in the track stage
        doc, first = json.loads((od / "auto_reads.json").read_text()), load_cameras(match_id)
        if first.get("layout") != SV.LAYOUT:
            raise ValueError("not a match with the side views of cmp2026")
        field = field_reads(pd.read_csv(od / SCORES_FILE), doc)
        before = {"end_reads": len(doc["reads"]) - len(field), "boxes": int(first["boxes_kept"])}
        if place is None:
            _looks(match_id, first["cameras"], {})
            for f in (od / CAMERAS_FILE, od / DETECTIONS_FILE, *(cfg.work_dir(match_id) / f for f in WORK_FILES[:3])):
                f.unlink(missing_ok=True)
            doc["end_view"] = {"skipped": "side views left out (side_redo.py)", "end_reads": 0}
            _write_reads(od, doc, field, {"off": True, "before": before})
            return {"off": True, "before": before}
        info = json.loads((od / "match.json").read_text())
        info["broadcast"] = {**(info.get("broadcast") or {}), "side_views": True, "side_place": place}
        (od / "match.json").write_text(json.dumps(info, indent=1))
        at = SV.place_of(match_spec(match_id))
        cams = cameras(tags, "views", at)
        boxes = sifted(pd.read_csv(od / DETECTIONS_FILE), cams)
        boxes = boxes[boxes["view"] != ""]
        boxes.to_csv(od / DETECTIONS_FILE, index=False)
        (od / CAMERAS_FILE).write_text(json.dumps({**first, "boxes_kept": len(boxes), "side_place": place, "cameras": cams}, indent=1))
        _looks(match_id, first["cameras"], cams)
        # the tracker's pass sees the new cameras and the field picture's reads
        _write_reads(od, doc, field, {})
        reads, meta = retie(match_id, doc, cameras(tags, "reader", at), tying_tracks(match_id))
        doc["end_view"] = {**(doc.get("end_view") or {}), **meta}
        res = {"place": place, "before": before, "now": {"end_reads": len(reads), "boxes": len(boxes)}, "crops_never_read": meta["crops_never_read"],
               "cameras": {v: bool(c.get("ok")) for v, c in cams.items()}}
        _write_reads(od, doc, field + reads, res)
        return res
    except BaseException:
        undo(match_id)
        raise


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("what", choices=["read", "apply", "undo"])
    ap.add_argument("--match", required=True, help="match id, or several separated by commas")
    ap.add_argument("--readings", type=Path)
    ap.add_argument("--place", help="broadcast.side_place as JSON")
    ap.add_argument("--off", action="store_true", help="leave the side views out")
    a = ap.parse_args()
    if a.what == "read" and not a.readings or a.what == "apply" and (bool(a.place) == a.off or a.place and not a.readings):
        ap.error("read needs --readings; apply needs --readings and --place, or --off")
    for m in a.match.split(","):
        r = read(m, a.readings) if a.what == "read" else undo(m) if a.what == "undo" else apply(m, a.readings, None if a.off else json.loads(a.place))
        print(m, a.what, r, flush=True)


if __name__ == "__main__":
    main()
