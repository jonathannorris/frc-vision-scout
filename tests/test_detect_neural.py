"""No model packages or hardware required except for the explicitly selected video test."""
import json
import os
import sys
from types import SimpleNamespace

import numpy as np
import pytest

from frc_vision_scout import detect, detect_neural as N, views


@pytest.mark.parametrize("system,device,setting,want", [
    ("darwin", "mps", "", True), ("darwin", None, "", True), ("linux", "mps", "", False), ("darwin", "cpu", "", False),
    ("darwin", "auto", "0", False), ("darwin", "mps", "off", False), ("darwin", "mps", "on", True), ("darwin", "mps", "True", True),
    ("darwin", "mps", "matcher", False), ("darwin", "mps", "matcher, Finder", True),
    ("darwin", None, "1", True), ("darwin", "cpu", "1", False),
    ("linux", "mps", "1", False), ("linux", "cuda", "finder", False),
])
def test_switch(monkeypatch, system, device, setting, want):
    monkeypatch.setenv("FRC_NEURAL_ENGINE", setting)
    monkeypatch.setattr(sys, "platform", system)
    assert detect._neural_requested(device) is want


def test_key(tmp_path):
    p = tmp_path / "finder.pt"
    p.write_bytes(b"old")
    sha = N.digest(p)
    p.write_bytes(b"new")
    spec = N.specification(sha, 352, 1920, {"tool": "1"})
    assert spec["input"] == [1, 3, 352, 1920]
    assert N.cache_key(spec) == N.cache_key(json.loads(json.dumps(spec)))
    assert len({N.cache_key(v) for v in (
        spec, dict(spec, weights=N.digest(p)), dict(spec, format=0), dict(spec, versions={"tool": "2"}),
        N.specification(sha, 384, 1920, spec["versions"]), N.specification(sha, 352, 960, spec["versions"]))}) == 6


@pytest.mark.parametrize("damage", ["weight", "spec", "extra", "missing"])
def test_cache(tmp_path, damage):
    def build(dest):
        (dest / "weights").mkdir(parents=True)
        (dest / "weights" / "weight.bin").write_bytes(b"ok")

    spec = N.specification("a", 352, 1920, {})
    path = N.cached(tmp_path, spec, build)
    assert path == N.cached(tmp_path, spec, pytest.fail)
    if damage == "spec":
        (path.parent / "build.json").write_text("{}")
    elif damage == "extra":
        (path / "more").touch()
    elif damage == "missing":
        (path / "weights" / "weight.bin").unlink()
    else:
        (path / "weights" / "weight.bin").write_bytes(b"no")
    with pytest.raises(ValueError, match="checksum|empty compiled directory"):
        N.cached(tmp_path, spec, pytest.fail)


def test_interrupted_build(tmp_path):
    def fail(path):
        path.mkdir()
        raise OSError("disk full")

    with pytest.raises(OSError):
        N.cached(tmp_path, {}, fail)
    assert not list(tmp_path.iterdir())


def test_silent_error():
    ref = [np.zeros((3, 2, 2), np.float32)] * 9
    good = [a + .09 for a in ref]
    boxes = np.array([[1, 2, 9, 10, .85, 0, 3, 4]], np.float32)
    assert N.check(ref, good, boxes, boxes) == pytest.approx(.09)
    for left, right in [(boxes, boxes[:0]), (boxes[:0], boxes), (boxes, boxes + [0, 0, 0, 0, 0, 1, 0, 0]),
                        (boxes, boxes + [0, 0, 0, 0, 0, 0, 10, 0])]:
        with pytest.raises(ValueError, match="disagree"):
            N.check(ref, good, left, right)
    for wrong in (ref[0] + .69, ref[0] + np.nan, ref[0][:1]):
        with pytest.raises(ValueError, match="o7"):
            N.check(ref, [*good[:7], wrong, good[8]], boxes, boxes)


def test_shapes_and_padding():
    crop = np.zeros((29, 64, 3), np.uint8)
    crop[0, 0] = [3, 2, 1]
    x = N.picture(crop)
    assert x.shape == (1, 3, 32, 64) and x.dtype == np.float16
    assert np.all(x[:, :, 0] == 114) and x[0, :, 1, 0].tolist() == [1, 2, 3]
    assert N.clip(np.array([[-2., 0, 70, 32, .7, 1, 5, 7]]), 29, 64).tolist() == [[0, 0, 64, 29, .7, 1, 5, 6]]
    outputs = {f"o{i}": np.zeros((1, c, 32 // s, 64 // s), np.float16)
               for i, (s, c) in enumerate((s, c) for s in N.STRIDES for c in N.CHANNELS)}
    fake = SimpleNamespace(predict=lambda inputs: outputs)
    assert len(N.predict(fake, x)) == 9
    outputs["o0"] = outputs["o0"].astype(np.float32)        # as coremltools 9 returns them
    assert len(N.predict(fake, x)) == 9
    outputs["o0"] = outputs["o0"].astype(np.float64)
    with pytest.raises(ValueError, match="o0"):
        N.predict(fake, x)
    outputs["o0"] = outputs["o0"].astype(np.float16)
    outputs["o8"].flat[-1] = np.inf
    with pytest.raises(ValueError, match="o8"):
        N.predict(fake, x)
    outputs["o8"] = np.zeros((4, 3, 1, 2), np.float16)
    with pytest.raises(ValueError, match="o8"):
        N.predict(fake, x)


def detector():
    d = detect.YoloRobotDetector.__new__(detect.YoloRobotDetector)
    d.fast, d.half, d.device, d.imgsz, d.conf, d.iou = False, False, "mps", 64, .01, .5
    d.settings = {"neural_engine": {}}
    d.model = SimpleNamespace(predict=lambda crops, **kw: [SimpleNamespace(boxes=None) for c in crops])
    return d


def test_fallback_is_sticky_and_discards_batch(capsys):
    d = detector()

    def broken(crops):
        raise RuntimeError("bad program\nwrong output")

    d.neural = SimpleNamespace(run=broken)
    crops = [np.zeros((32, 64, 3), np.uint8)] * 4
    assert d.detect_crops(crops, 8) == [[], [], [], []]
    assert d.detect_crops(crops, 8) == [[], [], [], []]
    assert "bad program" in d.settings["neural_engine"]["refused"]
    assert capsys.readouterr().out.splitlines() == [
        "detector: Neural Engine disabled (RuntimeError: bad program wrong output), using PyTorch"]


def test_loading_needs_real_pictures_per_size(monkeypatch):
    d = detector()
    f = d.neural = N.Finder.__new__(N.Finder)
    f.samples, f.models, f.status, f.conf, f.iou = {}, {}, {}, .01, .5
    calls = []

    def load(h, w, samples):
        assert len(samples) == 3
        f.status[f"{h}x{w}"] = {"pictures": 0, "with_robots": 3}
        return h, w

    f.load = load
    monkeypatch.setattr(N, "predict", lambda model, x: calls.append((model, x.shape)))
    monkeypatch.setattr(N, "decode", lambda *a: np.array([[2, 2, 12, 14, .8, 1, 8, 7]]))
    band = np.zeros((64, 64, 3), np.uint8)
    assert d.detect_crops([band] * 3, 8) == [[], [], []]
    band[:32] = 255
    assert d.detect_crops([band], 8) == [[]]
    assert d.detect_crops([band, band], 8)[0][0]["by"] == 15
    assert d.detect_crops([band], 8)[0][0]["alliance"] == "blue"
    row = views.detect_half(d, [band] * 3, 540)[0][0]
    assert (row["x1"], row["by"]) == (24, 554)
    assert calls == [((64, 64), (1, 3, 64, 64))] * 3 + [((32, 32), (1, 3, 32, 32))] * 3


@pytest.mark.skipif(sys.platform != "darwin" or not os.getenv("FRC_NEURAL_TEST_MATCH"), reason="Mac with local match inputs only")
def test_mac_video(monkeypatch, tmp_path):
    """Use a local match with its video, detector weights, calibration and score bar already staged."""
    from frc_vision_scout import config, video

    m = os.environ["FRC_NEURAL_TEST_MATCH"]
    monkeypatch.setenv("FRC_NEURAL_ENGINE", "finder")
    monkeypatch.setenv("FRC_NEURAL_CACHE", str(tmp_path))
    config.use_match(m)
    band = detect.detect_band(m, True)
    start = detect.match_events(m)["match_start"]
    frames = [fr.copy() for _, fr in video.iter_frames_selected(m, {start + k for k in (30, 70, 125)})]
    assert len(frames) == 3
    for _ in range(2):
        d = detect.YoloRobotDetector(detect.weights_for(m), band=band, device="mps")
        assert d.detect_batch(frames) == d.detect_batch(frames)
        status = d.settings["neural_engine"]
        assert "refused" not in status
        info, = status.values()
        assert info["checked"] >= 3 and info["with_robots"] >= 1 and info["pictures"] == 6
        del d
    assert len(list(tmp_path.glob("*/build.json"))) == 1


def test_sparse_pose_decode(monkeypatch):
    # One blue candidate on the middle scale with a one-cell offset for each side.
    heads = [np.full((c, 96 // s, 128 // s), -20, np.float16) for s in N.STRIDES for c in N.CHANNELS]
    heads[3][1::16, 2, 4] = 20
    heads[4][1, 2, 4] = 0
    heads[5][:, 2, 4] = [.25, .5, 0]
    monkeypatch.setattr(N, "suppress", lambda rows, iou: rows)
    rows = N.decode(heads, 96, 128, .01, .5)
    np.testing.assert_allclose(rows, [[56, 24, 88, 56, .5, 1, 72, 48]], atol=.0001)
    assert rows.dtype == np.float32
    assert N.decode(heads, 96, 128, .5, .5).shape == (0, 8)


def test_missing_optional_package(monkeypatch, tmp_path, capsys):
    # Exercise construction with a stand-in for YOLO, without importing PyTorch or touching any device.
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setenv("FRC_NEURAL_ENGINE", "finder")
    monkeypatch.delenv("FRC_DETECT_COMPILED", raising=False)
    monkeypatch.setitem(sys.modules, "torch", SimpleNamespace(
        backends=SimpleNamespace(cudnn=SimpleNamespace(enabled=False)), get_num_threads=lambda: 2, __version__="test"))
    monkeypatch.setitem(sys.modules, "ultralytics", SimpleNamespace(YOLO=lambda p: SimpleNamespace(model=None)))
    monkeypatch.setitem(sys.modules, "coremltools", None)
    w = tmp_path / "weights.pt"
    w.write_bytes(b"fixture")
    d = detect.YoloRobotDetector(w, device="mps")
    assert d.neural is None and "coremltools" in d.settings["neural_engine"]["refused"]
    assert len(capsys.readouterr().out.splitlines()) == 1
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(N, "digest", pytest.fail)
    assert "neural_engine" not in detect.YoloRobotDetector(w, device="mps").settings


def test_bad_third_sample_never_enables_model(monkeypatch, tmp_path, capsys):
    d = detector()
    f = d.neural = N.Finder.__new__(N.Finder)
    f.samples, f.models, f.versions, f.sha, f.status = {}, {}, {}, "sha", {}
    f.net, f.root, f.conf, f.iou = None, tmp_path, d.conf, d.iou
    f.ct = SimpleNamespace(models=SimpleNamespace(CompiledMLModel=lambda *a, **kw: object()),
                           ComputeUnit=SimpleNamespace(CPU_AND_NE="test"))
    monkeypatch.setattr(N, "cached", lambda *a: tmp_path)
    empty = np.empty((0, 8), np.float32)
    ref = [np.ones((2, 4, 8), np.float32)] * 9
    outputs = iter([ref, ref, [r * 2 for r in ref]])
    monkeypatch.setattr(N, "reference", lambda *a: (ref, empty))
    monkeypatch.setattr(N, "predict", lambda *a: next(outputs))
    monkeypatch.setattr(N, "decode", lambda *a: empty)
    crop = np.zeros((32, 64, 3), np.uint8)
    crop[:16] = 1
    assert d.detect_crops([crop]*4, 0) == [[], [], [], []]
    assert d.neural is None and not f.models and not f.status
    assert "median error" in capsys.readouterr().out


def test_one_element_shapes_become_scalars_while_converting():
    seen = []
    ops = SimpleNamespace(
        _cast=lambda context, node, dtype, name: seen.append("original"),
        _get_inputs=lambda context, node, expected: [node.x],
        mb=SimpleNamespace(const=lambda val, name: val))
    original = ops._cast
    context = SimpleNamespace(add=lambda value, name: seen.append(value))

    def node(val, fixed=True):
        return SimpleNamespace(name="n", x=SimpleNamespace(val=val, can_be_folded_to_const=lambda: fixed))

    with N.scalar_casts(ops):
        ops._cast(context, node(np.array([7])), int, "int32")
        ops._cast(context, node(np.array([7]), fixed=False), int, "int32")
        ops._cast(context, node(np.int32(3)), int, "int32")
    assert seen == [7, "original", "original"] and type(seen[0]) is int
    assert ops._cast is original


def test_robots_are_checked_after_an_empty_start(monkeypatch, capsys):
    """The pictures at the load showed no robot: the first ones that do are compared too, then every 1,000th."""
    d = detector()
    f = d.neural = N.Finder.__new__(N.Finder)
    f.net, f.samples, f.conf, f.iou = None, {}, .01, .5
    f.models, f.status = {(32, 64): None}, d.settings["neural_engine"]
    f.status["32x64"] = dict(checked=3, with_robots=0, moved=0, worst_median=0., pictures=0)
    state = f.status["32x64"]
    empty, robot = np.empty((0, 8), np.float32), np.array([[2, 2, 12, 14, .8, 1, 8, 7]], np.float32)
    rows, truth = [empty], [empty]
    heads = [np.zeros((2, 2, 2), np.float32)] * 9
    monkeypatch.setattr(N, "predict", lambda *a: heads)
    monkeypatch.setattr(N, "decode", lambda *a: rows[0])
    monkeypatch.setattr(N, "reference", lambda *a: (heads, truth[0]))
    crop = np.zeros((32, 64, 3), np.uint8)
    d.detect_crops([crop] * 29, 0)
    assert state["checked"] == 3
    d.detect_crops([crop], 0)
    assert (state["checked"], state["with_robots"]) == (4, 0)        # the 30th, in case the program misses robots
    rows[0] = truth[0] = robot
    d.detect_crops([crop] * 5, 0)
    assert (state["checked"], state["with_robots"]) == (7, 3)
    before = detect.neural_pictures(d)
    d.detect_crops([crop] * 965, 0)
    assert state["checked"] == 8 and detect.neural_use(d, before) == {"pictures": {"32x64": 965}}
    rows[0], state["with_robots"] = empty, 2
    d.detect_crops([crop] * 30, 0)
    assert "strong finder boxes" in d.settings["neural_engine"]["refused"] and d.neural is None
    capsys.readouterr()


def scripted(monkeypatch, pictures):
    """A detector whose Neural Engine and PyTorch give the boxes of pictures = [(Neural Engine, PyTorch), ...], one pair per picture."""
    d = detector()
    f = d.neural = N.Finder.__new__(N.Finder)
    f.net, f.samples, f.conf, f.iou = None, {}, .01, .5
    f.models, f.status = {(32, 64): None}, d.settings["neural_engine"]
    state = f.status["32x64"] = dict(checked=3, with_robots=0, moved=0, worst_median=0., pictures=0)
    heads = [np.zeros((2, 2, 2), np.float32)] * 9
    monkeypatch.setattr(N, "predict", lambda *a: heads)
    monkeypatch.setattr(N, "decode", lambda *a: pictures[state["pictures"]][0])
    monkeypatch.setattr(N, "reference", lambda *a: (heads, pictures[state["pictures"] - 1][1]))
    d.detect_crops([np.zeros((32, 64, 3), np.uint8)] * len(pictures), 0)
    return d, state


BOX = np.array([[2, 2, 102, 62, .8, 1, 50, 50]], np.float32)
SHIFT = BOX + np.float32([12, 0, 0, 0, 0, 0, 0, 0])
NONE = np.empty((0, 8), np.float32)
WEAK = BOX * np.float32([1, 1, 1, 1, .4, 1, 1, 1])


def test_one_moved_box_does_not_turn_the_option_off(monkeypatch):
    d, state = scripted(monkeypatch, [(SHIFT, BOX)] + [(BOX, BOX)] * 999)
    assert "refused" not in d.settings["neural_engine"] and d.neural is not None
    assert (state["moved"], state["with_robots"], state["checked"]) == (1, 4, 8)     # 3 at the load, the moved one, three with robots right after it, and the 1,000th
    d, state = scripted(monkeypatch, [(NONE, NONE)] * 29 + [(NONE, WEAK)] + [(BOX, BOX)] * 9)       # a box hardly strong may be in only one of the two
    assert "refused" not in d.settings["neural_engine"] and state["moved"] == 1


def test_boxes_that_keep_moving_turn_it_off_after_any_history(monkeypatch, capsys):
    for start in (0, 2999):
        d, state = scripted(monkeypatch, [(BOX, BOX)] * start + [(SHIFT, BOX)] * 3)
        assert "moved a little" in d.settings["neural_engine"]["refused"] and d.neural is None and state["moved"] == 3
    monkeypatch.setattr(N, "LATER", 1)       # every picture compared
    d, state = scripted(monkeypatch, ([(SHIFT, BOX)] + [(BOX, BOX)] * 9) * 20)      # one in ten: two at most among the last 20
    assert state["moved"] == 20 and d.neural is not None
    d, state = scripted(monkeypatch, ([(SHIFT, BOX)] + [(BOX, BOX)] * 8) * 20)
    assert state["moved"] == 3 and d.neural is None
    capsys.readouterr()


def test_two_boxes_never_share_one_partner():
    heads = [np.zeros((2, 2, 2), np.float32)] * 9
    with pytest.raises(ValueError, match="disagree"):
        N.check(heads, heads, np.r_[BOX, SHIFT], BOX)
    with pytest.raises(N.Moved):
        N.check(heads, heads, np.r_[SHIFT, BOX], np.r_[BOX, BOX + np.float32([21, 0, 10, 0, 0, 0, 0, 0])])


def test_a_picture_of_the_load_counts_once(monkeypatch, tmp_path, capsys):
    """Moved, good, moved at the load, and the same three again in the first batch: two strikes, not four."""
    f = N.Finder.__new__(N.Finder)
    f.net, f.samples, f.models, f.status, f.conf, f.iou, f.sha, f.versions, f.root = None, {}, {}, {}, .01, .5, "", {}, tmp_path
    f.ct = SimpleNamespace(models=SimpleNamespace(CompiledMLModel=lambda *a, **k: None), ComputeUnit=SimpleNamespace(CPU_AND_NE=0))
    monkeypatch.setattr(N, "cached", lambda *a: tmp_path / "key" / "finder.mlmodelc")
    heads = [np.zeros((2, 2, 2), np.float32)] * 9
    monkeypatch.setattr(N, "picture", lambda c: int(c[1, 1, 0]))
    monkeypatch.setattr(N, "predict", lambda model, x: x)
    monkeypatch.setattr(N, "decode", lambda x, *a: SHIFT if x in (1, 3) else BOX)
    monkeypatch.setattr(N, "reference", lambda net, x, *a: (heads, BOX))
    check = N.check
    monkeypatch.setattr(N, "check", lambda ref, got, *a: check(ref, heads, *a))
    crops = [np.full((32, 64, 3), k, np.uint8) for k in (1, 2, 3, 4, 5, 6)]
    for c in crops:
        c[0, 0] = 0
    f.run(crops)
    state = f.status["32x64"]
    assert state["moved"] == 4 and sum(state["recent"]) == 2 and state["with_robots"] == 3
    capsys.readouterr()


@pytest.mark.parametrize("wrong", [NONE, BOX - np.float32([0, 0, 0, 0, 0, 1, 0, 0]), SHIFT + np.float32([12, 0, 12, 0, 0, 0, 12, 0]), BOX + np.float32([0, 0, 0, 0, 0, 0, 20, 0]),
                                   np.r_[BOX, BOX + np.float32([200, 0, 200, 0, 0, 0, 200, 0])]], ids=["lost", "colour", "place", "bumper point", "extra"])
def test_another_robot_turns_it_off_at_once(monkeypatch, capsys, wrong):
    two = np.r_[BOX, BOX + np.float32([0, 90, 0, 90, 0, 0, 0, 90])]
    for a, b in ((wrong, BOX), (BOX, wrong), (two[:1], two)):       # one of two robots lost is enough
        with pytest.raises(ValueError, match="strong finder boxes") as e:
            N.check([np.zeros((2, 2, 2), np.float32)] * 9, [np.zeros((2, 2, 2), np.float32)] * 9, b, a)
        assert not isinstance(e.value, N.Moved)
    d, state = scripted(monkeypatch, [(BOX, BOX)] * 4 + [(BOX, BOX)] * 995 + [(wrong, BOX)])
    assert "disagree" in d.settings["neural_engine"]["refused"] and d.neural is None
    capsys.readouterr()
