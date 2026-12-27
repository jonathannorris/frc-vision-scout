"""The robot detector's network as a compiled MIGraphX program (AMD cards), for detect.YoloRobotDetector's fast path. Same weights, off by default.

PyTorch sends the network to an AMD card kernel by kernel and gets little out of it: 3.8 ms a picture of 448 x 1920 on the RX 9070 XT, 1.0 ms as one compiled program
(experiment 106, 26 Dec 2026). Only the convolutions run in the program, in FP16; what they give (bins of the box sides, scores, key points) is turned into boxes by the same
head code as before, in FP32. The numbers are not those of the PyTorch path to the last digit.

    FRC_DETECT_COMPILED=<folder>    use the programs in it. Unset: nothing of this module runs.
    <folder>/lib                    MIGraphX itself, when the Python in use has none: pip install --no-deps --target <folder>/lib migraphx migraphx-libs (docs/pipeline.md)
    <folder>/<name>.mxr             one program for one weights file, picture size, card and MIGraphX version; the name says which (program_name)

A program is made once, outside a run (under a minute of the card for each size); without --sizes, all that the layouts use and that are not there yet:
    python -m frc_vision_scout.detect_compiled --folder <folder> --weights robot_pose.pt [--sizes 448x1920,544x1920]
It needs the package onnx as well (in <folder>/lib or the Python in use).

Whatever is missing (the package, a program for the size, room on the card for it) is said once, and that size takes the PyTorch path."""
from __future__ import annotations

import hashlib
import os
import re
import sys
from pathlib import Path

ENV = "FRC_DETECT_COMPILED"
HEIGHTS = range(320, 513, 32)                       # field bands detect.band_rows can give
SIZES = {"robot_pose": [*((h, 1920) for h in HEIGHTS), (544, 1920), (288, 960)],    # ... the views below the field picture: whole, and at half size (Ontario)
         "robot_pose_cmp2026": [(h, 1920) for h in HEIGHTS]}                        # ... Houston's and California's views are 384 high as well
BATCH = 16          # pictures a program takes; a shorter batch is filled up on the card
FORMAT = 1          # of what the program gives; to be raised when export() changes


def folder() -> Path | None:
    v = os.environ.get(ENV, "").strip()
    return None if v.lower() in ("", "0", "off", "false", "no") else Path(v).expanduser()


def library(where: Path):
    """The migraphx module, from the Python in use or <folder>/lib. PyTorch must be loaded first: it brings the ROCm libraries MIGraphX needs."""
    import torch  # noqa: F401

    lib = str(where / "lib")
    if lib not in sys.path:
        sys.path.append(lib)        # at the end: nothing else is taken from there
    import migraphx

    return migraphx


def card(torch, dev=None) -> str:
    return str(torch.cuda.get_device_properties(dev or 0).gcnArchName).split(":")[0]


def program_name(weights: Path, h: int, w: int, version: str, arch: str) -> str:
    """The file of one program. The weights count by content: a new robot_pose.pt never meets a program of the old one."""
    sha = hashlib.sha256(Path(weights).read_bytes()).hexdigest()[:12]
    return f"{Path(weights).stem}-{sha}_{BATCH}x{h}x{w}_{arch}_migraphx{version.split('+')[0]}_v{FORMAT}.mxr"


def blas_steps(prog) -> list[str]:
    """Steps of a program that go to hipBLASLt or rocBLAS instead of a kernel of its own. There should be none: hipBLASLt of ROCm 10.0 reads beyond the end of a matrix on
    gfx1201, FP16 included, and the card can fault (ROCm/rocm-libraries PR 8909). MIGraphX 2.17 makes its own kernels for matrix products there."""
    return sorted(set(re.findall(r"gpu::(?:hipblaslt\w*|\w*gemm\w*)", str(prog))))


class Compiled:
    """The programs of one detector: ready(h, w) says whether there is one for a size, run(x) is the network."""

    def __init__(self, det, where: Path):
        import torch

        self.torch, self.det, self.where, self.head = torch, det, where, det.net.model[-1]
        self.programs, self.used, self.why = {}, set(), None
        self.strides = [int(s) for s in self.head.stride.tolist()]
        try:
            self.mgx = library(where)
        except (ImportError, OSError) as e:
            self.mgx, self.why = None, f"MIGraphX cannot be loaded ({e})"
        if self.mgx is None:
            self._say(self.why)
        else:
            self.version, self.arch = self.mgx.__version__, card(torch, det.dev)

    @staticmethod
    def _say(what: str) -> None:
        print(f"detector: {what}; the PyTorch network is used", flush=True)

    def ready(self, h: int, w: int, n: int) -> bool:
        if self.mgx is None or n > BATCH:
            return False
        if (h, w) not in self.programs:
            self.programs[h, w] = self._load(h, w)
        return self.programs[h, w] is not None

    def _load(self, h: int, w: int):
        f = self.where / program_name(self.det.weights, h, w, self.version, self.arch)
        if not f.exists():
            self._say(f"no compiled program {f.name}")
            return None
        try:
            return Program(self.mgx, self.mgx.load(str(f)), self.torch, self.det.dev)
        except (RuntimeError, ValueError) as e:         # a file of no use, or no room on the card (torch's OutOfMemoryError is a RuntimeError)
            self._say(f"the compiled program {f.name} cannot be loaded ({e})")
            return None

    def run(self, x):
        """x (n, 3, h, w), 0..1, n <= BATCH: what the network in PyTorch gives, (n, 4 + classes + key points, cells)."""
        n, _, h, w = x.shape
        self.used.add((h, w))
        y = self.programs[h, w](x)[:n].float()
        nc, b = self.det.nc, 4 * self.head.reg_max
        feats = [self.torch.empty(n, 1, h // s, w // s, device=y.device) for s in self.strides]     # only their sizes count
        return self.head._inference({"boxes": y[:, :b], "scores": y[:, b:b + nc], "kpts": y[:, b + nc:], "feats": feats})


class Program:
    """One loaded program with its input and output in PyTorch's memory on the card. It is sent on PyTorch's current stream, so everything keeps its order."""

    def __init__(self, mgx, prog, torch, dev):
        self.prog, self.torch, self.mem, self.args = prog, torch, {}, {}
        types = {"half_type": torch.float16, "float_type": torch.float32}
        for k, s in prog.get_parameter_shapes().items():
            t = torch.zeros(s.lens(), dtype=types[s.type_string()], device=dev)
            if list(s.strides()) != list(t.stride()):
                raise ValueError(f"{k} is not laid out in the usual order")
            self.mem[k], self.args[k] = t, mgx.argument_from_pointer(s, t.data_ptr())
        out = [k for k in self.mem if "output" in k]
        if set(self.mem) != {"x", *out} or len(out) != 1:
            raise ValueError(f"not a program of detect_compiled: {sorted(self.mem)}")
        self.out = out[0]

    def __call__(self, x):
        self.mem["x"][:len(x)] = x
        if len(x) < BATCH:
            self.mem["x"][len(x):] = x[-1:]
        self.prog.run_async(self.args, self.torch.cuda.current_stream().cuda_stream, "ihipStream_t")
        return self.mem[self.out]


# ------------------------------------------------------------------------------------------------ making the programs
def export(weights: Path, h: int, w: int, out: Path) -> None:
    """The network up to the head's last convolutions as an ONNX file, FP16, on the processor."""
    import torch
    from ultralytics import YOLO

    m = YOLO(str(weights)).model.fuse().eval().half()
    head = m.model[-1]

    def raw(x):
        p = head.forward_head(list(x), **head.one2many)
        return torch.cat((p["boxes"], p["scores"], p["kpts"]), 1)

    head.forward = raw
    with torch.no_grad():
        torch.onnx.export(m, (torch.zeros(BATCH, 3, h, w, dtype=torch.float16),), str(out), input_names=["x"], output_names=["y"], opset_version=17, dynamo=False)


def build(where: Path, weights: Path, h: int, w: int, mode: str = "eager") -> Path:
    import torch

    if mode != "eager":         # which kernel won, for the next size; eager would write down its untried first proposals
        os.environ.setdefault("MIGRAPHX_PROBLEM_CACHE", str(where / "problems.json"))
    mgx = library(where)
    f = where / program_name(weights, h, w, mgx.__version__, card(torch))
    if f.exists():
        return f
    onnx = f.with_suffix(".onnx")
    export(weights, h, w, onnx)
    p = mgx.parse_onnx(str(onnx))
    p.compile(mgx.get_target("gpu"), offload_copy=False, compile_mode=getattr(mgx.compile_modes, mode))
    if blas := blas_steps(p):
        raise RuntimeError(f"the program would call {', '.join(blas)} (see blas_steps)")
    part = f.with_suffix(".part")
    mgx.save(p, str(part))
    part.replace(f)
    onnx.unlink()
    return f


def main():
    import argparse
    import time

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--folder", type=Path, default=folder())
    ap.add_argument("--weights", type=Path, required=True)
    ap.add_argument("--sizes", help="heights x widths of the pictures, separated by commas (default: all the layouts use)")
    ap.add_argument("--mode", default="eager", choices=["eager", "balanced", "max"], help="how long MIGraphX looks for the best kernels: eager (default) takes "
                    "its first proposal, under a minute a size; balanced times the proposals on the card, about nine minutes a size for a sixth less time in the network")
    a = ap.parse_args()
    if a.folder is None:
        ap.error(f"--folder or {ENV}")
    a.folder.mkdir(parents=True, exist_ok=True)
    for h, w in [tuple(map(int, s.split("x"))) for s in a.sizes.split(",")] if a.sizes else SIZES.get(a.weights.stem, SIZES["robot_pose"]):
        t = time.time()
        f = build(a.folder, a.weights, h, w, a.mode)
        print(f"{f.name}: {f.stat().st_size / 1e6:.0f} MB, {time.time() - t:.0f} s", flush=True)


if __name__ == "__main__":
    main()
