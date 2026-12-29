"""Tests for the per-robot fuel range (fuel.py, method odds_unseen_v1): narrow for a lone shooter whose seen
launches account for the counted balls, wider where partners shoot together, where few launches were seen or where
a ball has no launch at all; always low <= estimate <= high <= the alliance's counted balls; estimate unchanged.
Run: python tests/test_fuel_range.py (prints ok) or with pytest."""
import numpy as np
import pandas as pd

from frc_vision_scout import field_geometry as GEO
from frc_vision_scout import fuel

N = 900            # frames (30 s at 30 fps)
KP = (9.0, 9.0, 0.0)   # gamma lag kernel: median about 2.6 s
FAR = {s: (1.0, 0.5) if s[0] == "R" else (GEO.FIELD_LENGTH - 1.0, 0.5) for s in fuel.SLOTS}   # far from the own hub


def _near(al):
    hx, hy = GEO.HUB_RED if al == "red" else GEO.HUB_BLUE
    return (hx + (2.0 if al == "red" else -2.0), hy)


def make_inputs(launches, balls, pos=None, absent=()):
    """launches: [(frame, slot or "", candidates "R1;R2" or "")]; balls: {alliance: [counter frames]};
    pos: {slot: (x, y)} (default: every robot 2 m from its own hub); absent: slots with no position."""
    frames = np.arange(N)
    inc = {al: np.bincount(np.asarray(balls.get(al, []), int), minlength=N)[:N] for al in fuel.ALLIANCES}
    counter = {al: np.cumsum(inc[al]).astype(float) for al in fuel.ALLIANCES}
    on = {al: np.ones(N, bool) for al in fuel.ALLIANCES}
    ev = dict(match_start=0, teleop_start=300, match_end=N - 1)
    periods = [("auto", 0, 300), ("shift1", 300, N - 1), ("post", N - 1, 10 ** 9)]
    rows = []
    for f, slot, cands in launches:
        best = slot or cands.split(";")[0]
        rows.append(dict(launch_frame=f, slot=slot, best_slot=best, candidates=cands or slot, target="own_hub",
                         unassigned_reason="" if slot else "ambiguous", launcher_status="detected"))
    L = pd.DataFrame(rows, columns=["launch_frame", "slot", "best_slot", "candidates", "target",
                                    "unassigned_reason", "launcher_status"])
    sh = pd.DataFrame(dict(frame=np.repeat(frames, 6), slot=np.tile(fuel.SLOTS, N), shooting=False))
    meta = pd.DataFrame(dict(frame=np.repeat(frames, 6), t=np.repeat(frames / 30.0, 6), slot=np.tile(fuel.SLOTS, N),
                             team=np.tile([1, 2, 3, 4, 5, 6], N),
                             alliance=np.tile(["red"] * 3 + ["blue"] * 3, N)))
    xy = {}
    for s in fuel.SLOTS:
        p = (pos or {}).get(s, _near(fuel.alliance_of(s)))
        xy[s] = np.full((N, 2), np.nan) if s in absent else np.tile(np.asarray(p, float), (N, 1))
    teams = dict(zip(fuel.SLOTS, [1, 2, 3, 4, 5, 6]))
    return fuel.Inputs("test", 0, N - 1, frames, inc, counter, on, on, 90, ev, periods, L, L, sh, meta, teams, [],
                       {}, extra=dict(xy=xy))


def solve(inp):
    est = fuel.attribute(inp, fuel.Config(), KP)
    rb = fuel.range_bounds(inp, est)
    rf, af, _ = fuel.robot_tables(inp, {"est": est}, est.med_lag, rb)
    return est, rb, rf.set_index(["slot", "period"])


LAG = 78   # frames from a launch to its counted ball in these tests (about the kernel's median)


def stream(slot, start, n, step=6, cands=""):
    return [(start + i * step, slot, cands) for i in range(n)]


def test_lone_shooter_whose_launches_match_the_counter_has_a_narrow_range():
    L = stream("R1", 100, 40)
    inp = make_inputs(L, {"red": [f + LAG for f, _, _ in L]}, pos={"R2": FAR["R2"], "R3": FAR["R3"]})
    _, _, rf = solve(inp)
    r = rf.loc[("R1", "total")]
    assert r.fuel_est == 40 and r.fuel_low == 40 and r.fuel_high == 40
    assert r.range_method == fuel.RANGE_METHOD == "odds_unseen_v1"
    for s in ("R2", "R3"):   # out of reach of the hub, no launches: nothing
        assert tuple(rf.loc[(s, "total")][["fuel_est", "fuel_low", "fuel_high"]]) == (0, 0, 0)
    # partners sitting in reach change little while the seen launches account for the counted balls
    _, _, rf2 = solve(make_inputs(L, {"red": [f + LAG for f, _, _ in L]}))
    r2 = rf2.loc[("R1", "total")]
    assert r2.fuel_est == 40 and r2.fuel_low >= 36 and rf2.loc[("R2", "total")].fuel_high <= 4


def test_few_seen_launches_for_many_counted_balls_widen_the_range():
    seen = stream("R1", 100, 8, step=30)                      # 8 launches seen ...
    balls = [100 + LAG + i * 6 for i in range(40)]            # ... 40 balls counted over the same 8 s
    _, rb, rf = solve(make_inputs(seen, {"red": balls}))
    r, p = rf.loc[("R1", "total")], rf.loc[("R2", "total")]
    assert r.fuel_est == 40 and p.fuel_est == 0               # the estimate still gives every ball to R1
    assert r.fuel_low <= 30 and p.fuel_high >= 10              # but a partner in reach may have shot unseen
    assert rb["red"]["seen"][balls].mean() < 0.5
    # the same match with the partners far from the hub: nobody else could have, so the range closes
    _, _, rf_far = solve(make_inputs(seen, {"red": balls}, pos={"R2": FAR["R2"], "R3": FAR["R3"]}))
    assert rf_far.loc[("R1", "total")].fuel_low == 40 and rf_far.loc[("R2", "total")].fuel_high == 0


def test_two_partners_shooting_together_get_the_odds_range():
    L = stream("R1", 100, 40) + stream("R2", 103, 40)
    balls = sorted(f + LAG for f, _, _ in L)
    _, _, rf = solve(make_inputs(L, {"red": balls}, pos={"R3": FAR["R3"]}))
    for s in ("R1", "R2"):
        r = rf.loc[(s, "total")]
        assert abs(r.fuel_est - 40) <= 1
        # equal evidence, odds 2: between a third and two thirds of the 80 balls (rounded outward)
        assert 25 <= r.fuel_low <= 27 and 53 <= r.fuel_high <= 55
    assert tuple(rf.loc[("R3", "total")][["fuel_low", "fuel_high"]]) == (0, 0)


def test_launches_with_no_robot_widen_the_range_of_their_candidates():
    firm = stream("R1", 100, 40)
    amb = stream("", 100, 40, cands="R1;R2")
    balls = lambda L: [f + LAG for f, _, _ in L]
    _, _, a = solve(make_inputs(firm, {"red": balls(firm)}, pos={"R2": FAR["R2"], "R3": FAR["R3"]}))
    _, _, b = solve(make_inputs(amb, {"red": balls(amb)}, pos={"R2": FAR["R2"], "R3": FAR["R3"]}))
    wa = a.loc[("R1", "total")].fuel_high - a.loc[("R1", "total")].fuel_low
    wb = b.loc[("R1", "total")].fuel_high - b.loc[("R1", "total")].fuel_low
    assert wa == 0 and wb >= 12     # 40 balls, each launch R1's or R2's: about a third to two thirds
    assert b.loc[("R2", "total")].fuel_low <= b.loc[("R2", "total")].fuel_est <= b.loc[("R2", "total")].fuel_high


def test_balls_with_no_launch_are_in_the_high_of_robots_in_reach_only():
    L = stream("B1", 100, 10)
    balls = [f + LAG for f, _, _ in L] + [700 + i for i in range(12)]     # 12 balls with nothing seen before them
    inp = make_inputs(L, {"blue": balls}, pos={"B3": FAR["B3"]}, absent=("B2",))
    est, _, rf = solve(inp)
    af = fuel.robot_tables(inp, {"est": est}, est.med_lag)[1].set_index(["alliance", "period"])
    assert af.loc[("blue", "total")].unattributed == 12
    b1, b2, b3 = (rf.loc[(s, "total")] for s in ("B1", "B2", "B3"))
    assert (b1.fuel_est, b1.fuel_low, b1.fuel_high) == (10, 10, 22)     # the only robot in reach
    assert (b2.fuel_est, b2.fuel_low, b2.fuel_high) == (0, 0, 0)        # no-show slot: no position, no fuel
    assert (b3.fuel_est, b3.fuel_low, b3.fuel_high) == (0, 0, 0)        # too far from its hub
    # nobody in reach at all: any robot on the field may have shot them
    _, _, rf2 = solve(make_inputs(L, {"blue": balls}, pos={"B1": FAR["B1"], "B2": FAR["B2"], "B3": FAR["B3"]}))
    assert rf2.loc[("B3", "total")].fuel_high in (12, 13) and rf2.loc[("B1", "total")].fuel_high in (22, 23)
    assert rf2.loc[("B1", "total")].fuel_low >= 9


def _mixed():
    rng = np.random.default_rng(3)
    L = (stream("R1", 60, 30) + stream("R2", 200, 25, step=9) + stream("", 420, 20, cands="R2;R3")
         + stream("R3", 400, 6, step=25) + stream("B1", 90, 50, step=5) + stream("B2", 95, 10, step=20))
    red = sorted(int(f + LAG + rng.integers(-15, 16)) for f, s, c in L if (s or c)[0] == "R")
    red += [640 + 3 * i for i in range(25)]
    blue = sorted(int(f + LAG + rng.integers(-15, 16)) for f, s, c in L if (s or c)[0] == "B") + [800, 805]
    return make_inputs(L, {"red": red, "blue": blue})


def test_ranges_stay_consistent_with_the_estimate_and_the_alliance_total():
    inp = _mixed()
    est, rb, rf = solve(inp)
    rf = rf.reset_index()
    assert ((rf.fuel_low >= 0) & (rf.fuel_low <= rf.fuel_est) & (rf.fuel_est <= rf.fuel_high)
            & (rf.fuel_high <= rf.alliance_counted)).all()
    assert (rf.share_low <= rf.share).all() and (rf.share <= rf.share_high).all() and (rf.share_high <= 1).all()
    for al in fuel.ALLIANCES:
        lo, hi, y = rb[al]["lo"], rb[al]["hi"], inp.inc[al]
        assert (lo >= 0).all() and (lo <= hi + 1e-9).all() and (hi <= y + 1e-9).all()
        assert (lo.sum(0) <= y + 1e-9).all()
        for j in range(3):   # one robot's high leaves room for its partners' lows
            assert (hi[j] + np.delete(lo, j, axis=0).sum(0) <= y + 1e-9).all()
    # periods add up to no more than the total range allows, and the timeline ends on the total
    tl, _ = fuel.timelines(inp, {"est": est}, rb)
    assert ((tl.fuel_low <= tl.fuel_est) & (tl.fuel_est <= tl.fuel_high)).all()
    for s in fuel.SLOTS:
        t = rf[(rf.slot == s) & (rf.period == "total")].iloc[0]
        x = tl[tl.slot == s]
        assert (np.diff(x.fuel_low) >= 0).all() and (np.diff(x.fuel_high) >= 0).all()
        last = x.iloc[-1]
        assert (last.fuel_est, last.fuel_low, last.fuel_high) == (t.fuel_est, t.fuel_low, t.fuel_high)
        counter = np.cumsum(inp.inc[t.alliance])
        assert (x.fuel_high.to_numpy() <= counter).all()


def test_the_estimate_does_not_depend_on_the_range():
    inp = _mixed()
    est = fuel.attribute(inp, fuel.Config(), KP)
    base = fuel.robot_tables(inp, {"est": est}, est.med_lag, fuel.range_bounds(inp, est, 1.0, 0.0))[0]
    wide = fuel.robot_tables(inp, {"est": est}, est.med_lag, fuel.range_bounds(inp, est, 4.0, 3.0))[0]
    same = [c for c in base.columns if c not in ("fuel_low", "fuel_high", "share_low", "share_high",
                                                 "_range_lo", "_range_hi",
                                                 "confidence", "confidence_reason")]   # the grade follows the range
    pd.testing.assert_frame_equal(base[same], wide[same])
    assert ((wide.fuel_high - wide.fuel_low) >= (base.fuel_high - base.fuel_low)).all()
    assert (wide.fuel_high - wide.fuel_low).sum() > (base.fuel_high - base.fuel_low).sum()
    # odds 1 with no unseen allowance: the range is the estimate, give or take the rounding of whole balls
    t = base[base.period == "total"]
    assert ((t.fuel_high - t.fuel_low) <= 2).all()


def _one_throw_and_a_stream(people, robot=()):
    """Blue's robot fires 17 that the counter filed as passes (2026onnob_qm48), beside one throw by a person."""
    inp = make_inputs([], {"blue": [100 + LAG + i for i in range(17)]})
    inp.launches = pd.DataFrame([dict(launch_frame=100, slot="", best_slot="HP_blue", candidates="HP_blue", target="own_hub", unassigned_reason="human_player",
                                 launcher_status="detected")] +
                           [dict(launch_frame=f, slot="B3", best_slot="B3", candidates="B3", target="own_hub", unassigned_reason="", launcher_status="detected") for f in robot])
    n = len(list(robot))
    caps = {s: {p[0]: (n, n) if s == "B3" and p[0] == "auto" else (0, 0) for p in inp.periods} for s in ("B1", "B2", "B3")}
    inp.extra.update(caps={s: c | {"total": (n, n) if s == "B3" else (0, 0)} for s, c in caps.items()}, views=dict(alliances=["blue"]), **({"people": {"blue": (0, 1)}} if people else {}))
    return fuel.attribute(inp, fuel.Config(), KP).balls["blue"].src.value_counts().to_dict()


def test_one_throw_never_takes_a_robots_stream():
    assert _one_throw_and_a_stream(people=True) == {"unattributed": 15, "HP": 2}                 # one seen, at 77 % found: two at most
    assert _one_throw_and_a_stream(people=False) == {"unattributed": 15, "HP": 2}                # one field observation and one possible miss
    got = _one_throw_and_a_stream(people=True, robot=range(95, 111))
    assert got["B3"] >= 15 and got.get("HP", 0) <= 2 and "unattributed" not in got               # the robot's launches are known: they explain the rest


if __name__ == "__main__":
    for k, v in list(globals().items()):
        if k.startswith("test_"):
            v()
    print("ok")
