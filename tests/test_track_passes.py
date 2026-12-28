"""track.run_passes: which passes a match gets, and that only the pass that is the result makes names and files."""
import os

import numpy as np
import pandas as pd

from frc_vision_scout import identity as ID
from frc_vision_scout import track as T
from frc_vision_scout import track_joint as TJ
from frc_vision_scout import track_views as TV

M = "2026zz_qm1"


def _passes(tmp_path, monkeypatch, tops, views=True, joint=False):
    """run_passes with made-up passes. tops(views switched on, observations left out) -> top speed of R1. -> (passes made, finished, report)"""
    monkeypatch.setattr(T, "out_dir", lambda m: tmp_path)
    monkeypatch.setattr(T, "work_dir", lambda m, sub=None: tmp_path)
    monkeypatch.setattr(TJ, "active", lambda m: joint)
    monkeypatch.delenv(TV.ENV, raising=False)
    made, finished = [], []

    def one(match_id, *args, _view_drop=None, _draft=False):
        assert _draft
        on = os.environ.get(TV.ENV) != "0"
        what = (on, len(_view_drop or ()))
        made.append(what)
        if on:
            TV.LAST_SLOT_OBS, TV.LAST_ALL = {"R1": frozenset({1, 2})}, frozenset({1, 2, 3})
        sp = pd.DataFrame({"frame": [0, 1], "slot": "R1", "speed_mps": [1.0, tops(*what)]})
        return T.Draft(sp, on and views, {}, 0.1, lambda: finished.append(what) or {"pipeline_log": {}})

    monkeypatch.setattr(T, "_run", one)
    return made, finished, T.run_passes(M, sheet=False)


def test_a_match_without_view_observations_is_tracked_once(tmp_path, monkeypatch):
    made, finished, rep = _passes(tmp_path, monkeypatch, lambda on, n: 4.0, views=False)
    assert made == finished == [(True, 0)]
    assert rep["pipeline_log"]["views_tracker"]["top_speed_without_views_mps"] == {"R1": 4.0}


def test_only_the_result_is_finished(tmp_path, monkeypatch):
    made, finished, _ = _passes(tmp_path, monkeypatch, lambda on, n: 4.0)
    assert made == [(True, 0), (False, 0)] and finished == [(True, 0)]


def test_a_slot_the_views_make_faster_is_tracked_again(tmp_path, monkeypatch):
    fast = 4.0 + TV.SPEED_MARGIN + 1
    made, finished, rep = _passes(tmp_path, monkeypatch, lambda on, n: fast if on and not n else 4.0)
    assert made == [(True, 0), (False, 0), (True, 2)] and finished == [(True, 2)]
    assert [p["refused_for_speed"] for p in rep["pipeline_log"]["views_tracker"]["passes"]] == [2, 0]


def test_views_that_stay_too_fast_are_all_left_out(tmp_path, monkeypatch):
    fast = 4.0 + TV.SPEED_MARGIN + 1
    made, finished, _ = _passes(tmp_path, monkeypatch, lambda on, n: fast if on and n < 3 else 4.0)
    assert made[-1] == (True, 3) and finished == made[-1:]


def test_joint_asks_for_the_pass_without_views_only_when_too_fast(tmp_path, monkeypatch):
    made, finished, _ = _passes(tmp_path, monkeypatch, lambda on, n: 4.0, joint=True)
    assert made == finished == [(True, 0)]
    # too fast with and without the views: the views are not the reason, and the pass with them is the result
    made, finished, _ = _passes(tmp_path, monkeypatch, lambda on, n: TV.SPEED_CAP + 1, joint=True)
    assert made == [(True, 0), (False, 0)] and finished == [(True, 0)]


def test_chain_votes_take_the_box_that_overlaps_most():
    rng = np.random.default_rng(3)
    x, y = rng.uniform(0, 900, 240), rng.uniform(0, 400, 240)
    tr = pd.DataFrame(dict(frame=np.repeat(np.arange(40), 6), slot=["R1", "R2", "R3", "B1", "B2", "B3"] * 40, x0=x, y0=y, x1=x + 90, y1=y + 60,
                           status=np.where(rng.random(240) < 0.8, "detected", "coasting")))
    pick = rng.integers(0, 240, 150)
    dx = rng.uniform(-40, 40, 150)
    sc = pd.DataFrame(dict(frame=tr.frame.to_numpy()[pick], x0=x[pick] + dx, y0=y[pick], x1=x[pick] + 90 + dx, y1=y[pick] + 60, margin=rng.uniform(0, 9, 150),
                           alliance=np.where(rng.random(150) < 0.5, "red", "blue"), pred=rng.integers(1, 4, 150)))
    want: dict = {}
    for r in sc[sc.margin >= 4].itertuples():
        best = (0.0, None)
        for q in tr[(tr.frame == r.frame) & (tr.status == "detected")].itertuples():
            ix = max(min(q.x1, r.x1) - max(q.x0, r.x0), 0) * max(min(q.y1, r.y1) - max(q.y0, r.y0), 0)
            best = max(best, (ix / (2 * 90 * 60 - ix), q.slot), key=lambda a: a[0])
        if best[1] and best[0] >= 0.5 and (best[1][0] == "R") == (r.alliance == "red"):
            c = want.setdefault(best[1], {})
            c[int(r.pred)] = c.get(int(r.pred), 0) + 1
    got = {s: dict(v) for s, v in ID.chain_votes(sc, tr, 4.0, 0.5).items() if v}
    assert got == want and want


def test_view_boxes_of_the_match_before_are_forgotten(tmp_path, monkeypatch):
    monkeypatch.setattr(TJ, "LAST_USED", {"R1": [(1, 77)]})
    _passes(tmp_path, monkeypatch, lambda on, n: 4.0, joint=True)
    assert TJ.LAST_USED == {}


def test_a_read_with_one_robot_or_none_to_vote_for(monkeypatch):
    from frc_vision_scout import track_identity as TI

    monkeypatch.setattr(TI, "load_summary", lambda m: {"teams": {"red": [1, 2, 3], "blue": [4, 5, 6]}})
    tr = pd.DataFrame(dict(frame=0, slot=TI.SLOTS, status=["detected", "absent", "absent", "absent", "absent", "absent"], u_px=100.0, v_px=100.0,
                           x0=80.0, x1=120.0, y0=80.0, y1=120.0))
    votes, unused = TI.read_votes(M, tr, [dict(frame=0, team=2, u=500.0, v=100.0), dict(frame=0, team=5, u=100.0, v=100.0), dict(frame=0, team=1, u=100.0, v=100.0)])
    assert [r["team"] for r in unused] == [2, 5] and "no other" in unused[0]["why"] and len(votes["R1"]) == 1


def test_the_fingerprint_covers_the_code_that_makes_the_tracks(tmp_path, monkeypatch):
    import inspect

    src = inspect.getsource(T)
    for f in ("track_joint.py", "track_views.py", "track_noshow.py", "stalls.py", "native.py", "track_milp.py"):
        assert f'"{f}"' in src


def test_the_fingerprint_covers_the_view_pictures_and_the_checks(tmp_path, monkeypatch):
    """A tracker run after a new no-show check or new boxes in the views said "not identical to the previous run with the same code and inputs"."""
    from frc_vision_scout import config as cfg

    monkeypatch.setattr(cfg, "OUT_DIR", tmp_path / "out")
    monkeypatch.setattr(cfg, "WORK_DIR", tmp_path / "work")
    m = "2026zzz_qm1"
    od = cfg.out_dir(m)
    od.mkdir(parents=True, exist_ok=True)
    (od / "tracks.csv").write_text("t")
    of = lambda: T.reproducibility(m, od / "tracks.csv")["code_and_inputs_sha256"]      # noqa: E731
    seen = {of()}
    for f in ("no_show_checks.json", "view_detections.csv", "view_cameras.json", "match.json"):
        (od / f).write_text("1")
        seen.add(of())
    assert len(seen) == 5
