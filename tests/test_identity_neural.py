"""The Mac matcher with stand-ins for both Core ML and MPS."""
import sys
from types import SimpleNamespace

import numpy as np
import pytest
import torch

from frc_vision_scout import identity_match as IM, identity_match_model as MM, identity_neural as N


@pytest.mark.parametrize("system,device,value,want", [
    ("darwin", "mps", None, True), ("darwin", "mps", "", True), ("linux", "auto", None, False), ("darwin", "cpu", None, False), ("darwin", "mps", "0", False),
    ("darwin", "mps", "off", False), ("darwin", "mps", "finder", False), ("darwin", "mps", "1", True),
    ("darwin", "mps", " ON ", True), ("darwin", "auto", "True", True), ("darwin", "mps", "yes", True),
    ("darwin", "cpu", "1", False), ("darwin", "cuda", "1", False), ("linux", "mps", "1", False),
    ("linux", "auto", "1", False), ("linux", "cuda", "1", False),
])
def test_switch(monkeypatch, system, device, value, want):
    monkeypatch.setattr(sys, "platform", system)
    monkeypatch.delenv("FRC_NEURAL_MATCHER", raising=False)
    if value is not None:
        monkeypatch.setenv("FRC_NEURAL_MATCHER", value)
    monkeypatch.delenv("FRC_NEURAL_ENGINE", raising=False)
    assert IM.neural_requested(device) is want
    monkeypatch.setenv("FRC_NEURAL_ENGINE", "off")       # the switch of both, unless the matcher has its own word
    assert IM.neural_requested(device) is (want and bool(value))


def test_auto(monkeypatch):
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(torch.cuda, "is_available", lambda: False)
    monkeypatch.setattr(torch.backends.mps, "is_available", lambda: True)
    monkeypatch.setenv("FRC_NEURAL_MATCHER", "0")       # PyTorch, but not on the processor
    assert MM.pick_device() == "mps"
    monkeypatch.delenv("FRC_NEURAL_MATCHER")
    monkeypatch.delenv("FRC_NEURAL_ENGINE", raising=False)
    assert MM.pick_device() == "mps"
    assert MM.pick_device("cpu") == "cpu"
    monkeypatch.setattr(torch.cuda, "is_available", lambda: True)
    assert MM.pick_device() == "cuda"


def test_cache_key():
    net = torch.nn.BatchNorm1d(2).requires_grad_(False)

    def key(name="matcher", size=196, version=1):
        spec = N.specification(net, name, size, dict(torch=version))
        assert spec["input"] == [1, 3, size, size]
        return N.cache.cache_key(spec)

    before = key()
    assert before == key()
    net.running_mean[0] += 1
    assert len({before, key(), key(name="gate"), key(size=224), key(version=2)}) == 5


def pictures(n):
    a = torch.zeros(n, 3, 4, 4)
    a[:, :, :, 0] = 1
    return torch.cat([a, a.flip(-1)])


def fake(name="gate"):
    net = N.Network(name, object(), 196)
    net.start("a")
    net.dim, net.key = 2, "key"
    net.cpu = lambda x: torch.tensor([[1., 0.]]).repeat(len(x), 1)
    net.model = SimpleNamespace(predict=lambda inputs: {"y": np.array([[4., 0.]], np.float16)})
    return net


def mps(model, x):
    return torch.tensor([[0., 1.]]).repeat(len(x) // 2, 1)


def test_empty_start_and_per_match_counts():
    net = fake()
    empty = torch.ones_like(pictures(4))
    assert torch.equal(net.run(empty, mps), mps(None, empty))
    net.run(pictures(1), mps)
    assert not net.status["checked"] and net.status["mps"] == 10
    got = net.run(pictures(2), mps)
    assert got.tolist() == [[1, 0], [1, 0]] and net.status["checked"] == 6
    first = net.status
    net.start("b")
    net.run(pictures(498), mps)
    assert first["coreml"] == 4 and first["checked"] == 6
    assert net.status["coreml"] == 996 and net.status["checked"] == 7 and not net.status["mps"]


def test_missing_coreml(monkeypatch, capsys):
    monkeypatch.setitem(sys.modules, "coremltools", None)
    net = N.Network("matcher", object(), 196)
    net.start("m")
    x = pictures(4)
    assert torch.equal(net.run(x, mps), mps(None, x))
    assert "coremltools" in net.start("next")["refused"]
    assert torch.equal(net.run(x, mps), mps(None, x))
    assert len(capsys.readouterr().out.splitlines()) == 1


def test_bad_load_or_late_check_discards_whole_batch(monkeypatch):
    monkeypatch.setattr(N, "check_library", lambda *a: None)
    model = MM.Models.__new__(MM.Models)
    matcher, gate = model.neural = fake("matcher"), fake()
    redone = []

    def retry(net, batch):
        redone.append((net, batch))
        return mps(net, batch)

    model.emb_batch = retry
    x = pictures(4)
    model.emb_both_batch(x, x)
    redone.clear()
    matcher.pictures = 996
    answers = iter([[1, 0]] * 3 + [[0, 1]])
    matcher.model.predict = lambda inputs: {"y": np.array([next(answers)], np.float32)}
    e, f = model.emb_both_batch(x, x)
    assert redone == [(matcher.net, x)]
    assert e.tolist() == [[0, 1]] * 4 and f.tolist() == [[1, 0]] * 4
    assert "cosine" in matcher.status["refused"] and matcher.status["coreml"] == 8
    assert not gate.refused and gate.status["coreml"] == 16
    gate.start("next")
    gate.model.predict = lambda inputs: {"y": np.array([[0, 1]], np.float32)}
    model.emb_both_batch(x, x)
    assert "cosine" in gate.status["refused"] and not gate.status["coreml"]
    assert redone == [(matcher.net, x), (matcher.net, x), (gate.net, x)]


@pytest.mark.parametrize("y", [np.array([[np.nan, 0]]), np.zeros((1, 2)), np.ones((2, 1)), np.ones((1, 2), int)])
def test_corrupt_output(y):
    net = fake()
    net.model.predict = lambda inputs: {"y": y if y.dtype == int else y.astype(np.float32)}
    net.run(pictures(4), mps)
    assert "invalid embedding" in net.refused and net.status["mps"] == 8


def test_check_against_cached_photos(monkeypatch, tmp_path):
    from frc_vision_scout import config, identity_library as IL

    ref = np.array([0., 1.], np.float32)
    monkeypatch.setattr(IM, "matcher_files", lambda: dict(base_library=tmp_path, model_id="test"))
    monkeypatch.setattr(IM, "settings", IM.Settings)
    monkeypatch.setattr(config, "load_match_info", lambda _: {"teams": {"red": [1], "blue": []}})
    monkeypatch.setattr(IL, "Library", lambda *a, **kw: SimpleNamespace(proto=lambda t, al: (ref, 1, 0)))
    net, x = fake("matcher"), pictures(4)
    old = torch.tensor([[.9998, .02]]).repeat(4, 1)
    # Cosine alone passes. Against the cached team the difference consumes a fifth of the slot margin.
    got = net.run(x, lambda _, b: old[:len(b) // 2])
    assert torch.equal(got, old) and "library score" in net.refused
    assert net.status["max_score_change"] == pytest.approx(.02, abs=1e-5)
    (tmp_path / "made_from.json").write_text('{"model_id":"other"}')
    net = fake("matcher")
    net.run(x, mps)
    assert "another matcher" in net.refused


def test_reloaded_program_must_pass_again(tmp_path, monkeypatch):
    # Use the real cache, a small CPU module, and two loads with different answers from the same program.
    monkeypatch.setenv("FRC_NEURAL_CACHE", str(tmp_path))
    builds, loads = [], []

    class Tiny(torch.nn.Module):
        backbone = SimpleNamespace(nreg=0)

        def forward(self, x):
            return torch.tensor([[1., 0.]]).repeat(len(x), 1)

    def build(ct, net, shape, path):
        builds.append(path.name)
        path.mkdir()
        (path / "weights").write_bytes(b"example")

    def load(path, compute_units):
        loads.append(path)
        assert compute_units == "all"
        y = np.array([[1., 0.] if len(loads) == 1 else [0., 1.]], np.float32)
        return SimpleNamespace(predict=lambda inputs: {"y": y})

    monkeypatch.setattr(N, "export", build)
    monkeypatch.setitem(sys.modules, "transformers", SimpleNamespace(__version__="test"))
    monkeypatch.setitem(sys.modules, "coremltools", SimpleNamespace(
        __version__="test", models=SimpleNamespace(CompiledMLModel=load), ComputeUnit=SimpleNamespace(ALL="all")))
    for i in range(2):
        net = N.Network("gate", Tiny(), 196)
        net.dim = 2
        net.start("m")
        with torch.inference_mode():
            net.run(torch.zeros_like(pictures(3)), mps)
            assert len(loads) == i
            net.run(pictures(3), mps)
        assert net.status["checked"] == 6
        assert bool(net.refused) == bool(i)
    assert builds == ["matcher.mlmodelc"] and loads[0] == loads[1]


def test_match_status_and_flip_average(tmp_path, monkeypatch):
    import json
    import pandas as pd
    from frc_vision_scout import kept_crops

    model = MM.Models.__new__(MM.Models)
    model.dev, model.size, model.thr = "mps", 196, .5
    model.ckpt, model.tag, model.model_id = "ck", "tag", "id"
    model.gate = SimpleNamespace(prob=lambda f, g: f[:, 1])
    model.emb_batch = mps
    matcher, gate = model.neural = fake("matcher"), fake()
    monkeypatch.setattr(N, "check_library", lambda *a: None)
    gate.model.predict = lambda inputs: {"y": np.zeros((1, 2), np.float32)}

    def predict(inputs):
        x = inputs["x"]
        assert x.shape == (1, 3, 196, 196) and x.dtype == np.float16
        return {"y": np.array([[1., 0.] if x[0, 0, 0, 0] > 0 else [0., 1.]], np.float32)}

    matcher.model.predict = predict
    matcher.cpu = lambda x: torch.stack([torch.tensor([1., 0.] if p[0, 0, 0] > 0 else [0., 1.]) for p in x])
    crop = np.zeros((196, 196, 3), np.uint8)
    crop[:, :98] = 255
    monkeypatch.setattr(kept_crops, "take_looks", lambda *a: [crop] * 3)
    path = tmp_path / "rows.csv"
    pd.DataFrame(dict(frame=[0, 15, 30], slot="R1", status="detected", x0=10, x1=60, y0=10, y1=60, conf=.9)).to_csv(path)
    info = MM.one_match(model, "match", path, path, (0, 30), str(tmp_path))
    status = info["neural_matcher"]
    assert status == json.loads((tmp_path / "timing.json").read_text())["neural_matcher"]
    assert status["matcher"]["coreml"] == 6 and status["gate"]["mps"] == 6
    assert "refused" in status["gate"] and pd.read_csv(tmp_path / "crops.csv.gz").gate_pass.all()
    np.testing.assert_allclose(np.load(tmp_path / "emb.npz")["e"], 2 ** -.5, atol=.001)


def test_small_batches_on_a_mac(monkeypatch):
    """The graphics part shares the Mac's memory; other devices keep the size asked for."""
    sizes = []

    class Net:
        def __call__(self, x):
            sizes.append(len(x))
            return torch.ones(len(x), 2)

    model = MM.Models.__new__(MM.Models)
    monkeypatch.setattr(torch.Tensor, "to", lambda self, *a, **k: self)
    monkeypatch.setattr(torch, "autocast", lambda *a, **k: __import__("contextlib").nullcontext())
    imgs = [np.zeros((8, 8, 3), np.uint8)] * 70
    for dev, want in (("mps", [64, 64, 12]), ("cpu", [140])):
        model.dev = dev
        sizes.clear()
        assert model.emb(Net(), imgs, 28).shape == (70, 2)
        assert sizes == want
