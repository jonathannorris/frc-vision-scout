"""Tests for the composite-layout fit acceptance rule (fit_rule.py, experiment 50): the consensus camera position of a
field and day, the per-fit decision, the record it writes (approved by the rule, never by a person), the batch switch
(off by default) and that other layouts are never judged. No video is read; re-fits are faked.
Run: python -m pytest tests (or the repository's no-pytest runner)."""
import json

import numpy as np

from frc_vision_scout import batch, config as cfg, field, fit_rule as FR, layout as L

CMP = L.COMPOSITES["cmp2026"]
P = FR.PARAMS


def _fit(c, res=0.8, ok=True, pinned=False):
    return dict(centre=list(c), res_rms=res, check_ok=ok, pinned=pinned)


def _group(n=8, centre=(8.3, -4.8, 3.5), jitter=0.1, seed=0):
    rng = np.random.default_rng(seed)
    return {f"2026arc_qm{i + 1}": _fit(np.asarray(centre) + rng.uniform(-jitter, jitter, 3)) for i in range(n)}


# ---------------------------------------------------------------------------- the switch
def test_setting_is_off_by_default(monkeypatch):
    monkeypatch.delenv(FR.ENV, raising=False)
    assert FR.setting() is None
    for v in ("", "0", "off"):
        monkeypatch.setenv(FR.ENV, v)
        assert FR.setting() is None
    monkeypatch.setenv(FR.ENV, FR.RULE)
    assert FR.setting() == FR.RULE
    monkeypatch.setenv(FR.ENV, "accept_everything")
    try:
        FR.setting()
        raise AssertionError("an unknown rule must stop the run")
    except SystemExit:
        pass


def test_only_composite_layouts_are_judged(monkeypatch):
    monkeypatch.setattr(L, "match_spec", lambda m: L.STANDARD)
    assert not FR.applies("2026onham_qm1")
    monkeypatch.setattr(L, "match_spec", lambda m: CMP)
    assert FR.applies("2026arc_qm1")


def test_runner_waits_for_the_rule_only_when_on(monkeypatch):
    class A:
        until = None
    r = batch.Runner.__new__(batch.Runner)
    r.rule_done, r.phase = set(), {}
    went = []
    r.after_cal_go = went.append
    monkeypatch.setattr(L, "match_spec", lambda m: CMP)
    r.fit_rule = None                      # off: straight on, as before
    r.after_cal("2026arc_qm1")
    assert went == ["2026arc_qm1"] and "2026arc_qm1" not in r.phase
    r.fit_rule = FR.RULE                   # on, composite: waits for the event's rule task
    r.after_cal("2026arc_qm2")
    assert r.phase["2026arc_qm2"] == "await_rule" and went == ["2026arc_qm1"]
    monkeypatch.setattr(L, "match_spec", lambda m: L.STANDARD)
    r.after_cal("2026onham_qm1")           # on, but not a composite: as before
    assert went == ["2026arc_qm1", "2026onham_qm1"]


# ---------------------------------------------------------------------------- groups
def test_group_is_event_and_local_day():
    times = {"2026arc_qm62": 1777590000, "2026arc_qm63": 1777644000, "2026arc_f1m1": 1777737240}
    g = {m: FR.group_of(m, times, "America/Chicago") for m in times}
    assert len(set(g.values())) == 3 and all(v.startswith("2026arc 2026-") for v in g.values())
    assert FR.group_of("2026arc_qm5", {}, None) == "2026arc quals"
    assert FR.group_of("2026arc_sf3m1", {}, None) == "2026arc playoffs"


# ---------------------------------------------------------------------------- consensus and decisions
def test_consensus_needs_enough_good_fits():
    g = _group(P["min_members"] - 1)
    c = FR.consensus(g)
    assert c["centre"] is None and c["clusters"] == [] and "no camera position" in c["reason"]
    g["2026arc_qm19"] = _fit((8.3, -4.8, 3.5), res=P["max_res_rms_px"] + 0.5)   # a poor fit is no member
    g["2026arc_qm20"] = _fit((8.3, -4.8, 3.5), pinned=True)                     # nor a pinned one
    g["2026arc_qm21"] = _fit((8.3, -4.8, 3.5), ok=False)                        # nor one check_camera refused
    assert FR.consensus(g)["centre"] is None
    c = FR.consensus(_group(P["min_members"]))
    assert c["centre"] is not None and np.allclose(c["centre"], (8.3, -4.8, 3.5), atol=0.1)


def test_consensus_ignores_strays_and_finds_two_positions():
    g = _group(8)
    g["2026arc_qm20"] = _fit((8.3, -9.0, 6.0))   # a fit far down the valley
    c = FR.consensus(g)
    assert len(c["clusters"]) == 1 and np.allclose(c["centre"], (8.3, -4.8, 3.5), atol=0.1)
    assert "2026arc_qm20" not in c["clusters"][0]["members"]
    # two cameras on one day (2026cmptx: 0.8 m apart in height)
    two = {**_group(8, (8.25, -5.0, 3.15)), **{f"2026arc_qm{30 + i}": f for i, f in enumerate(
        _group(P["min_members"], (8.27, -4.85, 3.93), jitter=0.05, seed=1).values())}}
    c = FR.consensus(two)
    assert len(c["clusters"]) == 2
    assert np.allclose(c["clusters"][0]["centre"], (8.25, -5.0, 3.15), atol=0.1)
    assert np.allclose(c["clusters"][1]["centre"], (8.27, -4.85, 3.93), atol=0.1)


def test_decide_fit():
    g = _group(8)
    c = FR.consensus(g)
    assert FR.decide_fit(_fit(c["centre"]), c)[0] == "accept"
    d, why, num = FR.decide_fit(_fit(np.asarray(c["centre"]) + [0, -0.4, 0.4]), c)
    assert d == "refit" and "from the nearest consensus" in why[0] and num["from_consensus_m"] > P["accept_m"]
    assert num["cluster_centre_m"] == c["centre"]
    assert FR.decide_fit(_fit(c["centre"], res=P["max_res_rms_px"] + 0.1), c)[0] == "refit"
    assert FR.decide_fit(_fit(c["centre"], ok=False), c)[0] == "refit"
    assert FR.decide_fit(_fit(c["centre"], pinned=True), c)[0] == "refit"   # never accepted as fitted
    d, why, _ = FR.decide_fit(_fit(np.asarray(c["centre"]) + [0, -3.0, 2.0]), c)
    assert d == "review" and "too far" in why[-1]
    d, why, _ = FR.decide_fit(_fit(c["centre"]), dict(clusters=[], reason="no camera position"))
    assert d == "review" and "no consensus" in why[0]
    assert FR.judge_refit(P["max_refit_res_rms_px"] - 0.1, True) == (True, [])
    assert not FR.judge_refit(0.9, False)[0] and not FR.judge_refit(P["max_refit_res_rms_px"] + 0.01, True)[0]
    assert not FR.judge_refit(None, True)[0]


# ---------------------------------------------------------------------------- apply() on files
def _cam(centre):
    """A camera at `centre` looking at the field centre (the numbers only need to round-trip)."""
    return field._look_at_camera(np.asarray(centre, float), [8.27, 4.03, 0.0], 1200.0)


def _write_fit(od, m, centre, res=0.8, approved=False, by=None):
    d = od / m
    d.mkdir(parents=True, exist_ok=True)
    (d / "match.json").write_text("{}")
    cam = _cam(centre)
    (d / "calibration.json").write_text(json.dumps(dict(
        camera=cam.to_dict(), camera_check=dict(problems=[]),
        fit_summary=dict(all=dict(residual_px=dict(rms=res))))))
    cb = dict(method="batch automatic calibration (first fit)", needs_review=True, approved=approved,
              camera_position_m=list(map(float, centre)), fx=cam.fx)
    if approved:
        cb.update(needs_review=False, approved_by=by)
    (d / "calibration_batch.json").write_text(json.dumps(cb))


def _setup(monkeypatch, tmp_path):
    monkeypatch.setattr(cfg, "OUT_DIR", tmp_path)
    monkeypatch.setattr(L, "match_spec", lambda m: CMP)
    monkeypatch.setattr(FR, "_tba_times", lambda ek: ({}, None))   # quals / playoffs groups


def test_apply_accepts_refits_and_leaves_the_rest(monkeypatch, tmp_path):
    _setup(monkeypatch, tmp_path)
    good = (8.3, -4.8, 3.5)
    for i in range(6):
        _write_fit(tmp_path, f"2026arc_qm{i + 1}", np.add(good, [0.02 * i, 0, 0]))
    _write_fit(tmp_path, "2026arc_qm7", (8.3, -5.6, 4.1))           # drifted: re-fit
    _write_fit(tmp_path, "2026arc_qm8", (8.3, -5.7, 4.2))           # drifted: re-fit refused -> review
    _write_fit(tmp_path, "2026arc_qm9", good, approved=True, by="Claude agent")
    _write_fit(tmp_path, "2026arc_f1m1", good)                      # playoffs: no consensus there
    # a match reusing the drifted qm7
    (tmp_path / "2026arc_qm10").mkdir()
    (tmp_path / "2026arc_qm10" / "match.json").write_text("{}")
    (tmp_path / "2026arc_qm10" / "calibration.json").write_text(json.dumps(dict(
        json.loads((tmp_path / "2026arc_qm7" / "calibration.json").read_text()), reused_from="2026arc_qm7",
        reuse_check={"passed": True})))
    calls = []

    def fake_refit(m, centre, source, p=P):
        calls.append(m)
        if m == "2026arc_qm8":
            return dict(ok=False, res_rms=2.3, check_ok=True, problems=["re-fit residual RMS 2.3 px > 1.2 px"])
        cb = (tmp_path / m / "calibration_batch.json").read_text()
        _write_fit(tmp_path, m, centre, res=0.9)
        (tmp_path / m / "calibration_batch.json").write_text(cb)   # a re-fit leaves the batch record alone
        return dict(ok=True, res_rms=0.9, check_ok=True, problems=[])
    monkeypatch.setattr(FR, "refit_at_centre", fake_refit)
    out = FR.apply("2026arc", log=lambda s: None)
    assert sorted(calls) == ["2026arc_qm7", "2026arc_qm8"]
    dec = {m: r["decision"] for m, r in out.items()}
    assert all(dec[f"2026arc_qm{i + 1}"] == "accept" for i in range(6))
    assert dec["2026arc_qm7"] == "accept_refit" and dec["2026arc_qm8"] == "review"
    assert dec["2026arc_qm9"] == "approved_before" and dec["2026arc_f1m1"] == "review"
    cb = json.loads((tmp_path / "2026arc_qm1" / "calibration_batch.json").read_text())
    assert cb["approved"] and cb["approved_by"] == "auto rule cmp_consensus_v1" and cb["approved_by_rule"]
    assert cb["fit_rule"]["decision"] == "accept" and "person" not in json.dumps(cb).lower()
    cb7 = json.loads((tmp_path / "2026arc_qm7" / "calibration_batch.json").read_text())
    assert cb7["approved_by_rule"] and cb7["free_fit"]["camera_position_m"] == [8.3, -5.6, 4.1]
    assert np.allclose(cb7["camera_position_m"], cb7["fit_rule"]["cluster_centre_m"], atol=1e-6)
    cb8 = json.loads((tmp_path / "2026arc_qm8" / "calibration_batch.json").read_text())
    assert not cb8["approved"] and cb8["fit_rule"]["decision"] == "review"
    cb9 = json.loads((tmp_path / "2026arc_qm9" / "calibration_batch.json").read_text())
    assert cb9["approved_by"] == "Claude agent" and "fit_rule" not in cb9   # an earlier approval is left alone
    # the copy follows its re-fitted root
    c10 = json.loads((tmp_path / "2026arc_qm10" / "calibration.json").read_text())
    c7 = json.loads((tmp_path / "2026arc_qm7" / "calibration.json").read_text())
    assert c10["reused_from"] == "2026arc_qm7" and c10["camera"] == c7["camera"]


def test_apply_does_not_refit_after_detection(monkeypatch, tmp_path):
    _setup(monkeypatch, tmp_path)
    for i in range(6):
        _write_fit(tmp_path, f"2026arc_qm{i + 1}", (8.3, -4.8, 3.5))
    _write_fit(tmp_path, "2026arc_qm7", (8.3, -5.6, 4.1))
    (tmp_path / "2026arc_qm7" / "status.json").write_text(json.dumps({"stages": {"detect": {"status": "ok"}}}))
    monkeypatch.setattr(FR, "refit_at_centre", lambda *a, **k: (_ for _ in ()).throw(AssertionError("no re-fit")))
    out = FR.apply("2026arc", ["2026arc_qm7"], log=lambda s: None)
    assert list(out) == ["2026arc_qm7"] and out["2026arc_qm7"]["decision"] == "review"
    assert "detection already ran" in out["2026arc_qm7"]["reasons"][-1]


def test_apply_does_not_refit_under_detections_no_status_tells_of(monkeypatch, tmp_path):
    """detect run by hand: detections.csv is there, status.json is not"""
    _setup(monkeypatch, tmp_path)
    for i in range(6):
        _write_fit(tmp_path, f"2026arc_qm{i + 1}", (8.3, -4.8, 3.5))
    _write_fit(tmp_path, "2026arc_qm7", (8.3, -5.6, 4.1))
    (tmp_path / "2026arc_qm7" / "detections.csv").write_text("frame\n")
    monkeypatch.setattr(FR, "refit_at_centre", lambda *a, **k: (_ for _ in ()).throw(AssertionError("no re-fit")))
    out = FR.apply("2026arc", ["2026arc_qm7"], log=lambda s: None)
    assert out["2026arc_qm7"]["decision"] == "review" and "detection already ran" in out["2026arc_qm7"]["reasons"][-1]


def test_apply_never_judges_other_layouts(monkeypatch, tmp_path):
    _setup(monkeypatch, tmp_path)
    monkeypatch.setattr(L, "match_spec", lambda m: L.STANDARD)
    for i in range(6):
        _write_fit(tmp_path, f"2026onham_qm{i + 1}", (8.3, 25.0, 9.0))
    assert FR.apply("2026onham", log=lambda s: None) == {}
    for i in range(6):
        cb = json.loads((tmp_path / f"2026onham_qm{i + 1}" / "calibration_batch.json").read_text())
        assert not cb["approved"] and "fit_rule" not in cb


def test_dry_run_changes_nothing(monkeypatch, tmp_path):
    _setup(monkeypatch, tmp_path)
    for i in range(6):
        _write_fit(tmp_path, f"2026arc_qm{i + 1}", (8.3, -4.8, 3.5))
    before = {p: p.read_text() for p in tmp_path.rglob("*.json")}
    out = FR.apply("2026arc", dry_run=True, log=lambda s: None)
    assert all(r["decision"] == "accept" for r in out.values())
    assert {p: p.read_text() for p in tmp_path.rglob("*.json")} == before


def test_rule_approved_fits_are_no_pin_source(monkeypatch, tmp_path):
    monkeypatch.setattr(batch, "OUT_DIR", tmp_path)
    _write_fit(tmp_path, "2026arc_qm1", (8.3, -4.8, 3.5), approved=True, by=FR.BY)
    cb = json.loads((tmp_path / "2026arc_qm1" / "calibration_batch.json").read_text())
    (tmp_path / "2026arc_qm1" / "calibration_batch.json").write_text(json.dumps(dict(cb, approved_by_rule=True)))
    _write_fit(tmp_path, "2026arc_qm2", (8.3, -4.8, 3.5), approved=True, by="Claude agent")
    order = {"2026arc_qm1": 0, "2026arc_qm2": 1, "2026arc_qm3": 2}
    assert batch.pin_source("2026arc_qm3", ["2026arc_qm1", "2026arc_qm2"], order) == "2026arc_qm2"
    assert batch.pin_source("2026arc_qm3", ["2026arc_qm1"], order) is None


def test_refit_at_centre_keeps_the_free_fit(monkeypatch, tmp_path):
    """The re-fit's file handling, with the fit itself stubbed: an accepted re-fit replaces calibration.json and keeps
    the free fit beside it; a refused one is put aside and the free fit is back in place."""
    from frc_vision_scout import field_landmarks as FL

    _setup(monkeypatch, tmp_path)
    m, od = "2026arc_qm1", tmp_path / "2026arc_qm1"
    _write_fit(tmp_path, m, (8.3, -5.6, 4.1))
    (od / "landmarks.json").write_text(json.dumps({"fit_prior": "rectilinear"}))
    free = (od / "calibration.json").read_text()
    seen = {}

    def fake_build(match_id, trusted=None, trusted_source=None, pin_free=(), fit_prior=None, verbose=False):
        seen.update(centre=list(np.round(trusted.center, 3)), pin_free=pin_free, prior=fit_prior)
        (od / "landmarks.json").write_text(json.dumps({"pin": "centre"}))

    def run_ok(match_id):
        c = dict(camera=_cam(seen["centre"]).to_dict(), fit_summary=dict(all=dict(residual_px=dict(rms=1.1))))
        (od / "calibration.json").write_text(json.dumps(c))
        return c

    def run_refused(match_id):
        (od / "calibration_refused.json").write_text(json.dumps(dict(
            camera=_cam(seen["centre"]).to_dict(), camera_check=dict(problems=["pixel aspect fy/fx 1.17"]),
            fit_summary=dict(all=dict(residual_px=dict(rms=1.0))))))
        raise field.CalibrationRefused(f"{match_id}: calibration refused: pixel aspect fy/fx 1.17 is not square "
                                       f"(fit kept in {od}/calibration_refused.json, look at calibration_overlay.png)")

    monkeypatch.setattr(FL, "build_auto", fake_build)
    monkeypatch.setattr(field, "run", run_refused)
    r = FR.refit_at_centre(m, [8.3, -4.8, 3.5], "test")
    assert not r["ok"] and seen["centre"] == [8.3, -4.8, 3.5] and "cx" in seen["pin_free"]
    assert (od / "calibration.json").read_text() == free and not (od / "calibration_free.json").exists()
    assert (od / "calibration_refit_refused.json").exists() and not (od / "calibration_refused.json").exists()
    assert "fit kept in" not in r["problems"][0] and "calibration_refit_refused.json" in r["problems"][0]

    monkeypatch.setattr(field, "run", run_ok)
    r = FR.refit_at_centre(m, [8.3, -4.8, 3.5], "test")
    assert r["ok"] and abs(r["res_rms"] - 1.1) < 1e-9
    assert (od / "calibration_free.json").read_text() == free
    assert json.loads((od / "landmarks_free.json").read_text()) == {"fit_prior": "rectilinear"}
