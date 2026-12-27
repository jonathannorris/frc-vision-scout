"""The compiled network of detect_compiled.py: off without its switch, the PyTorch network whenever something is missing, and the same answers as the PyTorch head from the same
raw numbers. No card and no MIGraphX: a stand-in program runs the network's convolutions in PyTorch on the processor."""
from types import SimpleNamespace

import numpy as np
import pytest

torch = pytest.importorskip("torch")
pytest.importorskip("ultralytics")

from frc_vision_scout import detect, detect_compiled as C  # noqa: E402

H, W = 64, 96


@pytest.fixture(scope="module")
def net():
    from ultralytics.nn.tasks import PoseModel

    torch.manual_seed(0)
    m = PoseModel("yolo11n-pose.yaml", nc=2, data_kpt_shape=(1, 3), verbose=False).fuse().eval()
    return m


def _det(net, tmp_path):
    w = tmp_path / "robot_pose.pt"
    w.write_bytes(b"weights")
    d = detect.YoloRobotDetector.__new__(detect.YoloRobotDetector)
    d.net, d.nc, d.kpt_shape, d.dev, d.weights, d.half, d.conf, d.iou, d.fast = net, 2, (1, 3), torch.device("cpu"), w, False, 0.0, 0.5, True
    return d


class _Program:
    """What a loaded program does, in PyTorch: raw head numbers of a full batch."""

    def __init__(self, net):
        self.net, self.sizes = net, []

    def __call__(self, x):
        self.sizes.append(len(x))
        x = torch.cat((x, x[-1:].expand(C.BATCH - len(x), -1, -1, -1)))
        head, kept = self.net.model[-1], []
        hook = head.register_forward_pre_hook(lambda _m, a: kept.append(list(a[0])))
        self.net(x)
        hook.remove()
        p = head.forward_head(kept[0], **head.one2many)
        return torch.cat((p["boxes"], p["scores"], p["kpts"]), 1)


def _compiled(det, tmp_path, monkeypatch, program=None):
    monkeypatch.setattr(C, "library", lambda where: SimpleNamespace(__version__="2.17.0+rocm10.0.0", load=lambda f: f))
    monkeypatch.setattr(C, "card", lambda *a: "gfx1201")
    if program is not None:
        monkeypatch.setattr(C, "Program", lambda *a: program)
        (tmp_path / C.program_name(det.weights, H, W, "2.17.0+rocm10.0.0", "gfx1201")).write_bytes(b"program")
    return C.Compiled(det, tmp_path)


@pytest.mark.parametrize("v,on", [("", False), ("0", False), ("off", False), ("/data/programs", True)])
def test_off_without_a_folder(monkeypatch, v, on):
    monkeypatch.setenv(C.ENV, v)
    assert (C.folder() is not None) == on
    monkeypatch.delenv(C.ENV)
    assert C.folder() is None


def test_the_same_numbers_as_the_network_in_pytorch(net, tmp_path, monkeypatch):
    """Before the double boxes are removed: with a network that has learnt nothing, which of two equal boxes stays hangs on the last digit."""
    d = _det(net, tmp_path)
    p = _Program(net)
    c = _compiled(d, tmp_path, monkeypatch, p)
    x = torch.rand(5, 3, H, W, generator=torch.Generator().manual_seed(1))
    with torch.inference_mode():
        assert c.ready(H, W, 5)
        a, b = net(x)[0], c.run(x)
    assert a.shape == b.shape and torch.allclose(a, b, atol=1e-3)


def test_the_detector_uses_it(net, tmp_path, monkeypatch):
    d = _det(net, tmp_path)
    p = _Program(net)
    d.compiled = _compiled(d, tmp_path, monkeypatch, p)
    out, fine = d._batch_once([np.zeros((H, W, 3), np.uint8)] * 5)
    assert fine and len(out) == 5 and p.sizes == [5] and d.compiled.used == {(H, W)}


def test_without_the_package_pytorch_does_it(net, tmp_path, monkeypatch, capsys):
    def none(where):
        raise ImportError("No module named 'migraphx'")

    monkeypatch.setattr(C, "library", none)
    d = _det(net, tmp_path)
    pictures = [np.zeros((H, W, 3), np.uint8)] * 2
    before, _ = d._batch_once(pictures)
    d.compiled = C.Compiled(d, tmp_path)
    after, _ = d._batch_once(pictures)
    assert all(np.array_equal(a, b) for a, b in zip(before, after)) and not d.compiled.used
    assert capsys.readouterr().out.count("the PyTorch network is used") == 1


def test_a_size_without_a_program_is_said_once(net, tmp_path, monkeypatch, capsys):
    d = _det(net, tmp_path)
    c = _compiled(d, tmp_path, monkeypatch)
    assert not c.ready(H, W, 16) and not c.ready(H, W, 16)
    assert capsys.readouterr().out.count("no compiled program") == 1


def test_a_program_that_cannot_be_loaded(net, tmp_path, monkeypatch, capsys):
    d = _det(net, tmp_path)
    c = _compiled(d, tmp_path, monkeypatch, object())

    def full(*a):
        raise RuntimeError("out of memory")

    monkeypatch.setattr(C, "Program", full)
    assert not c.ready(H, W, 16) and "cannot be loaded" in capsys.readouterr().out


def test_larger_batches_stay_in_pytorch(net, tmp_path, monkeypatch):
    c = _compiled(_det(net, tmp_path), tmp_path, monkeypatch, object())
    assert c.ready(H, W, C.BATCH) and not c.ready(H, W, C.BATCH + 1)


def test_the_name_changes_with_the_weights(tmp_path):
    a = tmp_path / "robot_pose.pt"
    a.write_bytes(b"one")
    n = C.program_name(a, 448, 1920, "2.17.0+rocm10.0.0", "gfx1201")
    assert n.startswith("robot_pose-") and "16x448x1920_gfx1201_migraphx2.17.0" in n
    a.write_bytes(b"two")
    assert C.program_name(a, 448, 1920, "2.17.0+rocm10.0.0", "gfx1201") != n


def test_head_in_fp16_decodes_in_fp32():
    import copy

    from ultralytics.nn.tasks import PoseModel

    torch.manual_seed(0)
    a = PoseModel("yolo11n-pose.yaml", nc=2, data_kpt_shape=(1, 3), verbose=False).fuse().eval()
    b = copy.deepcopy(a).half()
    detect._half_head(b.model[-1])
    x = torch.rand(2, 3, H, W)
    with torch.inference_mode():
        p, q = a(x)[0], b(x.half())[0]
    assert q.dtype == torch.float32 and b.model[-1].cv2[0][0].conv.weight.dtype == torch.float16
    assert torch.allclose(p[:, 4:6], q[:, 4:6], atol=2e-2) and torch.allclose(p[:, :4], q[:, :4], atol=1.0)


def test_a_number_that_is_none_is_computed_again(net, tmp_path, monkeypatch):
    """The guard of the detector (test_detect_twice.py) stands behind the compiled network as well."""
    d, p, broken = _det(net, tmp_path), _Program(net), [True]

    def once_wrong(x):
        y = p(x)
        if broken.pop() if broken else False:
            y[0, 0, 0] = float("nan")
        return y

    monkeypatch.delenv("FRC_DETECT_FILL", raising=False)
    d.compiled = _compiled(d, tmp_path, monkeypatch, once_wrong)
    out = d._detect_batch_fast([np.zeros((H, W, 3), np.uint8)] * 2)
    assert len(out) == 2 and d.computed_again == 1 and len(p.sizes) == 2


def test_the_views_sizes_are_in_the_list():
    from frc_vision_scout.layout import COMPOSITES
    from frc_vision_scout.views import layout_views

    lay = layout_views(COMPOSITES["cmp2026"])
    assert (lay["pad"], 1920) in C.SIZES["robot_pose_cmp2026"]
    assert all(h % 32 == 0 and w % 32 == 0 for v in C.SIZES.values() for h, w in v)


def test_calls_of_the_matrix_libraries_are_seen():
    own = "main:@9 = gpu::code_object[symbol=mlir_dot0_softmax](main:@7,main:@8) -> half_type, {16, 4, 840, 840}"
    assert C.blas_steps(own) == []
    assert C.blas_steps(own + "\nmain:@10 = gpu::hipblaslt_op[op=gpu::hip_gemm](main:@7)\nmain:@11 = gpu::gemm[alpha=1](main:@8)") == ["gpu::gemm", "gpu::hip_gemm", "gpu::hipblaslt_op"]
