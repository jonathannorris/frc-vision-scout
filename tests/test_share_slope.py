"""share_slope.py: a right split gives 1 however noisy the rating is, and a spread put in comes out again."""
import json
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "experiments" / "split_check"))
import share_slope as S  # noqa: E402

TEAMS = [str(100 + i) for i in range(45)]


def _season(seed: int, matches: int = 90, cv: float = 0.4):
    """two events of the same teams with known fuel per robot and match"""
    g = np.random.default_rng(seed)
    strength = dict(zip(TEAMS, g.gamma(2.0, 55.0, len(TEAMS))))
    rows_of, truth = {}, {}
    for ev in ("2026aa", "2026bb"):
        rows = []
        for i in range(matches):
            pick = [TEAMS[j] for j in g.permutation(len(TEAMS))[:6]]
            for al, ts in (("red", pick[:3]), ("blue", pick[3:])):
                fuel = {t: strength[t] * g.lognormal(-cv ** 2 / 2, cv) for t in ts}
                rows.append((f"{ev}_qm{i + 1}", al, tuple(ts), sum(fuel.values())))
                truth[f"{ev}_qm{i + 1}", al] = fuel
        rows_of[ev] = rows
    return rows_of, truth


def _slopes(factor: float):
    fair, plain = [], []
    for seed in range(6):
        rows_of, truth = _season(seed)
        split = {k: {t: max(np.mean(list(v.values())) + factor * (x - np.mean(list(v.values()))), 0) for t, x in v.items()} for k, v in truth.items()}
        P = np.array(list(S.parts(rows_of["2026aa"], split, S.others(rows_of, "2026aa")).values()))
        fair.append(S.slope(P))
        plain.append(P.sum(0)[2] / P.sum(0)[3])
    return np.mean(fair), np.mean(plain)


def test_a_right_split_gives_one_and_the_plain_slope_does_not():
    fair, plain = _slopes(1.0)
    assert fair == pytest.approx(1.0, abs=0.08)
    assert plain < 0.95


def test_a_split_too_even_comes_out_as_such():
    right, _ = _slopes(1.0)
    even, _ = _slopes(0.7)
    assert even / right == pytest.approx(0.7, abs=0.02)


def test_the_match_itself_is_not_in_its_rating_and_strangers_are_left_out():
    rows_of, truth = _season(1)
    rows, o = rows_of["2026aa"], S.others(rows_of, "2026aa")
    k = rows[0][:2]
    before = S.parts(rows, truth, o)[k][1]
    changed = [(*rows[0][:3], rows[0][3] + 500), *rows[1:]]
    assert S.parts(changed, truth, o)[k][1] == pytest.approx(before)
    o.pop(rows[0][2][0])
    assert k not in S.parts(rows, truth, o)


def _match(key: str, n: int = 90) -> dict:
    return {"key": key, "comp_level": "qm" if "_qm" in key else "sf", "score_breakdown": {a: {"hubScore": {"totalCount": n}} for a in ("red", "blue")},
            "alliances": {"red": {"team_keys": ["frc1", "frc2", "frc3"]}, "blue": {"team_keys": ["frc4", "frc5", "frc6"], "dq_team_keys": ["frc4"]}}}


def test_official_counts_qualification_matches_only_and_no_test_matches(tmp_path):
    held = sorted(m for m in S.LEAVE_OUT if "_qm" in m)[0]
    (tmp_path / "event__2026xx__matches.json").write_text(json.dumps([_match("2026xx_qm1"), _match("2026xx_sf1m1"), _match(held)]))
    assert S.official(tmp_path, "2026xx") == [("2026xx_qm1", "red", ("1", "2", "3"), 90.0)]
    assert S.official(tmp_path, "2026yy") == []


def test_export_without_all_three_robots_is_left_out(tmp_path):
    def export(m: str, fuel: list) -> None:
        (tmp_path / m).mkdir()
        rows = [{"period": "total", "alliance": "red", "team": i + 1, "fuel_est": f} for i, f in enumerate(fuel)]
        (tmp_path / m / "meta.json").write_text(json.dumps({"tables": {"robot_fuel": rows, "alliance_fuel": [
            {"period": "total", "alliance": "red", "counter_balls": 100, "human_player": 10}]}}))
    export("2026xx_qm1", [50, 30, 10])
    export("2026xx_qm2", [50, None, 10])
    export(sorted(S.LEAVE_OUT)[0], [50, 30, 10])
    assert S.read_split(str(tmp_path / "*")) == {("2026xx_qm1", "red"): ({"1": 50.0, "2": 30.0, "3": 10.0}, 0.1)}
