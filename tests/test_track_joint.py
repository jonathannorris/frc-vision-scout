"""track_joint and track_milp.Relax (experiment 100): reads as evidence, overlapping pieces, view pieces, local conflicts."""
import numpy as np
import pandas as pd

from frc_vision_scout import identity_certainty as IC
from frc_vision_scout import track_joint as J
from frc_vision_scout import track_milp as M
from frc_vision_scout.track import summarise_tracklets

COMM = [("red", 1), ("red", 2), ("red", 3), ("blue", 4), ("blue", 5), ("blue", 6)]


def pieces(spec):
    """spec: (first frame, last frame, x0, x1, y, p_red) per piece, straight lines, a detection every frame"""
    rows, tracks = [], []
    for a, b, x0, x1, y, pr in spec:
        fr = list(range(a, b + 1))
        tracks.append({"frames": fr, "dets": list(range(len(rows), len(rows) + len(fr)))})
        rows += [(f, x, y, pr) for f, x in zip(fr, np.linspace(x0, x1, len(fr)))]
    d = pd.DataFrame(rows, columns=["frame", "fx", "fy", "p_red"])
    d["bx"], d["by"], d["w"], d["conf"] = d.fx * 100, d.fy * 100, 80.0, 0.9
    d["cxx"], d["cxy"], d["cyy"] = 0.01, 0.0, 0.01
    return d, tracks


FULL = [(0, 299, 2, 3, 1, 1.0), (0, 299, 14, 13, 6, 1.0), (0, 299, 2, 3, 6, 0.0), (0, 299, 14, 13, 1, 0.0),
        (0, 299, 6, 7, 4, 0.0)]


def solve(spec, reads, relax, held=None):
    d, tr = pieces(spec)
    return M.solve(tr, summarise_tracklets(tr, d), d, 0, 299, COMM, reads, None, {}, relax=relax, held=held)


def chain(paths, team):
    return paths[[t for _, t in COMM].index(team)]


def test_wrong_read_does_not_ban_a_piece():
    spec = FULL + [(0, 99, 8, 8.5, 2, 1.0), (100, 299, 8.5, 9, 2, 1.0)]
    reads = {0: 1, 1: 2, 5: 3, 6: 1}   # piece 6 is robot 3; a shirt behind it says 1, and 1 is seen elsewhere
    assert chain(solve(spec, reads, None), 3) == [5]
    assert chain(solve(spec, reads, M.Relax(weight={0: 5, 1: 5, 5: 5, 6: 2})), 3) == [5, 6]


def test_right_read_still_holds():
    # two robots meet and part; the reads after the meeting name them, against the shorter jump
    spec = FULL[1:] + [(0, 149, 5, 8, 2.0, 1.0), (0, 149, 11, 8.4, 2.0, 1.0), (151, 299, 8, 5, 2.0, 1.0),
                       (151, 299, 8.4, 11, 2.0, 1.0)]
    reads = {0: 2, 4: 1, 5: 3, 6: 3, 7: 1}
    p = solve(spec, reads, M.Relax(weight={k: 1.0 for k in reads}))
    assert chain(p, 1) == [4, 7] and chain(p, 3) == [5, 6]


def test_pieces_sharing_frames_are_chained():
    spec = FULL + [(0, 150, 8, 8.5, 2, 1.0), (149, 299, 8.5, 9, 2, 1.0)]
    reads = {0: 1, 1: 2}
    assert len(chain(solve(spec, reads, None), 3)) == 1
    assert chain(solve(spec, reads, M.Relax()), 3) == [5, 6]


def test_held_link_decides_a_crossing():
    spec = FULL[1:] + [(0, 149, 5, 8, 2.0, 1.0), (0, 149, 11, 8.4, 2.0, 1.0), (160, 299, 8.1, 5, 2.0, 1.0),
                       (160, 299, 8.3, 11, 2.0, 1.0)]
    reads = {0: 2, 4: 1, 5: 3}
    assert chain(solve(spec, reads, M.Relax()), 1) == [4, 6]
    assert chain(solve(spec, reads, M.Relax(), held=[(4, 7), (5, 6)]), 1) == [4, 7]


def view_table(spec, d, noise=0.05):
    o, vtr = pieces(spec)
    o["view"], o["cut"], o["cut_bottom"] = "red", False, False
    o["x0"], o["x1"], o["y0"], o["y1"] = o.bx - 40, o.bx + 40, o.by - 40, o.by
    return o, [{**t, "view": "red"} for t in vtr]


def test_view_piece_holds_a_gap_and_a_partner_puts_it_in_doubt():
    d, tr = pieces([(0, 99, 4, 6, 3, 1.0), (140, 299, 7, 9, 3, 1.0)])
    o, vtr = view_table([(0, 299, 4, 9, 3, 1.0)], d)
    o["fx"] = np.r_[np.linspace(4, 6, 100), np.linspace(6, 7, 40), np.linspace(7, 9, 160)]
    P = J.pair_table(d, tr, o, vtr)
    T = J.ties(P, np.array(["red"]))
    assert sorted(T.k) == [0, 1]
    assert J.held(d, tr, T, {}, J.Crossing(d, tr, o, vtr), {}) == [(0, 1)]
    assert J.held(d, tr, T, {0: 1, 1: 2}, J.Crossing(d, tr, o, vtr), {}) == []       # read as two teams
    d2, tr2 = pieces([(0, 99, 4, 6, 3, 1.0), (140, 299, 7, 9, 3, 1.0), (0, 101, 9, 6.4, 3, 1.0)])   # a partner gets there too
    T2 = T.copy()
    assert J.held(d2, tr2, T2, {}, J.Crossing(d2, tr2, o, vtr), {}) == []


def test_other_colour_is_never_tied():
    d, tr = pieces([(0, 99, 4, 6, 3, 0.0)])
    o, vtr = view_table([(0, 99, 4, 6, 3, 1.0)], d)
    assert not len(J.ties(J.pair_table(d, tr, o, vtr), np.array(["red"])))


def test_fuse_weighs_by_error():
    z, R = J.fuse(np.array([[0.0, 0.0], [1.0, 0.0]]), np.array([[0.01, 0, 0.01], [0.04, 0, 0.04]]))
    assert abs(z[0] - 0.2) < 1e-9 and R[0, 0] < 0.01


def test_doubted_reads_weigh_little():
    d, tr = pieces([(0, 99, 4, 6, 3, 1.0)])
    r = [{"frame": f, "u": d.bx[f], "v": d.by[f], "team": t, **({"doubt": 1} if t == 2 else {})}
         for f, t in ((10, 1), (20, 1), (30, 2), (40, 2))]
    out, src, w, sure = J.weigh_reads(r, tr, d, {"red": [1, 2, 3], "blue": [4, 5, 6]}, {}, {}, {})
    assert out == {0: 1} and src[0] == "auto" and w[0] == 2.0


def test_conflict_is_local_under_rules_3():
    T = pd.DataFrame({"frame": np.arange(300), "slot": "R1", "seg": 0, "team": 7})
    R = pd.DataFrame({"frame": [10, 50, 100, 140, 200, 250], "slot": "R1", "seg": 0, "ev_team": [7, 7, 8, 7, 7, 7]})
    S = IC.local_conflicts(T, R).seg.to_numpy()
    assert len(set(S[:51])) == 1 and len(set(S[51:140])) == 1 and len(set(S[140:])) == 1 and len(set(S)) == 3
    R2 = R[R.frame <= 100]      # nothing names 7 after the other team's read: all that follows stays in doubt
    S2 = IC.local_conflicts(T, R2).seg.to_numpy()
    assert S2[60] == S2[299] != S2[50]


def test_smooth_join_needs_a_small_step_and_partners_in_sight():
    def run(x1, partner_x, partner_frames=range(0, 200)):
        d, tr = pieces([(0, 99, 2, 4, 3, 1.0), (100, 199, x1, 8, 3, 1.0)])
        n = len(d)
        F = np.vstack([d[["fx", "fy"]].to_numpy(), [[partner_x, 3.0]]])
        dets = {"R1": dict(zip(d.frame, range(n))), "R2": {f: n for f in partner_frames}, "B1": {}}
        return IC.smooth_joins({"R1": [0, 1], "R2": [], "B1": []}, tr, dets, F, 2)["R1"]

    assert run(4.1, 6.0) == [100]
    assert run(4.9, 6.0) == []                       # a jump
    assert run(4.1, 4.5) == []                       # the partner is right there
    assert run(4.1, 6.0, range(0, 50)) == []         # nobody knows where the partner is


def test_box_of_the_other_colour_puts_the_name_in_doubt():
    fr = np.arange(60)
    rows, det = [], []
    for k, (s, al, x) in enumerate([("R1", "red", 2.0), ("B1", "blue", 5.0), ("B2", "blue", 8.0), ("B3", "blue", 3.5)]):
        for f in fr:
            lost = s == "B3" and 20 <= f < 40
            rows.append((f, s, al, x, 3.0, "coasted" if lost else "detected", np.nan if lost else x * 100, 50.0))
            det.append((f, x * 100, 50.0, "blue" if s == "R1" and 20 <= f < 40 else al))
    T = pd.DataFrame(rows, columns=["frame", "slot", "alliance", "x_m", "y_m", "status", "x0", "y0"])
    D = pd.DataFrame(det, columns=["frame", "x0", "y0", "alliance"])
    hit = IC.other_colour(T, D)
    assert {s for s, _ in hit} == {"R1"} and ("R1", 30) in hit and ("R1", 5) not in hit
    far = T.assign(x_m=np.where(T.slot == "B3", 9.0, T.x_m))
    assert not IC.other_colour(far, D)                                # the unseen blue robot is far away
    T.loc[T.slot == "B3", ["status", "x0"]] = ["detected", 350.0]     # all blue robots in sight elsewhere: only the colour is wrong
    assert not IC.other_colour(T, D)


def test_number_read_on_another_robot_puts_the_name_in_doubt():
    T = pd.concat([pd.DataFrame({"frame": np.arange(100), "slot": s, "team": t}) for s, t in (("R1", 1), ("R2", 2))])
    R = pd.DataFrame([(10, "R1", 1), (30, "R2", 1), (40, "R2", 1), (60, "R1", 1), (80, "R2", 1)], columns=["frame", "slot", "ev_team"])
    assert IC.read_elsewhere(T, R) == {("R1", f) for f in range(11, 60)}   # the lone read at 80 does not count


def test_a_number_that_moves_with_the_robot_stays_its_own():
    d, tr = pieces([(0, 99, 4, 6, 3, 1.0)])
    teams = {"red": [1, 2, 3], "blue": [4, 5, 6]}
    d = d.assign(bx=300 + 2.0 * d.frame, by=400.0)
    r = [{"frame": f, "u": d.bx[f], "v": d.by[f], "team": 1} for f in (10, 50, 90)]
    assert J.weigh_reads(r, tr, d, teams, {}, {}, {})[3] == {0}
    assert J.weigh_reads(r[:2], tr, d, teams, {}, {}, {})[3] == set()     # two reads are not enough
    d = d.assign(bx=300 + 0.2 * d.frame)
    r = [{**q, "u": d.bx[q["frame"]]} for q in r]
    assert J.weigh_reads(r, tr, d, teams, {}, {}, {})[3] == set()         # stays where it is, as a shirt at the rail does


def test_a_long_gap_is_not_confirmed():
    T = pd.DataFrame({"frame": np.arange(200), "slot": "R1", "status": "detected", "pos_state": "d"})
    T.loc[50:99, ["status", "pos_state"]] = ["coasted", "c"]
    T.loc[120:180, ["status", "pos_state"]] = ["coasted", "v"]     # an alliance view saw it
    T.loc[190:195, ["status", "pos_state"]] = ["coasted", "c"]     # a short gap
    assert IC.long_gaps(T) == {("R1", f) for f in range(50, 100)}


def test_a_read_that_gave_way_to_a_hand_read_stays_away():
    """merge_auto_reads leaves it out; weighing the reads again must not bring it back."""
    from frc_vision_scout.track import merge_auto_reads

    # piece 0 is read by hand as 1; piece 1 (at the same time) and piece 2 (later) automatically as 1; piece 3 by hand as 1 and as 2
    d, tr = pieces([(0, 99, 4, 6, 3, 1.0), (50, 150, 9, 11, 5, 1.0), (200, 299, 4, 6, 3, 1.0), (200, 299, 12, 13, 6, 1.0)])
    teams = {"red": [1, 2, 3], "blue": [4, 5, 6]}
    at = lambda t, k, tm: {"frame": tr[t]["frames"][k], "u": d.bx[tr[t]["dets"][k]], "v": d.by[tr[t]["dets"][k]], "team": tm}      # noqa: E731
    auto = [at(t, k, 1) for t in (1, 2, 3) for k in (10, 30, 50)]
    hand_log = {"tracklets_with_conflicting_reads": {3: {1: 1, 2: 1}}}
    read, src, alog = merge_auto_reads(auto, {0: 1}, hand_log, tr, d, teams)
    assert read == {0: 1, 2: 1}
    out, src, w, sure = J.weigh_reads(auto, tr, d, teams, read, src, {"auto_reads": alog})
    assert out == {0: 1, 2: 1} and src == {0: "hand", 2: "auto"} and not sure & {1, 3}
    # a free piece of an alliance view shows the same robot at the same time: its label stays
    out, *_ = J.weigh_reads(auto, tr, d, teams, read, src, {"auto_reads": alog}, None, {4: [(60, 1, False)] * 3})
    assert out[4] == 1


def test_automatic_reads_beside_hand_reads_that_differ_or_a_doubted_label():
    from frc_vision_scout.track import merge_auto_reads

    # piece 0: by hand 1. Piece 1, at the same time: one doubted read of 2, and an end camera read 1 there twice, through a tie. Piece 2: by hand 2 and 3
    d, tr = pieces([(0, 99, 4, 6, 3, 1.0), (50, 150, 9, 11, 5, 1.0), (200, 299, 4, 6, 3, 1.0)])
    teams = {"red": [1, 2, 3], "blue": [4, 5, 6]}
    at = lambda t, k, tm, **q: {"frame": tr[t]["frames"][k], "u": d.bx[tr[t]["dets"][k]], "v": d.by[tr[t]["dets"][k]], "team": tm, **q}      # noqa: E731
    auto = [at(1, 10, 2, doubt=1)] + [at(2, k, tm) for k, tm in ((5, 1), (15, 1), (25, 1), (35, 2))]
    log = {"bumper_reads": {"tracklets_with_conflicting_reads": {2: [2, 3]}}}
    read, src, log["auto_reads"] = merge_auto_reads(auto, {0: 1}, log["bumper_reads"], tr, d, teams)
    out, src, w, _ = J.weigh_reads(auto, tr, d, teams, read, src, log, [(1, 60, 1, False), (1, 70, 1, False)])
    assert out == {0: 1, 1: 2} and w[1] == J.DOUBT_MAX            # it kept a whole read's weight of 1; piece 2 became team 1's


def test_a_hint_does_not_undo_the_matchers_label():
    d, tr = pieces([(0, 99, 4, 6, 3, 1.0)])
    teams = {"red": [1, 2, 3], "blue": [4, 5, 6]}
    weigh = lambda more: J.weigh_reads([], tr, d, teams, {0: 1}, {0: "matcher"}, {}, more)[:3]      # noqa: E731
    assert weigh([(0, 10, 2, False)]) == ({0: 1}, {0: "matcher"}, {0: 1.0})          # it was team 2 with weight 0.05
    assert weigh([(0, 10, 1, False)]) == ({0: 1}, {0: "matcher"}, {0: 1.0})          # and the same team seen once more made it weaker
    assert weigh([(0, f, 2, False) for f in range(6)]) == ({0: 2}, {0: "auto"}, {0: 3.0})


def test_doubted_reads_alone_stay_weak_in_every_camera():
    d, tr = pieces([(0, 99, 4, 6, 3, 1.0)])
    teams = {"red": [1, 2, 3], "blue": [4, 5, 6]}
    more = [(0, f, 2, True) for f in range(12)]                    # read twelve times by an end camera, through a tie
    free = {1: [(f, 3, True) for f in range(4)]}                   # and on a piece only the end camera saw
    out, _, w, _ = J.weigh_reads([], tr, d, teams, {}, {}, {}, more, free)
    assert out == {0: 2, 1: 3} and w[0] == w[1] == J.DOUBT_MAX
    _, _, w, _ = J.weigh_reads([], tr, d, teams, {}, {}, {}, more + [(0, 50, 2, False)], {1: free[1] + [(9, 3, False)]})
    assert w[0] > 1 and w[1] == 2.0                                # one clear read, and the others help it
