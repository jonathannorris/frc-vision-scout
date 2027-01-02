"""Combined naming and certainty grades by default (19 Dec 2026): FRC_IDENTITY_MODE unset means combined,
FRC_IDENTITY_CERTAINTY unset means on, and every way the matcher cannot serve a match ends on the reader's names with
the reason recorded (identity_combine.fallback_reason). The tracker runs end to end on six synthetic robots (the
harness of test_tracker_window); no model, no video.

    PYTHONPATH=src .venv/bin/python data/work/exp23_reader_fast_20261213/scripts/run_tests_nopytest.py \
        tests/test_identity_default.py
"""
import json
import os
import sys
import time
import types
from pathlib import Path

import pytest
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
import test_tracker_window as TW  # noqa: E402

from frc_vision_scout import batch  # noqa: E402
from frc_vision_scout import batch_matcher as BM  # noqa: E402
from frc_vision_scout import config as cfg  # noqa: E402
from frc_vision_scout import identity_certainty as ICERT  # noqa: E402
from frc_vision_scout import identity_combine as IC  # noqa: E402
from frc_vision_scout import identity_match as IM  # noqa: E402
from frc_vision_scout import track  # noqa: E402
from frc_vision_scout.field import Calibration  # noqa: E402

M = "2099dflt_qm5"
MS, ME, NV = 30, 330, 360
TEAMS = {"red": [11, 12, 13], "blue": [21, 22, 23]}
SLOT_TEAM = {"R1": 11, "R2": 12, "R3": 13, "B1": 21, "B2": 22, "B3": 23}
READ_SLOTS = ("R1", "R2", "B1", "B2")      # the reader reads these; R3 and B3 only the matcher names
OUTPUTS = ("tracks.csv", "identities.json", "identity.json", "robot_summary.csv")


def _clean_env(monkeypatch):
    for k in ("FRC_IDENTITY_MODE", "FRC_IDENTITY_CERTAINTY", "FRC_IDENTITY_CERTAINTY_BAR",
              "FRC_IDENTITY_CERTAINTY_VARIANT", IC.FALLBACK_ENV, "FRC_MATCHER_MODEL", "FRC_MATCHER_CKPT",
              "FRC_MATCHER_GATE", "FRC_MATCHER_BASE_LIBRARY", "FRC_MATCHER_LIBRARY", "FRC_MATCHER_DEVICE",
              "FRC_IDENTITY_MARGIN", "FRC_IDENTITY_FILL_MARGIN", "FRC_POSITION_OFFSET_M"):
        monkeypatch.delenv(k, raising=False)


def _dirs(tmp_path, monkeypatch):
    _clean_env(monkeypatch)
    for mod in (cfg, batch):
        monkeypatch.setattr(mod, "OUT_DIR", tmp_path / "out")
        monkeypatch.setattr(mod, "WORK_DIR", tmp_path / "work")
    monkeypatch.setattr(cfg, "DATA_DIR", tmp_path / "data")
    monkeypatch.setattr(IM, "DEFAULT_MODEL_DIR", tmp_path / "work" / "models" / "matcher" / "v2_a")
    monkeypatch.setattr(IM, "DEFAULT_BASE_LIBRARY", tmp_path / "work" / "models" / "matcher" / "base_library")
    cfg._FPS_CACHE[M] = 30


def _detections():
    cal = Calibration("t", TW._camera(), {})
    rows = []
    for f in range(NV):
        for s in track.SLOTS:
            if s == "B3" and f % 50 in (7, 8):   # a few short gaps, as real detections have
                continue
            x, y = TW._robot_xy(s, f)
            (u, v), = cal.field_to_image(np.array([[x, y, track.BUMPER_H]]))
            rows.append(dict(frame=f, x0=u - 30, y0=v - 50, x1=u + 30, y1=v + 10,
                             alliance="red" if s[0] == "R" else "blue", conf=0.9, bx=u, by=v, slot=s))
    return cal, pd.DataFrame(rows)


def _inputs(monkeypatch, gallery_missing=()):
    """out/<M>: overlay summary, hand reads (none), auto_reads.json (READ_SLOTS read every 30 frames),
    detections.csv; work/<M>/matcher: decide.csv.gz + crops.csv.gz naming every slot with margin 0.5 in one piece,
    decision.json with gallery counts (teams in gallery_missing have no photo)."""
    cal, det = _detections()
    od = cfg.out_dir(M)
    (od / "overlay_summary.json").write_text(json.dumps({
        "events": {"match_start": MS, "auto_end": MS + 100, "teleop_start": MS + 120, "match_end": ME},
        "teams": TEAMS, "frames_total": NV}))
    (od / "match.json").write_text(json.dumps({"teams": TEAMS}))
    (od / "bumper_reads.json").write_text("[]")
    pd.DataFrame(dict(frame=range(NV), phase="teleop", shift_num=0, red_fuel=0, blue_fuel=0)).to_csv(
        od / "overlay.csv", index=False)
    reads = [{"frame": int(r.frame), "u": float(r.bx), "v": float(r.by), "team": SLOT_TEAM[r.slot], "margin": 20.0,
              "alliance": r.alliance, "det_conf": 0.9} for r in det.itertuples()
             if r.slot in READ_SLOTS and MS <= r.frame < ME and r.frame % 30 == 0]
    (od / "auto_reads.json").write_text(json.dumps({"reads": reads, "model": "test", "settings": {
        "read_margin": 10.0, "fill_margin": 4.0}}))
    det.drop(columns="slot").to_csv(od / "detections.csv", index=False)
    md = IM.match_dir(M)
    md.mkdir(parents=True, exist_ok=True)
    q = det[(det.frame >= MS) & (det.frame < ME)]
    D = pd.DataFrame([dict(slot=s, stretch=0, team=SLOT_TEAM[s], smargin=0.5, frame=f)
                      for s in track.SLOTS for f in range(MS, ME, 30)])
    D.to_csv(md / "decide.csv.gz", index=False)
    C = q[q.frame % 15 == 0].assign(stretch=0, gate_pass=True)[["slot", "stretch", "frame", "x0", "y0", "x1", "y1",
                                                                   "gate_pass"]]
    C.to_csv(md / "crops.csv.gz", index=False)
    gal = {str(t): ([0, 0] if t in gallery_missing else [8, 2]) for al in TEAMS for t in TEAMS[al]}
    (md / "decision.json").write_text(json.dumps({"match": M, "gallery": gal}))
    os.utime(od / "detections.csv", (time.time() - 100, time.time() - 100))   # detect ran before the matcher
    monkeypatch.setattr(track, "load_detections", lambda mid: det.drop(columns="slot").copy())
    monkeypatch.setattr(track, "load_calibration", lambda mid: cal)


def _track(monkeypatch, **env):
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    track.run(M, use_appearance=False, sheet=False, auto_identity=True, position_offset=0.0)
    od = cfg.out_dir(M)
    out = {f: (od / f).read_bytes() for f in OUTPUTS}
    ident = json.loads((od / "identities.json").read_text())
    ident["_automatic"] = json.loads((od / "identity.json").read_text())
    rep = json.loads((od / "track_report.json").read_text())
    joins = (od / "identity_joins.json").exists()
    for k in env:
        monkeypatch.delenv(k)
    return out, ident, rep, joins


def _names(ident):
    return {s: (ident[s].get("team"), ident[s].get("method")) for s in track.SLOTS}


def _reset_outputs():
    od = cfg.out_dir(M)
    for f in (*OUTPUTS, "identity_joins.json", "track_report.json"):
        (od / f).unlink(missing_ok=True)


# ------------------------------------------------------------------------------------------ the switches
def test_defaults_combined_and_certainty_on(monkeypatch):
    _clean_env(monkeypatch)
    assert IM.identity_mode() == "combined" and IC.enabled() and IM.matcher_chain() and IM.reader_allowed()
    monkeypatch.setenv("FRC_IDENTITY_MODE", "")
    assert IM.identity_mode() == "combined"
    for v in ("reader", "matcher_first", "matcher_only", "combined"):
        monkeypatch.setenv("FRC_IDENTITY_MODE", v)
        assert IM.identity_mode() == v
    monkeypatch.delenv("FRC_IDENTITY_MODE")
    assert ICERT.enabled() and ICERT.rules() == 3 and ICERT.bar() == "abcn" and ICERT.variant() == "segment"
    for v in ("", "1", "on", "TRUE", "yes"):
        monkeypatch.setenv("FRC_IDENTITY_CERTAINTY", v)
        assert ICERT.enabled(), v
    for v in ("0", "off", "false", "No"):
        monkeypatch.setenv("FRC_IDENTITY_CERTAINTY", v)
        assert not ICERT.enabled(), v
    monkeypatch.setenv("FRC_IDENTITY_CERTAINTY", "maybe")
    try:
        ICERT.enabled()
        raise AssertionError("no error")
    except ValueError:
        pass


def test_batch_default_runs_the_matcher_steps_and_reader_mode_does_not(tmp_path, monkeypatch):
    _dirs(tmp_path, monkeypatch)
    monkeypatch.setenv("FRC_IDENTITY_AUTO", "1")
    a = types.SimpleNamespace(until=None, force=False, from_stage=None, no_export=True, trim="off",
                              redo_calibration=False)
    r = batch.Runner([M], a)
    assert r.mf and r.cb and not r.mo and r.stages == batch.STAGES_MF
    monkeypatch.setenv("FRC_IDENTITY_MODE", "reader")
    r = batch.Runner([M], a)
    assert not r.mf and r.stages == batch.STAGES_ID
    monkeypatch.delenv("FRC_IDENTITY_MODE")
    monkeypatch.setenv(IC.FALLBACK_ENV, "no model")   # the batch found the matcher unusable: reader path, no steps
    r = batch.Runner([M], a)
    assert not r.mf and r.stages == batch.STAGES_ID
    p = batch.build_parser()
    assert p.parse_args(["run", "x"]).identity_mode is None   # unset: FRC_IDENTITY_MODE's default, combined


# ------------------------------------------------------------------------------------------ (a) and (b)
def test_reader_with_certainty_off_is_the_old_path(tmp_path, monkeypatch):
    """(a) FRC_IDENTITY_MODE=reader and certainty off: byte-identical to identity_source "reader" (the code path of
    old main), no joins file, no combined section; the matcher's files are not read."""
    _dirs(tmp_path, monkeypatch)
    _inputs(monkeypatch)
    monkeypatch.setenv("FRC_IDENTITY_CERTAINTY", "0")
    track.run(M, use_appearance=False, sheet=False, auto_identity=True, position_offset=0.0,
              identity_source="reader")
    od = cfg.out_dir(M)
    old = {f: (od / f).read_bytes() for f in OUTPUTS}
    assert not (od / "identity_joins.json").exists()
    monkeypatch.delenv("FRC_IDENTITY_CERTAINTY")
    _reset_outputs()
    new, ident, rep, joins = _track(monkeypatch, FRC_IDENTITY_MODE="reader", FRC_IDENTITY_CERTAINTY="off")
    assert new == old and not joins and "combined" not in ident["_automatic"]
    assert "combine" not in rep["pipeline_log"]["auto_reads"]
    assert _names(ident)["R3"] == (13, "elimination") and _names(ident)["B3"] == (23, "elimination")


def test_unset_is_combined_with_certainty(tmp_path, monkeypatch):
    """(b) nothing set: combined naming (the matcher names R3 and B3) and the joins file for the certainty grades."""
    _dirs(tmp_path, monkeypatch)
    _inputs(monkeypatch)
    _, ident, rep, joins = _track(monkeypatch)
    comb = rep["pipeline_log"]["auto_reads"]["combine"]
    assert joins and "fallback" not in comb and comb["matcher_reads"] > 0
    assert ident["_automatic"]["combined"]["tracklets_labelled_by_matcher"] > 0
    n = _names(ident)
    assert n["R3"] == (13, "matcher") and n["B3"] == (23, "matcher") and n["R1"][0] == 11
    assert "identity_fallback" not in batch.track_stats(M)
    assert ICERT.load_inputs(M)["D"] is not None      # combined: the grades use the matcher's answers too


def test_the_readers_names_are_not_graded_on_an_earlier_matcher_run(tmp_path, monkeypatch):
    """A match named with both is named again by the reader alone: the matcher's files still lie in the work folder."""
    _dirs(tmp_path, monkeypatch)
    _inputs(monkeypatch)
    _track(monkeypatch)
    assert ICERT.load_inputs(M)["D"] is not None
    _track(monkeypatch, FRC_IDENTITY_MODE="reader")
    got = ICERT.load_inputs(M)
    assert got["D"] is None and got["C"] is None and got["reads"]


# ------------------------------------------------------------------------------------------ (c) fallbacks
def _reader_names(tmp_path, monkeypatch):
    _track(monkeypatch, FRC_IDENTITY_MODE="reader")
    n = _names(json.loads((cfg.out_dir(M) / "identities.json").read_text()))
    assert n["R3"] == (13, "elimination")
    _reset_outputs()
    return n


def _check_fallback(monkeypatch, code, reader_names):
    _, ident, rep, joins = _track(monkeypatch)
    comb = rep["pipeline_log"]["auto_reads"]["combine"]
    assert comb["fallback_code"] == code and comb["fallback"].startswith("reader's reads only: "), comb
    assert comb["matcher_reads"] == 0 and ident["_automatic"]["combined"]["fallback_code"] == code
    assert _names(ident) == reader_names              # the reader's names, the matcher's not used
    assert joins                                      # certainty grades still written (bumper reads alone)
    I = ICERT.load_inputs(M)
    assert I["D"] is None and I["C"] is None and I["joins"] is not None and I["reads"]
    add, _ = ICERT.export_fields(M, list(track.SLOTS), MS, ME - 1, 30.0)
    assert set(add["R1"]["id_state"]) <= {"C", "P", "U", "-"} and "C" in add["R1"]["id_state"]
    fb = batch.track_stats(M)["identity_fallback"]
    assert fb["code"] == code and fb["reason"] == comb["fallback"]
    _reset_outputs()
    return comb["fallback"]


def test_fallback_setup(tmp_path, monkeypatch):
    """No model or base library configured or found (also: torch missing, the DINOv2 cache missing): the batch
    sets FALLBACK_ENV for the run and every final track uses the reader's reads."""
    _dirs(tmp_path, monkeypatch)
    _inputs(monkeypatch)
    rn = _reader_names(tmp_path, monkeypatch)
    why = batch.combined_setup_problem()
    assert why and "FRC_MATCHER_MODEL" in why
    monkeypatch.setenv(IC.FALLBACK_ENV, why)
    assert "could not be set up" in _check_fallback(monkeypatch, "setup", rn)
    monkeypatch.delenv(IC.FALLBACK_ENV)


def test_fallback_setup_problems_named(tmp_path, monkeypatch):
    _dirs(tmp_path, monkeypatch)
    import importlib.util
    real = importlib.util.find_spec
    monkeypatch.setattr(importlib.util, "find_spec", lambda n, *a: None if n == "torch" else real(n, *a))
    assert batch.combined_setup_problem() == "torch is not installed"
    monkeypatch.setattr(importlib.util, "find_spec", real)
    rd = IM.DEFAULT_MODEL_DIR                     # the default places: model found, base library not
    rd.mkdir(parents=True)
    (rd / "config.json").write_text("{}")
    (rd / "ckpt_step001000_raw.pt").write_bytes(b"x")
    (rd / "gate_model.npz").write_bytes(b"x")
    IM._FILES.clear()
    assert "FRC_MATCHER_BASE_LIBRARY" in batch.combined_setup_problem()
    IM.DEFAULT_BASE_LIBRARY.mkdir(parents=True)
    for f in ("library.csv", "library.npz"):
        (IM.DEFAULT_BASE_LIBRARY / f).write_bytes(b"x")
    IM._FILES.clear()
    f = IM.matcher_files()
    assert f["run_dir"] == str(rd) and f["ckpt"] == "ckpt_step001000_raw.pt" and f["model_id"].startswith("v2_a__")
    assert f["base_library"] == str(IM.DEFAULT_BASE_LIBRARY)
    monkeypatch.setenv("HF_HOME", str(tmp_path / "hf"))   # no DINOv2 in the cache
    assert "DINOv2" in batch.combined_setup_problem()
    IM._FILES.clear()


def test_explicit_matcher_first_still_fails_without_setup(tmp_path, monkeypatch):
    _dirs(tmp_path, monkeypatch)
    IM._FILES.clear()
    assert batch.main(["run", "--matches", M, "--identity", "--identity-mode", "matcher_first"]) == 2


def test_fallback_not_run_single_match(tmp_path, monkeypatch):
    """A single-match run outside the batch (process-match: `FRC_IDENTITY_AUTO=1 frc-vision-scout run <m>`): no
    matcher steps, so no decide.csv.gz."""
    _dirs(tmp_path, monkeypatch)
    _inputs(monkeypatch)
    rn = _reader_names(tmp_path, monkeypatch)
    IM.matcher_path(M, "decide.csv.gz").unlink()
    _check_fallback(monkeypatch, "not_run", rn)


def test_fallback_stale_detections(tmp_path, monkeypatch):
    _dirs(tmp_path, monkeypatch)
    _inputs(monkeypatch)
    rn = _reader_names(tmp_path, monkeypatch)
    os.utime(cfg.out_dir(M) / "detections.csv", None)                  # detect re-run after the matcher steps
    os.utime(IM.matcher_path(M, "decide.csv.gz"), (time.time() - 50, time.time() - 50))
    _check_fallback(monkeypatch, "stale", rn)


def test_fallback_no_reference_photos(tmp_path, monkeypatch):
    monkeypatch.setenv(IC.MISSING_ENV, "0")      # the rule until 24 Dec 2026
    """An event's early match where a team has no reference photo yet: the matcher could only name it by
    elimination, so the match is named by the reader."""
    _dirs(tmp_path, monkeypatch)
    _inputs(monkeypatch, gallery_missing=(13,))
    rn = _reader_names(tmp_path, monkeypatch)
    assert IC.teams_without_reference(json.loads(IM.matcher_path(M, "decision.json").read_text())) == [13]
    assert "team 13" in _check_fallback(monkeypatch, "no_reference", rn)


def test_fallback_failed_step_and_no_gpu(tmp_path, monkeypatch):
    _dirs(tmp_path, monkeypatch)
    _inputs(monkeypatch)
    rn = _reader_names(tmp_path, monkeypatch)
    assert IC.step_failure_marker(M, {"match": "RuntimeError: HIP error"}) == "step_failed"
    assert "match failed: RuntimeError: HIP error" in _check_fallback(monkeypatch, "step_failed", rn)
    assert IC.step_failure_marker(M, {"match": "MatcherNoGPU: no GPU for the matcher"}) == "no_gpu"
    _check_fallback(monkeypatch, "no_gpu", rn)
    assert IC.step_failure_marker(M, {}) is None and not IM.matcher_path(M, IC.FALLBACK_FILE).exists()
    _, ident, _, _ = _track(monkeypatch)                 # steps fine again: combined names
    assert _names(ident)["R3"] == (13, "matcher")


def test_match_step_refuses_the_cpu_in_combined(tmp_path, monkeypatch):
    """No GPU (a PC without its card; a Mac has one, MPS): the match step fails softly with MatcherNoGPU instead of running the
    matcher on the CPU; FRC_MATCHER_DEVICE=cpu still allows it. No model is loaded either way here."""
    _dirs(tmp_path, monkeypatch)
    fake = types.SimpleNamespace(cuda=types.SimpleNamespace(is_available=lambda: False), backends=types.SimpleNamespace(mps=types.SimpleNamespace(is_available=lambda: False)))
    real_torch = sys.modules.get("torch")
    sys.modules["torch"] = fake
    try:
        _no_gpu_checks(tmp_path, monkeypatch)
    finally:
        if real_torch is None:
            sys.modules.pop("torch", None)
        else:
            sys.modules["torch"] = real_torch


def _no_gpu_checks(tmp_path, monkeypatch):
    monkeypatch.setattr(IM, "matcher_files", lambda: {"model_id": "x"})
    loaded = []

    class _Models:
        def __init__(self, *a):
            loaded.append(a)
            raise RuntimeError("stop here")
    import frc_vision_scout as pkg
    name = "frc_vision_scout.identity_match_model"   # a stand-in module: the real one imports torch
    real_mm, real_attr = sys.modules.get(name), getattr(pkg, "identity_match_model", None)
    fake_mm = types.ModuleType(name)
    fake_mm.Models = _Models
    sys.modules[name] = fake_mm
    pkg.identity_match_model = fake_mm
    try:
        _no_gpu_task(monkeypatch, loaded)
    finally:
        for mod, v in ((sys.modules, real_mm),):
            if v is None:
                mod.pop(name, None)
            else:
                mod[name] = v
        if real_attr is None:
            delattr(pkg, "identity_match_model")
        else:
            pkg.identity_match_model = real_attr


def _no_gpu_task(monkeypatch, loaded):
    res = BM.task_match(M)["stages"]["match"]
    assert res["status"] == "failed" and res["error"].startswith(IC.NO_GPU_ERROR) and not loaded
    monkeypatch.setenv("FRC_MATCHER_DEVICE", "cpu")
    BM._MODELS.clear()
    res = BM.task_match(M)["stages"]["match"]
    assert res["status"] == "failed" and "stop here" in res["error"] and loaded


@pytest.mark.parametrize("switch", ["0", None])
def test_a_macs_graphics_count_and_a_late_refusal_repeats_the_match(tmp_path, monkeypatch, switch):
    """With MPS the combined mode runs the matcher whatever the Core ML switch says. A network refused after it had done pictures: once more without it."""
    _dirs(tmp_path, monkeypatch)
    monkeypatch.delenv("FRC_MATCHER_DEVICE", raising=False)
    monkeypatch.delenv("FRC_NEURAL_MATCHER", raising=False)
    if switch is not None:
        monkeypatch.setenv("FRC_NEURAL_MATCHER", switch)
    yes, no = types.SimpleNamespace(is_available=lambda: True), types.SimpleNamespace(is_available=lambda: False)
    monkeypatch.setitem(sys.modules, "torch", types.SimpleNamespace(cuda=no, backends=types.SimpleNamespace(mps=yes)))
    runs = iter([{"matcher": {"coreml": 900, "refused": "cosine"}, "gate": {"coreml": 900}}, {"matcher": {"coreml": 0, "refused": "cosine"}, "gate": {"coreml": 1800}}])
    fake = types.ModuleType("frc_vision_scout.identity_match_model")
    fake.Models = lambda *a: object()
    fake.one_match = lambda *a, **k: {"neural_matcher": next(runs)}
    import frc_vision_scout as pkg
    monkeypatch.setitem(sys.modules, fake.__name__, fake)
    monkeypatch.setattr(pkg, "identity_match_model", fake, raising=False)
    monkeypatch.setattr(BM, "_MODELS", {})
    monkeypatch.setattr(IM, "events_of", lambda m: (0, 30))
    monkeypatch.setattr(IM, "matcher_files", lambda: {"model_id": "v2"})
    res = BM.task_match(M)["stages"]["match"]
    assert res["status"] == "ok", res
    assert res["result"]["neural_matcher"]["matcher"]["coreml"] == 0 and next(runs, None) is None


def test_batch_writes_and_clears_the_marker(tmp_path, monkeypatch):
    """Combined in the batch: a failed matcher step writes the marker (and status.json info) before the reader path;
    once the steps succeed the marker goes."""
    _dirs(tmp_path, monkeypatch)
    monkeypatch.setenv("FRC_IDENTITY_AUTO", "1")
    a = types.SimpleNamespace(until=None, force=False, from_stage=None, no_export=True, trim="off",
                              redo_calibration=False)
    r = batch.Runner([M], a)
    assert r.cb
    r.det_q = []
    monkeypatch.setattr(r, "refresh", lambda m: None)
    monkeypatch.setattr(batch, "stage_done", lambda st_, s: (st_["stages"].get(s) or {}).get("status") in batch.DONE)
    S = r.st[M]["stages"]
    for s in ("precheck", "overlay", "calibration", "detect"):
        S[s] = {"status": "ok"}
    S["track_noreads"] = {"status": "ok"}
    S["match"] = {"status": "failed", "error": "MatcherNoGPU: no GPU for the matcher"}
    r.mf_note_failure(M, "match")
    r.mf_advance(M)
    assert r.phase[M] == "identify" and r.det_q == [("identify", M)]
    mk = json.loads(IM.matcher_path(M, IC.FALLBACK_FILE).read_text())
    assert mk["code"] == "no_gpu" and mk["stages"] == ["match"]
    assert r.st[M]["info"]["matcher_first"]["combine_fallback"] == {"code": "no_gpu", "stages": ["match"]}
    r.det_q.clear()
    r.mf_failed_now.clear()
    S["match"] = {"status": "ok"}
    S["match_decide"] = {"status": "ok"}
    (IM.match_dir(M) / "decision.json").write_text("{}")
    r.mf_advance(M)
    assert not IM.matcher_path(M, IC.FALLBACK_FILE).exists()
    assert "combine_fallback" not in r.st[M]["info"]["matcher_first"]


class _WentOn(Exception):
    pass


@pytest.mark.parametrize("args, setting, starts, falls_back", [
    ([], None, False, False), (["--from", "track"], None, False, False), (["--from", "identify", "--until", "identify"], None, False, False),
    (["--from", "track"], "1", True, True), (["--until", "detect"], None, True, False), (["--from", "fuel"], None, True, False)])
def test_a_missing_matcher_stops_the_run_unless_allowed(tmp_path, monkeypatch, capsys, args, setting, starts, falls_back):
    """The names of a finished match were lost without a word when it was repeated from the tracker on where the matcher's
    files are missing (experiment 101). A run that names nobody does not need them."""
    _dirs(tmp_path, monkeypatch)
    monkeypatch.setenv(IC.FALLBACK_ENV, "")
    for k in ("FRC_IDENTITY_AUTO", "FRC_IDENTITY_MODE"):
        monkeypatch.setenv(k, "")
    monkeypatch.setenv(batch.OPTIONAL_ENV, setting or "")

    def went_on():
        raise _WentOn
    monkeypatch.setattr("frc_vision_scout.identity.apply_pipeline_defaults", went_on)
    run = ["run", "--matches", M, "--identity", *args]
    if starts:
        with pytest.raises(_WentOn):
            batch.main(run)
    else:
        assert batch.main(run) == 2
        said = capsys.readouterr().out
        assert "the matcher cannot run (" in said and "FRC_MATCHER_MODEL" in said and batch.OPTIONAL_ENV in said      # the season queue looks for the first words
    assert bool(os.environ[IC.FALLBACK_ENV]) == falls_back


def _answers():
    """Red 11, 12, 13 (13 without a photo), blue 21, 22, 23. Three pieces a side with the matcher's answers and the crops' scores."""
    import pandas as pd

    D = pd.DataFrame([("R1", 0, 11, .5), ("R2", 0, 12, .3), ("R3", 0, 13, .4), ("R3", 1, 11, .3), ("B1", 0, 21, .5), ("B2", 0, 22, .5), ("B1", -1, 21, .5), ("R1", -1, 11, .5)], columns=["slot", "stretch", "team", "smargin"])
    C = pd.DataFrame([("R1", 0, .7, .2, 0), ("R2", 0, .1, .65, 0), ("R3", 0, .2, .1, 0), ("R3", 1, .4, .1, 0), ("B1", 0, .7, .2, .1), ("B2", 0, .2, .5, .1)], columns=["slot", "stretch", "score0", "score1", "score2"]).assign(gate_pass=True)
    return D, C, {"red": [11, 12, 13], "blue": [21, 22, 23]}, lambda *miss: {"gallery": {str(t): [0, 0 if t in miss else 5] for t in (11, 12, 13, 21, 22, 23)}}


def _named(D):
    return {(r.slot, int(r.stretch)): int(r.team) for r in D.itertuples() if r.team == r.team}


def test_one_team_without_a_photo_does_not_silence_the_other_alliance(monkeypatch):
    D, C, teams, dec = _answers()
    monkeypatch.setenv(IC.MISSING_ENV, "alliance")
    assert _named(IC.usable_answers(D, C, dec(13), teams)) == {("B1", 0): 21, ("B2", 0): 22, ("B1", -1): 21}
    assert IC.usable_answers(D, C, dec(), teams) is D and IC.alliances_left(dec(13), teams) == ["blue"] and IC.alliances_left(dec(13, 21), teams) == []


def test_partners_count_only_when_they_look_like_themselves(monkeypatch):
    D, C, teams, dec = _answers()
    monkeypatch.setenv(IC.MISSING_ENV, "partners")
    got = _named(IC.usable_answers(D, C, dec(13), teams))
    assert {k: v for k, v in got.items() if k[0][0] == "R"} == {("R1", 0): 11, ("R2", 0): 12}      # never 13, and not the piece that only wins because 13 has no score
    assert IC.alliances_left(dec(11, 12, 13), teams) == ["blue"] and IC.alliances_left(dec(13), teams) == ["red", "blue"]


def test_missing_mode_can_be_switched_off(tmp_path, monkeypatch):
    _dirs(tmp_path, monkeypatch)
    _inputs(monkeypatch, gallery_missing=(13,))
    assert IC.missing_mode() == "partners" and IC.fallback_reason(M) is None
    monkeypatch.setenv(IC.MISSING_ENV, "0")
    assert IC.missing_mode() == "" and IC.fallback_reason(M)[0] == "no_reference"
    monkeypatch.setenv(IC.MISSING_ENV, "alliance")
    assert IC.fallback_reason(M) is None
    d = IC.load_matcher_reads(M)
    assert d["missing"]["teams"] == [13] and len(d["missing"]["alliances_used"]) == 1
    side = "blue" if d["missing"]["alliances_used"] == ["blue"] else "red"
    assert all(r["alliance"] == side for r in d["reads"])


def test_other_events_photos_give_way_to_the_events_own(monkeypatch):
    from types import SimpleNamespace

    from frc_vision_scout.identity_library import Library

    lib = SimpleNamespace(own={11: [("m", "read", np.ones(2))]}, self_max=40, base=lambda t, al: (np.full(2, 5.0), 3))
    monkeypatch.setenv("FRC_MATCHER_OWN_FIRST", "0")
    assert Library.proto(lib, 11, "red")[1:] == (3, 1) and Library.proto(lib, 11, "red")[0][0] == 6.0
    monkeypatch.setenv("FRC_MATCHER_OWN_FIRST", "1")
    assert Library.proto(lib, 11, "red")[1:] == (0, 1) and Library.proto(lib, 11, "red")[0][0] == 1.0
    assert Library.proto(lib, 12, "red")[1:] == (3, 0)


def _season_library(tmp_path, monkeypatch):
    """A base library of six events (one simulated: no dates, one of last year) and the TBA dates around 2026xxa."""
    import pandas as pd

    from frc_vision_scout import identity_library as IL

    dates = {"2026xxa": "2026-04-10", "2026xxb": "2026-03-01", "2026xxc": "2026-04-20", "2026xxd": "2026-05-20", "2025xxe": "2025-04-01"}
    monkeypatch.setattr(IL, "_event_dates", lambda e: (dates.get(e), dates.get(e)))
    monkeypatch.setattr(IL, "SEASON_MAX", 3)
    rows = [("2026xxa", 11)] * 2 + [("2026xxb", 11)] * 2 + [("2026xxd", 11)] * 2 + [("2026xxc", 11)] * 2 + [("2025xxe", 11)] * 2 + [("2026sim", 11)] * 2 + [("2025xxe", 12)] * 2
    bp = tmp_path / "base"
    bp.mkdir()
    pd.DataFrame(rows, columns=["event", "team"]).assign(alliance="red", match="").to_csv(bp / "library.csv", index=False)
    np.savez(bp / "library.npz", e=np.eye(len(rows), dtype=np.float32))
    return lambda: IL.Library("2026xxa", {"model_id": "m", "base_library": str(bp)}, store=IL.Store("2026xxa", "m", tmp_path))


def test_every_other_event_of_the_season_gives_photos_nearest_first(tmp_path, monkeypatch):
    lib = _season_library(tmp_path, monkeypatch)
    monkeypatch.setenv("FRC_MATCHER_EARLIER_EVENTS", "earlier")
    assert lib().allowed == {"2026xxb", "2025xxe"} and not lib().season
    monkeypatch.setenv("FRC_MATCHER_EARLIER_EVENTS", "season")
    x = lib()
    assert x.season and x.allowed == {"2026xxb", "2026xxc", "2026xxd"}      # not itself, not last year, not a simulated event (it has no dates)
    assert x.proto(11, "red")[1:] == (3, 0) and x.sources[11] == {"2026xxc": 2, "2026xxb": 1}      # 10 days off before 40 (and 40 before 50)
    assert x.proto(12, "red")[1:] == (0, 0)
    x.own[11] = [("m", "read", np.ones(14, np.float32))]
    assert x.proto(11, "red")[1:] == (0, 1)      # its own first photo ends the others


def test_photos_of_another_event_alone_have_to_look_right_by_themselves():
    D, C, teams, dec = _answers()
    d = {**dec(), "season": True}
    d["gallery"]["11"] = [6, 0]      # 11 is known from another event only
    assert IC.teams_seen_elsewhere(d) == [11]
    assert {k for k in _named(IC.usable_answers(D, C, d, teams)) if k[0][0] == "R"} == {("R1", 0), ("R2", 0)}      # 13 at .1 (no score) and 11 at .4 do not count
    assert len(_named(IC.usable_answers(D, C, d, teams))) == 5 and IC.usable_answers(D, C, {**d, "season": False}, teams) is D


def test_the_matchs_own_numbers_decide_about_photos_of_another_event():
    D, C, teams, dec = _answers()
    d = {**dec(), "season": True}
    d["gallery"]["12"] = [6, 0]
    C = C.assign(frame=100, x0=[100., 300., 500., 500., 700., 900.], y0=50.)      # one crop a piece
    read = lambda team, x, f=100: {"team": team, "alliance": "red", "frame": f, "box": [x, 50, x + 80, 120]}      # noqa: E731
    n = lambda *r: IC.numbers_against_photos(D, C, list(r), [12])      # noqa: E731
    assert n(read(12, 310), read(12, 305, 110)) == {12: (2, 0)} and n(read(12, 105)) == {12: (0, 1)}
    assert n(read(12, 310, 200), read(11, 100), read(12, 2000)) == {12: (0, 0)}      # too late, another team, nobody there
    red = lambda num: {k: v for k, v in _named(IC.usable_answers(D, C, d, teams, numbers=num)).items() if k[0][0] == "R"}      # noqa: E731
    assert IC.usable_answers(D, C, d, teams, numbers={12: (2, 0)}) is D      # the photos are good: as with own ones
    assert red({}) == red({12: (1, 1)}) == {("R1", 0): 11, ("R2", 0): 12}
    assert red({12: (0, 1)}) == {("R1", 0): 11}      # a rebuilt robot: its foreign photos count as none


def test_a_match_is_graded_by_the_rule_it_was_named_with(tmp_path, monkeypatch):
    """The grades use the matcher's answers the names used: the mode recorded in identity.json, whatever the environment says when the match is graded again."""
    from frc_vision_scout import identity_certainty as ICERT

    _dirs(tmp_path, monkeypatch)
    _inputs(monkeypatch, gallery_missing=(13,))
    _track(monkeypatch, **{IC.MISSING_ENV: "alliance"})
    side = "R" if 13 in TEAMS["red"] else "B"
    assert json.loads((cfg.out_dir(M) / "identity.json").read_text())["combined"]["missing"]["mode"] == "alliance"
    for now in ("alliance", "0", "partners"):
        monkeypatch.setenv(IC.MISSING_ENV, now)
        D = ICERT.load_inputs(M)["D"]
        assert set(D[D.team.notna()].slot.str[0]) == {"R", "B"} - {side}, now


def test_a_piece_with_two_names_speaks_neither_for_nor_against_a_teams_photos(tmp_path, monkeypatch):
    """The answers of a second hold for all three robots of an alliance together, so a piece can change its name when a partner's piece ends. The last second's name counted for all of it.
    And what was read in a replay counts for nothing."""
    from frc_vision_scout import stalls as ST

    _dirs(tmp_path, monkeypatch)
    C = pd.DataFrame([dict(slot=s, stretch=0, frame=f, x0=x, y0=100.0) for s, x in (("R1", 100.0), ("R2", 600.0)) for f in range(0, 300, 30)])
    D = pd.DataFrame([dict(slot="R1", stretch=0, frame=f, team=12 if f < 270 else 11) for f in range(0, 300, 30)] + [dict(slot="R2", stretch=0, frame=f, team=12) for f in (0, 30)])
    read = lambda f, x: dict(frame=f, team=12, alliance="red", box=[x, 100.0, x + 80, 160.0])      # noqa: E731
    decision = {"season": True, "gallery": {"12": [5, 0], "11": [0, 5]}}
    (cfg.out_dir(M) / "auto_reads.json").write_text(json.dumps({"reads": [read(0, 100.0), read(60, 600.0), read(150, 600.0)]}))
    monkeypatch.setattr(ST, "frame_map", lambda m: ST.FrameMap([(140, 200)]))
    assert IC.numbers_of_match(M, D, C, decision) == {12: (1, 0)}
