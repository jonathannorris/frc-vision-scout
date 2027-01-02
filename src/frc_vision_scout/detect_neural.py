"""Opt-in Mac robot finder. One picture per Core ML call, even inside a larger detector batch.

Keep the ordinary YOLO instance untouched. A program that loads and produces plausible boxes can still
be wrong on the Neural Engine. Compare against a separate CPU copy before trusting each loaded program.
"""
from __future__ import annotations

import hashlib
import json
import os
import platform
import tempfile
from contextlib import contextmanager
from copy import deepcopy
from pathlib import Path

import numpy as np

STRIDES = (8, 16, 32)
CHANNELS = (64, 2, 3)  # YOLO11 pose: 4 x 16 bins, two alliances, one point with visibility
FORMAT = 1
CHECK = 3          # pictures compared at the load, and then pictures with robots
LOOK_FOR = 30      # until those are found: every picture with a strong box, and every 30th without one
LATER = 1000       # afterwards every 1,000th picture
GIVE_UP, RECENT = 3, 20      # so many of the last 20 comparisons with a moved box (Moved): the program is not trusted. Half precision moves one
#                              edge by 9 to 12 pixels in some 200 pictures


class Moved(ValueError):
    """A picture with the same robots, but a strong box lies a little elsewhere, or a box hardly strong is only in one of the two."""


def digest(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def specification(sha, h, w, versions):
    return dict(format=FORMAT, weights=sha, input=[1, 3, h, w], versions=versions)


def cache_key(spec):
    return hashlib.sha256(json.dumps(spec, sort_keys=True).encode()).hexdigest()


def checksums(folder):
    if not folder.is_dir() or folder.is_symlink():
        raise ValueError("missing or invalid compiled directory")
    files = {}
    for p in folder.rglob("*"):
        if p.is_symlink():
            raise ValueError("unexpected link in compiled directory")
        if p.is_file():
            files[str(p.relative_to(folder))] = digest(p)
    if not files:
        raise ValueError("empty compiled directory")
    return files


def cached(root, spec, build):
    """Publish by directory rename. Verify the whole bundle on a cache hit, including its weights."""
    root.mkdir(parents=True, exist_ok=True)
    target = root / cache_key(spec)
    name = "finder.mlmodelc"
    if not target.exists():
        with tempfile.TemporaryDirectory(dir=root) as tmp:
            stage = Path(tmp) / "entry"
            stage.mkdir()
            build(stage / name)
            manifest = dict(spec=spec, files=checksums(stage / name))
            (stage / "build.json").write_text(json.dumps(manifest, indent=2))
            try:
                stage.rename(target)
            except OSError:
                if not target.is_dir():  # a simultaneous builder can win
                    raise
    if target.is_symlink() or (target / "build.json").is_symlink():
        raise ValueError("invalid cache entry")
    have = json.loads((target / "build.json").read_text())
    if have != dict(spec=spec, files=checksums(target / name)):
        raise ValueError("cached finder has the wrong settings or checksum")
    return target / name


@contextmanager
def scalar_casts(ops):
    """coremltools 9 calls int() on one-element arrays, which NumPy 2.4 and later refuse. Only while converting."""
    original = ops._cast

    def cast(context, node, dtype, dtype_name):
        x = ops._get_inputs(context, node, expected=1)[0]
        value = x.val if x.can_be_folded_to_const() else None
        if isinstance(value, np.ndarray) and value.size == 1:
            return context.add(ops.mb.const(val=dtype(value.item()), name=node.name), node.name)
        return original(context, node, dtype, dtype_name)

    ops._cast = cast
    try:
        yield
    finally:
        ops._cast = original


def export(ct, net, shape, dest):
    """Trace the three convolutions at each scale. Leave all decoding and suppression in FP32."""
    import torch

    class Raw(torch.nn.Module):
        def __init__(self):
            super().__init__()
            self.net = deepcopy(net)
            head = self.net.model[-1]

            def raw(features):
                return tuple(branch[i](f) for i, f in enumerate(features) for branch in (head.cv2, head.cv3, head.cv4))

            head.forward = raw

        def forward(self, x):
            return self.net(x / 255.)

    with torch.no_grad():
        trace = torch.jit.trace(Raw().eval(), torch.zeros(shape), check_trace=False)
    from coremltools.converters.mil.frontend.torch import ops

    with scalar_casts(ops):
        model = ct.convert(trace, inputs=[ct.TensorType("x", shape=shape, dtype=np.float16)],
                           outputs=[ct.TensorType(f"o{i}", dtype=np.float16) for i in range(9)],
                           minimum_deployment_target=ct.target.macOS15, compute_precision=ct.precision.FLOAT16,
                           compute_units=ct.ComputeUnit.CPU_ONLY, skip_model_load=True)
    package = dest.parent.parent / "finder.mlpackage"
    model.save(str(package))
    ct.models.utils.compile_model(str(package), str(dest))


def picture(crop):
    """Ultralytics' centred stride padding at native width, then BGR to RGB. Keep 0..255."""
    pad = -len(crop) % 32
    if pad:
        crop = np.pad(crop, ((pad // 2, pad - pad // 2), (0, 0), (0, 0)), constant_values=114)
    return np.ascontiguousarray(crop[None, :, :, ::-1].transpose(0, 3, 1, 2), dtype=np.float16)


def predict(model, x):
    h, w = x.shape[-2:]
    outputs = model.predict({"x": x})
    heads = []
    for i in range(9):
        y = outputs[f"o{i}"]
        s = STRIDES[i // 3]
        if y.shape != (1, CHANNELS[i % 3], h // s, w // s) or y.dtype not in (np.float16, np.float32) or not np.isfinite(y).all():
            raise ValueError(f"invalid finder output o{i} ({y.shape}, {y.dtype}, expected finite float16 or float32)")  # the type depends on coremltools
        heads.append(y[0])
    return heads


def clip(rows, h, w):
    rows[:, [0, 2, 6]] = rows[:, [0, 2, 6]].clip(0, w)
    rows[:, [1, 3, 7]] = (rows[:, [1, 3, 7]] - (-h % 32) // 2).clip(0, h)
    return rows


def decode(heads, h, w, conf, iou):
    """Only decode cells above the threshold. Rows are in detect._batch_once order."""
    parts = []
    for level, stride in enumerate(STRIDES):
        bins, logits, points = heads[3 * level:3 * level + 3]
        scores = 1 / (1 + np.exp(-logits.astype(np.float32).clip(-80, 80)))
        y, x = np.nonzero(scores.max(0) > conf)
        if not len(x):
            continue
        classes = scores[:, y, x]
        d = bins[:, y, x].astype(np.float32).reshape(4, 16, -1)
        d = np.exp(d - d.max(1, keepdims=True))
        l, t, r, b = (d * np.arange(16, dtype=np.float32)[None, :, None]).sum(1) / d.sum(1)
        px, py = points[:2, y, x].astype(np.float32)
        ax, ay = x + .5, y + .5
        parts.append(np.column_stack(((ax - l) * stride, (ay - t) * stride, (ax + r) * stride, (ay + b) * stride,
                                      classes.max(0), classes.argmax(0), (2 * px + x) * stride, (2 * py + y) * stride)))
    if not parts:
        return np.empty((0, 8), np.float32)
    rows = np.concatenate(parts).astype(np.float32)
    return clip(suppress(rows, iou), h, w)


def suppress(rows, iou):
    import torch
    from torchvision.ops import batched_nms

    boxes = torch.from_numpy(rows)
    keep = batched_nms(boxes[:, :4], boxes[:, 4], boxes[:, 5].long(), iou)[:300]
    return rows[keep.numpy()]


def reference(net, x, h, w, conf, iou):
    """The normal PyTorch model, including its own decoder. Split its raw outputs back into scales."""
    import torch
    from ultralytics.utils.nms import non_max_suppression

    with torch.inference_mode():
        pred, raw = net(torch.from_numpy(x).float() / 255.)
        rows = non_max_suppression(pred, conf, iou, nc=2)[0][:, :8].numpy().copy()
        start, heads = 0, []
        for stride in STRIDES:
            ny, nx = x.shape[2] // stride, w // stride
            end = start + ny * nx
            for key in ("boxes", "scores", "kpts"):
                heads.append(raw[key][0, :, start:end].numpy().reshape(-1, ny, nx))
            start = end
    return heads, clip(rows, h, w)


def check(ref, got, expected, rows):
    """Worst per-head median on a single frame. Also reject missing, extra or displaced strong detections; Moved for a small shift."""
    if len(ref) != 9 or len(got) != 9:
        raise ValueError("wrong number of finder outputs")
    worst = 0.
    for i, (a, b) in enumerate(zip(ref, got)):
        if a.shape != b.shape or not np.isfinite(a).all() or not np.isfinite(b).all():
            raise ValueError(f"bad shape or nonfinite values in o{i}")
        error = float(np.median(np.abs(a - b)))
        if error > .2:
            raise ValueError(f"o{i} median error {error:.3g} against PyTorch")
        worst = max(error, worst)
    moved = False
    for left, right in ((expected, rows), (rows, expected)):
        free, rest = np.ones(len(right), bool), []
        for r in left[left[:, 4] >= .3]:
            near = free & (right[:, 5] == r[5]) & (abs(right[:, 4] - r[4]) <= .15)
            near &= np.max(abs(right[:, [0, 1, 2, 3, 6, 7]] - r[[0, 1, 2, 3, 6, 7]]), axis=1) <= 8
            if near.any():
                free[min(np.flatnonzero(near), key=lambda j: abs(right[j, 4] - r[4]))] = False
            else:
                rest.append(r)
        for r in rest:      # after the others, so that none takes another robot's box
            near = free & same_robot(r, right)
            if near.any():
                free[near.argmax()] = False
            elif r[4] >= .4:
                raise ValueError("strong finder boxes or bumper points disagree with PyTorch")
        moved |= bool(rest)
    if moved:
        raise Moved("strong finder boxes moved a little against PyTorch, too often")
    return worst


def same_robot(r, rows):
    """Boxes of the same colour and confidence that cover the same place, the bumper point within a fifth of the width (8 to 16 pixels)."""
    side = np.minimum(rows[:, 2:4], r[2:4]) - np.maximum(rows[:, :2], r[:2])
    both = np.prod(np.maximum(side, 0), axis=1)
    area = np.prod(rows[:, 2:4] - rows[:, :2], axis=1) + np.prod(r[2:4] - r[:2])
    return (rows[:, 5] == r[5]) & (abs(rows[:, 4] - r[4]) <= .15) & (both >= .8 * (area - both)) & (np.max(abs(rows[:, 6:8] - r[6:8]), axis=1) <= np.clip(.2 * (r[2] - r[0]), 8, 16))


class Finder:
    def __init__(self, model, weights, sha, root, conf, iou, status):
        import coremltools as ct
        import torch
        import ultralytics

        if digest(weights) != sha:
            raise ValueError("finder weights changed during loading")
        self.net = deepcopy(model).cpu().float().fuse(verbose=False).eval().requires_grad_(False)
        head = self.net.model[-1]
        if (head.nc, head.reg_max, list(head.kpt_shape), tuple(head.stride.tolist())) != (2, 16, [1, 3], STRIDES):
            raise ValueError("unsupported pose head")
        self.versions = dict(coremltools=ct.__version__, torch=str(torch.__version__), ultralytics=ultralytics.__version__,
                             numpy=np.__version__, macos=platform.mac_ver()[0], machine=platform.machine())
        self.ct, self.sha, self.root = ct, sha, Path(os.environ.get("FRC_NEURAL_CACHE") or root)
        self.conf, self.iou, self.status = conf, iou, status
        self.models, self.samples = {}, {}

    def load(self, h, w, examples):
        spec = specification(self.sha, h + (-h % 32), w, self.versions)
        path = cached(self.root, spec, lambda dest: export(self.ct, self.net, spec["input"], dest))
        model = self.ct.models.CompiledMLModel(str(path), compute_units=self.ct.ComputeUnit.CPU_AND_NE)
        state = dict(key=path.parent.name, checked=0, with_robots=0, moved=0, worst_median=0., pictures=0)
        for crop in examples:
            x = picture(crop)
            got = predict(model, x)
            self.compare(state, x, got, decode(got, h, w, self.conf, self.iou), h, w)
        worst = state["worst_median"]
        self.status[f"{h}x{w}"] = state
        print(f"detector: Core ML CPU_AND_NE {h}x{w} batch 1 checked on {len(examples)} pictures, worst median {worst:.4f}", flush=True)
        return model

    def compare(self, state, x, got, rows, h, w):
        """One picture against PyTorch on the processor; raises when they disagree, or when boxes moved a little in GIVE_UP of the last RECENT."""
        ref, expected = reference(self.net, x, h, w, self.conf, self.iou)
        state["checked"] += 1
        state["recent"] = state.get("recent", [])[1 - RECENT:] + [0]
        try:
            state["worst_median"] = max(state["worst_median"], check(ref, got, expected, rows))
        except Moved:
            state["moved"] += 1
            state["recent"][-1] = 1
            if sum(state["recent"]) >= GIVE_UP:
                raise
            return
        state["with_robots"] += bool((expected[:, 4] >= .3).any())

    def due(self, state, rows):
        """The first pictures of a video often show no robot, so the check at the load may have compared no box at all."""
        n = state["pictures"]
        if state.get("recent", [0])[-1]:       # boxes had moved in the last one: compare on until one agrees
            return True
        if state["with_robots"] < CHECK:
            return bool((rows[:, 4] >= .3).any()) or n % LOOK_FOR == 0
        return n % LATER == 0

    def run(self, crops):
        h, w = size = crops[0].shape[:2]
        if w % 32 or any(c.shape != (h, w, 3) or c.dtype != np.uint8 for c in crops):
            raise ValueError("expected equal-sized uint8 BGR pictures at native width")
        known = ()          # pictures of this batch that were compared at the load
        if size not in self.models:
            samples = self.samples.setdefault(size, [])
            for c in crops:
                if np.ptp(c[::8, ::8], axis=(0, 1)).any():
                    samples.append(c.copy())
                if len(samples) == CHECK:
                    break
            if len(samples) < CHECK:
                return None  # use PyTorch until there are enough real pictures, even for single-picture callers
            known = self.samples.pop(size)
            self.models[size] = self.load(h, w, known)
        state, out = self.status[f"{h}x{w}"], []
        for c in crops:
            x = picture(c)
            got = predict(self.models[size], x)
            rows = decode(got, h, w, self.conf, self.iou)
            state["pictures"] += 1
            if self.due(state, rows) and not any(np.array_equal(c, k) for k in known):
                self.compare(state, x, got, rows, h, w)
            out.append(rows)
        return out
