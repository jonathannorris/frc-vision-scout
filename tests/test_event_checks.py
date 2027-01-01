"""experiments/event_checks: the scripts that look over a finished event."""
import csv
import importlib.util
import json
from pathlib import Path

import pytest

HERE = Path(__file__).parents[1] / "experiments/event_checks"


def load(name):
    mod = importlib.util.module_from_spec(s := importlib.util.spec_from_file_location("ec_" + name, HERE / f"{name}.py"))
    s.loader.exec_module(mod)
    return mod


scan, names, clock = load("scan"), load("name_check"), load("clock_check")
SLOTS = ("R1", "R2", "R3", "B1", "B2", "B3")


def page(match="2026xx_qm1", nobody=0, moved=20.0, robots=None, **more):
    side = {s: "red" if s[0] == "R" else "blue" for s in SLOTS}
    return {
        "id": match, "fps": 30, "events": {"match_start": 0, "match_end": 4800}, "official": {a: {"auto": 10, "teleop": 50} for a in ("red", "blue")},
        "identity_certainty": {"matcher_decision": True, "robots": {}},
        "robots": {s: {"team": 100 + i, "alliance": side[s], **(robots or {}).get(s, {})} for i, s in enumerate(SLOTS)},
        "tables": {
            "alliance_fuel": [{"alliance": a, "period": "total", "counter_balls": 60 + nobody, "human_player": 0, "unattributed": nobody} for a in ("red", "blue")],
            "robot_fuel": [{"slot": s, "team": 100 + i, "alliance": side[s], "period": "total", "fuel_est": 20, "confidence": "A", "hub_launches_detected": 20, "hub_launches_shared": 0}
                           for i, s in enumerate(SLOTS)],
            "robot_summary": [{"slot": s, "distance_m": moved, "detected_frac": .9} for s in SLOTS]}, **more}


def put(folder, m):
    d = folder / m["id"]
    d.mkdir(parents=True)
    d.joinpath("meta.json").write_text(json.dumps(m))
    d.joinpath("frames.json").write_text("{}")
    return d


def test_a_clean_match_says_nothing(tmp_path, capsys):
    put(tmp_path, page())
    assert scan.main([str(tmp_path)]) == 0
    assert "LOOK" not in (out := capsys.readouterr().out) and "FAULT" not in out and "attempts per fuel 1.00" in out


def test_parts_that_do_not_add_up_are_a_fault(tmp_path, capsys):
    m = page()
    m["tables"]["robot_fuel"][0]["fuel_est"] = 25
    put(tmp_path, m)
    assert scan.main([str(tmp_path)]) == 1 and "FAULT qm1 red total: parts add up to 65, counted 60" in capsys.readouterr().out


def test_what_needs_a_look():
    assert any("counted 90, official 60" in x for x in scan.looks(page(nobody=30))[0])
    assert sum("20 fuel (total) on 3.3 ft" in x for x in scan.looks(page(moved=1.0))[0]) == 6
    look, note = scan.looks(page(robots={"R1": {"doubtful": True, "doubt_note": "On the field, asleep"}, "B1": {"absent": True}}, clock_gaps=[{"missing_s": 20}]))
    assert any("does not know the words" in x for x in look) and any("20 s of the match missing" in x for x in look) and "103 absent" in note


def test_a_box_on_the_depot():
    still = {"f0": 0, "step": 6, "x": [.4] * 40, "y": [6.0] * 40}
    assert scan.on_depot(page(robots={"B1": {"path": still}, "B2": {"path": {**still, "x": [8.0] * 40}}})) == [(103, 0, 8)]
    assert scan.on_depot(page(robots={"R1": {"path": {**still, "x": [16.1] * 40, "y": [2.0] * 40}}})) == [(100, 0, 8)]     # the red one, turned by 180 degrees


def test_the_event_line():
    weak = page()
    for r in weak["tables"]["robot_fuel"]:
        r.update(confidence="D", hub_launches_detected=5)
    look = scan.event([weak])[1]
    assert any("0.25 attempts" in x for x in look) and any("100 % of the fuel has grade C or D" in x for x in look)


def rows(speed=1.0, skip=0):
    """A score bar read twice a second: 20 s of autonomous, 3 s pause, 140 s of teleop."""
    for i in range(330):
        t = i / 2
        k = t * speed + (skip if t > 80 else 0)
        if k < 20:
            yield {"t": t, "phase": "auto", "timer_s": 20 - k}
        elif 23 <= k <= 163:
            yield {"t": t, "phase": "teleop", "timer_s": 163 - k}


def test_clock_against_video():
    assert clock.check(rows(), []) == []
    assert any(x.startswith("out: the clock runs 2.00 times") for x in clock.check(rows(speed=2), []))
    assert ["12 s missing, not on the page" in x for x in clock.check(rows(skip=12), [])] == [True]
    assert clock.check(rows(skip=12), [{"missing_s": 12.2}]) == []                         # the page says it already
    assert any("30 s of the match missing in all" in x for x in clock.check(rows(skip=30), [{"missing_s": 30}]))


def table(path, lines):
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, list(lines[0]))
        w.writeheader()
        w.writerows(lines)


def event(tmp_path, own_reads):
    m, box = page(), {"x0": 10, "y0": 10, "x1": 50, "y1": 50}
    d, data = put(tmp_path / "staged", m), tmp_path / "out" / m["id"]
    d.joinpath("frames.json").write_text(json.dumps({"fuel": {"R1": [[0, [0]], [300, [18]]]}}))
    data.mkdir(parents=True)
    data.joinpath("auto_reads.json").write_text(json.dumps({"teams": {"red": [100, 101, 102], "blue": [103, 104, 105]}}))
    table(data / "tracks.csv", [{"frame": f, "slot": "R1", "team": "100", **box} for f in range(0, 600, 15)])
    table(data / "auto_read_scores.csv", [{"frame": f, "pred": "101" if i >= own_reads else "100", "margin": 12, **box} for i, f in enumerate(range(150, 450, 15))])
    return ["--data", str(tmp_path / "out"), str(tmp_path / "staged")]


@pytest.mark.parametrize("own, hit", [(0, True), (18, False)])
def test_a_partners_number_on_a_track(tmp_path, capsys, own, hit):
    assert names.main(event(tmp_path, own)) == 0
    assert ("LOOK qm1 R1 named 100, seen as 101 from 5 to 14 s: 20 numbers, 0 photos, its own 0; 18 fuel in it" in capsys.readouterr().out) == hit


def test_tables_of_another_run_are_not_checked(tmp_path, capsys):
    args = event(tmp_path, 0)
    f = tmp_path / "out/2026xx_qm1/tracks.csv"
    f.write_text(f.read_text().replace(",100,", ",102,"))
    names.main(args)
    assert "NOT CHECKED 2026xx_qm1: tables of another run" in capsys.readouterr().out
