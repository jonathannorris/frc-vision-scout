"""Tests for the batch speed switches (experiments 29 and 37): FRC_SHARE_BLOBS (the score-bar pass also makes the
shots blobs), FRC_BATCH_PRETRACK_CPU (identify's tracker pass on a CPU worker) and FRC_BATCH_GPU_PROCS. Light: no
models, no videos (synthetic frames only, a few MB).

    PYTHONPATH=src .venv/bin/python data/work/exp23_reader_fast_20261213/scripts/run_tests_nopytest.py \
        tests/test_batch_speed.py
"""
import json
import types

import numpy as np
import pandas as pd

from frc_vision_scout import batch, identity, shots_detect


# ------------------------------------------------------------------------------------------ shared blobs (FRC_SHARE_BLOBS)
def _frames(n, seed=0):
    """Synthetic field views: a static yellow block (background) and two moving yellow squares."""
    rng = np.random.default_rng(seed)
    for i in range(n):
        f = np.zeros((shots_detect.TOP, 1920, 3), np.uint8)
        f[:] = rng.integers(0, 40, 3, dtype=np.uint8)
        f[300:330, 100:160] = (0, 220, 230)             # never moves -> background
        x = 200 + 9 * i
        f[200:207, x:x + 7] = (0, 220, 230)             # moving ball, 49 px
        y = 100 + (i * 7) % 300
        f[y:y + 5, 900 + 3 * i:905 + 3 * i] = (10, 230, 240)
        yield i, f


def test_pack_unpack_exact_types():
    items = [(7, [(1.25, 2.5, 6, 2, 3), (100.0, 3.0000000001, 360, 20, 18)]), (8, []), (9, [(0.1, 0.2, 7, 3, 3)])]
    z = shots_detect.pack_blobs(items)
    back = list(shots_detect.unpack_blobs(z, 0, 100))
    assert back == items
    for _, bl in back:
        for t in bl:
            assert [type(v) for v in t] == [float, float, int, int, int]
    assert list(shots_detect.unpack_blobs(z, 8, 9)) == [(8, [])]


def test_shared_blobs_equal_seeked_stock(tmp_path, monkeypatch):
    import frc_vision_scout.config as cfg

    n, f0, f1 = 40, 12, 30
    monkeypatch.setattr(cfg, "WORK_DIR", tmp_path)
    monkeypatch.setattr(shots_detect, "_signature", lambda m: {"sig": 1})
    # stock: seek to f_start - H, as detect_blobs does
    stock = list(shots_detect._blobs_from_frames(((i, f) for i, f in _frames(n) if i >= f0 - shots_detect.H
                                                  and i < f1 + shots_detect.H), f0, 0, 0))
    stock = [(i, b) for i, b in stock if i < f1]
    assert any(b for _, b in stock), "the synthetic frames must produce blobs"
    col = shots_detect.BlobCollector("mX", threads=2)
    for _ in col.tee(_frames(n)):
        pass
    assert col.close(True) is not None
    monkeypatch.setenv("FRC_SHARE_BLOBS", "1")
    monkeypatch.setattr(shots_detect, "_video_gone", lambda m: False)      # (the frames are made up: no file)
    got = list(shots_detect.detect_blobs("mX", f0, f1))
    assert got == stock
    # a different video signature -> not used
    monkeypatch.setattr(shots_detect, "_signature", lambda m: {"sig": 2})
    assert shots_detect.load_shared("mX", f0, f1) is None


def test_collector_incomplete_writes_nothing(tmp_path, monkeypatch):
    import frc_vision_scout.config as cfg

    monkeypatch.setattr(cfg, "WORK_DIR", tmp_path)
    monkeypatch.setattr(shots_detect, "_signature", lambda m: {"sig": 1})
    col = shots_detect.BlobCollector("mY", threads=0)
    for i, _ in col.tee(_frames(20)):
        if i == 10:
            break
    assert col.close(False) is None
    assert shots_detect.load_shared("mY", 0, 5) is None


# ------------------------------------------------------------------------------------------ identify split (FRC_BATCH_PRETRACK_CPU)
def _identity_fixture(tmp_path, monkeypatch):
    import frc_vision_scout.config as cfg
    from frc_vision_scout import identity_endview, track

    monkeypatch.setattr(cfg, "OUT_DIR", tmp_path / "out")
    monkeypatch.setattr(cfg, "WORK_DIR", tmp_path / "work")
    monkeypatch.setattr(identity, "out_dir", lambda m: cfg.out_dir(m))
    monkeypatch.setattr(identity, "work_dir", lambda m, n="": cfg.work_dir(m, n))
    monkeypatch.setattr(cfg, "use_match", lambda m: None)
    calls = []

    def fake_track_run(m, sheet=True, auto_identity=False):
        calls.append(("track", m))
        doc = json.loads((cfg.out_dir(m) / identity.READS_FILE).read_text())
        pd.DataFrame({"frame": [0, 0], "slot": ["R1", "B1"], "status": ["detected", "coasted"],
                      "n_reads": [doc["n_reads"]] * 2}).to_csv(cfg.out_dir(m) / "tracks.csv", index=False)
    monkeypatch.setattr(track, "run", fake_track_run)

    def fake_end(m, reader, teams, s, sel, tracks=None):
        calls.append(("end", m, len(tracks), reader.candidates))
        return [{"frame": 5, "u": 1.0, "v": 2.0, "team": teams["red"][0], "margin": 12.0, "alliance": "red",
                 "det_conf": 0.9, "box": [0, 0, 1, 1], "source": "automatic"}], {"timing_s": {"total": 1.0},
                                                                                "end_reads": 1}
    monkeypatch.setattr(identity_endview, "run", fake_end)
    monkeypatch.setattr(identity_endview, "tracks_path", lambda m, s: None)

    class R:
        device, dtype, adapter_info, load_s, candidates = "cpu", "torch.float32", None, 0.0, []

        def set_candidates(self, c, splits="own"):
            self.candidates = list(c)
    reader = R()
    monkeypatch.setattr(identity, "get_reader", lambda s: reader)
    teams = {"red": [1, 2, 3], "blue": [4, 5, 6]}
    sc = pd.DataFrame({"frame": [0, 20], "alliance": ["red", "blue"], "conf": [.9, .8], "x0": [1., 2], "y0": [1., 2],
                       "x1": [5., 6], "y1": [5., 6], "bx": [3., 4], "by": [4., 5], "overlap": [0., 0],
                       "n_windows": [4, 4], "pred": [1, 5], "second": [2, 4], "margin": [12.5, 3.0],
                       "cand1_score": [1., 2], "cand2_score": [0., 1], "cand3_score": [0., 0],
                       **{f"s{t}": [0.1 * t, 0.2] for t in range(1, 7)}})
    s = identity.settings(endview=1, end_pretrack="auto", windows="few4")
    sel = {"candidates": 2, "match_start": 0, "match_end": 100}
    return calls, reader, teams, sc, s, sel


def _strip(doc):
    doc = dict(doc)
    doc.pop("created", None)
    doc["timing_s"] = None
    if "end_view" in doc:
        ev = dict(doc["end_view"])
        ev["pretrack"] = {k: v for k, v in ev["pretrack"].items() if k != "seconds"}
        doc["end_view"] = ev
    return doc


def test_split_equals_inline(tmp_path, monkeypatch):
    calls, reader, teams, sc, s, sel = _identity_fixture(tmp_path, monkeypatch)
    reader.set_candidates(teams["red"] + teams["blue"])
    od = tmp_path / "out"
    timing = {"score_wall_s": 1.0, "model_calls_s": 1.0, "preprocess_cpu_s": 0.1}
    # inline (stock): pretrack + end views + finish
    tracks, pre = identity.pretrack("mA", sc.copy(), teams, s, sel)
    er, em = __import__("frc_vision_scout.identity_endview", fromlist=["x"]).run("mA", reader, teams, s, sel, tracks)
    em["pretrack"] = pre
    identity._finish("mA", reader, sc.copy(), teams, s, sel, None, timing, 0.5, 0.0, 2, 8, er, em, pre, 3.0)
    a_doc = json.loads((od / "mA" / identity.READS_FILE).read_text())
    a_csv = (od / "mA" / identity.SCORES_FILE).read_bytes()
    a_tr = (od / "mA" / "tracks.csv").read_bytes()
    # split: main (writes interim + state), tracker pass (CPU), end (GPU), in a "fresh" reader state
    r = identity.split_main("mA", sc.copy(), teams, s, sel, dict(casc=None, timing=timing, t_crop=0.5, load_s=0.0,
                                                                 n_crops=2, n_items=8, main_s=2.0))
    assert r["pending_end_view"]
    assert json.loads((od / "mA" / identity.READS_FILE).read_text())["pretrack_interim"]
    reader.candidates = [9, 9, 9, 9, 9, 9]          # another match was read in between
    identity.pretrack_cpu("mA")
    assert (od / "mA" / "tracks.csv").read_bytes() == a_tr
    identity.run_end("mA")
    b_doc = json.loads((od / "mA" / identity.READS_FILE).read_text())
    assert (od / "mA" / identity.SCORES_FILE).read_bytes() == a_csv
    assert _strip(a_doc) == _strip(b_doc)
    assert calls[-1][3] == [1, 2, 3, 4, 5, 6]          # candidates set again before the end views
    assert not (tmp_path / "work" / "mA" / "identity" / identity.SPLIT_STATE).exists()


def test_split_enabled_flag(monkeypatch):
    monkeypatch.delenv("FRC_BATCH_PRETRACK_CPU", raising=False)
    assert not identity.split_enabled()
    monkeypatch.setenv("FRC_BATCH_PRETRACK_CPU", "1")
    assert identity.split_enabled()


# ------------------------------------------------------------------------------------------ batch bookkeeping
def _fake_runner(monkeypatch):
    monkeypatch.setattr(batch, "save_status", lambda st: None)
    r = types.SimpleNamespace(st={"m": {"stages": {}, "info": {}}}, phase={}, det_q=[("detect", "n")], cpu=[],
                              split_main={}, split_pre={}, logs=[], after=[], updated=[])
    r.push = lambda prio, kind, args: r.cpu.append((prio, kind, args))
    r.log = lambda msg: r.logs.append(msg)
    r.update = lambda m, res: (r.updated.append(res), r.st[m]["stages"].update(res["stages"]))
    r.after_identify = lambda m: r.after.append(m)
    r.refresh = r.save = lambda m: None
    return r


def test_batch_split_flow(monkeypatch):
    r = _fake_runner(monkeypatch)
    f = batch.Runner._finish_split
    main = {"status": "ok", "seconds": 40.0, "result": {"pending_end_view": True}}
    assert f(r, "identify", "m", {"stages": {"identify": main}})
    assert r.st["m"]["stages"]["identify"]["status"] == "running" and r.cpu == [(-3, "pretrack", ("m",))]
    assert f(r, "pretrack", "m", {"stages": {"pretrack": {"status": "ok", "seconds": 15.0}}})
    assert r.det_q[0] == ("identify_end", "m")
    end = {"status": "ok", "seconds": 30.0, "result": {}}
    assert f(r, "identify_end", "m", {"stages": {"identify": end}})
    assert r.st["m"]["stages"]["identify"]["seconds"] == 70.0
    assert r.st["m"]["stages"]["identify"]["split"] == {"main_s": 40.0, "end_s": 30.0, "pretrack_s": 15.0}
    assert r.after == ["m"]
    # an ordinary identify result (no split) is not handled here
    assert not f(r, "identify", "m", {"stages": {"identify": {"status": "ok", "result": {}}}})
    assert not f(r, "detect", "m", {"stages": {}})


def test_batch_split_pretrack_failure(monkeypatch):
    r = _fake_runner(monkeypatch)
    f = batch.Runner._finish_split
    f(r, "identify", "m", {"stages": {"identify": {"status": "ok", "seconds": 1, "result": {"pending_end_view": 1}}}})
    assert f(r, "pretrack", "m", {"stages": {"pretrack": {"status": "failed", "error": "boom"}}})
    assert r.st["m"]["stages"]["identify"]["status"] == "failed"
    assert "boom" in r.st["m"]["stages"]["identify"]["error"]
    assert r.after == ["m"] and ("identify_end", "m") not in r.det_q


def test_split_finish_keeps_the_end_view_skipped_note(tmp_path, monkeypatch):
    """_finish (shared by run and run_end) still writes main's end_view_skipped note for a full-frame layout."""
    calls, reader, teams, sc, s, sel = _identity_fixture(tmp_path, monkeypatch)
    timing = {"score_wall_s": 1.0, "model_calls_s": 1.0, "preprocess_cpu_s": 0.1}
    identity._finish("mB", reader, sc.copy(), teams, dict(s, endview=0), sel, None, timing, 0.5, 0.0, 2, 8, None, None,
                     None, 3.0, "no end views here")
    doc = json.loads((tmp_path / "out" / "mB" / identity.READS_FILE).read_text())
    assert doc["end_view_skipped"] == "no end views here" and "end_view" not in doc
    identity._finish("mB", reader, sc.copy(), teams, dict(s, endview=0), sel, None, timing, 0.5, 0.0, 2, 8, None, None,
                     None, 3.0)
    assert "end_view_skipped" not in json.loads((tmp_path / "out" / "mB" / identity.READS_FILE).read_text())


def test_switches_are_off_by_default(monkeypatch):
    for k in ("FRC_BATCH_PRETRACK_CPU", "FRC_BATCH_GPU_PROCS", "FRC_SHARE_BLOBS"):
        monkeypatch.delenv(k, raising=False)
    assert not identity.split_enabled() and not shots_detect.shared_enabled() and batch.gpu_procs_setting() == 1
    for v, want in (("2", 2), ("0", 1), ("", 1), ("x", 1), ("3", 3)):
        monkeypatch.setenv("FRC_BATCH_GPU_PROCS", v)
        assert batch.gpu_procs_setting() == want
    monkeypatch.setenv("FRC_BATCH_PRETRACK_CPU", "0")
    monkeypatch.setenv("FRC_SHARE_BLOBS", "0")
    assert not identity.split_enabled() and not shots_detect.shared_enabled()


def test_shared_blobs_signature_names_the_layout(tmp_path, monkeypatch):
    """A match.json broadcast layout written after the score-bar pass makes the stored blobs unusable."""
    import frc_vision_scout.config as cfg
    from frc_vision_scout import layout

    v = tmp_path / "v.mp4"
    v.write_bytes(b"x" * 10)
    monkeypatch.setattr(cfg, "video_path", lambda m: v)
    monkeypatch.setattr(cfg, "video_frame_step", lambda m: 1)
    monkeypatch.setattr(layout, "match_spec", lambda m: layout.STANDARD)
    a = shots_detect._signature("mZ")
    assert a["layout"] == layout.STANDARD.as_dict() and a == shots_detect._signature("mZ")
    monkeypatch.setattr(layout, "match_spec", lambda m: layout.spec_from({"field_y0": 270, "end_views": False}))
    assert shots_detect._signature("mZ") != a


def test_batch_split_gpu_death_during_end_views(monkeypatch):
    """A failure record for the end-view task lands on the identify stage and stops the match there."""
    r = _fake_runner(monkeypatch)
    f = batch.Runner._finish_split
    f(r, "identify", "m", {"stages": {"identify": {"status": "ok", "seconds": 1, "result": {"pending_end_view": 1}}}})
    f(r, "pretrack", "m", {"stages": {"pretrack": {"status": "ok", "seconds": 2.0}}})
    assert f(r, "identify_end", "m", {"stages": {"identify": {"status": "failed", "error": "GPU process died"}}})
    assert r.st["m"]["stages"]["identify"]["status"] == "failed" and r.after == ["m"]
    assert r.split_main == {} and r.split_pre == {}
