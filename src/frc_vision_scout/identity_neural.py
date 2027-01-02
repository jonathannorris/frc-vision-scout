"""Opt-in Mac photo matcher. Convert the two DINOv2 networks separately and keep PyTorch for checks and retries."""
from __future__ import annotations

import hashlib
import json
import math
import os
import platform
from copy import deepcopy
from pathlib import Path

import numpy as np
import torch
from torch.nn import functional as F

from . import detect_neural as cache

CHECK, LATER = 3, 1000
MIN_COSINE = .9995


def specification(net, name, size, versions):
    # The checkpoint leaves out frozen weights. Hash the actual loaded tensors, including the base and BN buffers.
    h = hashlib.sha256()
    for key, tensor in net.state_dict().items():
        a = tensor.contiguous().numpy()
        h.update(str((key, a.shape, a.dtype.str)).encode())
        h.update(a)
    return dict(format=1, network=name, weights=h.hexdigest(), input=[1, 3, size, size], versions=versions)


class Plain(torch.nn.Module):
    """Fix the position embeddings at 196 px. Leave unit length and mirror averaging in FP32."""
    def __init__(self, net):
        super().__init__()
        d = net.backbone.m
        e = d.embeddings
        self.patch = e.patch_embeddings.projection
        self.layers, self.norm, self.head = d.encoder.layer, d.layernorm, net.head
        pos = e.interpolate_pos_encoding(torch.zeros(1, 197, 768), 196, 196)
        self.register_buffer("cls", e.cls_token + pos[:, :1])
        self.register_buffer("pos", pos[:, 1:])

    def forward(self, x):
        x = self.patch(x).flatten(2).transpose(1, 2) + self.pos
        x = torch.cat([self.cls, x], 1)
        for layer in self.layers:
            x = layer(x)
            if isinstance(x, tuple):
                x = x[0]
        x = self.norm(x)
        x = torch.cat([x[:, 0], x[:, 1:].mean(1)], 1)
        return x if self.head is None else self.head(x)


def export(ct, net, shape, dest):
    from coremltools.converters.mil.frontend.torch import ops

    with torch.no_grad():
        trace = torch.jit.trace(Plain(net).eval(), torch.zeros(shape), check_trace=False)
    with cache.scalar_casts(ops):
        model = ct.convert(trace, inputs=[ct.TensorType("x", shape=shape, dtype=np.float16)],
                           outputs=[ct.TensorType("y", dtype=np.float16)], minimum_deployment_target=ct.target.macOS15,
                           compute_precision=ct.precision.FLOAT16, compute_units=ct.ComputeUnit.ALL, skip_model_load=True)
    package = dest.parent.parent / "matcher.mlpackage"
    model.save(str(package))
    ct.models.utils.compile_model(str(package), str(dest))


def predict(model, x, dim):
    y = model.predict({"x": x.numpy().astype(np.float16)})["y"]
    if y.shape != (1, dim) or y.dtype not in (np.float16, np.float32) or not np.isfinite(y).all() or not y.any():
        raise ValueError(f"invalid embedding ({y.shape}, {y.dtype})")
    return F.normalize(torch.from_numpy(y.astype(np.float32)), dim=1)


def averaged(e):
    a, b = e.chunk(2)
    y = F.normalize(a + b, dim=1)
    if not (y.norm(dim=1) > .99).all():
        raise ValueError("invalid mirror average")
    return y


def score_change(old, new, prototypes):
    """Compare against the same references, including MPS photos of these crops as in the event store."""
    old, new = old.half().float(), new.half().float()  # emb.npz round trip
    refs = [*old, *new, *(torch.as_tensor(p) for p in prototypes if p is not None)]
    unit = F.normalize(torch.stack(refs), dim=1)
    return float(((new - old) @ unit.T).abs().max())


def check_library(m, old, new, status):
    from . import config, identity_library as IL, identity_match as IM

    s, files = IM.settings(), IM.matcher_files()
    record = Path(files["base_library"]) / "made_from.json"
    if record.exists() and json.loads(record.read_text()).get("model_id") not in (None, files["model_id"]):
        raise ValueError("base library made with another matcher")
    lib = IL.Library(m.split("_")[0], files, as_of=m, self_max=s.self_max)
    teams = config.load_match_info(m)["teams"]
    photos = [lib.proto(int(t), al)[0] for al in ("red", "blue") for t in teams[al]]
    delta = score_change(old, new, photos)
    if not math.isfinite(delta):
        raise ValueError("nonfinite library score")
    status["max_score_change"] = delta
    if not delta <= min(.10, s.tau) / 10:
        raise ValueError(f"library score changed by {delta:.5f} against MPS")


class Network:
    def __init__(self, name, net, size):
        self.name, self.net, self.size = name, net, size
        self.dim = 256 if name == "matcher" else 1536
        self.model = self.cpu = self.refused = self.status = None
        self.pictures = 0

    def start(self, m):
        """Fresh counters and library check per match. Keep the program, check interval and any refusal."""
        self.match, self.samples = m, []
        self.status = dict(coreml=0, mps=0, checked=0)
        if self.refused:
            self.status["refused"] = self.refused
        return self.status

    @torch.inference_mode(False)
    def load(self):
        import coremltools as ct
        import transformers

        from .config import WORK_DIR

        if self.size != 196 or self.net.backbone.nreg:
            raise ValueError("expected DINOv2 base at 196 px without registers")
        self.cpu = deepcopy(self.net).cpu().float().eval().requires_grad_(False)
        versions = dict(coremltools=ct.__version__, torch=str(torch.__version__), transformers=transformers.__version__,
                        numpy=np.__version__, macos=platform.mac_ver()[0], machine=platform.machine())
        spec = specification(self.cpu, self.name, self.size, versions)
        root = Path(os.environ.get("FRC_NEURAL_CACHE") or WORK_DIR / "neural_engine")
        path = cache.cached(root, spec, lambda dest: export(ct, self.cpu, spec["input"], dest), "matcher.mlmodelc")
        self.model = ct.models.CompiledMLModel(str(path), compute_units=ct.ComputeUnit.ALL)
        self.key = path.parent.name

    def compare(self, x, y):
        ref = self.cpu(x)
        if ref.shape != y.shape or not torch.isfinite(ref).all():
            raise ValueError("invalid CPU embedding")
        cosine = float(F.cosine_similarity(ref, y).min())
        self.status["checked"] += len(x)
        self.status["worst_cosine"] = min(cosine, self.status.get("worst_cosine", 1.))
        if not cosine >= MIN_COSINE:
            raise ValueError(f"cosine {cosine:.6f} against CPU PyTorch")

    def ready(self, x, mps):
        if self.samples is None:
            return True
        for a, b in zip(*x.chunk(2)):
            if np.ptp(a.numpy(), axis=(1, 2)).any():
                self.samples.append((a.clone(), b.clone()))
                if len(self.samples) == CHECK:
                    break
        if len(self.samples) < CHECK:
            return False
        if self.model is None:
            self.load()
        self.status["key"] = self.key
        originals, mirrors = zip(*self.samples)
        pairs = torch.stack(originals + mirrors)
        got = torch.cat([predict(self.model, p, self.dim) for p in pairs.split(1)])
        self.compare(pairs, got)
        if self.name == "matcher":
            check_library(self.match, mps(self.net, pairs), averaged(got), self.status)
        self.samples = None
        return True

    def run(self, x, mps):
        if self.status is None:  # outside a match there is no library to check against
            return mps(self.net, x)
        if not self.refused:
            try:
                if self.ready(x, mps):
                    out = []
                    for i, p in enumerate(x.split(1), self.pictures + 1):
                        y = predict(self.model, p, self.dim)
                        if i % LATER == 0:
                            self.compare(p, y)
                        out.append(y)
                    result = averaged(torch.cat(out))
                    self.pictures += len(x)
                    self.status["coreml"] += len(x)
                    return result
            except Exception as e:
                self.model = self.cpu = self.samples = None
                self.refused = self.status["refused"] = f"{type(e).__name__}: {' '.join(str(e).split())[:240]}"
                print(f"{self.name}: Core ML disabled ({self.refused}), using MPS", flush=True)
        self.status["mps"] += len(x)
        return mps(self.net, x)
