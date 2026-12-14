"""Tests for the fuel confidence grade (fuel.py confidence(), method range_width_v1): the grade follows the
published range, so a narrow range never carries a worse grade than a wider one beside the same estimate; small
scorers are judged against a tenth of the alliance's balls; the reason text quotes the published range.
Run: python tests/test_fuel_grade.py (prints ok) or with pytest."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent))   # the range tests' helpers, however this file is run

from frc_vision_scout import fuel
from test_fuel_range import FAR, LAG, make_inputs, solve, stream


def grade(est, low, high, counted, solo=0.8, coast=0.0, split=0.0, lowprec=False, seen=True):
    return fuel.confidence("R1", est, low, high, solo, "2", coast, split, lowprec, counted=counted, seen=seen)


def test_thresholds_on_the_width_relative_to_the_estimate():
    assert fuel.GRADE_METHOD == "range_width_v1" and fuel.GRADE_WIDTH == (0.3, 0.6, 1.0)
    assert grade(100, 85, 115, 200)[0] == "A"      # 30 wide on 100
    assert grade(100, 84, 115, 200)[0] == "B"      # 31
    assert grade(100, 70, 130, 200)[0] == "B"      # 60
    assert grade(100, 69, 130, 200)[0] == "C"      # 61
    assert grade(100, 50, 150, 200)[0] == "C"      # 100: as wide as the estimate itself
    assert grade(100, 50, 151, 200)[0] == "D"      # wider than the estimate
    # the example that started this: grade B beside a range of 132 to 298 is no longer possible
    g, why = grade(230, 132, 298, 368, solo=0.31, split=0.35)
    assert g == "C" and why.endswith("range 132-298 is 166 balls wide, 72% of the estimate")


def test_the_grade_never_improves_as_the_range_widens():
    order = "ABCD"
    for est, counted in ((0, 30), (3, 300), (40, 100), (150, 400)):
        last = 0
        for w in range(0, counted - est + 1):
            g = order.index(grade(est, max(0, est - w // 2), min(counted, est + w - w // 2), counted)[0])
            assert g >= last, (est, counted, w)
            last = g


def test_small_scorers_are_judged_against_a_tenth_of_the_alliance():
    g, why = grade(2, 0, 8, 300)                   # 8 wide against 30 balls, not against 2
    assert g == "A" and "small scorer" in why and "300" in why and "range 0-8" in why
    assert grade(2, 0, 20, 300)[0] == "C" and grade(2, 0, 40, 300)[0] == "D"
    assert grade(2, 0, 8, 20)[0] == "D"            # few balls counted: the yardstick is 5 balls, 8 is wider
    assert grade(2, 1, 3, 20)[0] == "B"


def test_other_reasons_still_count():
    assert grade(100, 90, 110, 200, coast=0.29)[0] == "A"
    g, why = grade(100, 90, 110, 200, coast=0.3)   # estimated launcher positions: the range does not know
    assert g == "B" and "launcher position estimated (coasted) for 30%" in why
    g, why = grade(100, 90, 110, 200, lowprec=True)
    assert g == "D" and why.startswith("detected hub launches mostly false")
    g, why = grade(100, 90, 110, 200, solo=0.1, split=0.5)   # sharing is in the range already; named, not graded twice
    assert g == "A" and "90% of its credited balls from windows shared with 2" in why and "50% of its evidence" in why
    assert grade(0, 0, 0, 200, seen=False) == ("-", "no hub shooting detected")
    g, why = grade(0, 0, 12, 200, seen=False)
    assert g == "-" and why.startswith("no hub shooting detected; range 0-12")
    assert grade(0, 0, 3, 200, seen=True)[0] == "A"


def test_tables_carry_the_grade_of_their_own_range():
    L = stream("R1", 100, 40)
    inp = make_inputs(L, {"red": [f + LAG for f, _, _ in L]}, pos={"R2": FAR["R2"], "R3": FAR["R3"]})
    _, _, rf = solve(inp)
    r = rf.loc[("R1", "total")]
    assert r.confidence == "A" and r.grade_method == fuel.GRADE_METHOD
    assert r.confidence_reason.endswith(f"range {r.fuel_low}-{r.fuel_high} is 0 balls wide, 0% of the estimate")
    assert rf.loc[("R2", "total")].confidence == "-"
    # few launches seen for many counted balls, partners in reach: wider range, worse grade, and the text agrees
    seen = stream("R1", 100, 8, step=30)
    balls = [f + LAG for f, _, _ in stream("R1", 100, 40)]
    _, _, rf2 = solve(make_inputs(seen, {"red": balls}))
    for s in ("R1", "R2", "R3"):
        x = rf2.loc[(s, "total")]
        if x.confidence == "-":
            continue
        assert f"range {x.fuel_low}-{x.fuel_high} " in x.confidence_reason
        g = fuel.confidence(s, x.fuel_est, x.fuel_low, x.fuel_high, 1, "-", 0, 0, False, counted=x.alliance_counted)[0]
        assert x.confidence == g
    assert rf2.loc[("R1", "total")].confidence == "B"   # 40 (24-40): worse than the A of the narrow case above
    assert rf2.loc[("R2", "total")].confidence_reason.startswith("no hub shooting detected; range 0-16")


def test_the_export_names_the_methods_only_for_matches_that_have_them():
    from frc_vision_scout import dashboard_export as X
    from frc_vision_scout import dashboard_season as S
    old = {"scouting_summary": [{"slot": "R1", "total_fuel_est": 5, "confidence": "B"}],
           "robot_fuel": [{"slot": "R1", "period": "total", "fuel_est": 5}]}
    assert X.fuel_methods(old) == {} and X.fuel_methods({}) == {}
    mid = {"scouting_summary": [{"slot": "R1", "fuel_range_method": "odds_unseen_v1"}]}
    assert X.fuel_methods(mid) == {"range": "odds_unseen_v1"}
    new = {"scouting_summary": [{"slot": "R1", "withheld": True},
                                {"slot": "R2", "fuel_range_method": "odds_unseen_v1",
                                 "fuel_grade_method": "range_width_v1"}]}
    assert X.fuel_methods(new) == {"range": "odds_unseen_v1", "grade": "range_width_v1"}
    assert X.fuel_methods({"robot_fuel": [{"range_method": "odds_unseen_v1", "grade_method": "range_width_v1"}]}) \
        == {"range": "odds_unseen_v1", "grade": "range_width_v1"}
    # season files: added keys only where a match names its methods
    meta_old = {"id": "a", "tables": old, "robots": {}, "final": {"red_fuel": 10, "blue_fuel": 0}}
    meta_new = dict(meta_old, id="b", fuel_method={"range": "odds_unseen_v1", "grade": "range_width_v1"})
    f_old = S._match_figures(meta_old, S.robot_rows(meta_old))
    f_new = S._match_figures(meta_new, S.robot_rows(meta_new))
    assert "range_method" not in f_old and "grade_method" not in f_old
    assert f_new["range_method"] == "odds_unseen_v1" and f_new["grade_method"] == "range_width_v1"
    assert {k: v for k, v in f_new.items() if not k.endswith("_method")} == f_old
    g_old, g_new = S._new_group(), S._new_group()
    S._add_match(g_old, meta_old, S.robot_rows(meta_old))
    S._add_match(g_new, meta_old, S.robot_rows(meta_old))
    S._add_match(g_new, meta_new, S.robot_rows(meta_new))
    assert "fuel_range_new_matches" not in g_old["totals"] and g_new["totals"]["fuel_range_new_matches"] == 1


if __name__ == "__main__":
    for k, v in list(globals().items()):
        if k.startswith("test_"):
            v()
    print("ok")
