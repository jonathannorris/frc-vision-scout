"""Compiled versions of three hot spots of the shots and fuel stages (experiment 106), behind a switch, off by default.

    FRC_NATIVE unset / off    the Python code
    FRC_NATIVE=blood | c      the kernels of native_src/ in that language; build them first: native_src/build.sh blood|c

    solve_batch   shots_fastfit._solve_batch, the stacked robot-anchored flight fits
    fit_arc       view_launches.fit, the best flight per source through one arc
    follow_arcs   view_launches._follow_arcs, the chains of balls that move smoothly

Same model and same choices; the numbers differ in the last digits, because sums run in another order. A missing library is
an error, never a silent fall back to Python. ctypes lets go of Python's lock during a call, so "fitpool" threads still help.
"""
from __future__ import annotations

import ctypes as ct
import functools
import os
import sys
from pathlib import Path

import numpy as np

ENV, SRC = "FRC_NATIVE", Path(__file__).parent / "native_src"
_D, _I = ct.POINTER(ct.c_double), ct.POINTER(ct.c_int64)
_LINK = ("big", "sbig", "seed_big", "vmin", "vmax", "seed_a", "seed_av", "gravity", "s0", "sr", "sv", "drift", "gate", "miss", "rlo", "rhi", "nmin")


def language() -> str | None:
    """"blood", "c" or None (read at call time)."""
    v = os.environ.get(ENV, "").strip().lower()
    if v in ("", "0", "off", "no", "false"):
        return None
    if v not in ("blood", "c"):
        raise ValueError(f"{ENV}={v!r}: use blood, c or off")
    return v


@functools.lru_cache(None)
def _lib(lang: str):
    p = SRC / "lib" / f"libkern_{lang}.{'dylib' if sys.platform == 'darwin' else 'so'}"
    if not p.exists():
        raise FileNotFoundError(f"{ENV}={lang}: {p} is missing; run {SRC / 'build.sh'} {lang}")
    lib = ct.CDLL(str(p))
    lib.solve_batch.restype, lib.fit_arc.restype, lib.follow_arcs.restype = None, ct.c_int32, ct.c_int64
    if lang == "blood":
        lib.blood_last_trap_msg.restype = ct.c_char_p
    return lib


def _call(lang: str, name: str, args: list):
    """One kernel call. A Blood function that stops on an error (a bad index, no memory) returns 0 as if all were well and
    only leaves a mark: look at it every time."""
    lib = _lib(lang)
    got = getattr(lib, name)(*args)
    if lang == "blood" and lib.blood_cdylib_last_trap():
        raise RuntimeError(f"{name} (blood): {(lib.blood_last_trap_msg() or b'').decode()}")
    return got


def _f(a) -> np.ndarray:
    return np.ascontiguousarray(a, dtype=np.float64)


class _Args:
    """One call's arguments: C takes pointers, Blood (pointer, length) for every array."""

    def __init__(self, lang: str):
        self.sized, self.args, self.keep = lang == "blood", [], []

    def arr(self, *arrays, kind=_D):
        for x in arrays:
            self.keep.append(x)
            self.args.append(None if x is None else x.ctypes.data_as(kind))
            if self.sized:
                self.args.append(ct.c_size_t(0 if x is None else x.size))
        return self

    def long(self, *v):
        self.args += [ct.c_int64(int(x)) for x in v]
        return self

    def int(self, *v):
        self.args += [ct.c_int32(int(x)) for x in v]
        return self

    def num(self, *v):
        self.args += [ct.c_double(x) for x in v]
        return self


def solve_batch(lang, d, frames, C, f, fps, fl, xy, priors, hub=None, th_h=None):
    """shots_fastfit._solve_batch without its trajectory points: th (T,R,6), res (T,R), rms (T,R)."""
    from .shots_fit import G, SIG_HUB, SIG_PX
    T, n, _ = d.shape
    R = fl.shape[1]
    th, res, rms = np.empty((T, R, 6)), np.empty((T, R)), np.empty((T, R))
    a = _Args(lang).long(T, n, R).arr(_f(d), _f(frames), _f(C)).num(f, fps, G, SIG_PX, SIG_HUB).arr(_f(fl), _f(xy), _f(priors))
    a.arr(*((None, None) if hub is None else (_f(hub), _f(th_h)))).arr(th, res, rms)
    _call(lang, "solve_batch", a.args)
    return th, res, rms


@functools.lru_cache(None)
def _constants() -> np.ndarray:
    from . import view_launches as V
    return np.array([V.G, V.BALL_R, V.FPS, *V.HUBS[0], *V.HUBS[1], V.HUB_Z, *V.OWN_X, V.T_HUB, V.RISE, V.RISE_SD, V.PASS_TO, V.PASS_S, V.PASS_MAX,
                     *V.PASS_SD, V.HUB_NEAR, V.NOT_THEIRS, V.REACH, *V.SPEEDS, V.SIZE_SD, V.SIZE_MAX, V.GEO.FIELD_LENGTH, *V.ROBOT[:2]], float)


def _camera(cam) -> np.ndarray:
    """kind (0 alliance view, 1 field camera), f, C, R, then k1, k2 or t, k; kept on the camera."""
    if (got := getattr(cam, "_native", None)) is None:
        lens = (*cam.t, *cam.cam.k[:3]) if hasattr(cam, "cam") else (cam.k1, cam.k2)
        got = cam._native = np.array([float(hasattr(cam, "cam")), cam.f, *cam.C, *cam.R.ravel(), *lens], float)
    return got


def _sources(src):
    """(arrays, first frame, homeward) of a view_launches.Sources, kept on it."""
    if (got := getattr(src, "_native", None)) is None:
        got = src._native = (tuple(_f(x) for x in (src.xy, src.loose, src.fixed, src.sd)), float(src.f0),
                             not isinstance(src.expected, functools.partial))
    return got


def fit_arc(lang, arc, cam, src, prior, leads, only, planes) -> dict:
    """view_launches.fit. prior: None or src.expected (toward the hub), or a view_launches.like."""
    from . import view_launches as V
    like = None
    if prior is not None and prior is not src.expected:
        k, vel, spread = prior.like
        like = np.array([k, *vel, *spread], float)
    every = V.LEADS if len(cam.ends) == 1 else V.LEADS_FIELD
    (xy, loose, fixed, sd), f0, homeward = _sources(src)
    planes = V.ray_planes(cam, arc[:, 1:3]) if planes is None else planes
    leads = None if leads is None else _f(leads)
    chi, at, rms, A, Ve = np.empty(10), np.empty(10), np.empty(10), np.empty((10, 3)), np.empty((10, 3))
    a = _Args(lang).long(len(arc)).arr(_f(arc), _f(planes), _constants(), _camera(cam)).int(sum(1 << e for e in cam.ends)).arr(xy).long(len(xy)).num(f0)
    a.arr(loose, fixed, sd).int(homeward).arr(like, every).long(len(every)).arr(leads).long(0 if leads is None else len(leads))
    a.int(-1 if only is None else only).arr(chi, at, rms, A, Ve)
    if _call(lang, "fit_arc", a.args):
        raise RuntimeError("fit_arc: more hypotheses than it has room for")
    return dict(chi=chi, f0=at, A=A, V=Ve, rms=rms)


def follow_arcs(lang, f, X, r, p) -> list:
    """view_launches._follow_arcs."""
    lib, q, f = _lib(lang), np.array([p[k] for k in _LINK], float), np.ascontiguousarray(f, np.int64)
    if lang == "c":
        total, err, start, det = ct.c_int64(), _D(), _I(), _I()
        n = lib.follow_arcs(*_Args(lang).long(len(f)).arr(f, kind=_I).arr(_f(X), _f(r), q).args, *(ct.byref(x) for x in (total, err, start, det)))
        e, s, k = err[:n], start[:n + 1], np.ctypeslib.as_array(det, (max(total.value, 1),)).copy() if n else np.zeros(0, np.int64)
        lib.free_buf.argtypes = [ct.c_void_p]
        for x in (err, start, det):
            lib.free_buf(ct.cast(x, ct.c_void_p))
    else:
        nd, nx = len(f) + 64, 8 * len(f) + 1024
        while True:
            err, start, k = np.empty(nd), np.empty(nd + 1, np.int64), np.empty(nx, np.int64)
            n = _call(lang, "follow_arcs", _Args(lang).arr(f, kind=_I).arr(_f(X), _f(r), q, err).arr(start, k, kind=_I).args)
            if n >= 0:
                break
            nd, nx = 2 * nd, 2 * nx
        e, s = err[:n].tolist(), start[:n + 1].tolist()
    return [(k[a:b], x) for a, b, x in zip(s, s[1:], e)]
