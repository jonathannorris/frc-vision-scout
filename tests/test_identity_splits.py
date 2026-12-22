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
    for v in ("own", "all", "ALL"):
        monkeypatch.setenv("FRC_IDENTITY_SPLITS", v)
        assert I.settings()["splits"] == v.lower()
    monkeypatch.setenv("FRC_IDENTITY_SPLITS", "best")
    with pytest.raises(ValueError):
        I.settings()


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
    r.set_candidates(teams, "own")                                       # and the old way still works after it
    assert (r.score(pv) < got).all()
