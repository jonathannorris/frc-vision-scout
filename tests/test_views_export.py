"""Alliance views in the tracker, carried to the site data and the review video (experiment 76 part 2):
dashboard_export's pos_state / pos_view / pos_vbox and meta.alliance_views (only when tracks.csv has pos_state; the
export is byte for byte as before without it), match_window's trim of the per-v-frame lists, track_views.view_boxes,
and render's not-seen rule with "v" counted as seen. Synthetic match of test_match_window (1 frame per second).

    PYTHONPATH=src .venv/bin/python data/work/exp70_low_camera_rerun_20261219/scripts/run_tests_nopytest.py \
        tests/test_views_export.py
"""
import csv
import json
import sys
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_match_window as TMW  # noqa: E402

from frc_vision_scout import dashboard_export as E  # noqa: E402
from frc_vision_scout import layout as L  # noqa: E402
from frc_vision_scout import match_window as MW  # noqa: E402
from frc_vision_scout import render as R  # noqa: E402
from frc_vision_scout import track_views as TV  # noqa: E402

MID = "2026test_qm1"


# ============================================================================ view boxes
def test_view_boxes_take_interpolate_and_hold():
    obs = [(10, "red", 100, 600, 200, 700), (13, "red", 130, 600, 230, 730), (16, "blue", 1000, 600, 1100, 700)]
    bx = TV.view_boxes([10, 11, 12, 13, 14, 15, 16, 17, 30], obs)
    assert bx[0] == ("red", 100, 600, 200, 700)
    assert bx[1] == ("red", 110, 600, 210, 710)                   # a third of the way to frame 13
    assert bx[3] == ("red", 130, 600, 230, 730)
    assert bx[4] == ("red", 130, 600, 230, 730)                   # other view next: the nearer (13) ...
    assert bx[5] == ("blue", 1000, 600, 1100, 700)                # ... (16 is nearer to 15)
    assert bx[7] == ("blue", 1000, 600, 1100, 700) and bx[8][0] == "blue"   # after the last: held
    assert TV.view_boxes([5], []) == [None]
    assert TV.view_boxes([], obs) == []


# ============================================================================ export
def _pos_state(f, k):
    """synthetic pos_state: frames that are coasted in make_source (f % 7 == 0) are "v" for R1 and B2 in 70..139"""
    if f % 7:
        return "d"
    return "v" if (k in (0, 4) and 70 <= f < 140) else "c"


def _add_views(od: Path, strict: dict | None = None):
    tr = pd.read_csv(od / "tracks.csv")
    tr["pos_state"] = [_pos_state(f, TMW.SLOTS.index(s)) for f, s in zip(tr.frame, tr.slot)]
    tr.to_csv(od / "tracks.csv", index=False)
    rows = []
    for f in range(70, 140):
        if f % 7 == 0:
            rows.append(dict(frame=f, slot="R1", view="red", x0=100 + f, y0=700, x1=180 + f, y1=760.4, conf=0.8,
                             fx=3.0, fy=4.0, cut=0))
            rows.append(dict(frame=f, slot="B2", view="blue", x0=1200, y0=650.6, x1=1290, y1=720, conf=0.7,
                             fx=13.0, fy=4.0, cut=0))
    with open(od / "view_positions.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    (od / "track_report.json").write_text(json.dumps({"pipeline_log": {"views_tracker": {"observations": {
        "fits": {"red": [True, 0.5, [15.7, 8.1, 0.8], None], "blue": [False, None, None, "too few tags"]},
        "borrowed": {"blue": ["2026test_qm9", 12]}}, **(strict or {})}}}))


def _export(tmp: Path, views: bool, stale_views_file: bool = False, trim: bool = True, strict: dict | None = None, broadcast: dict | None = None):
    m = TMW._Monkey()
    od = tmp / "out" / MID
    try:
        TMW.make_source(od)
        if views:
            _add_views(od, strict)
        elif stale_views_file:   # an earlier run's view file beside tracks.csv without pos_state: not read
            (od / "view_positions.csv").write_text("frame,slot,view,x0,y0,x1,y1\n1,R1,red,1,2,3,4\n")
        if broadcast:
            p = od / "match.json"
            p.write_text(json.dumps({**(json.loads(p.read_text()) if p.exists() else {}), "broadcast": broadcast}))
        m(E, "OUT_DIR", tmp / "out")
        m(E, "DASH_DIR", tmp / "dash")
        m(E, "VIDEO_DIR", tmp / "videos")
        m(E, "_settle", lambda p, min_age_s=0: None)
        E.export_match(MID, 0, 0)
    finally:
        m.restore()
    d = tmp / "dash" / MID
    return (json.loads((d / "meta.json").read_text()), json.loads((d / "frames.json").read_text()),
            (d / "frames.json").read_bytes(), d / "meta.json")


def test_without_pos_state_the_export_is_unchanged():
    with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
        m1, f1, fb1, _ = _export(Path(a), views=False)
        m2, f2, fb2, _ = _export(Path(b), views=False, stale_views_file=True)
    assert fb1 == fb2
    m1.pop("exported_at"), m2.pop("exported_at")
    s1, s2 = m1.pop("sources"), m2.pop("sources")
    assert m1 == m2 and set(s1) == set(s2) and "view_positions.csv" not in s2
    assert "alliance_views" not in m2
    for t in f2["tracks"].values():
        assert not {"pos_state", "pos_view", "pos_vbox"} & set(t)


def test_view_boxes_stand_where_the_broadcast_draws_the_view():
    """Chesapeake draws its alliance views above the field, 540 rows above their place in the canonical frame the boxes were found in."""
    with tempfile.TemporaryDirectory() as a:
        _, frames, _, _ = _export(Path(a), views=True, broadcast=L.COMPOSITES["large_low_views"].as_dict())
    assert frames["tracks"]["R1"]["pos_vbox"][0] == [170, 160, 250, 220]


def test_pos_state_view_boxes_and_meta_record():
    with tempfile.TemporaryDirectory() as a:
        meta, frames, _, _ = _export(Path(a), views=True)
    f0 = frames["tracks_f0"]
    for k, s in enumerate(TMW.SLOTS):
        t = frames["tracks"][s]
        ps, st = t["pos_state"], t["status"]
        assert len(ps) == len(st)
        for i, (p, c) in enumerate(zip(ps, st)):
            assert (p == "d") == (c == "d") and (p == "-") == (c == "-")      # status unchanged; v only where c
            assert p in "dc-" or (p == "v" and c == "c")
            if p != "-":
                assert p == _pos_state(f0 + i, k)
        nv = ps.count("v")
        assert len(t["pos_view"]) == nv and len(t["pos_vbox"]) == nv
    r1 = frames["tracks"]["R1"]
    k70 = [i for i, p in enumerate(r1["pos_state"]) if p == "v"]
    assert f0 + k70[0] == 70 and r1["pos_view"] == "r" * len(k70)
    assert r1["pos_vbox"][0] == [170, 700, 250, 760]                  # video pixels, rounded
    assert frames["tracks"]["B2"]["pos_view"][0] == "b" and frames["tracks"]["B2"]["pos_vbox"][0][1] == 651
    p = meta["robots"]["R1"]["path"]                                  # the paths (team heat maps, auto page): seen by any camera
    assert {(c, _pos_state(p["f0"] + i * p["step"], 0)) for i, c in enumerate(p["status"])} == {("d", "d"), ("d", "v"), ("c", "c")}
    av = meta["alliance_views"]
    assert av["setting"] == "on" and av["fits"] == {"red": "own", "blue": "borrowed"}
    assert av["borrowed_from"] == {"blue": "2026test_qm9"} and av["vbox_frame"] == [1920, 1080]
    assert av["view_seen_s"]["R1"] == float(len(k70)) and av["view_seen_s"]["R2"] == 0.0
    assert "view_positions.csv" in meta["sources"] and "track_report.json" in meta["sources"]


def test_trim_keeps_the_v_entries_of_the_frames_kept():
    t = {"x": list(range(10)), "status": "dcccdccccd", "pos_state": "dvvcdcvvcd", "pos_view": "rrbb",
         "pos_vbox": [[1], [2], [3], [4]]}
    out = MW.slice_track(t, 2, 7)
    assert out["pos_state"] == "vcdcv" and out["pos_view"] == "rb" and out["pos_vbox"] == [[2], [3]]
    assert out["x"] == [2, 3, 4, 5, 6] and out["status"] == "ccdcc"
    assert MW.slice_track(t, 0, 10) == t
    assert MW.slice_track(t, 5, 5)["pos_vbox"] == []
    plain = {"x": [1, 2, 3], "status": "dcd"}
    assert MW.slice_track(plain, 1, 3) == {"x": [2, 3], "status": "cd"}
    # the exporter's trim agrees with a later install's trim (nothing changes the second time)
    with tempfile.TemporaryDirectory() as a:
        meta, frames, _, _ = _export(Path(a), views=True)
        m2, f2, info = MW.match_trim(meta, frames)
    assert f2["tracks"] == frames["tracks"]


# ============================================================================ the display rule
def test_v_counts_as_seen_and_breaks_runs():
    st = "d" + "c" * 12 + "d"
    ps = "d" + "c" * 6 + "v" + "c" * 5 + "d"
    assert R.not_seen_mask(R.pos_coasted(st), 5).sum() == 12
    assert R.not_seen_mask(R.pos_coasted(st, ps), 5).sum() == 6      # 6 > 5 frames: not seen; the 5 after v: no
    assert list(R.pos_coasted("dvc-")) == [False, False, True, False]


def _tracks_views(status, pos):
    rows = []
    for s in R.SLOTS:
        for k, c in enumerate(status if s == "R1" else "d" * len(status)):
            p = pos[k] if s == "R1" else "d"
            rows.append(dict(frame=100 + k, slot=s, team=1000, x_m=2.0 + 0.1 * k, y_m=4.0, u_px=200.0, v_px=300.0,
                             x0=150.0, y0=250.0, x1=250.0, y1=350.0, speed_mps=1.0,
                             status="detected" if c == "d" else "coasted", zone="neutral_zone", pos_state=p))
    return pd.DataFrame(rows)


def test_slot_arrays_with_pos_state():
    st = "d" * 5 + "c" * 30 + "d" * 5
    ps = "d" * 5 + "c" * 12 + "vv" + "c" * 16 + "d" * 5
    tr = _tracks_views(st, ps)
    a = R.SlotArrays(tr, 100, 139, fps=10).d["R1"]
    assert a["not_seen"][5:17].all() and not a["not_seen"][17:19].any() and a["not_seen"][19:35].all()
    assert a["ns_depth"][19] == 1 and a["ns_depth"][34] == 16       # counted from the last v frame
    assert abs(a["last_x_m"][30] - (2.0 + 0.1 * 18)) < 1e-9         # the last seen position: the v frame
    assert a["view"][17] and not a["coasted"][17] and a["coasted"][16]
    b = R.SlotArrays(tr.drop(columns="pos_state"), 100, 139, fps=10).d["R1"]
    assert b["not_seen"][5:35].all() and not b["view"].any()         # without the column: as before


def test_compose_frame_draws_the_view_inset():
    st = "d" * 5 + "c" * 10 + "d" * 5
    ps = "d" * 5 + "v" * 10 + "d" * 5
    tr = _tracks_views(st, ps)
    vb = R.ViewBoxes({"R1": {100 + k: ("red", 100.0, 700.0, 300.0, 900.0) for k in range(5, 15)}},
                     {"red": (0, 540, 956, 1080), "blue": (964, 540, 1920, 1080)}, 100, 20, 2.0)
    sa = R.SlotArrays(tr, 100, 119, fps=10)
    frame = np.zeros((1080, 1920, 3), np.uint8)
    frame[540:, :956] = 90        # the red view's picture: grey
    teams = {s: s for s in R.SLOTS}
    mm = np.zeros((R.MM_H, R.MM_W, 3), np.uint8)
    out = R.compose_frame(frame, 108, sa, teams, mm, None, None, None, vb)
    assert vb.shown("red", 108) and not vb.shown("blue", 108) and not vb.shown("red", 100) and vb.shown("red", 104)
    assert vb.shown("red", 115) and not vb.shown("red", 116)   # held 0.5 s = 1 frame at 2 fps
    h = int(round(540 * R.VIEW_INSET_SCALE))
    assert (out[h // 2, 10:20] == 90).all()                         # the inset is up, top left
    plain = R.compose_frame(frame, 108, sa, teams, mm, None, None, None, None)
    assert (plain[h // 2, 10:20] == 0).all()


def test_strict_meta_reports_refused_fits_and_views_used():
    with tempfile.TemporaryDirectory() as a:
        meta, _, _, _ = _export(Path(a), views=True, strict={
            "borrowed_fit_refused": ["blue"], "passes": [{"pass": 1, "all_views_left_out": False}]})
    av = meta["alliance_views"]
    assert av["fits"] == {"red": "own", "blue": "refused"} and av["borrowed_from"] == {"blue": "2026test_qm9"}
    assert av["used"] == {"red": True, "blue": True} and av["all_views_left_out"] is False
    with tempfile.TemporaryDirectory() as a:   # part 2's looser mode: no "used" fields
        meta, _, _, _ = _export(Path(a), views=True)
    assert "used" not in meta["alliance_views"] and "all_views_left_out" not in meta["alliance_views"]


def test_tall_marker_and_launch_return_to_video_pixels(tmp_path, monkeypatch):
    broadcast = {"field_tall": [120, 840]}
    raw = np.zeros((1080, 1920, 3), np.uint8)
    raw[320:400, 400:480] = 255
    field = L.normalise(raw, L.spec_from(broadcast))[:540]
    y, x = np.nonzero(field[:, :, 0])
    box = (x.min(), y.min(), x.max() + 1, y.max() + 1)
    assert box == (540, 150, 600, 210)     # scale 3/4, left margin 240
    make_source = TMW.make_source

    def marked_source(od):
        make_source(od)
        for file, columns in (("tracks.csv", ["x0", "y0", "x1", "y1"]), ("launches.csv", ["u0", "v0", "u1", "v1"])):
            table = pd.read_csv(od / file)
            table[columns] = box
            if file == "tracks.csv":
                table[["u_px", "v_px"]] = [570, 180]
            table.to_csv(od / file, index=False)

    monkeypatch.setattr(TMW, "make_source", marked_source)
    meta, frames, _, _ = _export(tmp_path, views=False, broadcast=broadcast)
    assert meta["field_view"] == [0, 120, 1920, 840]
    assert meta["broadcast"]["field_tall"] == [120, 840]
    track = frames["tracks"]["R1"]
    assert (track["u"][0], track["v"][0]) == (440, 360)
    assert [track[k][0] for k in ("b0", "b1", "b2", "b3")] == [400, 320, 480, 400]
    launches = frames["launches"]
    shot = dict(zip(launches["fields"], launches["rows"][0]))
    assert [shot[k] for k in ("u0", "v0", "u1", "v1")] == [400, 320, 480, 400]
    assert (shot["launch_x"], shot["launch_y"]) == (5, 4)


def test_the_export_says_which_version_made_each_step(tmp_path):
    import json

    from frc_vision_scout.version import RESULTS

    assert E.made_with(tmp_path) == {"export": RESULTS}      # nothing recorded: only the export itself
    (tmp_path / "status.json").write_text(json.dumps({"stages": {"detect": {"status": "ok", "version": "1"}}}))
    (tmp_path / "track_report.json").write_text(json.dumps({"version": "2"}))
    (tmp_path / "fuel_report.json").write_text("{}")
    assert E.made_with(tmp_path) == {"detections": "1", "tracks": "2", "export": RESULTS}
