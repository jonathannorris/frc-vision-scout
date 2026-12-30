import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "dashboard"))
import site_lists  # noqa: E402


def index():
    def m(i, t):
        return {"id": i, "event_key": i.split("_")[0], "exported_at": "2026-01-01", "teams": {"R1": t}}

    def p(i):
        return {"match": i, "slot": "R1", "alliance": "red"}
    return {"generated_at": "now", "season_matches": {"file": "season_matches.json", "version": "v1"},
            "matches": [m("2026aa_qm1", "10"), m("2026aa_qm2", "10"), m("2026bb_qm1", "20"), m("2026bb_qm2", "10")],
            "teams": {"10": [p("2026aa_qm1"), p("2026aa_qm2"), p("2026bb_qm2")], "20": [p("2026bb_qm1")]},
            "events": {"2026aa": {"name": "A"}, "2026bb": {"name": "B"}, "2026cc": {"name": "C"}}}


FIGS = {"version": "v1", "fields": ["fuel"], "slots": ["R1"], "matches": {"2026aa_qm1": {"s": [[5]]}, "2026bb_qm1": {"s": [[7]]}}}


def test_the_lists_hold_the_whole_index():
    out = {k: json.loads(v) for k, v in site_lists.build(index(), FIGS).items()}
    start = out[site_lists.START]
    assert start["teams"] == {"10": [3, 0, 1], "20": [1, 1]}
    assert [e["n"] for e in start["events"].values()] == [2, 2, 0]
    assert "matches" not in start and start["season_matches"] == index()["season_matches"]
    assert [m for ek in start["events"] for m in out[f"lists/{ek}.json"]["matches"]] == index()["matches"]
    assert out["lists/2026bb.json"]["figures"]["matches"] == {"2026bb_qm1": {"s": [[7]]}}
    for ek, e in start["events"].items():
        assert e["list"] == {"file": f"lists/{ek}.json", "version": out[f"lists/{ek}.json"]["version"]}


def test_only_the_changed_event_gets_a_new_version():
    a, changed = site_lists.build(index(), FIGS), index()
    changed["matches"][3]["exported_at"] = "2026-02-02"
    b = site_lists.build(changed, FIGS)
    assert {k for k in a if a[k] != b[k]} == {site_lists.START, "lists/2026bb.json"}
    assert a == site_lists.build(index(), FIGS)


def test_numbers_of_another_version_are_refused_and_none_are_fine_without_an_entry():
    with pytest.raises(ValueError):
        site_lists.build(index(), {**FIGS, "version": "v0"})
    held = index()
    del held["season_matches"]
    assert "figures" not in json.loads(site_lists.build(held)["lists/2026aa.json"])


def test_a_match_of_an_unknown_event_is_refused():
    bad = index()
    bad["matches"][0]["event_key"] = "2026zz"
    with pytest.raises(ValueError):
        site_lists.build(bad, FIGS)
