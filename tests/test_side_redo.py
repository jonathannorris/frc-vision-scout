"""side_redo.py: a finished match's side views under another centre row, from stored files. Run: python -m pytest tests (or the repository's no-pytest runner)."""
import json

import numpy as np
import pandas as pd

import test_side_views as T
from frc_vision_scout import side_redo as R, side_views as SV, views as V

TRUE = 880      # the row the broadcast of this match really has; the first run took 1002
TEAMS = {"red": [1, 2, 3], "blue": [4, 5, 6]}
PLACE = {"rows": [752, 1080], "centre": TRUE}


def _first_run(monkeypatch, tmp_path):
    """Everything the first run leaves of a match, made by the pipeline's own steps with a stand-in for the reader. Returns the tracks and the robot's place."""
    from frc_vision_scout import config, headings as H, identity as I

    monkeypatch.setattr(SV, "CENTRE_ROW", TRUE)                   # the cameras the tags and boxes are drawn with; SV.USUAL keeps 1002
    EV, det, frame, robot = T._stage_setup(monkeypatch, tmp_path)
    assert SV.USUAL.centre["blue"] == 1002
    monkeypatch.setattr(config, "WORK_DIR", tmp_path / "work")
    monkeypatch.setattr(config, "use_match", lambda m: 30.0)
    od, wd = tmp_path / "m", tmp_path / "work/m"
    (od / "overlay_summary.json").write_text(json.dumps({"events": {"match_start": 0, "auto_end": 300, "teleop_start": 390, "match_end": 1199}, "teams": TEAMS}))
    vp = V.ViewPass(det, V.match_views("m"), (0, 1199), (0, 1199), 16)
    for f in range(1200):
        if f % 3 == 0 or f in vp.tag_at:
            vp.add(f, frame(f))
    vp.finish(od)
    d, crops, pose, tm = EV.detect_and_pose("m", 0, 1199)
    al = d.alliance.iloc[0]
    k = TEAMS[al][1]
    tr = pd.DataFrame([dict(frame=f, slot="R1", team=k, alliance=al, status="detected", u_px=1.0, v_px=1.0, det_conf=0.9, x0=0.0, y0=0.0, x1=9.0, y1=9.0,
                            x_m=robot[0], y_m=robot[1]) for f in range(0, 1200, 10)])

    def scores(reader, dd, cc, wset, batch):
        S = np.zeros((2 * len(dd), 6))
        S[::2, (TEAMS["red"] + TEAMS["blue"]).index(k)] = 30.0
        return S, [(j, wset[0][0]) for j in range(len(dd)) for _ in range(2)], {"model_calls_s": 0.0}

    monkeypatch.setattr(I, "score_windows", scores)
    s = {**I.DEFAULTS, "windows": "few4", "end_margin": 10.0, "end_tied": 1, "endview": 1}
    reads, meta = EV.run("m", None, TEAMS, s, {}, tracks=tr, end_data=(d, crops, pose, tm))
    crop = dict(frame=30, alliance="red", conf=0.9, x0=100.0, y0=200.0, x1=160.0, y1=260.0, bx=130.0, by=250.0, overlap=0.0, n_windows=4, pred=1, second=2,
                margin=15.0, cand1_score=20.0, cand2_score=5.0, cand3_score=1.0)
    I.write_outputs("m", pd.DataFrame([crop, {**crop, "frame": 40, "margin": 6.0}]), TEAMS, s,
                    {"selection": {"match_start": 0, "match_end": 1199}, "end_view": meta}, end_reads=reads)
    b, cams = pd.read_csv(od / "view_detections.csv"), V.load_cameras("m")["cameras"]
    b = b[(b["view"] == "blue") & (b.bx != 760)].iloc[::2]
    C = H.Cam(cams["blue"], cams["blue"]["rect"][:2])
    xy = C.to_plane(b[["bx", "by"]].to_numpy(float), H.Z_POINT)
    n = len(b) + 1                                                # the last look is the field camera's
    (wd / "headings").mkdir(parents=True)
    np.savez_compressed(wd / "headings/looks.npz", p=np.arange(n * 3, dtype=np.uint8).reshape(n, 3), meta=json.dumps({"step": 6}),
                        frame=np.r_[b.frame, 5].astype(np.int32), cam=np.r_[np.full(n - 1, 2), 0].astype(np.uint8), al=np.zeros(n, np.uint8),
                        x=np.r_[xy[:, 0], 8.0].astype(np.float32), y=np.r_[xy[:, 1], 4.0].astype(np.float32), az=np.zeros(n, np.float32),
                        ppm=np.ones(n, np.float32), conf=np.ones(n, np.float32))
    monkeypatch.setattr(R, "tying_tracks", lambda m: tr)
    R.read("m", tmp_path / "tags")
    return tr, robot


def _files(tmp_path):
    F = [tmp_path / "m" / f for f in R.OUT_FILES] + [tmp_path / "work/m" / f for f in R.WORK_FILES]
    return {f.name: f.read_bytes() for f in F if f.exists()}


def test_the_first_runs_row_gives_the_first_run_again(monkeypatch, tmp_path):
    _first_run(monkeypatch, tmp_path)
    before = _files(tmp_path)
    reads, sc = json.loads(before["auto_reads.json"])["reads"], pd.read_csv(tmp_path / "work/m/identity/end_scored.csv.gz")
    assert len(reads) > 1
    r = R.apply("m", tmp_path / "tags", {"rows": [752, 1080], "centre": 1002})
    assert r["before"] == r["now"] and r["crops_never_read"] == 0, r
    after = _files(tmp_path)
    assert json.loads(after["auto_reads.json"])["reads"] == reads and after["auto_read_scores.csv"] == before["auto_read_scores.csv"]
    assert after["view_detections.csv"] == before["view_detections.csv"]
    assert json.loads(after["view_cameras.json"])["cameras"] == json.loads(before["view_cameras.json"])["cameras"]
    assert json.loads(after["end_pose.json"]) == json.loads(before["end_pose.json"])
    pd.testing.assert_frame_equal(pd.read_csv(tmp_path / "work/m/identity/end_scored.csv.gz"), sc)
    with np.load(tmp_path / "work/m/headings/looks.npz") as z:
        import io
        with np.load(io.BytesIO(before["looks.npz"])) as y:
            assert len(z["frame"]) == len(y["frame"]) and np.abs(z["x"] - y["x"]).max() < 1e-3 and (z["p"] == y["p"]).all()


def _off_by(tmp_path, robot, name="blue"):
    b, c = pd.read_csv(tmp_path / "m/view_detections.csv"), V.load_cameras("m")["cameras"][name]
    b = b[b.bx != 760]                                            # the crowd's box of _stage_setup
    xy = V.to_field(c, b[b["view"] == name][["bx", "by"]].to_numpy(float) - c["rect"][:2], 0.10)
    return float(np.median(np.hypot(*(xy - robot).T)))


def test_the_right_row_puts_the_robot_where_it_is_and_undo_takes_it_back(monkeypatch, tmp_path):
    tr, robot = _first_run(monkeypatch, tmp_path)
    before, was = _files(tmp_path), _off_by(tmp_path, robot)
    R.apply("m", tmp_path / "tags", {"rows": [752, 1080], "centre": 1002})        # an earlier try leaves nothing behind
    r = R.apply("m", tmp_path / "tags", PLACE)
    assert _off_by(tmp_path, robot) < 0.05 < was, (_off_by(tmp_path, robot), was)
    assert _off_by(tmp_path, robot, "blue2") < 0.05
    doc = json.loads((tmp_path / "m/auto_reads.json").read_text())
    assert doc["reads"][0]["frame"] == 30 and doc["reads"][0]["margin"] == 15.0 and doc["n_reads"] == len(doc["reads"]) == 1 + r["now"]["end_reads"]
    assert doc["side_views_again"]["place"] == PLACE and doc["end_view"]["end_reads"] == r["now"]["end_reads"] >= r["before"]["end_reads"]
    assert json.loads((tmp_path / "m/match.json").read_text())["broadcast"]["side_place"] == PLACE
    with np.load(tmp_path / "work/m/headings/looks.npz") as z:
        s = z["cam"] == 2
        assert s.any() and np.hypot(z["x"][s] - robot[0], z["y"][s] - robot[1]).max() < 0.05 and np.abs(z["az"][s]).max() > 0
        assert (z["x"][~s] == 8.0).all() and (~s).sum() == 1 and len(z["p"]) == len(z["x"])
    assert R.undo("m") and _files(tmp_path) == before


def test_a_match_without_its_side_views(monkeypatch, tmp_path):
    _first_run(monkeypatch, tmp_path)
    before = _files(tmp_path)
    R.apply("m", None, None)
    now = _files(tmp_path)
    assert not {"view_cameras.json", "view_detections.csv", "end_scored.csv.gz", "end_pose.json", "end_crops.csv"} & set(now)
    doc = json.loads(now["auto_reads.json"])
    assert [r["frame"] for r in doc["reads"]] == [30] and doc["reads_per_team"]["1"] == 1 and now["match.json"] == before["match.json"]
    with np.load(tmp_path / "work/m/headings/looks.npz") as z:
        assert z["cam"].tolist() == [0]
    assert R.undo("m") and _files(tmp_path) == before


def test_what_does_not_belong_together_is_refused_and_nothing_changes(monkeypatch, tmp_path):
    _first_run(monkeypatch, tmp_path)
    p = tmp_path / "work/m/identity/end_scores.npz"
    with np.load(p) as z:
        a = dict(z)
    np.savez_compressed(p, **{**a, "scores": a["scores"][:, ::-1]})
    before = _files(tmp_path)
    for broken in (lambda: R.apply("m", tmp_path / "tags", PLACE), lambda: R.apply("m", tmp_path / "nowhere", PLACE),
                   lambda: R.apply("m", tmp_path / "tags", {"rows": [700, 1040], "centre": 900})):
        try:
            broken()
            raise AssertionError("not refused")
        except (ValueError, FileNotFoundError):
            assert _files(tmp_path) == before


def test_the_tying_tracks_come_from_a_copy_without_names(monkeypatch, tmp_path):
    """The tracker runs in a scratch copy as before the matcher: the match's own folders stay as they are, nothing is left behind."""
    from types import SimpleNamespace

    from frc_vision_scout import config

    monkeypatch.setattr(config, "OUT_DIR", tmp_path / "out")
    monkeypatch.setattr(config, "WORK_DIR", tmp_path / "work")
    mine = ["out/m/tracks.csv", "out/m/match_reads.json", "work/m/matcher/decide.csv.gz", "work/m/identity/end_scored.csv.gz", "work/m/track/appearance.npz",
            "work/m/side_first/out/match.json", "work/models/x.pt"]
    for f in mine:
        (tmp_path / f).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / f).write_text("frame,slot\n1,OLD\n")

    def run(cmd, env, **kw):
        o, w = R.Path(env["FRC_OUT_DIR"]), R.Path(env["FRC_WORK_DIR"])
        assert cmd[-1] == "m" and (w / "m/track/appearance.npz").exists() and (w / "models/x.pt").exists()
        assert not [f for f in ("matcher", "identity/end_scored.csv.gz", "side_first") if (w / "m" / f).exists()] and not (o / "m/match_reads.json").exists()
        (o / "m/tracks.csv").write_text("frame,slot\n1,NEW\n")
        return SimpleNamespace(returncode=0, stdout="")

    monkeypatch.setattr(R.subprocess, "run", run)
    assert R.tying_tracks("m").slot.tolist() == ["NEW"]
    assert sorted(str(p.relative_to(tmp_path)) for d in ("out", "work") for p in (tmp_path / d).rglob("*") if p.is_file()) == sorted(mine)
    assert all("OLD" in (tmp_path / f).read_text() for f in mine)
