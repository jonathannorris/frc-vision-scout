"""Numbers scored by all their token splits (experiment 93, FRC_IDENTITY_SPLITS, identity.number_splits / split_tree).
The last two tests need torch and transformers (a tiny random model, nothing is downloaded)."""
import itertools

import numpy as np
import pytest

from frc_vision_scout import identity as I

DIGITS = [str(i) for i in range(10)]
VOCAB = {t: n for n, t in enumerate(["<s>", "<pad>", "</s>", *DIGITS, "95", "84", "58", "584", "76", "60", "07", "607", "01", "10", "100"])}
START, PAD, EOS = 0, 1, 2


def test_number_splits():
    s = {"+".join(x) for x in I.number_splits("9584", VOCAB)}
    assert s == {"9+584", "95+84", "9+5+84", "9+58+4", "95+8+4"}          # 958 is not a piece; 9+5+8+4 has four
    assert ["9", "5", "8", "4"] in I.number_splits("9584", VOCAB, 4)
    assert I.number_splits("95", VOCAB) == [["9", "5"], ["95"]]
    assert I.number_splits("33333", VOCAB) == [["3"] * 5]                 # cannot be cut shorter: its shortest split


def test_tree_holds_every_split_once():
    numbers = ["9584", "7607", "95"]
    t = I.split_tree(numbers, VOCAB, START, EOS)
    seqs = [(k, [VOCAB[p] for p in ps]) for k, n in enumerate(numbers) for ps in I.number_splits(n, VOCAB)]
    assert t["split_team"] == [k for k, _ in seqs]
    starts = {tuple(x[:c]) for _, x in seqs for c in range(len(x) + 1)}
    assert len(t["token"]) == len(starts) and t["token"][0] == START and t["depth"][0] == 0
    steps = list(zip(t["step_node"], t["step_token"], t["step_split"]))
    for i, (_, x) in enumerate(seqs):
        mine = [(n, tok) for n, tok, s in steps if s == i]
        assert [tok for _, tok in mine] == x + [EOS]
        for c, (n, _) in enumerate(mine):                                # the node = this split's first c pieces
            seen = np.where(t["sees"][n])[0]
            assert sorted(t["depth"][j] for j in seen) == list(range(c + 1))
            assert [t["token"][j] for j in sorted(seen, key=lambda j: t["depth"][j])] == [START] + x[:c]


def test_setting(monkeypatch):
    monkeypatch.delenv("FRC_IDENTITY_SPLITS", raising=False)
    assert I.settings()["splits"] == I.DEFAULTS["splits"]
    for v in ("own", "all", "ALL", "either"):
        monkeypatch.setenv("FRC_IDENTITY_SPLITS", v)
        assert I.settings()["splits"] == v.lower()
    monkeypatch.setenv("FRC_IDENTITY_SPLITS", "best")
    with pytest.raises(ValueError):
        I.settings()


TEAMS = {"red": [111, 222, 333], "blue": [444, 555, 666]}


def _scores(rows):
    """crops of a red robot, one window each: rows = (own scores of the three red teams, the same by all splits)"""
    import pandas as pd
    n = len(rows)
    S = np.zeros((2 * n + 1, 12))                       # as many empty crops again, so every median is 0
    for i, (own, splits) in enumerate(rows):
        S[i, :3], S[i, 6:9] = own, splits
    d = pd.DataFrame({"frame": range(len(S)), "alliance": "red", "bx": 0.0, "by": 0.0, "conf": 0.9, "x0": 0.0, "y0": 0.0,
                      "x1": 9.0, "y1": 9.0})
    return d, S, [(i, "w0.45_0.00") for i in range(len(S))]


def test_either_takes_the_larger_margin_and_keeps_every_old_read():
    d, S, items = _scores([([12, 0, 0], [8, 0, 0]),       # read by the own splits only
                           ([1, 0, 0], [0, 14, 0]),       # read by all splits only
                           ([5, 0, 0], [0, 0, 6]),        # no read: the larger margin feeds the vote
                           ([11, 0, 0], [0, 15, 0]),      # both, not the same team
                           ([11, 0, 0], [15, 0, 0])])     # both, the same team
    sc = I.read_scores(d, S, items, TEAMS)
    assert sc.pred.tolist()[:5] == [111, 222, 333, 111, 111]
    assert sc.margin.tolist()[:5] == [12, 14, 6, 11, 15]
    assert sc.by_splits.tolist()[:5] == [0, 1, 1, 0, 1] and sc.contradicted.tolist()[:5] == [0, 0, 0, 1, 0]
    reads = I.reads_from_scores(I.mark_contradicted(sc), 10.0)
    assert [(r["team"], r.get("doubt", 0)) for r in reads] == [(111, 0), (222, 0), (111, 1), (111, 0)]
    old = I.reads_from_scores(I.read_scores(d, S[:, :6], items, TEAMS), 10.0)
    assert {(r["frame"], r["team"]) for r in old} <= {(r["frame"], r["team"]) for r in reads}
    assert "by_splits" not in I.read_scores(d, S[:, :6], items, TEAMS)


def test_saved_scores_keep_their_shape():
    S = np.arange(24.0).reshape(2, 12)
    a = I.score_arrays(S)
    assert (a["scores"] == S[:, :6]).all() and (a["scores_splits"] == S[:, 6:]).all()
    assert list(I.score_arrays(S[:, :6])) == ["scores"]


class _Tok:
    def get_vocab(self):
        return VOCAB

    def __call__(self, text, add_special_tokens=False):
        own = {"9584": ["9", "584"], "7607": ["7", "607"], "10010": ["100", "10"]}[text]
        return type("T", (), {"input_ids": [VOCAB[p] for p in own]})()


def _reader(fast):
    try:
        import torch
        from transformers import TrOCRConfig
        from transformers.models.trocr.modeling_trocr import TrOCRForCausalLM
    except ImportError:
        pytest.importorskip("torch")
        pytest.importorskip("transformers")

    torch.manual_seed(1)
    dec = TrOCRForCausalLM(TrOCRConfig(vocab_size=len(VOCAB), d_model=32, decoder_layers=2, decoder_attention_heads=4,
                                       decoder_ffn_dim=48, cross_attention_hidden_size=20, max_position_embeddings=16,
                                       pad_token_id=PAD, bos_token_id=START, eos_token_id=EOS)).eval()

    class Enc(torch.nn.Module):
        def forward(self, pixel_values):
            return type("O", (), {"last_hidden_state": pixel_values})()

    model = torch.nn.Module()
    model.encoder, model.decoder = Enc(), dec
    r = I.Reader.__new__(I.Reader)
    r.torch, r.device, r.dtype, r.model, r.tok, r.fast = torch, "cpu", torch.float32, model, _Tok(), fast
    r.start, r.eos, r.pad, r.model_name = START, EOS, PAD, "tiny"
    if fast:
        r._share_cross_attention()
    return r, torch.randn(5, 7, 20)


def test_tree_scores_equal_one_row_per_split():
    _check(fast=False)


def test_tree_scores_with_shared_cross_attention():
    _check(fast=True)


def _check(fast):
    r, pv = _reader(fast)
    teams = [9584, 7607, 10010]
    r.set_candidates(teams, "all")
    got = r.score(pv)
    plain, _ = _reader(False)
    want = np.zeros((5, 3))
    for i, (k, t) in itertools.product(range(5), enumerate(teams)):
        p = 0.0
        for ps in I.number_splits(str(t), VOCAB):
            ids = [START] + [VOCAB[x] for x in ps] + [EOS]
            with r.torch.inference_mode():
                lp = plain.model.decoder(input_ids=r.torch.tensor([ids[:-1]]), encoder_hidden_states=pv[i:i + 1],
                                         use_cache=False).logits[0].log_softmax(-1)
            p += np.exp(sum(float(lp[c, ids[c + 1]]) for c in range(len(ids) - 1)))
        want[i, k] = np.log(p)
    assert np.allclose(got, want, atol=1e-4)
    r.set_candidates(teams, "own")
    own = r.score(pv)
    r.set_candidates(teams, "either")                                    # both, the own columns bit for bit
    both = r.score(pv)
    assert both.shape == (5, 6) and (both[:, :3] == own).all() and np.allclose(both[:, 3:], got, atol=1e-6)
    r.set_candidates(teams, "own")                                       # and the old way still works after it
    assert (r.score(pv) < got).all()


def test_either_is_the_default():
    assert I.DEFAULTS["splits"] == "either"
