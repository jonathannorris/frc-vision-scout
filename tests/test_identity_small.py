"""The small bumper reader (identity_small.py): the sums over digits, what it hands to the rest, and the switch."""
import itertools

import numpy as np
import pandas as pd

from frc_vision_scout import identity as I, identity_small as SM


def _probs(n, places, seed=0):
    x = np.random.default_rng(seed).normal(size=(n, places, 11))
    return x - np.log(np.exp(x).sum(-1, keepdims=True))


def _brute(lp, team):
    """every way to place digits and blanks, spelled out"""
    want, p = [int(c) for c in str(team)], -np.inf
    for path in itertools.product(range(11), repeat=len(lp)):
        out = [k for i, k in enumerate(path) if k != SM.BLANK and (i == 0 or path[i - 1] != k)]
        if out == want:
            p = np.logaddexp(p, sum(lp[i, k] for i, k in enumerate(path)))
    return p


def test_a_number_scores_the_sum_over_all_its_spellings():
    lp = _probs(2, 4)          # not DIGITS places: that shape is the look-and-read network's
    teams = [7, 33, 610, 118]
    got = SM.number_scores(lp, teams)
    for i in range(2):
        for k, t in enumerate(teams):
            assert abs(got[i, k] - _brute(lp[i], t)) < 1e-9


def test_five_digits_and_repeated_ones():
    lp = np.full((1, 48, 11), -20.0)
    for i, k in enumerate((1, 10, 1, 10, 1, 10, 0, 10, 2)):
        lp[0, i * 5:i * 5 + 5, k] = 0
    lp[0, 45:, 10] = 0
    s = SM.number_scores(lp, [11102, 1102, 11120, 102])[0]
    assert s.argmax() == 0 and s[0] > -1e-6 and s[1:].max() < -10


def test_folding_the_batch_norms_changes_nothing():
    import torch

    torch.manual_seed(0)
    net = SM._net(8, 32, 1).eval()
    for m in net.modules():
        if isinstance(m, torch.nn.BatchNorm2d):
            m.running_mean.normal_()
            m.running_var.uniform_(.5, 2)
    x = torch.randn(2, 3, SM.H, SM.W)
    with torch.inference_mode():
        a = net(x)
        SM._fold(net)
        assert not any(isinstance(m, torch.nn.BatchNorm2d) for m in net.modules())
        assert (net(x) - a).abs().max() < 1e-4


class _Fake(SM.SmallReader):
    """the class without a network: every strip says 610"""

    def __init__(self):
        self.cut, self.candidates, self.device = 5.0, [], "cpu"

    def digits(self, x):
        assert x.shape[1:] == (SM.H, SM.W, 3) and x.dtype == np.uint8
        lp = np.full((len(x), 48, 11), -9.0)
        lp[:, :, 10] = -0.01
        for p, k in ((10, 6), (20, 1), (30, 0)):
            lp[:, p] = -9.0
            lp[:, p, k] = -0.01
        return lp


def _crops(n):
    d = pd.DataFrame({"x0": 10.0, "y0": 10.0, "x1": 90.0, "y1": 70.0, "cx0": 0, "cy0": 0, "alliance": "red"}, index=range(n))
    return d, [np.zeros((80, 100, 3), np.uint8) for _ in range(n)]


def test_score_windows_hands_the_crops_over_and_leaves_out_tiny_ones():
    r = _Fake()
    r.set_candidates([610, 1114, 2056, 4039, 188, 1241])
    d, crops = _crops(3)
    d.loc[1, ["y1"]] = 13.0
    S, items, tm = I.score_windows(r, d, crops, I.WINDOW_SETS["few4"], 48)
    assert items == [(0, "strip"), (2, "strip")] and S.shape == (2, 6) and (S.argmax(1) == 0).all()
    assert {"model_calls_s", "score_wall_s", "preprocess_cpu_s"} <= set(tm)
    a = SM.number_scores(r.digits(np.zeros((1, SM.H, SM.W, 3), np.uint8)), r.candidates)[0]
    assert np.allclose(S[0], 2 * a)          # the cut of 5 becomes the pipeline's 10
    S, items, _ = I.score_windows(r, d.iloc[:0], [], I.WINDOW_SETS["few4"], 48)
    assert S.shape == (0, 6) and items == []


def test_no_medians_are_taken_off():
    """a one-digit number is unlikely on most strips; that must not turn a weak look at it into a read"""
    teams = {"red": [8, 701, 2135], "blue": [1, 2, 3]}
    S = np.tile([-60.0, -20, -20, -30, -30, -30], (9, 1))
    S[0] = [-20, -22, -30, -30, -30, -30]
    d = pd.DataFrame({"alliance": ["red"] * 9})
    sc = I.read_scores(d, S, [(i, SM.WINDOW) for i in range(9)], teams)
    assert sc.pred[0] == 8 and sc.margin[0] == 2
    old = I.read_scores(d, S, [(i, "band") for i in range(9)], teams)
    assert old.margin[0] > 30


def test_the_switch(tmp_path):
    f = tmp_path / "w.pt"
    f.write_bytes(b"x")
    s = I.settings(small=str(f), short="1", windows="few4", adapter="", splits="either")
    assert s["short"] == "" and s["splits"] == "own" and "w.pt" in s["model"]
    assert I.settings()["small"] == ""
    try:
        I.settings(small=str(tmp_path / "missing.pt"))
    except RuntimeError as e:
        assert "FRC_IDENTITY_SMALL" in str(e)
    else:
        raise AssertionError("a missing file must stop the run")


def test_it_reads_where_its_file_lies(tmp_path, monkeypatch, capsys):
    """the pipeline's default: the file decides, an explicit choice goes before it, and the log says which one it was and why"""
    import os

    from frc_vision_scout import config

    monkeypatch.setattr(config, "WORK_DIR", tmp_path)
    f = tmp_path / "models" / "small_bumper_reader.pt"

    def reader(**env):
        for k in [k for k in os.environ if k.startswith("FRC_IDENTITY")]:
            monkeypatch.delenv(k)
        for k, v in env.items():
            monkeypatch.setenv("FRC_IDENTITY_" + k, v)
        added = I.apply_pipeline_defaults()
        s = I.settings()
        text = I.which_reader(s)
        for k in added:                                     # by hand: monkeypatch would put them back after the test
            del os.environ[k]
        return s["small"], text

    small, text = reader()
    assert small == "" and "big text model" in text and "is missing" in text
    f.parent.mkdir()
    f.write_bytes(b"x")
    small, text = reader()
    assert small == str(f) and "small bumper reader" in text and "2d711642" in text
    ad = tmp_path / "adapter.pt"
    ad.write_bytes(b"y")
    assert reader(ADAPTER=str(ad))[0] == str(f)              # the big model's adapter is no wish for the big model
    for off in ("off", "0", ""):
        small, text = reader(SMALL=off)
        assert small == "" and "switched off" in text
    small, text = reader(MODEL="microsoft/trocr-base-str")
    assert small == "" and "asked for" in text


def test_lone_reads_are_left_out_with_the_small_reader(tmp_path, monkeypatch):
    import os

    from frc_vision_scout import config

    monkeypatch.setattr(config, "WORK_DIR", tmp_path)
    f = tmp_path / "small.pt"
    f.write_bytes(b"x")

    def lone(**env):
        for k in [k for k in os.environ if k.startswith("FRC_IDENTITY")]:
            monkeypatch.delenv(k)
        for k, v in env.items():
            monkeypatch.setenv("FRC_IDENTITY_" + k, v)
        added = I.apply_pipeline_defaults()
        for k in added:
            del os.environ[k]
        return added.get("FRC_IDENTITY_LONE")

    assert lone(SMALL=str(f)) == "1"
    assert lone() is None and lone(SMALL="off") is None and lone(SMALL=str(f), LONE="0") is None


def test_a_robot_of_the_other_alliance_is_no_read():
    teams = {"red": [1, 2, 3], "blue": [4, 5, 6]}
    row = lambda al, s, margin, strip: {"alliance": al, **{f"s{t}": v for t, v in zip(range(1, 7), s)}, "margin": margin, "pred": 1, "strip": strip}
    sc = pd.DataFrame([row("red", (0, -12, -20, -30, -9, -40), 12, .8),        # its own number fits best: a read
                       row("red", (-9, -21, -30, 0, -40, -40), 12, .8),        # the other alliance's fits far better: none, whatever the colour
                       row("red", (-4, -16, -30, 0, -40, -40), 12, .8),        # a little better on a clearly red bumper: stays
                       row("red", (-4, -16, -30, 0, -40, -40), 12, .1),        # the same with hardly any red: none
                       row("blue", (0, -40, -40, -4, -16, -30), 12, .1)])
    got = I.mark_other_alliance(sc, teams)
    assert got.other.tolist() == [0, 1, 0, 1, 1] and got.margin.tolist() == [12, 0, 12, 0, 0]
    assert I.mark_other_alliance(sc.drop(columns="strip"), teams).other.tolist() == [0, 1, 0, 0, 0]      # end views: no colour measured
    assert sc.margin.tolist() == [12] * 5


def test_the_look_network_scores_digits_then_the_end():
    lp = _probs(3, SM.DIGITS)
    got = SM.number_scores(lp, [8, 610, 11102])
    assert np.allclose(got[:, 0], lp[:, 0, 8] + lp[:, 1, SM.BLANK])
    assert np.allclose(got[:, 1], lp[:, 0, 6] + lp[:, 1, 1] + lp[:, 2, 0] + lp[:, 3, SM.BLANK])
    assert np.allclose(got[:, 2], sum(lp[:, i, k] for i, k in enumerate((1, 1, 1, 0, 2))))


def test_both_kinds_of_weights_load_and_fold(tmp_path):
    import torch

    torch.manual_seed(0)
    x = np.random.default_rng(0).integers(0, 256, (2, SM.H, SM.W, 3), dtype=np.uint8)
    for kind, make, places in (("", SM._net, SM.W // 4), ("look", SM._look, SM.DIGITS)):
        net = make(8, 48, 1).eval()
        for m in net.modules():
            if isinstance(m, torch.nn.BatchNorm2d):
                m.running_mean.normal_()
                m.running_var.uniform_(.5, 2)
        v = (torch.from_numpy(x).permute(0, 3, 1, 2).float() / 255 - .5) / .25
        with torch.inference_mode():
            want = net(v).numpy()
        f = tmp_path / f"{kind or 'ctc'}.pt"
        torch.save({"net": net.state_dict(), "arch": [8, 48, 1], "step": 1, "cut": 7.0, **({"kind": kind} if kind else {})}, f)
        r = SM.SmallReader(str(f), "cpu")
        got = r.digits(x)
        assert got.shape == (2, places, 11) and np.abs(got - want).max() < 1e-4
        assert np.abs(r.digits(x[:1]) - got[:1]).max() < 1e-4
        assert (r.floor is None) == (kind == "")


def test_an_unlikely_winner_is_no_read():
    teams = {"red": [1, 2, 3], "blue": [4, 5, 6]}
    row = lambda al, s, margin: {"alliance": al, **{f"s{t}": v for t, v in zip(range(1, 7), s)}, "margin": margin}
    sc = pd.DataFrame([row("red", (-12, -30, -30, 0, -40, -40), 18),       # best of its own under the floor, whatever the other alliance's
                       row("red", (-13, -30, -30, -40, -40, -40), 17),
                       row("blue", (-40, -40, -40, -1, -20, -20), 19)])
    got = I.mark_unlikely(sc, teams, -9 * 10 / 7)
    assert got.margin.tolist() == [18, 0, 19] and got.unlikely.tolist() == [0, 1, 0]
    assert got.s1.tolist() == sc.s1.tolist() and sc.margin.tolist() == [18, 17, 19]
    assert I.mark_unlikely(sc, teams, None) is sc
