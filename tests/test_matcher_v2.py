"""Tests for experiment 56's additions to matcher first: the matcher_only mode (the reader never called), the store
seeded from stored reader outputs, and the library_update refactor. Light: no model, no video.

    PYTHONPATH=src .venv/bin/python data/work/exp23_reader_fast_20261213/scripts/run_tests_nopytest.py \
        tests/test_matcher_v2.py
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
import test_identity_match as TI  # noqa: E402

from frc_vision_scout import batch  # noqa: E402
from frc_vision_scout import config as cfg  # noqa: E402
from frc_vision_scout import identity_library as IL  # noqa: E402
from frc_vision_scout import identity_match as IM  # noqa: E402

EV = TI.EV


def test_mode_matcher_only(monkeypatch):
    monkeypatch.setenv("FRC_IDENTITY_MODE", "matcher_only")
    assert IM.identity_mode() == "matcher_only" and IM.matcher_chain() and not IM.reader_allowed()
    monkeypatch.setenv("FRC_IDENTITY_AUTO", "1")
    assert batch.matcher_first_enabled()
    monkeypatch.setenv("FRC_IDENTITY_MODE", "matcher_first")
    assert IM.reader_allowed() and IM.matcher_chain()
    monkeypatch.setenv("FRC_IDENTITY_MODE", "reader")
    assert IM.reader_allowed() and not IM.matcher_chain()
    monkeypatch.delenv("FRC_IDENTITY_MODE")   # unset: combined (the default since 19 Dec 2026)
    assert IM.reader_allowed() and IM.matcher_chain()


def test_rule_full_keeps_pre_reasons_and_checks_slots(tmp_path, monkeypatch):
    TI._dirs(tmp_path, monkeypatch)
    m = f"{EV}_qm3"
    TI._match_inputs(m, wrong_slot="B2", wrong_team=23)
    pre = {"fire": True, "reasons": ["seed"], "short_by_detector": {}}
    d = IM.rule(m, {"seed_index": 3, "pre_rule": pre})
    assert d["second_pass"].startswith("skipped") and d["slots"] == {}
    d = IM.rule(m, {"seed_index": 3, "pre_rule": pre}, full=True)
    assert d["fire"] and d["reasons"][0] == "seed" and {"weak", "disagree"} <= set(d["reasons"])
    assert d["second_pass"] == "ran" and d["slots"]["B2"]["why"] == ["weak", "disagree"]


def test_finalise_identity_matcher_only_flags(tmp_path, monkeypatch):
    TI._dirs(tmp_path, monkeypatch)
    monkeypatch.setenv("FRC_IDENTITY_MODE", "matcher_only")
    m = f"{EV}_qm8"
    ij = {"needs_check": False, "alliances": {"red": {"needs_check": False, "reasons": []},
                                              "blue": {"needs_check": False, "reasons": []}},
          "slots": {"B2": {"team": 22, "named_by": "matcher"}}}
    (IM.match_dir(m, "track_matched") / "identity.json").write_text(json.dumps(ij))
    IM.finalise_identity(m, {"fire": True, "reasons": ["seed", "weak"], "rule": "r",
                             "slots": {"B2": {"cover": 0.3, "disagree_s": 0, "why": ["weak"]}}})
    out = json.loads((cfg.out_dir(m) / "identity.json").read_text())
    assert out["alliances"]["blue"]["needs_check"] and out["alliances"]["blue"]["reasons"] == ["matcher only: weak B2"]
    assert not out["alliances"]["red"]["needs_check"] and out["needs_check"]
    mf = out["matcher_first"]
    assert mf["rule_fired"] and mf["reader_called"] is False and mf["mode"] == "matcher_only"


def test_verdict_matcher_only():
    done = {s: "ok" for s in batch.STAGES_MF}
    st = TI._status(dict(done, identify="skipped"), rule={"fire": True, "reasons": ["seed"]})
    st["info"]["identity"]["matcher_mode"] = "matcher_only"
    v, fl = batch.verdict(st, None)
    assert v == "ok_matcher_identity" and fl[0] == "matcher only, the rule would call the reader: seed"


def _mo_runner(tmp_path, monkeypatch, ms):
    TI._dirs(tmp_path, monkeypatch)
    monkeypatch.setenv("FRC_IDENTITY_AUTO", "1")
    monkeypatch.setenv("FRC_IDENTITY_MODE", "matcher_only")
    r = batch.Runner(ms, TI._args())
    assert r.mf and r.mo
    r.det_q = []
    monkeypatch.setattr(r, "refresh", lambda m: None)
    return r


def test_matcher_only_runs_second_pass_and_never_the_reader(tmp_path, monkeypatch):
    m = f"{EV}_qm2"
    r = _mo_runner(tmp_path, monkeypatch, [m])
    for s in ("precheck", "overlay", "calibration", "detect", "track_noreads", "match"):
        r.st[m]["stages"][s] = {"status": "ok"}
    monkeypatch.setattr(batch, "stage_done", lambda st_, s: (st_["stages"].get(s) or {}).get("status") in batch.DONE)
    TI._match_inputs(m)
    pre = {"fire": True, "reasons": ["seed"], "short_by_detector": {}}
    (IM.match_dir(m) / "decision.json").write_text(json.dumps({"seed_index": 2, "pre_rule": pre}))
    r.st[m]["stages"]["match_decide"] = {"status": "ok"}
    r.ran[m] = {"match_decide"}
    r.mf_advance(m)
    assert r.phase[m] == "track_matched"            # matcher_first would skip it (seed) and call the reader
    r.st[m]["stages"]["track_matched"] = {"status": "ok"}
    r.ran[m].add("track_matched")
    calls = []
    monkeypatch.setattr(r, "mf_library", lambda m_, reader_ran: calls.append(reader_ran))
    monkeypatch.setattr(r, "mf_post", lambda m_: calls.append("post"))
    od = cfg.out_dir(m)
    monkeypatch.setattr(IM, "restore_track_pass", lambda m_, name: False)
    monkeypatch.setattr(IM, "finalise_identity", lambda m_, rule_: calls.append("final"))
    monkeypatch.setattr(batch, "track_stats", lambda m_: {})
    r.mf_advance(m)
    assert r.det_q == [] and r.st[m]["stages"]["identify"]["status"] == "skipped"
    assert calls == ["final", False, "post"] and r.st[m]["stages"]["track"]["result"]["from"] == "track_matched"
    rule = json.loads((IM.match_dir(m) / "rule.json").read_text())
    assert rule["fire"] and rule["reasons"] == ["seed"] and rule["second_pass"] == "ran"
    assert od.exists()


def test_matcher_only_failed_step_has_no_final_track(tmp_path, monkeypatch):
    m = f"{EV}_qm9"
    r = _mo_runner(tmp_path, monkeypatch, [m])
    for s in ("precheck", "overlay", "calibration", "detect"):
        r.st[m]["stages"][s] = {"status": "ok"}
    monkeypatch.setattr(batch, "stage_done", lambda st_, s: (st_["stages"].get(s) or {}).get("status") in batch.DONE)
    r.st[m]["stages"]["track_noreads"] = {"status": "failed", "error": "x"}
    r.mf_note_failure(m, "track_noreads")
    r.mf_advance(m)
    assert r.det_q == [] and r.phase[m] == "stopped" and r.st[m]["stages"]["track"]["status"] == "failed"


def _stored(tmp_path):
    od = tmp_path / "stored" / f"{EV}_qm4"
    od.mkdir(parents=True)
    rows = []
    for f in range(0, 300, 15):
        for i, s in enumerate(("R1", "R2")):
            rows.append(dict(frame=f, slot=s, x_m=1.0 + i, y_m=2.0, x0=100.0 * i, y0=0.0, x1=100.0 * i + 50, y1=50.0,
                             status="detected"))
    pd.DataFrame(rows).to_csv(od / "tracks.csv", index=False)
    (od / "identities.json").write_text(json.dumps({"R1": {"team": 11}, "R2": {"team": 12}, "_doc": "x"}))
    reads = [{"frame": 60, "team": 11, "margin": 12.0, "box": [0, 0, 50, 50]},
             {"frame": 60, "team": 13, "margin": 12.0, "box": [100, 0, 150, 50]},   # disagrees with R2's team
             {"frame": 200, "team": 11, "margin": 5.0, "box": [0, 0, 50, 50]}]      # not confident
    (od / "auto_reads.json").write_text(json.dumps({"reads": reads}))
    C = pd.DataFrame([dict(slot=r["slot"], frame=r["frame"], x0=r["x0"], y0=r["y0"], x1=r["x1"], y1=r["y1"],
                           gate_pass=True) for r in rows])
    return od, C


def test_seed_from_reads_uses_the_reader_rule(tmp_path, monkeypatch):
    TI._dirs(tmp_path, monkeypatch)
    od, C = _stored(tmp_path)
    e = np.arange(len(C) * 2, dtype=np.float16).reshape(-1, 2)
    st = IL.Store(EV, "mX", tmp_path / "store")
    out = IL.seed_from_reads(f"{EV}_qm4", st, C, e, od, per_match=10)
    P, emb = st.load(f"{EV}_qm4")
    assert set(P.team) == {11} and P.frame.between(0, 120).all() and len(P) == out["photos"] == 9
    assert (P.x_m == 1.0).all() and np.allclose(emb[0], e[P.crop.iloc[0]])
    rec = st.record(f"{EV}_qm4")
    assert rec["source"] == "read" and rec["reader_ran"] and rec["seeded_from"] == str(od)
    assert list(rec)[:2] == ["source", "candidates"]


def test_library_update_reader_branch_unchanged(tmp_path, monkeypatch):
    """The reader branch of library_update gives the same photos as seed_from_reads on the same inputs."""
    TI._dirs(tmp_path, monkeypatch)
    m = f"{EV}_qm4"
    od, C = _stored(tmp_path)
    md = IM.match_dir(m)
    C.to_csv(md / "crops.csv.gz", index=False)
    e = np.arange(len(C) * 2, dtype=np.float16).reshape(-1, 2)
    np.savez(md / "emb.npz", e=e)
    T = pd.read_csv(od / "tracks.csv")
    T.to_csv(IM.match_dir(m, "track_noreads") / "tracks.csv", index=False)
    for f in ("tracks.csv", "identities.json", "auto_reads.json"):
        (cfg.out_dir(m) / f).write_bytes((od / f).read_bytes())
    a = IL.library_update(m, IL.Store(EV, "mA", tmp_path / "sa"), reader_ran=True, per_match=10)
    b = IL.seed_from_reads(m, IL.Store(EV, "mB", tmp_path / "sb"), C, e, od, per_match=10)
    assert a["csv_sha"] == b["csv_sha"] and a["photos"] == b["photos"] and a["source"] == "read"


def test_base_match_only_keeps_the_match_own_references(tmp_path, monkeypatch):
    """Experiment 64: with FRC_MATCHER_BASE_MATCH_ONLY=1 a match's prototypes come only from base rows of that match
    (simulated robots of the same team number in other matches never name it); off, every allowed row counts."""
    bp = tmp_path / "base"
    bp.mkdir()
    G = pd.DataFrame(dict(file=["a", "b", "c"], team=[865, 865, 1310], event=["sim:x", "sim:y", "sim:x"],
                          match=["2026onbar_qm46", "2026onwin_qm61", "2026onbar_qm46"], alliance=["red", "red", "blue"]))
    G.to_csv(bp / "library.csv", index=False)
    e = np.eye(3, 4, dtype=np.float16)
    np.savez_compressed(bp / "library.npz", e=e)
    files = {"model_id": "m", "base_library": str(bp), "base_library_sha": "x"}
    monkeypatch.setenv("FRC_MATCHER_EARLIER_EVENTS", "sim:x,sim:y")
    monkeypatch.setenv("FRC_MATCHER_LIBRARY", str(tmp_path / "store"))
    monkeypatch.delenv("FRC_MATCHER_BASE_MATCH_ONLY", raising=False)
    v, n, _ = IL.Library("2026onbar", files, as_of="2026onbar_qm46").proto(865, "red")
    assert n == 2
    monkeypatch.setenv("FRC_MATCHER_BASE_MATCH_ONLY", "1")
    lib = IL.Library("2026onbar", files, as_of="2026onbar_qm46")
    v, n, _ = lib.proto(865, "red")
    assert n == 1 and np.allclose(v, e[0].astype(np.float32))
    v, n, _ = lib.proto(1310, "blue")
    assert n == 1 and np.allclose(v, e[2].astype(np.float32))
    assert IL.Library("2026onwin", files, as_of="2026onwin_qm61").proto(1310, "blue")[0] is None
