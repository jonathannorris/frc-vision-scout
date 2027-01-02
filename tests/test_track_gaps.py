"""track_gaps.py: places for a robot that no camera sees."""
import numpy as np
import pytest

from frc_vision_scout import track_gaps as TG

FPS = 30.0


def straight(a, b, n):
    """(n, 4) from a to b at constant speed"""
    a, b = np.asarray(a, float), np.asarray(b, float)
    p = a + (b - a) * np.linspace(0, 1, n)[:, None]
    return np.c_[p, np.broadcast_to((b - a) / (n - 1) * FPS, (n, 2))]


def match(gap=(100, 220), n=400):
    """R1 drives straight across the middle and is lost on the way; B1 stands far off in plain view"""
    X = {"R1": straight((6.2, 2.0), (10.2, 2.0), n), "B1": straight((8.0, 7.0), (8.0, 7.0), n)}
    seen = {s: np.ones(n, bool) for s in X}
    seen["R1"][gap[0]:gap[1]] = False
    boxes = {s: np.full((n, 5), np.nan) for s in X}
    return X, seen, boxes


def to_image(p):
    return np.asarray(p) * 100.0


def fill(X, seen, boxes):
    new = {s: x.copy() for s, x in X.items()}
    return new, TG.fill(new, seen, boxes, to_image, FPS)


def test_off_unless_asked(monkeypatch):
    monkeypatch.delenv(TG.ENV, raising=False)
    assert not TG.enabled()
    monkeypatch.setenv(TG.ENV, "1")
    assert TG.enabled()


def test_only_the_gap_changes_and_its_ends_meet():
    X, seen, boxes = match()
    new, log = fill(X, seen, boxes)
    assert log == {"gaps": 1, "frames": 120, "frames_in_hub": 0}
    for s in X:
        assert np.array_equal(new[s][seen[s]], X[s][seen[s]])
    step = np.hypot(*np.diff(new["R1"][:, :2], axis=0).T) * FPS
    assert step.max() < 5.0                       # no jump into or out of the gap
    assert np.isfinite(new["R1"]).all()


def test_short_and_open_gaps_are_left_alone():
    for gap in ((100, 130), (0, 90), (300, 400)):
        X, seen, boxes = match(gap)
        new, log = fill(X, seen, boxes)
        assert log["gaps"] == 0 and np.array_equal(new["R1"], X["R1"])


def test_a_robot_that_did_not_play_has_no_place():
    X, seen, boxes = match()
    X["B2"], seen["B2"], boxes["B2"] = np.full((400, 4), np.nan), np.zeros(400, bool), np.full((400, 5), np.nan)
    new, log = fill(X, seen, boxes)
    assert log["gaps"] == 1 and np.isnan(new["B2"]).all()


def test_path_keeps_out_of_a_hub():
    from frc_vision_scout.field_geometry import HUB_BLUE, HUB_SIZE

    X, seen, boxes = match((50, 350))
    X["R1"] = straight((HUB_BLUE[0], 1.0), (HUB_BLUE[0], 7.0), 400)     # the smoother's straight path runs through the hub
    new, _ = fill(X, seen, boxes)
    inside = lambda p: (np.abs(p[:, 0] - HUB_BLUE[0]) < HUB_SIZE / 2) & (np.abs(p[:, 1] - HUB_BLUE[1]) < HUB_SIZE / 2)
    F = TG.Filler(X, seen, boxes, to_image, FPS)
    assert not F.free[inside(np.c_[F.px.ravel(), F.py.ravel()]).reshape(F.px.shape)].any()
    assert inside(X["R1"][50:350]).sum() > 50


def test_one_way_round_a_hub_not_the_mean_of_two():
    from frc_vision_scout.field_geometry import HUB_BLUE, HUB_SIZE

    X, seen, boxes = match((50, 350))
    X["R1"] = straight((HUB_BLUE[0] - 1.6, HUB_BLUE[1]), (HUB_BLUE[0] + 1.6, HUB_BLUE[1]), 400)
    X["B1"][:, :2] = (14.0, 7.0)
    new, _ = fill(X, seen, boxes)
    p = new["R1"][50:350]
    assert not ((np.abs(p[:, 0] - HUB_BLUE[0]) < HUB_SIZE / 2) & (np.abs(p[:, 1] - HUB_BLUE[1]) < HUB_SIZE / 2)).any()
    assert np.hypot(*np.diff(new["R1"][:, :2], axis=0).T).max() * FPS < 16 * 0.3048


def test_avoids_carpet_where_robots_are_always_seen():
    """another robot is seen all along the straight way, and gets lost beside it: the lost robot is looked for there"""
    n = 1200
    X = {"R1": straight((7.0, 2.0), (9.5, 2.0), n), "B1": straight((7.0, 2.0), (9.5, 2.0), n), "B2": straight((7.0, 3.5), (9.5, 3.5), n)}
    X["R1"][:] = np.r_[straight((7.0, 2.0), (7.0, 2.0), 500), straight((7.0, 2.0), (9.5, 2.0), 240), straight((9.5, 2.0), (9.5, 2.0), 460)]
    seen = {s: np.ones(n, bool) for s in X}
    seen["R1"][500:740] = False
    seen["B2"][np.arange(n) % 40 < 25] = False     # lost for a moment again and again on the line y = 3.5
    X["B1"][450:800, :2] += (0, -1.2)              # not in the way itself while R1 is lost
    boxes = {s: np.full((n, 5), np.nan) for s in X}
    F = TG.Filler(X, seen, boxes, to_image, FPS)
    c = lambda x, y: F.map[int(x / TG.CELL_M), int(y / TG.CELL_M)]
    assert c(8.2, 2.0) > 0.8 > 0.6 > c(8.2, 3.5)
    assert F.path("R1", 500, 740)[120, 1] > 2.2


def test_motion_shares_add_up():
    A = TG._transitions()
    assert A.shape == (TG.MODES, TG.MODES) and A.sum(1) == pytest.approx(1)
    assert A[1, 1] > A[1, 3] and A[2, 2] == pytest.approx(A[5, 5])


def test_a_curve_past_a_hub_is_not_bent_into_it():
    """a short gap: the change the evidence makes must not push the smoother's path through a hub"""
    from frc_vision_scout.field_geometry import HUB_BLUE, HUB_SIZE

    for r in (0.65, 0.8, 1.0):
        X, seen, boxes = match((150, 240))
        t = np.linspace(-np.pi / 2, np.pi / 2, 90)
        x = X["R1"]
        x[150:240, :2] = np.c_[HUB_BLUE[0] + r * np.cos(t), HUB_BLUE[1] + (r + .2) * np.sin(t)]
        x[:150, :2] = x[150, :2] + np.c_[np.linspace(-3, 0, 150), np.zeros(150)]
        x[240:, :2] = x[239, :2] + np.c_[np.linspace(0, -3, 160), np.zeros(160)]
        x[:, 2:] = np.gradient(x[:, :2], axis=0) * FPS
        new, _ = fill(X, seen, boxes)
        p = new["R1"][150:240]
        assert not ((np.abs(p[:, 0] - HUB_BLUE[0]) < HUB_SIZE / 2) & (np.abs(p[:, 1] - HUB_BLUE[1]) < HUB_SIZE / 2)).any()


def test_a_picture_without_the_camera_says_nothing():
    """all robots gone for ten seconds, one of them parked on both sides of it: it stays where it was"""
    n = 700
    X = {"R1": straight((6.2, 2.0), (6.2, 2.0), n), "B1": straight((8.0, 7.0), (8.0, 7.0), n)}
    seen = {s: np.r_[np.ones(200, bool), np.zeros(300, bool), np.ones(200, bool)] for s in X}
    boxes = {s: np.full((n, 5), np.nan) for s in X}
    away = TG.camera_away(np.arange(n), [f for f in range(n) if not 200 <= f < 500])
    assert away.sum() == 300
    new = {s: x.copy() for s, x in X.items()}
    TG.fill(new, seen, boxes, to_image, FPS, away)
    assert np.hypot(*(new["R1"][:, :2] - X["R1"][:, :2]).T).max() < 0.5


def test_camera_away_needs_another_camera_or_several_empty_pictures():
    f = np.arange(100, 120)
    assert not TG.camera_away(f, [x for x in f if x not in (105, 106, 107, 108)]).any()
    assert TG.camera_away(f, [x for x in f if not 105 <= x < 110]).tolist() == [105 <= x < 110 for x in f]
    assert TG.camera_away(f, f, {102, 500}).tolist() == [x == 102 for x in f]


def table(**kw):
    import pandas as pd

    return pd.DataFrame({"frame": [1, 1, 2, 2], "slot": ["R1", "R2"] * 2, **{c: 1.0 for c in TG.COLUMNS[:-1]}, "zone": "neutral_zone", "status": "coasted", **kw})


def places(frames=(2,), slots=("R1",)):
    import pandas as pd

    return pd.DataFrame({"frame": list(frames), "slot": list(slots), **{c: 3.0 for c in TG.COLUMNS[:-1]}, "zone": "outside"})


def test_the_file_beside_the_tracks(tmp_path):
    tr = table()
    tr.to_csv(tmp_path / "tracks.csv", index=False)
    assert TG.shown(tr, tmp_path) is tr
    TG.write(tmp_path, [places()])
    new = TG.shown(tr, tmp_path)
    assert new.x_m.tolist() == [1, 1, 3, 1] and new.zone.tolist()[2] == "outside" and tr.x_m.tolist() == [1, 1, 1, 1]
    TG.write(tmp_path, [])
    assert (tmp_path / TG.FILE).exists() and TG.shown(tr, tmp_path) is tr
    TG.write(tmp_path, None)
    assert not (tmp_path / TG.FILE).exists()


def test_only_a_robot_no_camera_saw_gets_another_place(tmp_path):
    from frc_vision_scout import dashboard_export as D

    for kw in ({"status": ["detected", "absent", "coasted", "coasted"]}, {"pos_state": ["d", "v", "c", "c"]}):
        tr = table(**kw)
        tr.to_csv(tmp_path / "tracks.csv", index=False)
        TG.write(tmp_path, [places((1, 1, 2), ("R1", "R2", "R1"))])
        assert TG.shown(tr, tmp_path).x_m.tolist() == [1, 1, 3, 1]
        got = D.places_shown(*(D.read_csv_stable(tmp_path / f)[0] for f in ("tracks.csv", TG.FILE)))
        assert [float(x) for x in got.col("x_m")] == [1, 1, 3, 1]


def test_a_file_of_other_tracks_changes_nothing(tmp_path, monkeypatch):
    """tracks.csv made anew, the file left from the run before: neither the export, the pictures nor the summary take it"""
    from frc_vision_scout import dashboard_export as D
    from frc_vision_scout import render as R
    from frc_vision_scout import stalls

    od = tmp_path / "m"
    od.mkdir()
    monkeypatch.setattr(D, "OUT_DIR", tmp_path)
    monkeypatch.setattr(D, "_settle", lambda p: None)
    monkeypatch.setattr(R, "out_dir", lambda m: od)
    monkeypatch.setattr(stalls, "frame_map", lambda m: stalls.FrameMap([]))
    (od / "overlay.csv").write_text("frame,t,phase\n1,0,auto\n")
    tr = table(team=1, alliance="red", x0=0.0, y0=0.0, x1=0.0, y1=0.0)
    tr.to_csv(od / "tracks.csv", index=False)
    TG.write(od, [places()])
    assert TG.FILE in D.load_sources("m", 0, 0)[0] and R.shown_tracks("m").x_m.tolist() == [1, 1, 3, 1]
    table(team=1, alliance="red", x0=0.0, y0=0.0, x1=0.0, y1=0.0, x_m=2.0).to_csv(od / "tracks.csv", index=False)
    src, sig = D.load_sources("m", 0, 0)
    assert TG.FILE not in src and TG.FILE not in sig
    assert R.shown_tracks("m").x_m.tolist() == [2, 2, 2, 2]


def test_the_pictures_hold_the_new_place_over_a_cut_in_the_middle_of_a_gap(tmp_path, monkeypatch):
    import pandas as pd

    from frc_vision_scout import render as R
    from frc_vision_scout import stalls

    slots = ["R1", "R2", "R3", "B1", "B2", "B3"]
    fm = stalls.FrameMap([(3, 5)])
    tr = pd.concat([table().iloc[:1].assign(frame=f, t=f / 30, slot=s) for f in range(1, 7) for s in slots], ignore_index=True)      # frames 3 and 4: the place of frame 2
    tr.to_csv(tmp_path / "tracks.csv", index=False)
    TG.write(tmp_path, [places((2, 5), ("R1", "R1"))])
    monkeypatch.setattr(R, "out_dir", lambda m: tmp_path)
    monkeypatch.setattr(stalls, "frame_map", lambda m: fm)
    got = R.shown_tracks("m")
    assert got[got.slot == "R1"].x_m.tolist() == [1, 3, 3, 3, 3, 1] and got[got.slot == "R2"].x_m.tolist() == [1] * 6
    assert got.frame.tolist() == tr.frame.tolist() and got.slot.tolist() == tr.slot.tolist()


# a run that starts after tracking keeps the match's own way, whatever the setting says now
M = "2026xxtst_qm1"


@pytest.fixture(params=[("1", False), ("0", True)], ids=["on now, made without", "off now, made with"])
def made_the_other_way(request, tmp_path, monkeypatch):
    from frc_vision_scout import batch, cli

    setting, file = request.param
    monkeypatch.setenv(TG.ENV, setting)
    for mod in (batch, batch.cfg):
        for k in ("OUT_DIR", "WORK_DIR"):
            monkeypatch.setattr(mod, k, tmp_path / k)
    od = tmp_path / "OUT_DIR" / M
    od.mkdir(parents=True)
    monkeypatch.setattr(cli, "_od", lambda m: od)
    for s in ("track", "fuel"):
        for p in cli.stage_outputs(s, M):
            p.write_text("{}")
    table().to_csv(od / "tracks.csv", index=False)
    if file:
        TG.write(od, [places()])
    monkeypatch.setattr(batch, "stage_outputs", lambda m, s: [od / "tracks.csv"] if s == "track" else [])
    monkeypatch.setattr(batch, "calibration_meta", lambda m: {"root": m, "reused_from": None, "auto": False, "approved": False, "trusted": True, "approved_by": None})
    return od


def finished_runner(od, **kw):
    import json
    import types

    from frc_vision_scout import batch

    st = {s: {"status": "ok"} for s in batch.STAGES_MF} | {"track": {"status": "ok", "result": {"identity_source": "combined"}}}
    (od / "status.json").write_text(json.dumps({"match": M, "stages": st, "info": {}}))
    return batch.Runner([M], types.SimpleNamespace(**{**dict(until=None, force=False, from_stage=None, no_export=False, trim="light", redo_calibration=False, workers=1), **kw}))


def test_an_ordinary_batch_does_not_track_again(made_the_other_way, monkeypatch):
    monkeypatch.setenv("FRC_IDENTITY_AUTO", "0")
    assert finished_runner(made_the_other_way).post_todo(M) == []
    assert finished_runner(made_the_other_way, from_stage="fuel").post_todo(M) == ["fuel", "figures", "export", "trim"]
    assert finished_runner(made_the_other_way, from_stage="track").post_todo(M)[0] == "track"


def test_combined_naming_does_not_track_again(made_the_other_way, monkeypatch):
    from frc_vision_scout import identity_combine

    monkeypatch.setenv("FRC_IDENTITY_AUTO", "1")
    monkeypatch.delenv("FRC_IDENTITY_MODE", raising=False)
    monkeypatch.delenv(identity_combine.FALLBACK_ENV, raising=False)

    def tasks(**kw):
        r, out = finished_runner(made_the_other_way, **kw), []
        assert r.mf and r.cb
        monkeypatch.setattr(r, "push", lambda *a: out.append(a))
        monkeypatch.setattr(r, "mf_library", lambda m, reader_ran: None)
        r.mf_advance(M)
        return [t[2][1] for t in out if t[1] == "post"]

    assert tasks() == []
    assert tasks(from_stage="fuel") == [["fuel", "figures", "export", "trim"]]
    assert tasks(from_stage="track") == [["track"]]


def test_the_command_line_does_not_track_again(made_the_other_way, monkeypatch):
    from frc_vision_scout import cli, track
    from frc_vision_scout.seasons.y2026 import fuel, fuel_views

    ran = []
    monkeypatch.setattr(track, "run", lambda *a, **k: ran.append("track"))
    monkeypatch.setattr(fuel, "run", lambda *a, **k: ran.append("fuel"))
    monkeypatch.setattr(fuel_views, "enabled", lambda: False)
    monkeypatch.setattr(cli, "check_inputs", lambda *a, **k: None)
    before = {p.name: p.read_bytes() for p in made_the_other_way.iterdir()}
    assert not cli.run_stage("track", M) and cli.run_stage("fuel", M, force=True)
    assert ran == ["fuel"] and {p.name: p.read_bytes() for p in made_the_other_way.iterdir()} == before


def test_export_takes_the_hidden_places():
    from frc_vision_scout import dashboard_export as D

    head = ["frame", "slot", *TG.COLUMNS, "status"]
    tr = D.Table("tracks.csv", head, [["1", "R1", *"1111111", "a", "coasted"], ["2", "R1", *"1111111", "a", "detected"]])
    hid = D.Table(TG.FILE, head[:-1], [["1", "R1", *"2222222", "b"]])
    assert D.places_shown(tr, None) is tr
    got = D.places_shown(tr, hid)
    assert got.rows == [["1", "R1", *"2222222", "b", "coasted"], tr.rows[1]] and tr.rows[0][2] == "1"
