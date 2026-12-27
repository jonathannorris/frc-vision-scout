"""The robot detector's network as a compiled MIGraphX program (AMD cards), for detect.YoloRobotDetector's fast path. Same weights, off by default.

PyTorch sends the network to an AMD card kernel by kernel and gets little out of it: 3.8 ms a picture of 448 x 1920 on the RX 9070 XT, 1.0 ms as one compiled program
(experiment 106, 26 Dec 2026). Only the convolutions run in the program, in FP16; what they give (bins of the box sides, scores, key points) is turned into boxes by the same
head code as before, in FP32. The numbers are not those of the PyTorch path to the last digit.

    FRC_DETECT_COMPILED=<folder>    use the programs in it. Unset: nothing of this module runs.
    <folder>/lib                    MIGraphX itself, when the Python in use has none: pip install --no-deps --target <folder>/lib migraphx migraphx-libs (docs/pipeline.md)
    <folder>/<name>/                one program for one weights file, picture size, card and MIGraphX version; the name says which (program_name):
        program.mxr, build.json     the program, and what it was made from with its checksum (build_data). Both are checked before it is used

A program is made once, outside a run (one to one and a half minutes for each size); without --sizes, all that the layouts use and that are not there yet:
    python -m frc_vision_scout.detect_compiled --folder <folder> --weights robot_pose.pt [--sizes 448x1920,544x1920]
It needs the package onnx as well (in <folder>/lib or the Python in use).

Whatever is missing (the package, a program for the size, room on the card for it) or does not fit (another weights file, card or version, a damaged file, a program that calls
hipBLASLt or rocBLAS) is said once, and that size takes the PyTorch path; status.json has it as compiled_refused."""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
from contextlib import nullcontext
from pathlib import Path

ENV = "FRC_DETECT_COMPILED"
HEIGHTS = range(288, 513, 32)                       # field bands of the events so far (detect.band_rows); 288: Ontario's Technology Division, 2026oncmp2
SIZES = {"robot_pose": [*((h, 1920) for h in HEIGHTS), (544, 1920), (288, 960)],    # ... the views below the field picture: whole, and at half size (Ontario)
         "robot_pose_cmp2026": [(h, 1920) for h in HEIGHTS]}                        # ... Houston's and California's views are 384 high as well
BATCH = 16          # pictures a program takes; a shorter batch is filled up on the card
FORMAT = 2          # of what the program gives and of build.json; to be raised when export() or build_data() changes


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
    """The card a program is made for, with its features: gfx1201, or gfx90a:sramecc+:xnack-."""
    return str(torch.cuda.get_device_properties(dev or 0).gcnArchName)


def digest(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def program_name(stem: str, weights_sha: str, h: int, w: int, version: str, arch: str) -> str:
    """The folder of one program. The weights count by content: a new robot_pose.pt never meets a program of the old one. Version and card count in full."""
    return re.sub(r"[^\w.+-]", "_", f"{stem}-{weights_sha[:12]}_{BATCH}x{h}x{w}_{arch}_migraphx{version}_v{FORMAT}")


def shapes(prog) -> dict:
    """What a program takes and gives: {name: [type, size]}."""
    return {k: [s.type_string(), [int(n) for n in s.lens()]] for k, s in prog.get_parameter_shapes().items()}


def build_data(weights_sha: str, h: int, w: int, version: str, arch: str) -> dict:
    """What a program depends on. build.json has this, "program_sha256" and "shapes"."""
    return {"format": FORMAT, "weights_sha256": weights_sha, "batch": BATCH, "height": h, "width": w, "migraphx": version, "card": arch}


def unfit(d: Path, want: dict) -> str | None:
    """Why the program in folder d must not be used for `want` (build_data); None: it is the one that was made for it, to the byte."""
    try:
        have = json.loads((d / "build.json").read_text())
        for k, v in want.items():
            if have.get(k) != v:
                return f"made for another {k}: {have.get(k)}, not {v}"
        return None if have["program_sha256"] == digest(d / "program.mxr") else "damaged: its checksum is another one"
    except (OSError, ValueError, KeyError, AttributeError) as e:
        return f"without readable build data ({type(e).__name__}: {e})"


def blas_steps(prog) -> list[str]:
    """Steps of a program that go to hipBLASLt or rocBLAS instead of a kernel of its own. There should be none: hipBLASLt of ROCm 10.0 reads beyond the end of a matrix on
    gfx1201, FP16 included, and the card can fault (ROCm/rocm-libraries PR 8909). MIGraphX 2.17 makes its own kernels for matrix products there."""
    return sorted(set(re.findall(r"gpu::(?:hipblaslt\w*|\w*gemm\w*)", str(prog))))


def refuse_blas(prog) -> None:
    if "gpu::" not in str(prog):
        raise ValueError("its steps cannot be read, so nobody knows whether it calls hipBLASLt")
    if blas := blas_steps(prog):
        raise ValueError(f"it would call {', '.join(blas)} (see blas_steps)")


class Compiled:
    """The programs of one detector: ready(h, w) says whether there is one for a size, run(x) is the network. sha: the digest of the weights the detector has loaded. It holds
    for the detector's life: a weights file that is replaced meanwhile changes nothing here."""

    def __init__(self, det, where: Path, sha: str | None = None):
        import torch

        self.torch, self.det, self.where, self.head = torch, det, where, det.net.model[-1]
        self.programs, self.used, self.refused, self.why = {}, set(), {}, None
        self.strides = [int(s) for s in self.head.stride.tolist()]
        self.sha, self.mgx = sha or digest(det.weights), None
        try:
            if digest(det.weights) != self.sha:
                self.why = f"{det.weights} was replaced while the detector loaded it"
            else:
                self.mgx = library(where)
        except (ImportError, OSError) as e:
            self.why = f"MIGraphX cannot be loaded ({e})"
        if self.mgx is None:
            self._say(self.why)
        else:
            self.version, self.arch = str(self.mgx.__version__), card(torch, det.dev)

    @staticmethod
    def _say(what: str) -> None:
        print(f"detector: {what}; the PyTorch network is used", flush=True)

    def on_card(self):
        """MIGraphX and the stream go to PyTorch's current card: make it the detector's."""
        return self.torch.cuda.device(self.det.dev) if self.det.dev.type == "cuda" else nullcontext()

    def ready(self, h: int, w: int, n: int) -> bool:
        if self.mgx is None or n > BATCH:
            return False
        if (h, w) not in self.programs:
            self.programs[h, w] = self._load(h, w)
        return self.programs[h, w] is not None

    def expected(self, h: int, w: int) -> dict:
        """The program's sizes and types: pictures in, the head's raw numbers out."""
        out = 4 * self.head.reg_max + self.det.nc + int(self.det.kpt_shape[0]) * int(self.det.kpt_shape[1])
        return {"x": ["half_type", [BATCH, 3, h, w]], "out": ["half_type", [BATCH, out, sum((h // s) * (w // s) for s in self.strides)]]}

    def _load(self, h: int, w: int):
        d = self.where / program_name(Path(self.det.weights).stem, self.sha, h, w, self.version, self.arch)
        if not d.exists():
            why = f"no compiled program {d.name}"
        else:
            why = unfit(d, build_data(self.sha, h, w, self.version, self.arch))
            why = why and f"the compiled program {d.name} is refused: {why}"
        if why is None:
            try:
                with self.on_card():
                    prog = self.mgx.load(str(d / "program.mxr"))
                    refuse_blas(prog)
                    return Program(self.mgx, prog, self.torch, self.det.dev, self.expected(h, w))
            except Exception as e:  # noqa: BLE001 - a file of no use, or no room on the card: PyTorch does it, and the line says so
                why = f"the compiled program {d.name} cannot be used ({type(e).__name__}: {e})"
        self.refused[f"{h}x{w}"] = why
        self._say(why)
        return None

    def run(self, x):
        """x (n, 3, h, w), 0..1, n <= BATCH: what the network in PyTorch gives, (n, 4 + classes + key points, cells)."""
        n, _, h, w = x.shape
        self.used.add((h, w))
        with self.on_card():
            y = self.programs[h, w](x)[:n].float()
        nc, b = self.det.nc, 4 * self.head.reg_max
        feats = [self.torch.empty(n, 1, h // s, w // s, device=y.device) for s in self.strides]     # only their sizes count
        return self.head._inference({"boxes": y[:, :b], "scores": y[:, b:b + nc], "kpts": y[:, b + nc:], "feats": feats})


class Program:
    """One loaded program with its input and output in PyTorch's memory on the card. It is sent on PyTorch's current stream, so everything keeps its order."""

    def __init__(self, mgx, prog, torch, dev, expected: dict):
        self.prog, self.torch, self.mem, self.args = prog, torch, {}, {}
        have = shapes(prog)              # before any memory is taken or handed over
        out = [k for k in have if "output" in k]
        if set(have) != {"x", *out} or len(out) != 1 or have["x"] != expected["x"] or have[out[0]] != expected["out"]:
            raise ValueError(f"it takes and gives {have}, not {expected}")
        self.out = out[0]
        types = {"half_type": torch.float16, "float_type": torch.float32}
        for k, s in prog.get_parameter_shapes().items():
            t = torch.zeros(s.lens(), dtype=types[s.type_string()], device=dev)
            if list(s.strides()) != list(t.stride()):
                raise ValueError(f"{k} is not laid out in the usual order")
            self.mem[k], self.args[k] = t, mgx.argument_from_pointer(s, t.data_ptr())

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
    """The folder of the program; made unless a good one is there. Everything is written in a folder of its own and then renamed, so nobody sees half a program and two
    builders at once do not meet: the first one done wins."""
    import torch

    if mode != "eager":         # which kernel won, for the next size; eager would write down its untried first proposals
        os.environ.setdefault("MIGRAPHX_PROBLEM_CACHE", str(where / "problems.json"))
    mgx = library(where)
    sha, version, arch = digest(weights), str(mgx.__version__), card(torch)
    d, want = where / program_name(Path(weights).stem, sha, h, w, version, arch), build_data(sha, h, w, version, arch)
    if d.exists() and unfit(d, want) is None:
        return d
    tmp = Path(tempfile.mkdtemp(prefix=".build-", dir=where))
    try:
        onnx, new = tmp / "network.onnx", tmp / "new"
        new.mkdir()
        export(weights, h, w, onnx)
        if digest(weights) != sha:
            raise RuntimeError(f"{weights} was replaced during the build")
        p = mgx.parse_onnx(str(onnx))
        p.compile(mgx.get_target("gpu"), offload_copy=False, compile_mode=getattr(mgx.compile_modes, mode))
        refuse_blas(p)
        mgx.save(p, str(new / "program.mxr"))
        (new / "build.json").write_text(json.dumps({**want, "program_sha256": digest(new / "program.mxr"), "shapes": shapes(p), "mode": mode}, indent=1))
        if d.exists() and unfit(d, want) is not None:       # damaged: out of the way
            d.rename(tmp / "old")
        try:
            new.rename(d)
        except OSError:                                     # another builder was first
            if unfit(d, want) is not None:
                raise
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return d


def main():
    import argparse
    import time

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--folder", type=Path, default=folder())
    ap.add_argument("--weights", type=Path, required=True)
    ap.add_argument("--sizes", help="heights x widths of the pictures, separated by commas (default: all the layouts use)")
    ap.add_argument("--mode", default="eager", choices=["eager", "balanced", "max"], help="how long MIGraphX looks for the best kernels: eager (default) takes "
                    "its first proposal, one to one and a half minutes a size; balanced times the proposals on the card, about nine minutes a size for a sixth less time in the network")
    a = ap.parse_args()
    if a.folder is None:
        ap.error(f"--folder or {ENV}")
    a.folder.mkdir(parents=True, exist_ok=True)
    for h, w in [tuple(map(int, s.split("x"))) for s in a.sizes.split(",")] if a.sizes else SIZES.get(a.weights.stem, SIZES["robot_pose"]):
        t = time.time()
        f = build(a.folder, a.weights, h, w, a.mode)
        print(f"{f.name}: {(f / 'program.mxr').stat().st_size / 1e6:.0f} MB, {time.time() - t:.0f} s", flush=True)


if __name__ == "__main__":
    main()
