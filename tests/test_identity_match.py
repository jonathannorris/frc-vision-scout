"""Tests for matcher first, reader as fallback (identity_match.py, identity_library.py, batch_matcher.py; experiment
44). Light: no model, no video; synthetic tables only.

    PYTHONPATH=src .venv/bin/python data/work/exp23_reader_fast_20261213/scripts/run_tests_nopytest.py \
        tests/test_identity_match.py
"""
import gzip
import json
import types

import numpy as np
import pandas as pd

from frc_vision_scout import batch
from frc_vision_scout import config as cfg
from frc_vision_scout import identity_library as IL
from frc_vision_scout import identity_match as IM
from frc_vision_scout import track_identity

EV = "2099tst"
M0, M1 = 300, 300 + 30 * 20   # match start / end frames: 20 robot-seconds per slot
SLOTS = ["R1", "R2", "R3", "B1", "B2", "B3"]
TEAMS = {"red": [11, 12, 13], "blue": [21, 22, 23]}
SLOT_TEAM = {"R1": 11, "R2": 12, "R3": 13, "B1": 21, "B2": 22, "B3": 23}


def _dirs(tmp_path, monkeypatch):
    monkeypatch.setattr(cfg, "OUT_DIR", tmp_path / "out")
    monkeypatch.setattr(cfg, "WORK_DIR", tmp_path / "work")
    monkeypatch.setattr(cfg, "DATA_DIR", tmp_path / "data")
    monkeypatch.setattr(batch, "OUT_DIR", tmp_path / "out")
    monkeypatch.setattr(batch, "WORK_DIR", tmp_path / "work")
    for k in ("FRC_MATCHER_LIBRARY", "FRC_MATCHER_EARLIER_EVENTS", "FRC_MATCHER_SEED", "FRC_MATCHER_TAU",
              "FRC_IDENTITY_MODE"):
        monkeypatch.delenv(k, raising=False)


def _match_inputs(m, wrong_slot=None, wrong_team=None):
    """out/<m> (overlay_summary, match.json) and work/<m>/matcher/track_noreads + track_matched + decide.csv.gz: every
    slot present and named by the matcher with a confident answer; wrong_slot's answers name wrong_team instead."""
    od = cfg.out_dir(m)
    (od / "overlay_summary.json").write_text(json.dumps({"events": {"match_start": M0, "match_end": M1}}))
    (od / "match.json").write_text(json.dumps({"teams": TEAMS}))
    rows, drows = [], []
    for k, f in enumerate(range(M0, M1 + 1, IM.FPS)):
        for i, s in enumerate(SLOTS):
            al = "red" if s[0] == "R" else "blue"
            x, y = 2.0 * i, 1.0
            rows.append(dict(frame=f, slot=s, alliance=al, status="detected", x_m=x, y_m=y))
            t = wrong_team if s == wrong_slot else SLOT_TEAM[s]
            drows.append(dict(frame=f, slot=s, x_m=x, y_m=y, status="detected", team=t, margin=0.5, smargin=0.5,
                              stretch=0, bridged=False, match=m))
    T = pd.DataFrame(rows)
    for name in ("track_noreads", "track_matched"):
        d = IM.match_dir(m, name)
        T.to_csv(d / "tracks.csv", index=False)
        (d / "identities.json").write_text(json.dumps({s: {"team": SLOT_TEAM[s], "method": "matcher"} for s in SLOTS}))
        (d / "track_log.json").write_text(json.dumps({"no_show": {
            al: {"decision": "none", "evidence": {"ge3": 0.6, "ge2": 0.95}} for al in ("red", "blue")}}))
    pd.DataFrame(drows).to_csv(IM.match_dir(m) / "decide.csv.gz", index=False)


# ------------------------------------------------------------------------------------------ settings
def test_mode_default_combined_and_bad_value(monkeypatch):
    monkeypatch.delenv("FRC_IDENTITY_MODE", raising=False)
    assert IM.identity_mode() == "combined"   # the default since 19 Dec 2026 (was reader)
    monkeypatch.setenv("FRC_IDENTITY_MODE", "")
    assert IM.identity_mode() == "combined"
    monkeypatch.setenv("FRC_IDENTITY_MODE", "Reader")
    assert IM.identity_mode() == "reader"
    monkeypatch.setenv("FRC_IDENTITY_MODE", "matcher-first")
    assert IM.identity_mode() == "matcher_first"
    monkeypatch.setenv("FRC_IDENTITY_MODE", "both")
    try:
        IM.identity_mode()
        raise AssertionError("no error")
    except ValueError:
        pass


def test_matcher_first_needs_identity_on(monkeypatch):
    monkeypatch.setenv("FRC_IDENTITY_MODE", "matcher_first")
    monkeypatch.delenv("FRC_IDENTITY_AUTO", raising=False)
    assert not batch.matcher_first_enabled()
    monkeypatch.setenv("FRC_IDENTITY_AUTO", "1")
    assert batch.matcher_first_enabled()
    monkeypatch.setenv("FRC_IDENTITY_MODE", "reader")
    assert not batch.matcher_first_enabled()


def test_frozen_rule_defaults(monkeypatch):
    for k in ("FRC_MATCHER_SEED", "FRC_MATCHER_TAU", "FRC_MATCHER_COVER_MIN", "FRC_MATCHER_DISAGREE_S",
              "FRC_MATCHER_DISAGREE_SHARE", "FRC_MATCHER_RATE", "FRC_MATCHER_PER_MATCH", "FRC_MATCHER_SELF_MAX"):
        monkeypatch.delenv(k, raising=False)
    s = IM.settings()
    assert (s.seed, s.tau, s.cover_min, s.disagree_s, s.disagree_share, s.rate, s.per_match, s.self_max) == \
        (10, 0.10, 0.50, 5, 0.10, 2.0, 10, 40)
    assert (s.flag_ge3, s.min_ge2) == (0.045, 0.30)
    assert "first 10 qualification" in IM.rule_doc(s)


def test_matcher_files_errors(tmp_path, monkeypatch):
    monkeypatch.delenv("FRC_MATCHER_MODEL", raising=False)
    IM._FILES.clear()
    try:
        IM.matcher_files()
        raise AssertionError("no error")
    except RuntimeError as e:
        assert "FRC_MATCHER_MODEL" in str(e)
    rd = tmp_path / "r4d_base_onwin"
    rd.mkdir()
    (rd / "config.json").write_text("{}")
    (rd / "ckpt_step001500_ema.pt").write_bytes(b"weights")
    (rd / "gate_model.npz").write_bytes(b"gate")
    lib = tmp_path / "lib"
    lib.mkdir()
    (lib / "library.csv").write_text("team,event,alliance\n")
    (lib / "library.npz").write_bytes(b"x")
    monkeypatch.setenv("FRC_MATCHER_MODEL", str(rd))
    monkeypatch.setenv("FRC_MATCHER_BASE_LIBRARY", str(lib))
    f = IM.matcher_files()
    assert f["ckpt"] == "ckpt_step001500_ema.pt" and f["model_id"].startswith("r4d_base_onwin__ckpt_step001500_ema__")
    IM._FILES.clear()


# ------------------------------------------------------------------------------------------ decision (d28, verbatim)
def test_joint_picks_best_permutation():
    sc = {("R1", 0): 1, ("R2", 0): 1, ("R3", 0): 1}
    M = np.array([[0.9, 0.1, 0.0], [0.2, 0.8, 0.1], [0.0, 0.3, 0.7]])
    ans, margin, smg = IM.joint(M, (0, 0, 0), ["R1", "R2", "R3"], [11, 12, 13], sc)
    assert ans == {"R1": 11, "R2": 12, "R3": 13}
    assert margin > 0 and all(v > 0 for v in smg.values())
    ans, _, smg = IM.joint(M, (0, -1, 0), ["R1", "R2", "R3"], [11, 12, 13], sc)
    assert ans["R2"] is None and smg["R2"] == 0.0


def test_stretch_labels_need_one_confident_team():
    cache = {("red", (0, 1, 2)): ({"R1": 11, "R2": 12, "R3": 13}, 0.3, {"R1": 0, "R2": 1, "R3": 2},
                                  {"R1": 0.3, "R2": 0.05, "R3": 0.3}),
             ("red", (0, 1, 3)): ({"R1": 11, "R2": 12, "R3": 12}, 0.3, {"R1": 0, "R2": 1, "R3": 3},
                                  {"R1": 0.3, "R2": 0.3, "R3": 0.3})}
    lab = IM.stretch_labels(cache, 0.10)
    assert lab == {("R1", 0): 11, ("R3", 2): 13, ("R3", 3): 12}   # R2 stretch 1: once below tau -> no label


# ------------------------------------------------------------------------------------------ the rule
def test_rule_quiet_when_all_confident(tmp_path, monkeypatch):
    _dirs(tmp_path, monkeypatch)
    _match_inputs(f"{EV}_qm20")
    doc = IM.rule(f"{EV}_qm20", {"seed_index": 20, "pre_rule": {"fire": False, "reasons": []}})
    assert not doc["fire"] and doc["reasons"] == [] and doc["slots"]["R1"]["cover"] == 1.0
    assert json.loads((IM.match_dir(f"{EV}_qm20") / "rule.json").read_text())["fire"] is False
    assert IM.lowest_cover(doc)["red"][0] == 1.0


def test_rule_weak_and_disagree(tmp_path, monkeypatch):
    _dirs(tmp_path, monkeypatch)
    m = f"{EV}_qm21"
    _match_inputs(m, wrong_slot="B2", wrong_team=23)
    doc = IM.rule(m, {"seed_index": 21, "pre_rule": {"fire": False, "reasons": []}})
    assert doc["fire"] and set(doc["reasons"]) == {"weak", "disagree"}
    assert doc["slots"]["B2"]["why"] == ["weak", "disagree"] and doc["slots"]["R1"]["why"] == []


def test_rule_unnamed_short_and_seed(tmp_path, monkeypatch):
    _dirs(tmp_path, monkeypatch)
    m = f"{EV}_qm5"
    _match_inputs(m)
    d = IM.match_dir(m, "track_matched")
    ids = json.loads((d / "identities.json").read_text())
    ids["R3"] = {"team": None, "method": "unassigned"}
    (d / "identities.json").write_text(json.dumps(ids))
    (d / "track_log.json").write_text(json.dumps({"no_show": {"red": {"decision": "flag",
                                                                      "evidence": {"ge3": 0.3, "ge2": 0.9}}}}))
    doc = IM.rule(m, {"seed_index": 5, "pre_rule": {"fire": False, "reasons": []}})
    assert doc["fire"] and doc["reasons"][0] == "seed" and {"unnamed", "weak", "short"} <= set(doc["reasons"])
    assert doc["short"]["red"]["short"] is True


def test_rule_missing_inputs_is_failed(tmp_path, monkeypatch):
    _dirs(tmp_path, monkeypatch)
    doc = IM.rule(f"{EV}_qm30", None)
    assert doc["fire"] and doc["reasons"] == ["failed"] and "error" in doc["short"]


def test_pre_rule_skips_second_pass(tmp_path, monkeypatch):
    """The addendum: a short alliance by the detector (or seed / failed) is known before the second pass; the rule
    then fires with those reasons without reading the second pass (it was skipped)."""
    _dirs(tmp_path, monkeypatch)
    m = f"{EV}_qm13"
    IM.match_dir(m)
    pre = {"fire": True, "reasons": ["short"],
           "short_by_detector": {"blue": {"ge3": 0.01, "ge2": 0.9, "short": True},
                                 "red": {"ge3": 0.6, "ge2": 0.9, "short": False}}}
    doc = IM.rule(m, {"seed_index": 13, "pre_rule": pre})
    assert doc["fire"] and doc["reasons"] == ["short"] and doc["second_pass"].startswith("skipped")
    assert doc["short"]["blue"]["short"] and not doc["short"]["red"]["short"]


def test_short_by_detector_is_the_flag_test():
    s = IM.settings()
    log = {"no_show": {"red": {"evidence": {"ge3": 0.044, "ge2": 0.30}},
                       "blue": {"evidence": {"ge3": 0.044, "ge2": 0.29}}}}
    out = IM.short_by_detector(log, s)
    assert out["red"]["short"] and not out["blue"]["short"]
    assert IM.short_by_detector({"no_show": {"red": {"evidence": {"ge3": 0.045, "ge2": 0.9}}}}, s)["red"]["short"] is False


# ------------------------------------------------------------------------------------------ library store
def _tba(ev, start, end):
    p = cfg.DATA_DIR / "tba"
    p.mkdir(parents=True, exist_ok=True)
    (p / f"event__{ev}.json").write_text(json.dumps({"data": {"start_date": start, "end_date": end}}))


def _files(tmp_path):
    base = tmp_path / "base"
    base.mkdir(exist_ok=True)
    G = pd.DataFrame({"team": [11, 11, 12, 99], "event": ["2099old", "2099old", "2099new", "2099old"],
                      "alliance": ["red", "blue", "red", "red"]})
    G.to_csv(base / "library.csv", index=False)
    np.savez(base / "library.npz", e=np.eye(4, 3, dtype=np.float32))
    return {"model_id": "mX", "base_library": str(base), "base_library_sha": "b"}


def test_earlier_events_by_dates_and_override(tmp_path, monkeypatch):
    _dirs(tmp_path, monkeypatch)
    _tba(EV, "2099-03-27", "2099-03-29")
    _tba("2099old", "2099-03-01", "2099-03-03")
    _tba("2099new", "2099-03-27", "2099-03-29")
    assert IL.earlier_events(EV, ["2099old", "2099new", "2099nodates", EV]) == {"2099old", "2099new"}      # the season
    monkeypatch.setenv("FRC_MATCHER_EARLIER_EVENTS", "earlier")
    assert IL.earlier_events(EV, ["2099old", "2099new", "2099nodates", EV]) == {"2099old"}
    monkeypatch.setenv("FRC_MATCHER_EARLIER_EVENTS", "2099new, 2099old")
    assert IL.earlier_events(EV, []) == {"2099new", "2099old"}


def test_store_seed_index_and_library_as_of(tmp_path, monkeypatch):
    _dirs(tmp_path, monkeypatch)
    monkeypatch.setenv("FRC_MATCHER_EARLIER_EVENTS", "earlier")
    _tba(EV, "2099-03-27", "2099-03-29")
    _tba("2099old", "2099-03-01", "2099-03-03")
    files = _files(tmp_path)
    st = IL.Store(EV, "mX")
    for q, v in ((1, 1.0), (2, 2.0), (10, 10.0)):
        P = pd.DataFrame({"team": [11], "source": ["read"], "frame": [1]})
        st.write(f"{EV}_qm{q}", P, np.full((1, 3), v, np.float16), {"reader_ran": True})
    assert st.matches() == [f"{EV}_qm1", f"{EV}_qm2", f"{EV}_qm10"]   # schedule order, not text order
    assert st.seed_index(f"{EV}_qm3") == 3 and st.seed_index(f"{EV}_qm11") == 4
    assert st.seed_index(f"{EV}_sf1m1") is None
    lib = IL.Library(EV, files, as_of=f"{EV}_qm3", store=st)
    v, n, k = lib.proto(11, "red")
    assert n == 1 and k == 2                        # base: the red photo of 2099old only; own: qm1 and qm2, not qm10
    assert np.allclose(v, [1 + 1 + 2, 1 + 2, 1 + 2])   # base [1, 0, 0] + own rows [1, 1, 1] and [2, 2, 2]
    assert lib.proto(12, "red")[1] == 0            # 2099new did not end before the event began
    h1 = lib.version()["hash"]
    st.write(f"{EV}_qm2", pd.DataFrame({"team": [11], "source": ["read"], "frame": [1]}),
             np.full((1, 3), 5.0, np.float16), {})   # a re-run of qm2 replaces its photos only
    lib2 = IL.Library(EV, files, as_of=f"{EV}_qm3", store=st)
    assert np.allclose(lib2.proto(11, "red")[0], [1 + 1 + 5, 1 + 5, 1 + 5]) and lib2.version()["hash"] != h1
    assert IL.Library(EV, files, as_of=f"{EV}_qm3", store=st).version()["hash"] == lib2.version()["hash"]


def test_same_photos_same_hash(tmp_path, monkeypatch):
    """Saving the same photos twice (from different processes, into different stores) gives the same record checksums
    and the same library hash; the gzip header carries the temporary name with the process id (found when an
    interrupted and resumed run was compared with an uninterrupted one)."""
    _dirs(tmp_path, monkeypatch)
    _tba(EV, "2099-03-27", "2099-03-29")
    files = _files(tmp_path)
    P = pd.DataFrame({"team": [11, 12], "source": ["read", "matcher"], "frame": [1, 2]})
    e = np.arange(6, dtype=np.float16).reshape(2, 3)
    libs = []
    for pid, root in ((111, tmp_path / "storeA"), (222, tmp_path / "storeB")):
        monkeypatch.setattr(IL.os, "getpid", lambda pid=pid: pid)
        st = IL.Store(EV, "mX", root=root)
        rec = st.write(f"{EV}_qm1", P, e, {"reader_ran": True})
        libs.append((rec, IL.Library(EV, files, as_of=f"{EV}_qm2", store=st).version()["hash"]))
    (ra, ha), (rb, hb) = libs
    assert (tmp_path / "storeA").exists() and (tmp_path / "storeB").exists()
    assert ra["csv_sha"] == rb["csv_sha"] and ra["emb_sha"] == rb["emb_sha"] and ha == hb


def test_library_self_max_keeps_newest(tmp_path, monkeypatch):
    _dirs(tmp_path, monkeypatch)
    files = _files(tmp_path)
    monkeypatch.setenv("FRC_MATCHER_EARLIER_EVENTS", "none")
    st = IL.Store(EV, "mX")
    for q in range(1, 6):
        st.write(f"{EV}_qm{q}", pd.DataFrame({"team": [11, 11], "source": ["matcher"] * 2, "frame": [1, 2]}),
                 np.full((2, 3), q, np.float16), {})
    lib = IL.Library(EV, files, as_of=f"{EV}_qm9", self_max=3, store=st)
    v, n, k = lib.proto(11, "red")
    assert (n, k) == (0, 3) and np.allclose(v, [4 + 5 + 5] * 3)   # the newest 3 of 10 own photos


def test_library_update_from_matcher_labels(tmp_path, monkeypatch):
    _dirs(tmp_path, monkeypatch)
    m = f"{EV}_qm12"
    md = IM.match_dir(m)
    n = 30
    C = pd.DataFrame({"slot": ["R1"] * n + ["R2"] * 4, "stretch": [0] * n + [1] * 4,
                      "frame": list(range(n)) + list(range(4)), "gate_pass": [True] * (n + 4),
                      "x0": 0.0, "y0": 0.0, "x1": 1.0, "y1": 1.0})
    C.to_csv(md / "crops.csv.gz", index=False)
    np.savez(md / "emb.npz", e=np.arange((n + 4) * 2, dtype=np.float16).reshape(-1, 2))
    (md / "stretch_labels.json").write_text(json.dumps({"R1|0": 11}))
    pd.DataFrame({"frame": [0], "slot": ["R1"], "x_m": [1.5], "y_m": [2.5]}).to_csv(
        IM.match_dir(m, "track_noreads") / "tracks.csv", index=False)
    st = IL.Store(EV, "mX")
    out = IL.library_update(m, st, reader_ran=False, per_match=10)
    assert out == {**out, "photos": 10, "teams": 1, "source": "matcher", "candidates": n}
    P, e = st.load(m)
    assert list(P.frame) == [0, 3, 6, 10, 13, 16, 19, 23, 26, 29]   # evenly spread
    assert P.x_m.iloc[0] == 1.5 and np.isnan(P.x_m.iloc[1])
    assert np.allclose(e[1], [6, 7]) and st.record(m)["source"] == "matcher"
    sha = st.record(m)["csv_sha"]
    IL.library_update(m, st, reader_ran=False, per_match=10)
    assert st.record(m)["csv_sha"] == sha   # same inputs, same photos (byte for byte)


# ------------------------------------------------------------------------------------------ files
def test_load_match_reads_margin_and_shape(tmp_path, monkeypatch):
    _dirs(tmp_path, monkeypatch)
    m = f"{EV}_qm4"
    assert IM.load_match_reads(m) is None
    reads = [{"frame": 1, "u": 1.0, "v": 1.0, "team": 11, "margin": 99.0, "source": "matcher"}]
    (cfg.out_dir(m) / IM.MATCH_READS_FILE).write_text(json.dumps({"reads": reads, "settings": {"read_margin": 10.0},
                                                                 "model": "mX"}))
    a = IM.load_match_reads(m)
    assert a["source"] == "matcher" and a["scores"] is None and len(a["reads"]) == 1
    assert not (cfg.out_dir(m) / "auto_reads.json").exists()   # the reader's file is never written by the matcher


def test_save_restore_track_pass(tmp_path, monkeypatch):
    _dirs(tmp_path, monkeypatch)
    m = f"{EV}_qm6"
    od = cfg.out_dir(m)
    for f in ("tracks.csv", "identities.json", "robot_summary.csv", "identity.json", "identity_sheet.png"):
        (od / f).write_text(f"pass1 {f}")
    (od / "track_report.json").write_text(json.dumps({"pipeline_log": {"no_show": {"red": {"decision": "none"}}}}))
    IM.save_track_pass(m, "track_matched")
    assert IM.restore_track_pass(m, "track_matched") is False
    (od / "identity.json").write_text("rewritten by finalise")          # does not count
    (od / "identity_sheet.png").unlink()                                   # trim made a JPEG: does not count
    (od / "identity_sheet.jpg").write_text("jpg")
    assert IM.restore_track_pass(m, "track_matched") is False
    (od / "tracks.csv").write_text("the reader's track")
    assert IM.restore_track_pass(m, "track_matched") is True
    assert (od / "tracks.csv").read_text() == "pass1 tracks.csv" and (od / "identity_sheet.png").exists()
    assert not (od / "identity_sheet.jpg").exists()


def test_finalise_identity_marks_matcher(tmp_path, monkeypatch):
    _dirs(tmp_path, monkeypatch)
    m = f"{EV}_qm7"
    ij = {"needs_check": True, "alliances": {"red": {"needs_check": True, "reasons": ["few reads"]}},
          "slots": {"R1": {"team": 11, "named_by": "matcher"}}}
    (IM.match_dir(m, "track_matched") / "identity.json").write_text(json.dumps(ij))
    IM.finalise_identity(m, {"fire": False, "slots": {"R1": {"cover": 0.8, "disagree_s": 1}}, "rule": "r"})
    out = json.loads((cfg.out_dir(m) / "identity.json").read_text())
    assert out["needs_check"] is False and out["alliances"]["red"]["reasons_number_read_rule"] == ["few reads"]
    assert out["slots"]["R1"]["matcher_cover"] == 0.8 and out["matcher_first"]["reader_called"] is False


def test_named_by_matcher():
    assert track_identity.NAMED_BY["matcher"] == "matcher"


# ------------------------------------------------------------------------------------------ batch bookkeeping
def _args(**kw):
    a = dict(until=None, force=False, from_stage=None, no_export=True, trim="off", redo_calibration=False)
    a.update(kw)
    return types.SimpleNamespace(**a)


def test_stages_and_skipped_status(tmp_path, monkeypatch):
    _dirs(tmp_path, monkeypatch)
    assert batch.STAGES_MF.index("track_matched") < batch.STAGES_MF.index("identify") < batch.STAGES_MF.index("track")
    st = {"match": f"{EV}_qm1", "stages": {"identify": {"status": "skipped"}}, "info": {}}
    assert batch.stage_done(st, "identify") and "skipped" in batch.DONE
    assert batch.stages_of(st) == batch.STAGES_ID
    st["stages"]["match"] = {"status": "ok"}
    assert batch.stages_of(st) == batch.STAGES_MF


def test_reader_mode_unchanged(tmp_path, monkeypatch):
    _dirs(tmp_path, monkeypatch)
    monkeypatch.setenv("FRC_IDENTITY_AUTO", "1")
    monkeypatch.setenv("FRC_IDENTITY_MODE", "reader")   # the default is combined since 19 Dec 2026
    r = batch.Runner([f"{EV}_qm1"], _args())
    assert not r.mf and r.stages == batch.STAGES_ID
    monkeypatch.delenv("FRC_IDENTITY_AUTO")
    r = batch.Runner([f"{EV}_qm1"], _args())
    assert not r.mf and r.stages == batch.STAGES


def _status(stages, rule=None, needs_check=False, slots=True):
    idn = {"mode": "matcher_first", "rule": rule or {}, "needs_check": needs_check}
    if slots:
        idn["slots"] = {s: {"team": SLOT_TEAM[s], "named_by": "matcher"} for s in SLOTS}
    return {"match": f"{EV}_qm20", "stages": {s: {"status": v} for s, v in stages.items()},
            "info": {"identity": idn, "bumper_reads": False}}


def test_verdicts_matcher_first():
    done = {s: "ok" for s in batch.STAGES_MF}
    st = _status(dict(done, identify="skipped"), rule={"fire": False, "slots": {"R1": {"cover": 0.71},
                                                                                "B2": {"cover": 0.9}}})
    v, fl = batch.verdict(st, None)
    assert v == "ok_matcher_identity" and fl[:2] == ["matcher: lowest cover 0.71 (R1)", "matcher: lowest cover 0.90 (B2)"]
    st = _status(dict(done, track_matched="failed"), rule={"fire": True, "reasons": ["failed"]})
    v, fl = batch.verdict(st, None)
    assert v == "ok_auto_identity" and fl[0] == "reader called: track_matched failed"   # never failed:track_matched
    st = _status(dict(done, track_matched="skipped"), rule={"fire": True, "reasons": ["seed", "short"],
                                                            "short": {"blue": {"short": True}}}, needs_check=True)
    v, fl = batch.verdict(st, None)
    assert v == "needs_identity_check" and "reader called: seed, short blue" in fl
    st = _status(dict(done, identify="failed"), rule={"fire": True, "reasons": ["weak"]})
    assert batch.verdict(st, None)[0] == "failed:identify"
    st = _status(dict(done, match_decide="waiting", identify=None, track=None))
    assert batch.verdict(st, None)[0] == "incomplete:match_decide"


def test_reader_calls_line():
    sts = [{"info": {"identity": {"mode": "matcher_first", "rule": {"fire": True, "reasons": ["seed"]}}}}] * 10 + \
          [{"info": {"identity": {"mode": "matcher_first", "rule": {"fire": f, "reasons": ["weak"] if f else []}}}}
           for f in (True, False, False, False)]
    assert batch.reader_calls(sts) == ("matcher first: reader called on 11 of 14 matches (after the seed matches: "
                                       "1 of 4)")
    assert batch.reader_calls([{"info": {}}]) is None


def _mf_runner(tmp_path, monkeypatch, ms):
    _dirs(tmp_path, monkeypatch)
    monkeypatch.setenv("FRC_IDENTITY_AUTO", "1")
    monkeypatch.setenv("FRC_IDENTITY_MODE", "matcher_first")
    r = batch.Runner(ms, _args())
    assert r.mf and r.stages == batch.STAGES_MF
    r.det_q = []
    monkeypatch.setattr(r, "refresh", lambda m: None)
    return r


def test_ordering_gate_waits_for_earlier_matches(tmp_path, monkeypatch):
    ms = [f"{EV}_qm{i}" for i in (1, 2, 3)] + ["2099oth_qm1"]
    r = _mf_runner(tmp_path, monkeypatch, ms)
    decided = []
    monkeypatch.setattr(r, "mf_decide", lambda m: (decided.append(m), r.phase.__setitem__(m, "track_matched")))
    for m in r.matches:
        r.phase[m] = "match"
    r.phase[f"{EV}_qm3"] = "await_decide"
    r.phase["2099oth_qm1"] = "await_decide"
    r.mf_decide_ready()
    assert decided == ["2099oth_qm1"]               # other event: not held up; qm3 waits for qm1 and qm2
    r.phase[f"{EV}_qm1"] = "await_decide"
    r.mf_decide_ready()
    assert decided == ["2099oth_qm1", f"{EV}_qm1"]
    r.mf_settle(f"{EV}_qm1")
    r.phase[f"{EV}_qm2"] = "stopped"                # a stopped match never adds photos: counts as settled
    r.mf_decide_ready()
    assert decided[-1] == f"{EV}_qm3"


def test_unstick_releases_a_blocked_event(tmp_path, monkeypatch):
    ms = [f"{EV}_qm1", f"{EV}_qm2"]
    r = _mf_runner(tmp_path, monkeypatch, ms)
    r.phase = {ms[0]: "post", ms[1]: "await_decide"}
    assert r.mf_unstick() and r.mf_settled(ms[0])


def test_gpu_queue_order_matcher_first(tmp_path, monkeypatch):
    r = _mf_runner(tmp_path, monkeypatch, [f"{EV}_qm{i}" for i in range(1, 6)])
    r.det_q = [("detect", f"{EV}_qm4"), ("detect", f"{EV}_qm5")]
    r.mf_gpu("match", f"{EV}_qm2")
    r.mf_gpu("identify", f"{EV}_qm1")
    r.mf_gpu("match", f"{EV}_qm3")
    assert [k for k, _ in r.det_q] == ["identify", "match", "match", "detect", "detect"]
    assert [m for _, m in r.det_q][:3] == [f"{EV}_qm1", f"{EV}_qm2", f"{EV}_qm3"]


def test_resume_after_interrupt_reruns_only_unfinished(tmp_path, monkeypatch):
    """An interrupted batch: stages left running become interrupted and run again; finished matcher steps are not
    re-run; the decision of a match uses only earlier matches' photos, so photos written by later matches before the
    interruption change nothing."""
    m1, m2, m3 = (f"{EV}_qm{i}" for i in (1, 2, 3))
    _dirs(tmp_path, monkeypatch)
    st = batch.load_status(m2)
    st["stages"] = {s: {"status": "ok"} for s in ("precheck", "overlay", "calibration", "detect", "track_noreads",
                                                  "match")}
    st["stages"]["match_decide"] = {"status": "running"}
    batch.save_status(st)
    monkeypatch.setattr(batch, "stage_done", lambda st_, s: (st_["stages"].get(s) or {}).get("status") in batch.DONE)
    r = _mf_runner(tmp_path, monkeypatch, [m1, m2, m3])
    r.start = batch.Runner.start.__get__(r)
    st2 = r.st[m2]
    for k, rec in list(st2["stages"].items()):
        if rec.get("status") == "running":
            st2["stages"][k] = {**rec, "status": "interrupted"}
    assert not r.needs(m2, "match") and r.needs(m2, "match_decide")
    r.mf_advance(m2)
    assert r.phase[m2] == "await_decide"
    # photos as of qm2 ignore qm3's record (written before the interruption)
    files = _files(tmp_path)
    monkeypatch.setenv("FRC_MATCHER_EARLIER_EVENTS", "none")
    store = IL.Store(EV, "mX")
    one = pd.DataFrame({"team": [11], "source": ["matcher"], "frame": [1]})
    store.write(m1, one, np.ones((1, 3), np.float16), {})
    before = IL.Library(EV, files, as_of=m2, store=store).version()
    store.write(m3, one, np.full((1, 3), 7, np.float16), {})
    after = IL.Library(EV, files, as_of=m2, store=store).version()
    assert before == after


def test_library_step_runs_once(tmp_path, monkeypatch):
    m = f"{EV}_qm4"
    r = _mf_runner(tmp_path, monkeypatch, [m])
    r.st[m]["stages"]["match"] = {"status": "ok"}
    monkeypatch.setattr(IM, "matcher_files", lambda: {"model_id": "mX"})
    calls = []

    def upd(m_, store, reader_ran, per_match, extra=None):
        calls.append(reader_ran)
        store.write(m_, pd.DataFrame({"team": [11], "source": ["matcher"], "frame": [1]}),
                    np.ones((1, 3), np.float16), extra or {})
        return {"photos": 1}
    monkeypatch.setattr(IL, "library_update", upd)
    r.mf_library(m, reader_ran=False)
    r.ran[m] = set()
    r.mf_library(m, reader_ran=False)          # record there, nothing upstream ran: not again
    r.mf_library(m, reader_ran=True)           # the reader path now: again
    assert calls == [False, True] and r.mf_settled(m)


def test_decide_files_are_gzip_without_time(tmp_path):
    p = tmp_path / "a.csv.gz"
    pd.DataFrame({"a": [1]}).to_csv(p, index=False, compression={"method": "gzip", "mtime": 0})
    b1 = p.read_bytes()
    pd.DataFrame({"a": [1]}).to_csv(p, index=False, compression={"method": "gzip", "mtime": 0})
    assert p.read_bytes() == b1 and gzip.decompress(b1) == b"a\n1\n"


def test_failed_matcher_step_sends_to_reader_and_is_retried_later(tmp_path, monkeypatch):
    m = f"{EV}_qm15"
    r = _mf_runner(tmp_path, monkeypatch, [m])
    for s in ("precheck", "overlay", "calibration", "detect"):
        r.st[m]["stages"][s] = {"status": "ok"}
    monkeypatch.setattr(batch, "stage_done", lambda st_, s: (st_["stages"].get(s) or {}).get("status") in batch.DONE)
    r.st[m]["stages"]["track_noreads"] = {"status": "failed", "error": "x"}
    r.mf_advance(m)                                   # failed in an earlier invocation: retried
    assert r.phase[m] == "track_noreads" and r.cpu_q[-1][2:] == ("trk", (m, "track_noreads"))
    r.st[m]["stages"]["track_noreads"] = {"status": "failed", "error": "x"}
    r.mf_note_failure(m, "track_noreads")             # failed now: the reader runs, no failed: verdict
    r.mf_advance(m)
    assert r.phase[m] == "identify" and r.det_q == [("identify", m)]
    assert r.st[m]["info"]["matcher_first"]["rule"]["reasons"] == ["failed"]


def test_chain_moves_on_after_each_step(tmp_path, monkeypatch):
    """A step done in this invocation is not queued again although its dependency also ran in this invocation (the
    first build re-queued `match` after it finished, found on the rented machine)."""
    m = f"{EV}_qm16"
    r = _mf_runner(tmp_path, monkeypatch, [m])
    for s in ("precheck", "overlay", "calibration", "detect"):
        r.st[m]["stages"][s] = {"status": "ok"}
    r.ran[m] = {"detect"}
    monkeypatch.setattr(batch, "stage_done", lambda st_, s: (st_["stages"].get(s) or {}).get("status") in batch.DONE)
    r.mf_advance(m)
    assert r.phase[m] == "track_noreads"
    r.st[m]["stages"]["track_noreads"] = {"status": "ok"}
    r.ran[m].add("track_noreads")
    r.mf_advance(m)
    assert r.phase[m] == "match" and r.det_q == [("match", m)]
    r.det_q.clear()
    r.st[m]["stages"]["match"] = {"status": "ok"}
    r.ran[m].add("match")
    r.mf_advance(m)
    assert r.phase[m] == "await_decide" and r.det_q == []


def _finished(tmp_path, monkeypatch, m, until=None, **stages):
    """A combined-naming match that was finished before; `stages`: what this run finds instead."""
    from frc_vision_scout import identity_combine

    _dirs(tmp_path, monkeypatch)
    monkeypatch.setenv("FRC_IDENTITY_AUTO", "1")
    monkeypatch.setenv("FRC_IDENTITY_MODE", "combined")
    monkeypatch.setattr(batch, "stage_done", lambda st_, s: (st_["stages"].get(s) or {}).get("status") in batch.DONE)
    monkeypatch.setattr(batch, "balls_early", lambda m_, w: False)
    monkeypatch.setattr(identity_combine, "step_failure_marker", lambda m_, failed: None)
    r = batch.Runner([m], _args(**({"until": until} if until else {})))
    assert r.cb
    r.det_q = []
    monkeypatch.setattr(r, "refresh", lambda m_: None)
    monkeypatch.setattr(r, "mf_library", lambda m_, reader_ran: r.mf_settle(m_))
    S = r.st[m]["stages"]
    S.update({s: {"status": "ok", "result": {}} for s in batch.STAGES_MF})
    S["track"]["result"] = {"identity_source": "combined"}
    S.update(stages)
    return r


def _final_track_queued(r, m):
    return ("post", ["track"]) in [(q[2], list(q[3][1])) for q in r.cpu_q if q[2] == "post"]


def test_the_final_track_runs_again_after_the_matchers_steps(tmp_path, monkeypatch):
    """The pass without names writes into the match's folder: without a new final track the match would keep it, or the names of
    the reader alone that an earlier failure of the matcher had left."""
    m = f"{EV}_qm17"
    r = _finished(tmp_path, monkeypatch, m)
    r.mf_advance(m)
    assert not _final_track_queued(r, m)                              # nothing ran: nothing to do again
    r = _finished(tmp_path, monkeypatch, m, match={"status": "failed", "error": "no card"})
    r.mf_advance(m)
    assert r.det_q == [("match", m)]                                  # the failed step is tried again
    r.update(m, {"stages": {"match": {"status": "ok"}}})
    r.st[m]["stages"]["match_decide"] = {"status": "ok"}
    r.ran[m].add("match_decide")
    r.mf_advance(m)
    assert r.phase[m] == "final_track" and _final_track_queued(r, m)


def test_until_identify_stops_before_the_final_track(tmp_path, monkeypatch):
    m = f"{EV}_qm18"
    r = _finished(tmp_path, monkeypatch, m, until="identify", track={"status": "failed"})
    r.phase[m] = "identify"
    r.mf_after_identify(m)
    assert r.phase[m] == "done" and not r.cpu_q and r.mf_settled(m)


def _decidable(tmp_path, monkeypatch, m):
    """A match ready for its decision: R1 is one stretch, a join beside R2 cuts it after the first of its three crops (frame 330). That crop looks like 11,
    the two behind it like 12."""
    _dirs(tmp_path, monkeypatch)
    _match_inputs(m)
    md, near = IM.match_dir(m), IM.match_dir(m, "track_noreads")
    T = pd.read_csv(near / "tracks.csv")
    T.loc[T.slot == "R2", "x_m"] = 1.0
    T.to_csv(near / "tracks.csv", index=False)
    (near / IM.JOINS_FILE).write_text(json.dumps({"slots": {"R1": [[360, 1]], **{s: [] for s in SLOTS[1:]}}}))
    C = pd.DataFrame({"slot": "R1", "frame": [330, 390, 450], "stretch": 0, "gate_pass": True, "crowded": False, "x0": 0.0, "y0": 0.0, "x1": 9.0, "y1": 9.0})
    C.to_csv(md / "crops.csv.gz", index=False)
    np.savez(md / "emb.npz", e=np.eye(6, dtype=np.float16)[[0, 1, 1]])
    fr = np.arange(M0, M1 + 1)
    pd.concat([pd.DataFrame({"slot": s, "frame": fr, "stretch": 0}) for s in SLOTS]).to_csv(md / "stretch_frames.csv.gz", index=False)
    (md / "timing.json").write_text(json.dumps({"model_id": "mX"}))
    (cfg.out_dir(m) / "detections.csv").write_text("frame,x0,y0,x1,y1,alliance,conf,bx,by\n")
    vec = {t: np.eye(6, dtype=np.float32)[k] for k, t in enumerate(TEAMS["red"] + TEAMS["blue"])}
    return types.SimpleNamespace(model_id="mX", proto=lambda t, al: (vec[t], 1, 0), version=lambda: {})


def _answers(m):
    D = pd.read_csv(IM.match_dir(m) / "decide.csv.gz")
    return D[(D.slot == "R1") & D.team.notna()].team.astype(int).tolist()


def test_a_decision_without_the_cuts_does_not_use_those_of_the_one_before(tmp_path, monkeypatch):
    m = f"{EV}_qm19"
    lib = _decidable(tmp_path, monkeypatch, m)
    crops = IM.match_dir(m) / "crops.csv.gz"
    monkeypatch.setenv(IM.RISKY_CUT_ENV, "0")
    IM.decide(m, lib, None)
    plain, first = _answers(m), pd.read_csv(crops)
    assert set(plain) == {12}                                          # two of three crops
    monkeypatch.setenv(IM.RISKY_CUT_ENV, "1")
    IM.decide(m, lib, None)
    cut, table = _answers(m), pd.read_csv(crops)
    assert set(cut) == {11, 12} and "score0" in table
    IM.decide(m, lib, None)
    assert _answers(m) == cut and pd.read_csv(crops).equals(table)     # again with cuts: the same
    monkeypatch.setenv(IM.RISKY_CUT_ENV, "0")
    IM.decide(m, lib, None)
    assert _answers(m) == plain and pd.read_csv(crops).equals(first)


def test_a_stopped_replacement_leaves_no_photos_of_the_wrong_team(tmp_path, monkeypatch):
    _dirs(tmp_path, monkeypatch)
    store, m = IL.Store(EV, "mX"), f"{EV}_qm1"
    photos = lambda *t: pd.DataFrame({"team": t, "source": "read", "frame": range(len(t))})      # noqa: E731
    store.write(m, photos(11, 12), np.array([[1, 0], [0, 1]], np.float16), {})
    monkeypatch.setattr(IL.np, "save", lambda *a: (_ for _ in ()).throw(KeyboardInterrupt()))
    try:
        store.write(m, photos(12, 11), np.array([[0, 1], [1, 0]], np.float16), {})
        raise AssertionError("not stopped")
    except KeyboardInterrupt:
        pass
    assert store.record(m) is None and store.before(f"{EV}_qm2") == []      # none, and the batch makes them again
    monkeypatch.undo()


def test_a_restored_pass_brings_its_own_joins(tmp_path, monkeypatch):
    _dirs(tmp_path, monkeypatch)
    m = f"{EV}_qm8"
    od = cfg.out_dir(m)
    for joins in ("of this pass", None):
        for f in ("tracks.csv", "identities.json"):
            (od / f).write_text("the matcher's")
        (od / "track_report.json").write_text("{}")
        (od / IM.JOINS_FILE).write_text(joins) if joins else (od / IM.JOINS_FILE).unlink()
        IM.save_track_pass(m, "track_matched")
        (od / "tracks.csv").write_text("the reader's")
        (od / IM.JOINS_FILE).write_text("the reader's")
        assert IM.restore_track_pass(m, "track_matched")
        assert ((od / IM.JOINS_FILE).read_text() if (od / IM.JOINS_FILE).exists() else None) == joins


def test_no_picture_of_a_broadcast_stall_names_a_robot(tmp_path, monkeypatch):
    """Two of R1's three crops lie in a cut: they show whoever stood there in the replay."""
    from frc_vision_scout import stalls

    m = f"{EV}_qm20"
    lib = _decidable(tmp_path, monkeypatch, m)
    monkeypatch.setenv(IM.RISKY_CUT_ENV, "0")
    first = pd.read_csv(IM.match_dir(m) / "crops.csv.gz")
    IM.decide(m, lib, None)
    assert set(_answers(m)) == {12}
    kept = stalls.frame_map
    monkeypatch.setattr(stalls, "frame_map", lambda m_, od=None: stalls.FrameMap([(380, 480)]))
    for risky in ("0", "1", "1"):
        monkeypatch.setenv(IM.RISKY_CUT_ENV, risky)
        IM.decide(m, lib, None)
        D, C = pd.read_csv(IM.match_dir(m) / "decide.csv.gz"), pd.read_csv(IM.match_dir(m) / "crops.csv.gz")
        assert 12 not in _answers(m) and 11 in _answers(m) and C.stretch.tolist()[1:] == [-1, -1]
        assert (D.stretch[D.frame.between(380, 479)] == -1).all() and (D.stretch[D.frame < 380] >= 0).all()
    monkeypatch.setattr(stalls, "frame_map", kept)
    monkeypatch.setenv(IM.RISKY_CUT_ENV, "0")
    IM.decide(m, lib, None)
    assert set(_answers(m)) == {12} and pd.read_csv(IM.match_dir(m) / "crops.csv.gz").equals(first)


def test_no_picture_of_a_broadcast_stall_enters_the_photo_store(tmp_path, monkeypatch):
    from frc_vision_scout import stalls

    _dirs(tmp_path, monkeypatch)
    m = f"{EV}_qm21"
    md, od, n = IM.match_dir(m), cfg.out_dir(m), 8
    box = {"x0": 10.0, "y0": 10.0, "x1": 90.0, "y1": 70.0}
    fr = np.arange(0, 15 * n, 15)                                         # 0, 15, ... 105
    pd.DataFrame({"slot": "R1", "stretch": 0, "frame": fr, "gate_pass": True, **box}).to_csv(md / "crops.csv.gz", index=False)
    np.savez(md / "emb.npz", e=np.arange(n * 2, dtype=np.float16).reshape(-1, 2))
    (md / "stretch_labels.json").write_text(json.dumps({"R1|0": 11}))
    T = pd.DataFrame({"frame": np.arange(120), "slot": "R1", "x_m": 1.0, "y_m": 2.0, **box})      # the held box, all along
    T.to_csv(IM.match_dir(m, "track_noreads") / "tracks.csv", index=False)
    T.to_csv(od / "tracks.csv", index=False)
    (od / "identities.json").write_text(json.dumps({"R1": {"team": 11}}))
    read = lambda f: {"frame": f, "team": 11, "margin": 20.0, "box": list(box.values()), "source": "automatic"}      # noqa: E731
    (od / "auto_reads.json").write_text(json.dumps({"reads": [read(29)]}))
    st = IL.Store(EV, "mX")

    def frames(cuts, reader_ran=True):
        monkeypatch.setattr(stalls, "frame_map", lambda m_, od_=None: stalls.FrameMap(cuts))
        IL.library_update(m, st, reader_ran=reader_ran)
        P, e = st.load(m)
        assert e[:, 0].tolist() == [2 * f // 15 for f in P.frame]        # still each photo's own embedding
        return P.frame.tolist()

    assert frames([]) == list(range(0, 90, 15))                           # within 2 s of the read
    assert frames([(30, 70)]) == [0, 15, 75] == frames([(30, 70)], reader_ran=False)[:3]
    (od / "auto_reads.json").write_text(json.dumps({"reads": [read(40)]}))
    assert frames([(30, 70)]) == []                                       # a read from the frozen picture backs nothing
