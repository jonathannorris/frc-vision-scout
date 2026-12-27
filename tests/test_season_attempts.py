"""The season files take scoring attempts, passes and dead time of a match with the new counts from the match itself, never
from the older sources; matches without them stay as they were."""
import csv
import json

import pytest

from frc_vision_scout import dashboard_season as S

N, FPS = 900, 30


def _meta(mid, new, *, shots=100, few=False, passes=None, none=(), robot=None):
    r = {"id": mid, "event_key": "2026x", "tba_match_key": mid, "exported_at": mid, "fps": FPS,
         "events": {"match_start": 0, "auto_end": 90, "teleop_start": 150, "match_end": N},
         "robots": {s: {"team": str(n + 1), "alliance": "red" if s[0] == "R" else "blue"} for n, s in enumerate(S.SLOTS)},
         "tables": {"scouting_summary": [{"slot": s, "hub_launches_detected": 7, "total_fuel_est": 50} for s in S.SLOTS],
                    "robot_summary": [{"slot": s, "p95_speed_mps": 3.21} for s in S.SLOTS],
                    "shots_summary": [{"slot": s, "period": p, "launches_pass": 2} for s in S.SLOTS for p in ("auto", "shift1")]}}
    r["robots"]["R1"].update(robot or {})
    if new:
        rows = []
        for s in S.SLOTS:
            for p, k in (("auto", 10), ("total", shots)):
                a = None if s in none else k
                rows.append({"slot": s, "period": p, "source": "none" if a is None else "alliance_view", "shots": a,
                             "shots_low": a and a - 5, "shots_high": a and a + 9, "attempts_low": None if a is None else few and s[0] == "R",
                             "passes": passes})
        r["tables"]["robot_launches"] = rows
    return r


@pytest.fixture
def build(tmp_path, monkeypatch):
    for k in ("DEFENCE", "DEAD_TIME"):
        monkeypatch.setenv(f"FRC_{k}_CACHE", str(tmp_path / f"{k}.json"))
    monkeypatch.setenv("FRC_DASH_EXTRAS", str(tmp_path / "extras.csv"))

    def run(*metas):
        dash = tmp_path / "dash"
        with open(tmp_path / "extras.csv", "w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["match", "event", "slot", "alliance", "team", "pass_own", "pass_own_land", "dead_s"])
            w.writerows([m["id"], "2026x", s, "red" if s[0] == "R" else "blue", n + 1, 3, 1, 99.0] for m in metas for n, s in enumerate(S.SLOTS))
        for m in metas:
            (dash / m["id"]).mkdir(parents=True, exist_ok=True)
            tr = {s: {"x": [8.0 + (0 if s == "R1" else i % 60 / 10) for i in range(N)], "y": [1.0 + n] * N, "status": "d" * N}
                  for n, s in enumerate(S.SLOTS)}          # R1 never moves
            (dash / m["id"] / "meta.json").write_text(json.dumps(m))
            (dash / m["id"] / "frames.json").write_text(json.dumps(
                {"tracks_f0": 0, "tracks": tr, "overlay": {"timer_s": []}, "launches": {"fields": [], "rows": []}}))
        S.write_season(dash)
        f, s = (json.loads((dash / x).read_text()) for x in ("season_matches.json", "season.json"))
        return s, lambda mid, slot: dict(zip(f["fields"], f["matches"][mid]["s"][S.SLOTS.index(slot)])), f
    return run


def test_an_older_match_keeps_its_numbers_and_has_no_attempts(build):
    s, fig, f = build(_meta("2026x_qm1", False))
    r = fig("2026x_qm1", "R1")
    assert (r["pass_own"], r["pass_own_land"], r["dead_s"]) == (3, 1, 99.0)
    assert [r[k] for k in ("att", "att_lo", "att_hi", "att_few")] == [None] * 4
    assert f["fields"][-7:] == ["def_s", "att", "att_lo", "att_hi", "att_few", "defd_s", "spd_p95"]  # added at the end
    assert r["spd_p95"] == s["teams"]["1"]["season"]["spd_p95"] == 3.21                             # one match: its own speed is the median
    t = s["teams"]["1"]["season"]
    assert (t["hub"], t["pass"], t["extras_n"], t["dead_n"], t["pass_n"], t["att"], t["att_n"]) == (7, 4, 1, 1, 1, None, 0)
    assert "attempts" not in s["season"] and s["season"]["extras"]["dead_s"] == 594
    assert s["season"]["dead"] == {"matches": 1, "robots": 6, "s": 594.0} and s["season"]["passes"] == {"matches": 1, "robots": 6, "n": 18}


def test_a_new_match_takes_nothing_from_the_older_sources(build):
    s, fig, _ = build(_meta("2026x_qm1", True, none=("B1", "B2", "B3")))
    r, b = fig("2026x_qm1", "R1"), fig("2026x_qm1", "B1")
    assert (r["att"], r["att_lo"], r["att_hi"], r["att_few"]) == (100, 95, 109, 0)
    assert r["pass_own"] is None and r["pass_own_land"] is None                           # not counted: neither 0 nor the old 3
    assert r["dead_s"] == pytest.approx(28.0, abs=0.1) and fig("2026x_qm1", "R2")["dead_s"] == 0    # from the export, not 99
    assert [b[k] for k in ("att", "att_lo", "att_hi", "att_few")] == [None] * 4                # no usable view of blue
    t, u = s["teams"]["1"]["season"], s["teams"]["4"]["season"]
    assert (t["hub"], t["pass"], t["pass_own"], t["pass_n"], t["extras_n"], t["dead_n"]) == (100, None, None, 0, 0, 1)
    assert u["hub"] is None and u["att_n"] == 0
    g = s["events"]["2026x"]
    assert g["attempts"] == {"robots": 3, "n": 300, "few": 0} and g["extras"]["matches"] == 0 and "passes" not in g
    assert g["totals"]["hub_launches"] == 300 and g["totals"]["passes"] == 0


def test_counted_passes_of_a_new_match_are_used(build):
    s, fig, _ = build(_meta("2026x_qm1", True, passes=12))
    assert fig("2026x_qm1", "R1")["pass_own"] == 12 and s["teams"]["1"]["season"]["pass_n"] == 1


def test_no_mean_from_fewer_than_the_usual_minimum(build):
    two = [_meta(f"2026x_qm{i}", True, shots=100 + i) for i in (1, 2)] + [_meta("2026x_qm9", False)]
    t = build(*two)[0]["teams"]["1"]["events"]["2026x"]
    assert (t["n"], t["att_n"], t["att"], t["att_lo"], t["att_hi"]) == (3, 2, None, None, None)
    t = build(*two, _meta("2026x_qm3", True, shots=103))[0]["teams"]["1"]["events"]["2026x"]
    assert (t["n"], t["att_n"], t["att"], t["att_lo"], t["att_hi"]) == (4, 3, 102, 97, 111)


def test_counts_known_to_be_too_low_are_marked_and_in_no_mean(build):
    ms = [_meta(f"2026x_qm{i}", True) for i in (1, 2, 3)] + [_meta("2026x_qm4", True, shots=20, few=True)]
    s, fig, _ = build(*ms)
    assert (fig("2026x_qm4", "R1")["att"], fig("2026x_qm4", "R1")["att_few"], fig("2026x_qm4", "B1")["att_few"]) == (20, 1, 0)
    t = s["teams"]["1"]["season"]
    assert (t["att"], t["att_n"], t["att_few"]) == (100, 3, 1) and "att_few" not in s["teams"]["4"]["season"]
    assert s["season"]["attempts"] == {"robots": 24, "n": 1920, "few": 3}


@pytest.mark.parametrize("mark", ("absent", "doubtful"))
def test_a_robot_that_did_not_or_may_not_have_played_has_none(build, mark):
    s, fig, _ = build(_meta("2026x_qm1", True, passes=5, robot={mark: True}))
    r = fig("2026x_qm1", "R1")
    assert all(r[k] is None for k in ("att", "att_few", "dead_s", "pass_own", "def_s", "defd_s")) and s["season"]["attempts"]["robots"] == 5


def test_the_official_count_stands_beside_ours_and_a_replayed_play_is_marked(build):
    a, b, c = _meta("2026x_qm1", True), _meta("2026x_qm2", True), _meta("2026x_qm3", True)
    a["tba"] = {"red": {"hub": {"totalCount": 101}}, "blue": {"hub": {}}}
    b.update(tba={al: {"hub": {"totalCount": n}} for al, n in (("red", 7), ("blue", 8))}, video_of_replayed_play=True)
    _, _, f = build(a, b, c)
    m = f["matches"]
    assert m["2026x_qm1"]["off"] == [101, None] and "video_of_replayed_play" not in m["2026x_qm1"]
    assert m["2026x_qm2"]["off"] == [7, 8] and m["2026x_qm2"]["video_of_replayed_play"] is True
    assert "off" not in m["2026x_qm3"]                     # no official count, no key: the page then hides its switch


def test_our_count_has_the_fuel_of_the_results_screen(build):
    a, b, c = _meta("2026x_qm1", True), _meta("2026x_qm2", True), _meta("2026x_qm3", True)
    for m in (a, b, c):
        m["final"] = {"red_fuel": 90, "blue_fuel": 50}
    a["results_screen"] = {"red": {"auto": 20, "teleop": 79, "bar": 90, "added": 9}, "blue": {"auto": 10, "teleop": 140, "bar": 50, "added": 0, "why": "too much"}}
    b["results_screen"] = {"why": "no results screen in the video"}
    c["final"] = {"red_fuel": None, "blue_fuel": 50}            # the scoreboard broke: not known, not 0
    s, _, f = build(a, b, c)
    assert [f["matches"][f"2026x_qm{i}"]["bar"] for i in (1, 2, 3)] == [[99, 50], [90, 50], [None, 50]]
    assert s["season"]["totals"]["score_bar_fuel"] == 99 + 90 + 150


def test_a_match_without_known_fuel_counts_for_attempts_but_not_for_fuel(build):
    a, b = _meta("2026x_qm1", True), _meta("2026x_qm2", True)
    for r in b["tables"]["scouting_summary"]:
        r.update(total_fuel_est=None, fuel_not_known=True)
    alone, _, _ = build(a)
    both, fig, _ = build(a, b)
    x, y = (z["teams"]["1"]["season"] for z in (alone, both))
    assert fig("2026x_qm2", "R1")["fuel"] is None and x["fuel"] == y["fuel"] == 50 and (y["n"], y["att_n"]) == (2, 2)
