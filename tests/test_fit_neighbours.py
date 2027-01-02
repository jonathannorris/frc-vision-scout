"""Tests for the comparison of every camera fit with the fits of the matches before and after it (fit_neighbours.py) and for what the batch does
with one that lies alone: it waits for a look and a list of approvals does not carry it through. No video is read."""
import copy
import json

import pytest

from frc_vision_scout import batch, field, fit_neighbours as FN

GOOD = {"rvec": [1.99279, 0.00886, 0.00073], "tvec": [-8.12038, 0.1009, 7.66049], "fx": 1202.9, "fy": 1219.571, "cx": 939.065, "cy": 479.258,
        "k": [0.37865, -0.76487, 1.3731]}


def cam(turn=0.0, lens=1.0, tilt=0.0):
    d = copy.deepcopy(GOOD)
    d["rvec"][0] += tilt
    d["cx"] += turn
    d["fx"], d["fy"] = d["fx"] * lens, d["fy"] * lens
    return field.Camera.from_dict(d)


def event(odd=None, n=9):
    c = {f"2026test_qm{i}": cam(turn=0.2 * (i % 3)) for i in range(1, n + 1)}
    return {**c, **(odd or {})}


def test_playing_order():
    ms = ["2026test_f1m2", "2026test_qm10", "2026test_sf2m1", "2026test_qm9", "2026test_f1m1", "2026test_sf13m1"]
    assert sorted(ms, key=FN.play_order) == ["2026test_qm9", "2026test_qm10", "2026test_sf2m1", "2026test_sf13m1", "2026test_f1m1", "2026test_f1m2"]


def test_good_fits_and_a_single_wrong_lens():
    assert FN.compare(event()) == {}
    out = FN.compare(event({"2026test_qm5": cam(lens=1103 / 1202)}))
    assert list(out) == ["2026test_qm5"]
    assert min(out["2026test_qm5"]["before_px"], out["2026test_qm5"]["after_px"]) > 20 and out["2026test_qm5"]["apart_px"] < 1


def test_a_camera_that_stays_turned_is_no_wrong_fit():
    c = {f"2026test_qm{i}": cam(turn=0 if i < 6 else 25) for i in range(1, 12)}
    assert FN.compare(c) == {}


def test_two_wrong_fits_in_a_row_do_not_vouch_for_each_other():
    out = FN.compare(event({"2026test_qm5": cam(lens=.95), "2026test_qm6": cam(lens=.951)}, n=11))
    assert sorted(out) == ["2026test_qm5", "2026test_qm6"]


@pytest.mark.parametrize("q", ["qm1", "qm9"])
def test_the_first_and_the_last_match(q):
    assert list(FN.compare(event({f"2026test_{q}": cam(lens=.95)}))) == [f"2026test_{q}"]


def test_too_few_matches_say_nothing():
    assert FN.compare({"2026test_qm1": cam(), "2026test_qm2": cam(lens=.9)}) == {}


@pytest.fixture
def folder(tmp_path, monkeypatch):
    monkeypatch.setattr(batch, "OUT_DIR", tmp_path)
    monkeypatch.setattr(batch, "event_statuses", lambda ek: [])
    monkeypatch.setattr(batch, "write_event_files", lambda ek: None)
    for i in range(1, 8):
        d = tmp_path / f"2026test_qm{i}"
        d.mkdir()
        (d / "calibration.json").write_text(json.dumps({"camera": cam(lens=.95 if i == 4 else 1).to_dict()}))
        (d / "calibration_batch.json").write_text(json.dumps({"needs_review": True, "approved": False}))
    return tmp_path


def rec(folder, i):
    return json.loads((folder / f"2026test_qm{i}" / "calibration_batch.json").read_text())


def test_a_list_of_approvals_leaves_the_lone_fit_out(folder, capsys):
    ms = [f"2026test_qm{i}" for i in range(1, 8)]
    assert batch.approve_calibration(ms, "somebody") == 1
    assert [rec(folder, i)["approved"] for i in range(1, 8)] == [True, True, True, False, True, True, True]
    assert rec(folder, 4)["needs_review"] and "wrong fit" in rec(folder, 4)["neighbours"]["reason"]
    assert "2026test_qm4: NOT approved" in capsys.readouterr().out
    assert batch.calibration_meta("2026test_qm4")["auto"]
    assert batch.approve_calibration(["2026test_qm4"], "somebody", alone_too=True) == 0      # looked at by itself
    assert rec(folder, 4)["approved"] and rec(folder, 4)["neighbours"]["accepted_by"] == "somebody"
    assert batch.note_neighbours("2026test") == {}                                          # nothing waits: an approved fit is not touched


def test_an_approval_takes_the_rules_mark_away(folder, monkeypatch):
    """The fit rule had passed it, then somebody looked: it counts as looked at, and what the rule found stays."""
    from frc_vision_scout import field

    monkeypatch.setattr(field, "out_dir", lambda m: folder / m)
    monkeypatch.setattr(field, "calibration_path", lambda m: folder / m / "calibration.json")
    p = folder / "2026test_qm2" / "calibration_batch.json"
    p.write_text(json.dumps(dict(needs_review=False, approved=True, approved_by="auto rule cmp_consensus_v1", approved_by_rule=True, fit_rule={"decision": "accept"})))
    assert not field.looked_at("2026test_qm2")
    assert batch.approve_calibration(["2026test_qm2"], "somebody") == 0
    got = rec(folder, 2)
    assert field.looked_at("2026test_qm2") and "approved_by_rule" not in got and got["approved_by"] == "somebody" and got["fit_rule"] == {"decision": "accept"}


def test_the_note_goes_when_the_fit_is_made_again(folder):
    assert list(batch.note_neighbours("2026test", lambda _: None)) == ["2026test_qm4"]
    (folder / "2026test_qm4" / "calibration.json").write_text(json.dumps({"camera": cam().to_dict()}))
    assert batch.note_neighbours("2026test", lambda _: None) == {}
    assert "neighbours" not in rec(folder, 4)


def test_the_verdict_names_the_reason(monkeypatch):
    st = {"stages": {n: {"status": "ok"} for n in ("precheck", "calibration")},
          "info": {"calibration": {"root": "2026test_qm4", "root_needs_review": True, "neighbours": "the floor lies 30 px off"}}}
    monkeypatch.setattr(batch, "stages_of", lambda s: ["precheck", "calibration"])
    v, why = batch.verdict(st, None)
    assert v == "needs_calibration_review" and any("apart from its neighbours" in w and "30 px" in w for w in why)
