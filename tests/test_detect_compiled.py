"""The compiled network of detect_compiled.py: off without its switch, the PyTorch network whenever something is missing, and the same answers as the PyTorch head from the same
raw numbers. No card and no MIGraphX: a stand-in for its bindings runs the network's convolutions in PyTorch on the processor; what is tested is the real wrapper around it."""
import ctypes
import json
import shutil
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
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


VERSION, ARCH = "2.17.0+rocm10.0.0", "gfx1201"
KERNELS = "main:@9 = gpu::code_object[symbol=mlir_dot0_softmax](main:@7,main:@8) -> half_type, {16, 4, 840, 840}"
CTYPE = {"half_type": np.float16, "float_type": np.float32}


class _Shape:
    def __init__(self, kind, lens):
        self.kind, self.size = kind, list(lens)

    def type_string(self):
        return self.kind

    def lens(self):
        return self.size

    def strides(self):
        return [int(np.prod(self.size[i + 1:])) for i in range(len(self.size))]


class _Loaded:
    """MIGraphX's side of a loaded program: it sees nothing of PyTorch but the addresses it was given. The numbers come from the network in PyTorch."""

    def __init__(self, net, size=(H, W), text=KERNELS, kind="half_type", out="main:#output_0", cells=None):
        self.net, self.text, self.batches, self.streams = net, text, [], []
        cells = cells or sum((size[0] // int(s)) * (size[1] // int(s)) for s in net.model[-1].stride)
        self.shapes = {"x": _Shape(kind, (C.BATCH, 3, *size)), out: _Shape("half_type", (C.BATCH, 4 * net.model[-1].reg_max + 2 + 3, cells))}

    def __str__(self):
        return self.text

    def get_parameter_shapes(self):
        return self.shapes

    def run_async(self, args, stream, kind):
        mem = {k: np.ctypeslib.as_array((ctypes.c_uint8 * (int(np.prod(s.lens())) * np.dtype(CTYPE[s.type_string()]).itemsize)).from_address(at)).view(CTYPE[s.type_string()]).reshape(s.lens())
               for k, (s, at) in args.items()}
        out, = set(mem) - {"x"}
        x = torch.from_numpy(mem["x"].astype(np.float32))
        self.batches.append(mem["x"].copy())
        self.streams.append((stream, kind))
        head, kept = self.net.model[-1], []
        hook = head.register_forward_pre_hook(lambda _m, a: kept.append(list(a[0])))
        self.net(x)
        hook.remove()
        p = head.forward_head(kept[0], **head.one2many)
        mem[out][:] = torch.cat((p["boxes"], p["scores"], p["kpts"]), 1).numpy().astype(np.float16)


class _MIGraphX:
    """The bindings detect_compiled uses. load() needs the file it is given; saved: what a build writes."""

    __version__ = VERSION
    compile_modes = SimpleNamespace(eager=0, balanced=1, max=2)

    def __init__(self, prog):
        self.prog, self.loads, self.saved = prog, [], b"program"

    def load(self, f):
        self.loads.append(Path(f).read_bytes())
        return self.prog

    argument_from_pointer = staticmethod(lambda shape, at: (shape, at))
    get_target = staticmethod(lambda name: name)

    def parse_onnx(self, f):
        self.prog.compile = lambda *a, **k: None
        return self.prog

    def save(self, p, f):
        Path(f).write_bytes(self.saved)


def _put(where, det, size=(H, W), body=b"program", sha=None, **other):
    """A program folder as build() leaves it."""
    sha = sha or C.digest(det.weights)
    d = where / C.program_name(det.weights.stem, C.digest(det.weights), *size, VERSION, ARCH)
    d.mkdir()
    (d / "program.mxr").write_bytes(body)
    (d / "build.json").write_text(json.dumps({**C.build_data(sha, *size, VERSION, ARCH), "program_sha256": C.digest(d / "program.mxr"), **other}))
    return d


@pytest.fixture
def made(net, tmp_path, monkeypatch):
    """(detector, MIGraphX's stand-in, folder of its program); the real Compiled and Program, with PyTorch's memory on the processor."""
    det, mgx = _det(net, tmp_path), _MIGraphX(_Loaded(net))
    monkeypatch.setattr(C, "library", lambda where: mgx)
    monkeypatch.setattr(C, "card", lambda *a: ARCH)
    monkeypatch.setattr(torch.cuda, "current_stream", lambda *a: SimpleNamespace(cuda_stream=77))
    return det, mgx, _put(tmp_path, det)


def _refused(det, where, capsys, words):
    """PyTorch does it, with the numbers it always gives, and one line says why."""
    pictures = [np.random.default_rng(k).integers(0, 255, (H, W, 3), np.uint8) for k in range(2)]
    det.compiled = None
    want, _ = det._batch_once(pictures)
    det.compiled = c = C.Compiled(det, where)
    for _ in range(2):
        got, _ = det._batch_once(pictures)
        assert all(np.array_equal(a, b) for a, b in zip(want, got, strict=True)) and not c.used
    said = [x for x in capsys.readouterr().out.splitlines() if "the PyTorch network is used" in x]
    assert len(said) == 1 and all(w in said[0] for w in words), said
    return c


@pytest.mark.parametrize("v,on", [("", False), ("0", False), ("off", False), ("/data/programs", True)])
def test_off_without_a_folder(monkeypatch, v, on):
    monkeypatch.setenv(C.ENV, v)
    assert (C.folder() is not None) == on
    monkeypatch.delenv(C.ENV)
    assert C.folder() is None


def test_the_same_numbers_as_the_network_in_pytorch(made, net, tmp_path):
    """Through the real Program: a short batch is filled up with its last picture, the stream is PyTorch's own, and the numbers are the network's (FP16 in between). Before the
    double boxes are removed: with a network that has learnt nothing, which of two equal boxes stays hangs on the last digit."""
    d, mgx, _ = made
    c = C.Compiled(d, tmp_path)
    x = torch.rand(5, 3, H, W, generator=torch.Generator().manual_seed(1))
    with torch.inference_mode():
        assert c.ready(H, W, 5)
        a, b = net(x)[0], c.run(x)
    assert a.shape == b.shape and torch.allclose(a[:, 4:6], b[:, 4:6], atol=2e-3) and torch.allclose(a[:, :4], b[:, :4], atol=.2)
    sent = mgx.prog.batches[0]
    assert np.array_equal(sent[:5], x.numpy().astype(np.float16)) and all(np.array_equal(sent[k], sent[4]) for k in range(5, C.BATCH))
    assert mgx.prog.streams == [(77, "ihipStream_t")] and mgx.loads == [b"program"] and c.used == {(H, W)} and not c.refused


def test_the_detector_uses_it(made, tmp_path):
    d, mgx, _ = made
    d.compiled = C.Compiled(d, tmp_path)
    out, fine = d._batch_once([np.zeros((H, W, 3), np.uint8)] * 5)
    assert fine and len(out) == 5 and len(mgx.prog.batches) == 1 and d.compiled.used == {(H, W)}


def test_a_program_of_other_weights_under_the_right_name(made, tmp_path, capsys):
    """Astra's case of 27 Dec 2026: the shapes fit, the numbers are finite and the same each time, and all wrong."""
    d, mgx, f = made
    shutil.rmtree(f)
    _put(tmp_path, d, sha="0" * 64)
    c = _refused(d, tmp_path, capsys, ["refused", "weights_sha256"])
    assert not mgx.loads and "weights_sha256" in c.refused[f"{H}x{W}"]


@pytest.mark.parametrize("k,v", [("height", 32), ("width", 1920), ("batch", 8), ("migraphx", "2.17.0+rocm10.1.0"), ("card", "gfx1200"), ("format", 1), ("weights_sha256", None)])
def test_build_data_that_does_not_fit(made, tmp_path, capsys, k, v):
    d, mgx, f = made
    b = json.loads((f / "build.json").read_text())
    (f / "build.json").write_text(json.dumps({**b, k: v}))
    _refused(d, tmp_path, capsys, ["refused", k])
    assert not mgx.loads


@pytest.mark.parametrize("what,word", [("changed", "checksum"), ("cut", "checksum"), ("no program", "FileNotFoundError"), ("no data", "FileNotFoundError"), ("no json", "JSONDecodeError"),
                                       ("a list", "AttributeError"), ("no checksum", "KeyError")])
def test_a_damaged_program(made, tmp_path, capsys, what, word):
    d, mgx, f = made
    b = json.loads((f / "build.json").read_text())
    {"changed": lambda: (f / "program.mxr").write_bytes(b"pr0gram"), "cut": lambda: (f / "program.mxr").write_bytes(b"prog"), "no program": (f / "program.mxr").unlink,
     "no data": (f / "build.json").unlink, "no json": lambda: (f / "build.json").write_text("{"), "a list": lambda: (f / "build.json").write_text("[]"),
     "no checksum": lambda: (f / "build.json").write_text(json.dumps({k: v for k, v in b.items() if k != "program_sha256"}))}[what]()
    _refused(d, tmp_path, capsys, ["refused", word])
    assert not mgx.loads


@pytest.mark.parametrize("other,word", [(dict(text=KERNELS + "\nmain:@10 = gpu::hipblaslt_op[op=gpu::hip_gemm](main:@7)"), "hipblaslt_op"), (dict(text=""), "cannot be read"),
                                        (dict(size=(H, 2 * W)), "takes and gives"), (dict(kind="float_type"), "takes and gives"), (dict(cells=7), "takes and gives"),
                                        (dict(out="y"), "takes and gives")])
def test_a_loaded_program_is_looked_at_before_it_gets_memory(made, net, tmp_path, monkeypatch, capsys, other, word):
    d, mgx, _ = made
    mgx.prog = _Loaded(net, **other)
    given = []
    monkeypatch.setattr(mgx, "argument_from_pointer", lambda *a: given.append(a), raising=False)
    _refused(d, tmp_path, capsys, ["cannot be used", word])
    assert mgx.loads and not given and not mgx.prog.batches


def test_weights_replaced_while_the_detector_lives(made, tmp_path, capsys):
    """Sizes met later still get programs of the weights the detector has in memory; weights replaced while it loaded them switch the programs off."""
    d, mgx, _ = made
    sha, c = C.digest(d.weights), C.Compiled(d, tmp_path, C.digest(d.weights))
    d.weights.write_bytes(b"other weights")
    _put(tmp_path, d, size=(H, 2 * W))
    assert c.sha == sha and c.ready(H, W, 16) and not c.ready(H, 2 * W, 16)
    assert f"{sha[:12]}_16x{H}x{2 * W}" in capsys.readouterr().out
    c = C.Compiled(d, tmp_path, sha)
    assert not c.ready(H, W, 16) and "was replaced while the detector loaded it" in capsys.readouterr().out


def test_program_and_stream_are_the_detectors_cards(made, tmp_path, monkeypatch):
    from contextlib import contextmanager

    d, mgx, _ = made
    now, seen = [0], []

    @contextmanager
    def device(dev):
        was, now[0] = now[0], dev.index
        yield
        now[0] = was

    c = C.Compiled(d, tmp_path)
    c.det = SimpleNamespace(dev=torch.device("cuda:1"))
    monkeypatch.setattr(torch.cuda, "device", device)
    with c.on_card():
        seen.append(now[0])
    c.det, on = d, []
    monkeypatch.setattr(c, "on_card", lambda: on.append(1) or device(torch.device("cuda:1")))
    load, run = mgx.load, mgx.prog.run_async
    monkeypatch.setattr(mgx, "load", lambda f: seen.append(now[0]) or load(f))
    monkeypatch.setattr(mgx.prog, "run_async", lambda *a: seen.append(now[0]) or run(*a))
    with torch.inference_mode():
        assert c.ready(H, W, 1)
        c.run(torch.zeros(1, 3, H, W))
    assert seen == [1, 1, 1] and now == [0]


def _builds(made, tmp_path, monkeypatch, export=None):
    d, mgx, f = made
    shutil.rmtree(f)
    monkeypatch.setattr(C, "export", export or (lambda weights, h, w, out: out.write_bytes(b"onnx")))
    return d, mgx, f


def test_a_build_leaves_a_program_that_is_accepted(made, tmp_path, monkeypatch):
    d, mgx, f = _builds(made, tmp_path, monkeypatch)
    assert C.build(tmp_path, d.weights, H, W) == f and C.Compiled(d, tmp_path).ready(H, W, 16)
    assert sorted(p.name for p in f.iterdir()) == ["build.json", "program.mxr"] and not list(tmp_path.glob(".build-*"))
    mgx.saved = b"another"                                  # there already: not made again; damaged: made again
    assert C.build(tmp_path, d.weights, H, W) == f and (f / "program.mxr").read_bytes() == b"program"
    (f / "program.mxr").write_bytes(b"dam")
    assert C.build(tmp_path, d.weights, H, W) == f and (f / "program.mxr").read_bytes() == b"another" and C.Compiled(d, tmp_path).ready(H, W, 16)


def test_two_builders_at_once(made, tmp_path, monkeypatch):
    """Each writes in its own folder; at no moment is there a program that does not pass, and the second one keeps the first one's."""
    meet, seen = threading.Barrier(2, timeout=20), []

    def export(weights, h, w, out):
        assert not out.exists()
        out.write_bytes(b"onnx")
        seen.append(out)
        meet.wait()

    d, mgx, f = _builds(made, tmp_path, monkeypatch, export)
    half, plain = threading.Barrier(2, timeout=20), mgx.save

    def save(p, out):
        Path(out).write_bytes(b"pro")
        half.wait()
        assert not f.exists() or C.unfit(f, C.build_data(C.digest(d.weights), H, W, VERSION, ARCH)) is None
        plain(p, out)

    monkeypatch.setattr(mgx, "save", save)
    with ThreadPoolExecutor(2) as pool:
        got = [j.result() for j in [pool.submit(C.build, tmp_path, d.weights, H, W) for _ in range(2)]]
    assert got == [f, f] and len(set(seen)) == 2 and C.Compiled(d, tmp_path).ready(H, W, 16) and not list(tmp_path.glob(".build-*"))


def test_a_build_that_fails_leaves_nothing(made, net, tmp_path, monkeypatch):
    d, mgx, f = _builds(made, tmp_path, monkeypatch)
    mgx.prog.text = KERNELS + " gpu::gemm[alpha=1](main:@8)"
    with pytest.raises(ValueError, match="gpu::gemm"):
        C.build(tmp_path, d.weights, H, W)
    monkeypatch.setattr(C, "export", lambda weights, *a: Path(weights).write_bytes(b"new"))
    mgx.prog.text = KERNELS
    with pytest.raises(RuntimeError, match="replaced during the build"):
        C.build(tmp_path, d.weights, H, W)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["robot_pose.pt"]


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


def test_a_size_without_a_program_is_said_once(made, tmp_path, capsys):
    c = C.Compiled(made[0], tmp_path)
    assert not c.ready(H, 2 * W, 16) and not c.ready(H, 2 * W, 16)
    assert capsys.readouterr().out.count("no compiled program") == 1 and list(c.refused) == [f"{H}x{2 * W}"]


def test_no_room_on_the_card(made, tmp_path, monkeypatch, capsys):
    def full(*a, **k):
        raise RuntimeError("out of memory")

    monkeypatch.setattr(C, "Program", full)
    _refused(made[0], tmp_path, capsys, ["cannot be used", "out of memory"])


def test_larger_batches_stay_in_pytorch(made, tmp_path):
    c = C.Compiled(made[0], tmp_path)
    assert c.ready(H, W, C.BATCH) and not c.ready(H, W, C.BATCH + 1)


def test_the_name_says_everything_the_program_depends_on():
    sha = "ab" * 32
    n = C.program_name("robot_pose", sha, 448, 1920, VERSION, ARCH)
    assert n.startswith("robot_pose-abababababab_16x448x1920_gfx1201_migraphx2.17.0+rocm10.0.0")
    others = [("robot_pose", "cd" * 32, 448, 1920, VERSION, ARCH), ("robot_pose", sha, 480, 1920, VERSION, ARCH), ("robot_pose", sha, 448, 1920, "2.17.0+rocm10.1.0", ARCH),
              ("robot_pose", sha, 448, 1920, VERSION, "gfx90a:sramecc+:xnack-"), ("robot_pose", sha, 448, 1920, VERSION, "gfx90a:sramecc+:xnack+")]
    assert len({n, *(C.program_name(*o) for o in others)}) == 6 and not any(set(C.program_name(*o)) & set("/: ") for o in others)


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


def test_a_number_that_is_none_is_computed_again(made, tmp_path, monkeypatch):
    """The guard of the detector (test_detect_twice.py) stands behind the compiled network as well."""
    d, mgx, _ = made
    run, broken = mgx.prog.run_async, [True]

    def once_wrong(args, *a):
        run(args, *a)
        if broken and broken.pop():
            shape, at = next(v for k, v in args.items() if k != "x")
            np.ctypeslib.as_array((ctypes.c_uint16 * 1).from_address(at)).view(np.float16)[0] = np.nan

    monkeypatch.delenv("FRC_DETECT_FILL", raising=False)
    monkeypatch.setattr(mgx.prog, "run_async", once_wrong)
    d.compiled = C.Compiled(d, tmp_path)
    out = d._detect_batch_fast([np.zeros((H, W, 3), np.uint8)] * 2)
    assert len(out) == 2 and d.computed_again == 1 and len(mgx.prog.batches) == 2


def test_the_views_sizes_are_in_the_list():
    from frc_vision_scout.layout import COMPOSITES
    from frc_vision_scout.views import layout_views

    lay = layout_views(COMPOSITES["cmp2026"])
    assert (lay["pad"], 1920) in C.SIZES["robot_pose_cmp2026"]
    assert (288, 1920) in C.SIZES["robot_pose"]        # field band of 2026oncmp2: without its program the whole event took the PyTorch path (27 Dec 2026)
    assert all(h % 32 == 0 and w % 32 == 0 for v in C.SIZES.values() for h, w in v)


def test_calls_of_the_matrix_libraries_are_seen():
    own = "main:@9 = gpu::code_object[symbol=mlir_dot0_softmax](main:@7,main:@8) -> half_type, {16, 4, 840, 840}"
    assert C.blas_steps(own) == []
    assert C.blas_steps(own + "\nmain:@10 = gpu::hipblaslt_op[op=gpu::hip_gemm](main:@7)\nmain:@11 = gpu::gemm[alpha=1](main:@8)") == ["gpu::gemm", "gpu::hip_gemm", "gpu::hipblaslt_op"]
