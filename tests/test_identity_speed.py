"""Tests for the reader speed switches of experiment 23 (frc_vision_scout.identity / identity_endview): settings and
pipeline defaults, folding the adapter into the weights, and reading only tied end-view crops. No model is loaded.
Run: python -m pytest tests"""
import os

import numpy as np
import pandas as pd
import pytest

from frc_vision_scout import identity as I
from frc_vision_scout import identity_endview as IE

TEAMS = {"red": [111, 222, 333], "blue": [444, 555, 666]}
VARS = ["FRC_IDENTITY_STEP", "FRC_IDENTITY_FAST", "FRC_IDENTITY_MERGE_ADAPTER", "FRC_IDENTITY_END_TIED",
        "FRC_IDENTITY_END_PRETRACK", "FRC_IDENTITY_WINDOWS", "FRC_IDENTITY_THREADS"]


@pytest.fixture
def clean_env(monkeypatch):
    for v in VARS:
        monkeypatch.delenv(v, raising=False)
    return monkeypatch


def test_code_defaults_are_the_old_values(clean_env):
    s = I.settings()
    assert (s["step"], s["fast"], s["merge_adapter"], s["end_tied"], s["end_pretrack"]) == (10, 0, 0, 0, "")


def test_pipeline_defaults_fill_only_unset_variables(clean_env):
    clean_env.setenv("FRC_IDENTITY_STEP", "10")       # explicit old value is kept
    clean_env.setenv("FRC_IDENTITY_END_TIED", "")     # empty counts as set: the code default (off)
    added = I.apply_pipeline_defaults()
    assert "FRC_IDENTITY_STEP" not in added and "FRC_IDENTITY_END_TIED" not in added
    s = I.settings()
    assert (s["step"], s["fast"], s["merge_adapter"], s["end_tied"], s["windows"]) == (10, 1, 1, 0, "few4")
    for k in added:
        os.environ.pop(k)


def test_pipeline_defaults_new_values(clean_env):
    added = I.apply_pipeline_defaults()
    s = I.settings()
    assert (s["step"], s["fast"], s["merge_adapter"], s["end_tied"]) == (20, 1, 1, 1)
    assert s["end_pretrack"] == "auto"    # end views on a brand-new match (experiment 24)
    for k in added:
        os.environ.pop(k)


def test_pipeline_defaults_pretrack_can_be_turned_off(clean_env):
    clean_env.setenv("FRC_IDENTITY_END_PRETRACK", "")    # empty counts as set: off, as before experiment 24
    added = I.apply_pipeline_defaults()
    assert "FRC_IDENTITY_END_PRETRACK" not in added
    assert I.settings()["end_pretrack"] == ""
    clean_env.setenv("FRC_IDENTITY_END_PRETRACK", "0")
    assert I.settings()["end_pretrack"] == ""
    for k in added:
        os.environ.pop(k)


def test_pretrack_auto_runs_only_without_tracks(clean_env, monkeypatch, tmp_path):
    """auto: the tracker runs inside identify only when identity_endview.tracks_path finds no tracks.csv."""
    monkeypatch.setattr(IE, "out_dir", lambda m: tmp_path / m)
    s = dict(I.DEFAULTS, endview_tracks="", end_pretrack="auto")
    (tmp_path / "m1").mkdir()
    assert IE.tracks_path("m1", s) is None              # fresh match: pretrack would run
    (tmp_path / "m1" / "tracks.csv").write_text("frame\n")
    assert IE.tracks_path("m1", s) == tmp_path / "m1" / "tracks.csv"   # earlier tracks: used as before


def test_pretrack_values(clean_env):
    for v, want in (("auto", "auto"), ("ALWAYS", "always"), ("0", ""), ("off", "")):
        clean_env.setenv("FRC_IDENTITY_END_PRETRACK", v)
        assert I.settings()["end_pretrack"] == want
    clean_env.setenv("FRC_IDENTITY_END_PRETRACK", "sometimes")
    with pytest.raises(ValueError):
        I.settings()


def test_merge_adapter_matches_separate_layers():
    torch = pytest.importorskip("torch")
    nn = torch.nn

    class LoRALinear(nn.Module):   # the shape of identity.load_adapter's adapter layer
        def __init__(self, base, r=4, alpha=8.0):
            super().__init__()
            self.base, self.scale = base, alpha / r
            self.A = nn.Parameter(torch.randn(r, base.in_features))
            self.B = nn.Parameter(torch.randn(base.out_features, r) * 0.1)

        def forward(self, x):
            return self.base(x) + (x @ self.A.t() @ self.B.t()) * self.scale

    torch.manual_seed(0)
    m = nn.Sequential(LoRALinear(nn.Linear(16, 12)), nn.ReLU(), LoRALinear(nn.Linear(12, 5)))
    x = torch.randn(7, 16)
    with torch.no_grad():
        before = m(x)
        n = I.merge_adapter(m)
        after = m(x)
    assert n == 2 and all(type(k).__name__ != "LoRALinear" for k in m.modules())
    assert torch.allclose(before, after, atol=1e-4)


# ------------------------------------------------------------------ tied end-view crops
def _fake_end_match(n=40, seed=1):
    rng = np.random.default_rng(seed)
    rows = []
    for i in range(n):
        view = "red" if i % 2 else "blue"
        al = "red" if i % 3 else "blue"
        x0 = 100 + 10 * i if view == "red" else 1000 + 10 * i
        rows.append({"frame": 1000 + 10 * (i // 4), "view": view, "x0": x0, "y0": 700.0, "x1": x0 + 60, "y1": 760.0,
                     "conf": 0.9, "alliance": al, "bx": x0 + 30, "by": 745.0, "cx0": 0, "cy0": 0, "overlap": 0.0})
    d = pd.DataFrame(rows)
    crops = [np.zeros((10, 10, 3), np.uint8) for _ in range(n)]
    tied = rng.random(n) < 0.6
    return d, crops, tied


def _run_end(monkeypatch, tmp_path, end_tied):
    d, crops, tied = _fake_end_match()
    pose = {"red": {"ok": True}, "blue": {"ok": True}}
    tr = pd.DataFrame({"frame": [1000], "slot": ["R1"], "status": ["detected"]})
    scored = []

    def fake_score(reader, dd, cr, wset, batch):   # deterministic per (crop position, window), like the model
        S, items = [], []
        for j, r in enumerate(dd.itertuples()):
            for name, _, _ in wset:
                g = np.random.default_rng(int(r.x0) * 7 + len(name))
                S.append(g.normal(0, 8, 6))
                items.append((j, name))
        scored.append(len(dd))
        return np.array(S), items, {"model_calls_s": 0.0, "score_wall_s": 0.0, "preprocess_cpu_s": 0.0}

    def fake_assign(sc, pose_, tr_):   # geometry stand-in: the precomputed tie per crop (by its box)
        key = dict(zip(d.x0, tied))
        sc = sc.copy()
        sc["slot"] = ["R1" if key[x] else "" for x in sc.x0]
        sc["slot_team"] = -1
        sc["d1"], sc["d2"] = 1.0, 99.0
        sc["assign"] = ["ok" if key[x] else "far" for x in sc.x0]
        return sc

    def fake_end_reads(A, tr_, margin):
        A = A[(A.margin >= margin) & (A["assign"] == "ok")]
        return [{"frame": int(r.frame), "x0": float(r.x0), "team": int(r.pred), "margin": round(float(r.margin), 3)}
                for r in A.itertuples()]

    monkeypatch.setattr(IE, "detect_and_pose", lambda m, a, b: (d.copy(), crops, pose, {}))
    monkeypatch.setattr(IE, "assign", fake_assign)
    monkeypatch.setattr(IE, "end_reads", fake_end_reads)
    monkeypatch.setattr(IE, "work_dir", lambda m, name="": tmp_path)
    monkeypatch.setattr(IE.cfg, "use_match", lambda m: 30.0)
    monkeypatch.setattr(I, "score_windows", fake_score)
    s = {"windows": "few4", "batch": 48, "end_margin": 2.0, "end_tied": end_tied, "endview_tracks": ""}
    reads, meta = IE.run("m", None, TEAMS, s, {"match_start": 1000, "match_end": 1200}, tracks=tr)
    return reads, meta, scored, d, tied


def test_end_tied_reads_only_tied_crops_and_matches_replay(monkeypatch, tmp_path):
    reads_all, meta_all, sc_all, d, tied = _run_end(monkeypatch, tmp_path, 0)
    reads_t, meta_t, sc_t, _, _ = _run_end(monkeypatch, tmp_path, 1)
    assert sc_all == [len(d)] and sc_t == [int(tied.sum())]
    assert meta_t["crops_tied_read"] == int(tied.sum()) and meta_t["crops"] == len(d)
    # replay of experiment 20 (exp20lib.MatchReads.end_reads): all crops scored, medians over the tied crops only
    z = np.load(tmp_path / "end_scores.npz")
    assert set(z["crop"].tolist()) == set(np.where(tied)[0].tolist())   # indices still index end_crops.csv
    assert "tied" in pd.read_csv(tmp_path / "end_crops.csv").columns
    _, _, _, _, _ = _run_end(monkeypatch, tmp_path, 0)
    za = np.load(tmp_path / "end_scores.npz")
    sel = tied[za["crop"]]
    items = list(zip(za["crop"][sel].tolist(), za["window"][sel].astype(str).tolist()))
    sc = I.summarise(d, za["scores"][sel], items, TEAMS).reset_index(drop=True)
    sc = sc[sc.margin >= 2.0]
    want = [{"frame": int(r.frame), "x0": float(r.x0), "team": int(r.pred), "margin": round(float(r.margin), 3)}
            for r in sc.itertuples()]
    assert reads_t == want and len(want) > 0
    assert "tied" not in pd.read_csv(tmp_path / "end_crops.csv").columns   # switch off: file as before


def test_a_failed_try_leaves_no_thread_and_no_crops_behind():
    """The card ran full in the middle of a match: the step is tried again, so what the failed try held has to go (experiment 105)."""
    import gc
    import threading
    import time
    import weakref

    class Crop(np.ndarray):
        pass

    class Full:
        device, candidates = "cpu", [1]

        def pixels(self, ims):
            return np.zeros((len(ims), 3, 8, 8), np.float32)

        def score(self, pv):
            raise RuntimeError("CUDA out of memory")

    def attempt():
        crops = [np.zeros((90, 90, 3), np.uint8).view(Crop) for _ in range(300)]
        d = pd.DataFrame(dict(x0=[10.0] * 300, y0=10.0, x1=80.0, y1=80.0, cx0=0, cy0=0))
        try:
            I.score_windows(Full(), d, crops, I.WINDOW_SETS["few4"], 48)
        except RuntimeError:
            return weakref.ref(crops[0])

    before = threading.active_count()
    held = [attempt() for _ in range(3)]
    end = time.time() + 10
    while threading.active_count() > before and time.time() < end:
        time.sleep(0.05)
    gc.collect()
    assert threading.active_count() == before and [w() for w in held] == [None] * 3
