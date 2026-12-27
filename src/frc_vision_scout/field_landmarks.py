"""Build the reference image and landmark pixel picks for field calibration.

    uv run python -m frc_vision_scout.field_landmarks --match qm31

Writes (into data/out/<match>/):
  reference_field.png      temporal median of the field view over the whole video (step 30)
  reference_prematch.png   median of the first ~10 s (floor clear of scattered FUEL)
  landmarks.json           pixel picks -> field landmarks, consumed by `python -m frc_vision_scout.field`

Landmarks come from three sources:
  * AprilTag corners decoded with OpenCV's aruco (36h11) on 3-4x upscaled frames, median over the
    whole video (auto);
  * sub-pixel line traces of the guardrail top rails, the far floor edge and the centre line (auto,
    within manually chosen search bands);
  * MANUAL_PICKS below: points read off zoomed, grid-labelled crops (oblique wall AprilTags, tower
    uprights, field corners). For a different event/camera, edit landmarks.json (or this table)
    with new picks; the fitting code needs no change.
"""
from __future__ import annotations

import argparse
import json

import cv2
import numpy as np

from . import timing as TM
from .config import DEFAULT_MATCH_ID, FIELD_VIEW, out_dir, work_dir
from .video import crop, iter_frames

# (landmark key, u, v, sigma_px, how[, "check"]) -- full-frame pixel coordinates, picked on
# reference_field.png. "check" = independent check, evaluated but not used in the fit.
MANUAL_PICKS = {
    "qm31": [
        ("tag13_c", 72.2, 374.6, 1.5, "white panel centre, oblique, red OUTPOST (near-left corner)"),
        ("tag14_c", 93.4, 361.0, 1.5, "white panel centre, oblique, red OUTPOST"),
        ("tag15_c", 209.7, 290.6, 1.5, "white panel centre, oblique, red TOWER wall"),
        ("tag16_c", 226.9, 282.2, 1.5, "white panel centre, oblique, red TOWER wall"),
        ("tag29_c", 1577.8, 219.7, 1.5, "white panel centre, oblique, blue OUTPOST (far-right corner)"),
        ("tag30_c", 1590.8, 226.5, 1.5, "white panel centre, oblique, blue OUTPOST"),
        ("tag31_c", 1683.1, 276.0, 1.5, "white panel centre, oblique, blue TOWER wall"),
        ("tag32_c", 1699.7, 285.3, 1.5, "white panel centre, oblique, blue TOWER wall"),
        ("red_upright_near_bottom", 268.8, 350.0, 2.5, "foot of red tower upright", "check"),
        ("red_upright_near_top", 254.0, 183.0, 3.0, "top of red tower upright", "check"),
        ("red_upright_far_bottom", 304.0, 329.0, 2.5, "foot of red tower upright", "check"),
        ("red_upright_far_top", 286.0, 169.0, 3.0, "top of red tower upright", "check"),
        ("blue_upright_far_bottom", 1590.0, 314.0, 2.5, "foot of blue tower upright", "check"),
        ("blue_upright_far_top", 1602.5, 156.0, 3.0, "top of blue tower upright", "check"),
        ("blue_upright_near_bottom", 1627.5, 335.0, 2.5, "foot of blue tower upright", "check"),
        ("blue_upright_near_top", 1632.0, 180.0, 3.0, "top of blue tower upright", "check"),
        ("tag1_c", 484.0, 364.0, 2.5, "white panel centre on the red near-side TRENCH tag mount", "check"),
        ("tag22_c", 1425.0, 359.0, 2.5, "white panel centre on the blue near-side TRENCH tag mount", "check"),
        ("corner_far_red_rail", 356.0, 212.5, 3.0, "end of far guardrail top rail at red wall"),
        ("corner_far_blue_rail", 1556.0, 211.0, 3.0, "end of far guardrail top rail at blue wall"),
    ]
}

# Search bands for the auto line traces: name -> (image, mode, sample positions, hint polyline, half-window,
# min contrast, sigma[, excluded sample ranges]). Names listed in CHECK_LINES are evaluated but not fitted. For vertical lines (centre line) the samples are rows.
TRACE_SPECS = {
    "qm31": {
        "far_rail_top": ("prematch", "bright", (380, 1550, 20), ([380, 960, 1540], [212, 208.5, 211]), 4, 80, 1.0,
                         [(510, 690), (1230, 1395)]),
        "near_rail_top": ("median", "bright", (160, 1790, 20),
                          ([160, 300, 500, 960, 1450, 1800], [413, 425, 437, 447, 434, 410]), 5, 80, 1.0),
        "far_floor": ("prematch", "dark", (380, 1550, 20), ([380, 960, 1540], [248, 247.5, 246.5]), 3, 20, 1.5),
        "near_floor": ("median", "gradient", (700, 1260, 20), ([700, 960, 1200, 1260], [496.5, 500, 496.3, 493.6]), 3, 15, 2.0),
        "center_line": ("median", "bright_col", (250, 385, 6), ([250, 385], [955, 955]), 8, 100, 1.0),
    }
}


# The near floor edge itself is hidden behind the near guardrail's bottom extrusion; the trace follows
# the top edge of that extrusion, whose exact height/offset is unknown, so it is only a check.
CHECK_LINES = {"near_floor"}


def build_reference(match_id: str, save_samples: bool = True, start: int = 0, stop: int | None = None):
    frames = []
    for _, f in iter_frames(match_id, start=start, stop=stop, step=30):
        frames.append(crop(f, FIELD_VIEW).copy())
    frames = np.asarray(frames)
    if save_samples:
        np.save(work_dir(match_id, "field") / "samples_step30.npy", frames)
    med = np.median(frames, axis=0).astype(np.uint8)
    pre = np.median(frames[:10], axis=0).astype(np.uint8)
    od = out_dir(match_id)
    cv2.imwrite(str(od / "reference_field.png"), med)
    cv2.imwrite(str(od / "reference_prematch.png"), pre)
    return frames, med, pre


def named_corners(q: np.ndarray) -> np.ndarray:
    """The four corners of one tag as the detector returns them, reordered to tl, tr, br, bl as somebody facing the
    upright tag sees them. The detector's order comes from the decoded pattern, so it also holds for a tag seen at a
    steep slant, whose two highest corners in the picture are not its top corners (wall tags 6, 17 and 30 at Utah were
    named one place off and thrown out). OpenCV's 36h11 patterns are stored upside down: always half a turn."""
    return np.roll(np.asarray(q), -2, axis=0)


def detect_tags(frames: np.ndarray, scales=(3, 4)) -> dict[int, dict]:
    d = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_APRILTAG_36h11)
    p = cv2.aruco.DetectorParameters()
    p.cornerRefinementMethod = cv2.aruco.CORNER_REFINE_SUBPIX
    det = cv2.aruco.ArucoDetector(d, p)
    reads = []
    for k, fr in enumerate(frames):
        g0 = cv2.cvtColor(fr, cv2.COLOR_BGR2GRAY)
        for s in scales:
            g = cv2.resize(g0, None, fx=s, fy=s, interpolation=cv2.INTER_CUBIC)
            c, ids, _ = det.detectMarkers(g)
            if ids is None:
                continue
            for i, cc in zip(ids.ravel(), c):
                reads.append((k, int(i), (cc[0] + 0.5) / s - 0.5))
    return tags_of(reads, len(frames))


def tags_of(reads: list, n: int) -> dict[int, dict]:
    """detect_tags' answer from the reads [(frame, tag, corners)] of n frames, in the order of frames and scales."""
    acc: dict[int, list] = {}
    for k, i, q in reads:
        acc.setdefault(i, []).append((k, q))
    out = {}
    for i, v in acc.items():
        arr = np.array([x[1] for x in v])
        ks = np.array([x[0] for x in v])
        med = np.median(arr, axis=0)
        tl, tr, br, bl = named_corners(med)
        early, late = arr[ks < n // 4], arr[ks > 3 * n // 4]
        out[i] = dict(tl=tl.tolist(), tr=tr.tolist(), br=br.tolist(), bl=bl.tolist(), n_detections=len(v),
                      corner_std_px=float(arr.std(axis=0).max()),
                      early_minus_late_px=(early.mean((0, 1)) - late.mean((0, 1))).tolist()
                      if len(early) and len(late) else None)
    return out


def _subpix(col, i):
    if 0 < i < len(col) - 1:
        a, b, c = col[i - 1], col[i], col[i + 1]
        den = a - 2 * b + c
        if den != 0:
            return i + 0.5 * (a - c) / den
    return float(i)


def trace_line(img, mode, samples, hint, half, min_contrast):
    g = cv2.GaussianBlur(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY).astype(float), (3, 3), 0)
    out = []
    pos = np.arange(*samples)
    hints = np.interp(pos, *hint)
    for s, h in zip(pos, hints):
        lo = int(round(h - half))
        if mode == "bright_col":
            prof = g[s - 1:s + 2, lo:lo + 2 * half + 1].mean(0)
        else:
            prof = g[lo:lo + 2 * half + 1, s - 1:s + 2].mean(1)
        if mode == "gradient":
            prof = np.gradient(prof)
            i = int(np.argmax(prof)); contrast = prof[i]
        elif mode == "dark":
            i = int(np.argmin(prof)); contrast = np.median(prof) - prof[i]
        else:
            i = int(np.argmax(prof)); contrast = prof[i] - np.median(prof)
        if contrast < min_contrast or i in (0, len(prof) - 1):
            continue
        t = lo + _subpix(prof, i)
        out.append([float(t), float(s)] if mode == "bright_col" else [float(s), float(t)])
    return out


def build(match_id: str):
    frames, med, pre = build_reference(match_id)
    imgs = {"median": med, "prematch": pre}
    tags = detect_tags(frames)
    points = []
    for tid, t in sorted(tags.items()):
        for part in ("tl", "tr", "br", "bl"):
            points.append(dict(key=f"tag{tid}_{part}", uv=t[part], sigma_px=0.5,
                               how="aruco 36h11 decode, sub-pixel corner, median over video"))
    for key, u, v, s, how, *flag in MANUAL_PICKS.get(match_id, []):
        points.append(dict(key=key, uv=[u, v], sigma_px=s, how="manual pick: " + how, check_only=bool(flag)))
    lines = []
    for name, spec in TRACE_SPECS.get(match_id, {}).items():
        im, mode, samples, hint, half, mc, sig = spec[:7]
        excl = spec[7] if len(spec) > 7 else []
        uv = trace_line(imgs[im], mode, samples, hint, half, mc)
        k = 1 if mode == "bright_col" else 0
        uv = [p for p in uv if not any(a <= p[k] <= b for a, b in excl)]
        lines.append(dict(line=name, uv=uv, sigma_px=sig, check_only=name in CHECK_LINES,
                          how=f"auto trace ({mode}) on {im} reference within +-{half}px of a manual hint"))
    data = dict(match_id=match_id, reference_image="reference_field.png", points=points, lines=lines,
                tag_detection={str(k): v for k, v in tags.items()})
    path = out_dir(match_id) / "landmarks.json"
    path.write_text(json.dumps(data, indent=1))
    print(f"wrote {path}: {len(points)} points, {sum(len(l['uv']) for l in lines)} line samples")
    for k, v in sorted(tags.items()):
        print(f"  tag {k}: {v['n_detections']} detections, corner std {v['corner_std_px']:.2f}px, "
              f"early-late {np.round(v['early_minus_late_px'], 2)}")


# ============================================================================ automatic landmarks (new camera position)
# For a camera position without MANUAL_PICKS / TRACE_SPECS: AprilTags (auto) plus optional hand picks in
# data/out/<match>/landmark_picks.json give a first camera; the guardrail top rails, the far floor edge and the centre
# line are then projected with that camera and traced automatically along the projection (no hand-drawn hint
# polylines), excluding samples hidden behind hubs, trenches and towers; the fit is repeated with narrower search
# windows. landmarks.json gets the same format as build() plus "camera_init" (used by field.fit as an extra start).
#   landmark_picks.json: {"points": [[key, u, v, sigma_px, note], ...]}  (keys as in field_geometry.landmark_xyz)
AUTO_LINES = {  # name -> (reference image, trace polarity, min contrast)
    "far_rail_top": ("median", "bright", 25.0),
    "near_rail_top": ("median", "bright", 25.0),
    "far_floor": ("median", "dark", 12.0),
    "center_line": ("median", "bright", 25.0),
}
AUTO_SIGMA = {"far_rail_top": 1.0, "near_rail_top": 1.0, "far_floor": 1.5, "center_line": 1.0, "near_floor": 1.5}
# A camera on the other long side of the field (y < 0: the 2026 Championship, blue on the left; experiment 48) sees
# the floor edge along y = FIELD_WIDTH as its far floor edge and has the y = 0 edge hidden behind the guardrail at its
# feet, so it traces "near_floor" in place of "far_floor". Cameras on the usual side (y > the field centre) are
# unchanged: auto_lines() returns AUTO_LINES itself.
AUTO_LINES_OTHER_SIDE = {("near_floor" if k == "far_floor" else k): v for k, v in AUTO_LINES.items()}
AUTO_PASSES = ((14, 3.0), (6, 2.0), (3, 1.5))   # (half-window px, outlier gate in px) per pass
FIRST_FIT_STARTS = 4    # best distinct cells of the camera position search refined (first fit of an event)


def camera_side(cam) -> int:
    """+1 for a camera on the usual long side of the field (centre y >= the field's centre line along x, every Ontario
    camera), -1 for one on the other side (y < CENTER_Y)."""
    from . import field_geometry as G

    return 1 if float(cam.center[1]) >= G.CENTER_Y else -1


def auto_lines(cam) -> dict:
    """The traced lines for this camera: AUTO_LINES, or AUTO_LINES_OTHER_SIDE for a camera on the other side."""
    from . import field_geometry as G

    lines = AUTO_LINES if camera_side(cam) > 0 else AUTO_LINES_OTHER_SIDE
    return {k: v for k, v in lines.items() if k not in G.NO_LINE} if G.NO_LINE else lines


def load_picks(match_id: str) -> list[tuple]:
    p = out_dir(match_id) / "landmark_picks.json"
    if not p.exists():
        return []
    return [tuple(x) for x in json.loads(p.read_text()).get("points", [])]


def _occluders(cam):
    """Image polygons of field elements that hide the floor / rails behind them, with their distance to the camera."""
    from . import field_geometry as G

    out = []
    els = G.elements()
    for name, e in els.items():
        if any(k in name for k in G.LOW):
            continue
        h = next((v for k, v in G.HIDES_TO.items() if k in name), e["h"])
        poly = np.asarray(e["poly"])
        P = np.vstack([np.c_[poly, np.zeros(len(poly))], np.c_[poly, np.full(len(poly), h)]])
        uv = cam.project(P)
        if not np.isfinite(uv).all():
            continue
        hull = cv2.convexHull(uv.astype(np.float32))
        dist = float(np.linalg.norm(np.r_[poly.mean(0), h / 2] - cam.center))
        out.append((name, hull, dist))
    return out


def _trace_along(img, uv_line, xyz_line, cam, polarity, half, min_contrast, spacing=12.0):
    """Sub-pixel trace of a thin bright (or dark) line near its projected polyline. Profiles are taken along the
    image axis most perpendicular to the line. Returns [[u, v], ...] full-frame pixels."""
    g = cv2.GaussianBlur(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY).astype(float), (3, 3), 0)
    H, W = g.shape
    ok = np.isfinite(uv_line).all(1) & (uv_line[:, 0] > half + 2) & (uv_line[:, 0] < W - half - 3) & \
        (uv_line[:, 1] > half + 2) & (uv_line[:, 1] < H - half - 3)
    occ = _occluders(cam)
    out, last = [], None
    for i in np.nonzero(ok)[0]:
        u, v = uv_line[i]
        if last is not None and np.hypot(u - last[0], v - last[1]) < spacing:
            continue
        j = min(i + 1, len(uv_line) - 1)
        k = max(i - 1, 0)
        du, dv = uv_line[j] - uv_line[k]
        if not np.isfinite(du + dv):
            continue
        dpt = float(np.linalg.norm(xyz_line[i] - cam.center))
        hidden = any(dist < dpt and cv2.pointPolygonTest(hull, (float(u), float(v)), True) > -4
                     for _, hull, dist in occ)
        last = (u, v)
        if hidden:
            continue
        ui, vi = int(round(u)), int(round(v))
        if abs(du) >= abs(dv):   # mostly horizontal line: vertical profile at column ui
            lo = vi - half
            prof = g[lo:lo + 2 * half + 1, ui - 1:ui + 2].mean(1)
        else:                    # mostly vertical line: horizontal profile at row vi
            lo = ui - half
            prof = g[vi - 1:vi + 2, lo:lo + 2 * half + 1].mean(0)
        if polarity == "dark":
            t = int(np.argmin(prof)); contrast = np.median(prof) - prof[t]
        else:
            t = int(np.argmax(prof)); contrast = prof[t] - np.median(prof)
        if contrast < min_contrast or t in (0, len(prof) - 1):
            continue
        s = lo + _subpix(prof, t)
        out.append([float(ui), float(s)] if abs(du) >= abs(dv) else [float(s), float(vi)])
    return out


def _line_xyz(name, n=600):
    from . import field_geometry as G

    fixed, free = G.LINES[name]
    span = G.FIELD_WIDTH if free == "y" else G.FIELD_LENGTH
    s = np.linspace(*G.SPANS.get(name, (0.0, span)), n)
    P = np.zeros((n, 3))
    for ax, val in fixed.items():
        P[:, "xyz".index(ax)] = val
    P[:, "xyz".index(free)] = s
    return P


def _initial_camera(pts):
    """Pinhole pose + focal length from point landmarks (tag corners, picks) by solvePnP over a focal grid."""
    from .field import Camera, N_DIST

    obj = np.array([p["xyz"] for p in pts], np.float64)
    img = np.array([p["uv"] for p in pts], np.float64)
    best = None
    for f in np.geomspace(500, 4000, 40):
        K = np.array([[f, 0, 960.0], [0, f, 270.0], [0, 0, 1]])
        for flag in (cv2.SOLVEPNP_SQPNP, cv2.SOLVEPNP_IPPE, cv2.SOLVEPNP_ITERATIVE):
            try:
                ok, rv, tv = cv2.solvePnP(obj, img, K, None, flags=flag)
            except cv2.error:
                continue
            if not ok:
                continue
            pr, _ = cv2.projectPoints(obj, rv, tv, K, None)
            R, _ = cv2.Rodrigues(rv)
            if np.any((obj @ R.T + tv.ravel())[:, 2] <= 0):
                continue
            err = float(np.sqrt(np.mean(np.sum((pr.reshape(-1, 2) - img) ** 2, 1))))
            if best is None or err < best[0]:
                best = (err, f, rv.ravel(), tv.ravel())
    if best is None:
        raise RuntimeError("no initial camera from the point landmarks (need >= 4 points from >= 2 tags/picks)")
    err, f, rv, tv = best
    return Camera(rv, tv, f, f, 960.0, 270.0, np.zeros(N_DIST)), err


def _line_score(img_g, cam, polarity_by_line, half=4, spacing=10.0):
    """Mean contrast of the expected thin lines along their projections with this camera (higher = better aligned)."""
    H, W = img_g.shape
    tot, n_lines = 0.0, 0
    occ = _occluders(cam)
    for name, pol in polarity_by_line.items():
        P = _line_xyz(name, 300)
        uv = cam.project(P)
        vals, last = [], None
        for i in range(len(uv)):
            u, v = uv[i]
            if not (np.isfinite(u) and np.isfinite(v)) or not (half + 2 < u < W - half - 3 and half + 2 < v < H - half - 3):
                continue
            if last is not None and np.hypot(u - last[0], v - last[1]) < spacing:
                continue
            last = (u, v)
            dpt = float(np.linalg.norm(P[i] - cam.center))
            if any(dist < dpt and cv2.pointPolygonTest(hull, (float(u), float(v)), True) > -4 for _, hull, dist in occ):
                continue
            ui, vi = int(round(u)), int(round(v))
            if name == "center_line":
                prof = img_g[vi, ui - half:ui + half + 1]
            else:
                prof = img_g[vi - half:vi + half + 1, ui]
            c = (prof.max() - np.median(prof)) if pol == "bright" else (np.median(prof) - prof.min())
            vals.append(min(float(c), 60.0))
        if len(vals) >= 5:
            tot += float(np.mean(vals)) * min(1.0, len(vals) / 20)
            n_lines += 1
    return tot, n_lines


def _scan_focal(img, pts):
    """Planar tag targets leave focal length vs distance poorly determined. For each focal length on a grid, pose
    from the point landmarks (all IPPE / SQPNP solutions), then score how well the guardrail tops, far floor edge and
    centre line line up with thin bright/dark lines in the reference image. Returns the best camera."""
    from .field import Camera, N_DIST

    g = cv2.GaussianBlur(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY).astype(float), (3, 3), 0)
    obj = np.array([p["xyz"] for p in pts], np.float64)
    im = np.array([p["uv"] for p in pts], np.float64)
    pol = {k: v[1] for k, v in AUTO_LINES.items()}
    best, table = None, []
    for f in np.geomspace(700, 8000, 48):
        K = np.array([[f, 0, 960.0], [0, f, 270.0], [0, 0, 1]])
        sols = []
        for flag in (cv2.SOLVEPNP_IPPE, cv2.SOLVEPNP_SQPNP):
            try:
                n, rvs, tvs, errs = cv2.solvePnPGeneric(obj, im, K, None, flags=flag)
            except cv2.error:
                continue
            sols += [(rv.ravel(), tv.ravel(), float(np.ravel(e)[0])) for rv, tv, e in zip(rvs, tvs, errs)]
        for rv, tv, err in sols:
            R, _ = cv2.Rodrigues(rv)
            if np.any((obj @ R.T + tv)[:, 2] <= 0) or err > 3.0:
                continue
            cam = Camera(rv, tv, f, f, 960.0, 270.0, np.zeros(N_DIST))
            if cam.center[2] < 1.0:      # a broadcast camera is above the guardrail
                continue
            s, nl = _line_score(g, cam, pol)
            table.append((round(float(f)), round(s, 1), nl, np.round(cam.center, 1).tolist(), round(err, 2), cam))
            if best is None or s > best[0]:
                best = (s, cam, err)
    return best, table


def _passes(imgs, fit_pts, cam, fit_kw, verbose=False, tag=""):
    """The trace-and-fit passes of build_auto (AUTO_PASSES) from camera `cam`. Returns (cam, lines, log rows, prob,
    free, final rms px)."""
    from . import field as F

    log, lines, rms, prob, free = [], [], float("nan"), None, None
    for half, gate in AUTO_PASSES:
        lines = []
        for name, (im, pol, mc) in auto_lines(cam).items():
            P = _line_xyz(name)
            uv = cam.project(P)
            tr = _trace_along(imgs[im], uv, P, cam, pol, half, mc)
            # keep samples that agree with the current model within the gate (+ the window), per line
            if tr and half < AUTO_PASSES[0][0]:   # later passes: drop samples far from the current model
                arr = np.asarray(tr)
                d = _dist_to_projection(arr, uv)
                tr = arr[d <= max(gate, 1.0) + 1.0].tolist()
            lines.append(dict(line=name, uv=tr, sigma_px=AUTO_SIGMA[name], check_only=False,
                              how=f"auto trace ({pol}) on {im} reference within +-{half}px of the line projected "
                                  f"with the previous camera"))
        L = [dict(line=l["line"], uv=np.asarray(l["uv"], float), sigma=l["sigma_px"], how=l["how"], check_only=False)
             for l in lines if len(l["uv"]) >= 3]
        cam, free, prob, pts2, lines2, rejected = F.fit(fit_pts, L, verbose=False, cam_init=cam, **fit_kw)
        r = prob.residuals(np.r_[prob.cam_vec(cam), free])
        r = r[:2 * (len(prob.Ps) + sum(prob.nl))].reshape(-1, 2) * np.r_[prob.Ps, np.concatenate(
            [np.full(n, l["sigma"]) for l, n in zip(lines2, prob.nl)]) if prob.nl else np.zeros(0)][:, None]
        rms = float(np.sqrt(np.mean(np.sum(r ** 2, 1)))) if len(r) else float("nan")
        log.append(dict(step=f"{tag}half {half}px", line_samples={l["line"]: len(l["uv"]) for l in lines},
                        fit_rms_px=round(rms, 2), camera_m=np.round(cam.center, 2).tolist(), f=round(cam.fx, 1),
                        rejected_points=rejected))
        if verbose:
            print(f"  {tag}pass half={half}: samples {log[-1]['line_samples']} rms {rms:.2f}px f {cam.fx:.0f} "
                  f"camera {np.round(cam.center, 2)}", flush=True)
    return cam, lines, log, prob, free, rms


def _dist_to_projection(arr, uv):
    good = np.isfinite(uv).all(1)
    pl = uv[good]                        # densely projected line (600 samples) as a polyline
    if not len(pl) or not len(arr):
        return np.full(len(arr), 1e9)
    return np.array([np.min(np.hypot(pl[:, 0] - q[0], pl[:, 1] - q[1])) for q in arr])


ALIGN_HALF, ALIGN_TOL = 3, 1.0   # alignment score: ridge traced within +-3 px of the projection, counted if <= 1 px


def alignment_score(imgs, cam, half: int = None, tol: float = None) -> dict:
    """How much of the four AUTO_LINES the camera explains: per line the number of trace samples (every ~12 px along
    the projection, not hidden by field elements) whose ridge lies within ALIGN_TOL px of the projected line. The same
    measurement for every candidate camera of a match, so it compares hypotheses fairly (the fit's own residual does
    not: a wrong camera keeps only the samples it explains)."""
    half = ALIGN_HALF if half is None else half
    tol = ALIGN_TOL if tol is None else tol
    out = {}
    for name, (im, pol, mc) in auto_lines(cam).items():
        P = _line_xyz(name)
        uv = cam.project(P)
        tr = _trace_along(imgs[im], uv, P, cam, pol, half, mc)
        d = _dist_to_projection(np.asarray(tr), uv) if tr else np.zeros(0)
        out[name] = int((d <= tol).sum())
    out["total"] = int(sum(out.values()))
    return out


SEARCH_Y = (9.0, 60.0, 1.0)     # camera distance grid: y of the camera centre (m), start, stop, step
SEARCH_Z = (1.5, 24.0, 0.75)    # camera height grid (m)
SEARCH_HALF, SEARCH_TOL = 8, 3.0   # lenient alignment score for the grid (the grid is coarse)
SEARCH_SEP_M = 4.0              # refined cells must differ by more than this in camera distance


def position_search(imgs, fit_pts, x0: float, side: int = 1) -> list[dict]:
    """First fit of an event: for camera centres on a grid (x = x0, y and z over SEARCH_Y / SEARCH_Z), rotation and focal
    length from the point landmarks (centre held, rectilinear lens, principal point at the field-view centre), scored
    with alignment_score(half=SEARCH_HALF, tol=SEARCH_TOL). Returns the cells, best first. side -1 (a camera on the
    other long side, camera_side): the grid is mirrored, y = FIELD_WIDTH - d for d over SEARCH_Y; each cell keeps that
    distance as "yd" (equal to "y" on the usual side)."""
    from . import field as F

    out = []
    for yd in np.arange(*SEARCH_Y):
        y = yd if side > 0 else F.G.FIELD_WIDTH - yd
        for z in np.arange(*SEARCH_Z):
            C = np.array([x0, y, z])
            d = np.linalg.norm(C - [F.G.CENTER_X, F.G.CENTER_Y, 0.5])
            c0 = F._look_at_camera(C, [F.G.CENTER_X, F.G.CENTER_Y, 0.5], 100.0 * d)
            c0.k = F.RECTILINEAR_K.copy()
            pin = dict(center=C.tolist(), k=F.RECTILINEAR_K.tolist(), log_aspect=0.0, cx=960.0, cy=270.0)
            prob = F._Problem(fit_pts, [], None, pin)
            try:
                c, _, _ = prob.solve(c0)
            except Exception:  # noqa: BLE001
                continue
            r = c.project(prob.P) - prob.Puv
            rms = float(np.sqrt(np.mean(np.sum(r ** 2, 1)))) if len(r) else float("nan")
            if not np.isfinite(rms) or rms > 3.0:
                continue
            al = alignment_score(imgs, c, half=SEARCH_HALF, tol=SEARCH_TOL)
            out.append(dict(y=round(float(y), 2), z=round(float(z), 2), score=al["total"], tag_rms=rms, f=c.fx, cam=c,
                            yd=round(float(yd), 2)))
    return sorted(out, key=lambda g: (-g["score"], g["tag_rms"]))


MIN_PICKS_START = 10     # points read by hand that make a start of their own (first fit of an event)


def start_from_points(fit_pts, side: int = 1):
    """A camera from the point landmarks alone, lens free (a fisheye to begin with), for a first fit with many points read by hand: hub, walls and
    towers together fix distance, height and lens, which hub tags do not. The position search below holds the lens rectilinear and finds no
    good cell for a wide-angle camera close to the field (2026txcmp2: fits of 1.4 px or refused, from this start 0.6-1.1 px)."""
    from . import field as F

    best = None
    for d in (4.0, 7.0, 10.0, 14.0, 20.0):
        y = F.G.FIELD_WIDTH + d if side > 0 else -d
        for h in (3.0, 6.0, 9.0, 13.0):
            for f in (700.0, 1000.0, 1400.0, 2000.0):
                c0 = F._look_at_camera([F.G.CENTER_X, y, h], [F.G.CENTER_X, F.G.CENTER_Y, 0.0], f)
                try:
                    c, _, sol = F._Problem(fit_pts, [], F.AUTO_PRIOR).solve(c0)
                except Exception:  # noqa: BLE001
                    continue
                if (best is None or sol.cost < best[0]) and c.center[2] > 1.0:
                    best = (sol.cost, c)
    return None if best is None else best[1]


def _pinned_start(fit_pts, trusted, pin):
    """Rotation + focal length of the trusted camera adjusted to this match's point landmarks (hub tags), with the
    trusted camera centre, distortion, aspect and principal point held."""
    from . import field as F

    prob = F._Problem(fit_pts, [], None, pin)
    cam, _, sol = prob.solve(trusted)
    r = (cam.project(prob.P) - prob.Puv)
    return cam, float(np.sqrt(np.mean(np.sum(r ** 2, 1)))) if len(r) else float("nan")


@TM.part("points and lines of the field")
def build_auto(match_id: str, reuse_reference: bool = True, verbose: bool = True, trusted=None,
               trusted_source: str | None = None, pin_free: tuple = (), fit_prior: str = "rectilinear") -> dict:
    """landmarks.json for a new camera position with as little hand work as possible (see block comment above).

    trusted: a field.Camera of a trusted fit of the same event (hand fit, or an approved automatic one). Then the fit is
    PINNED: camera centre, distortion, aspect and principal point are held from it and only aim (rotation) and focal
    length are solved (the broadcast camera stays on its mount for the whole event; only pan, tilt and zoom change).
    Without it (first fit of an event), the camera centre is searched on a grid (position_search), the best distinct
    cells are refined with the trace-and-fit passes and the camera that explains most of the four traced lines
    (alignment_score) is kept; all hypotheses are logged in auto_log. field.check_camera then judges the result."""
    from . import field as F
    from . import field_geometry as G

    od, wd = out_dir(match_id), work_dir(match_id, "field")
    tags_path = wd / "tags.json"
    if reuse_reference and tags_path.exists() and (od / "reference_field.png").exists() \
            and (od / "reference_prematch.png").exists():
        med, pre = cv2.imread(str(od / "reference_field.png")), cv2.imread(str(od / "reference_prematch.png"))
        tags = {int(k): v for k, v in json.loads(tags_path.read_text()).items()}
    else:   # one streamed pass (every 30th frame, field view only); the samples are not kept on disk.
        # Broadcasts often open on a crowd / wide shot: when the overlay stage found the match, only frames from the
        # match itself are used (the field camera is then on the field), so "prematch" = the first ~10 s of the match.
        start, stop = 0, None
        sp = od / "overlay_summary.json"
        if sp.exists():
            ev = json.loads(sp.read_text()).get("events", {})
            if ev.get("match_start") is not None:
                start = max(0, int(ev["match_start"]))
            if ev.get("match_end") is not None:
                stop = int(ev["match_end"])
        with TM.part("reading the video for the fit"):
            frames, med, pre = build_reference(match_id, save_samples=False, start=start, stop=stop)
        with TM.part("looking for the tags"):
            tags = detect_tags(frames)
        tags_path.write_text(json.dumps({str(k): v for k, v in tags.items()}, indent=1))
        del frames
    imgs = {"median": med, "prematch": pre}
    points = []
    for tid, t in sorted(tags.items()):
        if tid not in G.TAGS:
            continue
        for part in ("tl", "tr", "br", "bl"):
            points.append(dict(key=f"tag{tid}_{part}", uv=t[part], sigma_px=0.5,
                               how="aruco 36h11 decode, sub-pixel corner, median over video"))
    picks = load_picks(match_id)
    for key, u, v, s, how, *flag in picks:
        points.append(dict(key=key, uv=[u, v], sigma_px=s, how="manual pick: " + how, check_only=bool(flag and flag[0])))
    fit_pts = [dict(key=p["key"], uv=list(map(float, p["uv"])), xyz=G.landmark_xyz(p["key"]).tolist(),
                    sigma=p["sigma_px"], how=p["how"], check_only=p.get("check_only", False))
               for p in points if not p.get("check_only")]
    log = []
    pin = None
    # fit_prior: a key of field.FIT_PRIORS, written to landmarks.json; "rectilinear_nofold" only from the batch's retry
    # of a refused first fit in a composite layout (batch.auto_calibrate)
    prior_name = fit_prior
    prior = F.FIT_PRIORS[prior_name]
    if trusted is not None:
        # ---- pinned: aim + focal length only, camera centre / lens from the trusted fit of this event
        pin = F.pin_from_camera(trusted, trusted_source or "trusted")
        start_pin = dict(pin)
        for k in pin_free:   # also fit these, e.g. ("cx", "cy") (data/work/calibration_fix_20261205), or everything
            pin.pop(k, None)   # but the centre (fit_rule.refit_at_centre)
        fit_kw = dict(prior=prior, pin=pin)
        # the start (aim + focal from the tags) always holds the trusted lens: the tags alone cannot fix it
        cam, err = _pinned_start(fit_pts, trusted, start_pin if pin_free else pin)
        log.append(dict(step=f"pinned start (centre, distortion, aspect, principal point of {pin['source']})",
                        tag_rms_px=round(err, 2), f=round(cam.fx, 1), trusted_f=round(trusted.fx, 1),
                        camera_m=np.round(cam.center, 2).tolist()))
        if verbose:
            print(f"{match_id}: {len(tags)} tags {sorted(tags)}, {len(picks)} picks; pinned to {pin['source']} camera "
                  f"{np.round(cam.center, 2)}; tag rms {err:.2f}px f {cam.fx:.0f} (trusted {trusted.fx:.0f})", flush=True)
        starts = [("pinned", cam)]
    else:
        # ---- first fit of an event. Hub-face tags are coplanar and all at one height, so they fix the aim but leave
        # the camera's distance / height / focal length free along a valley; the lines decide, but a fit started in the
        # wrong part of the valley settles there (2026onwat: camera at 15-17 m with a strongly distorted lens instead of
        # 25.5 m). So: search the camera centre on a grid (distance and height; rotation and focal length from the tags,
        # lens held rectilinear), score each by how many line samples it explains (lenient), refine the best distinct
        # cells (passes with the lens held, then everything free) and keep the camera explaining most of the lines.
        fit_kw = dict(prior=prior)
        cam, init_err = _initial_camera(fit_pts)
        log.append(dict(step="pnp", rms_px=round(init_err, 2), f=round(cam.fx, 1),
                        camera_m=np.round(cam.center, 2).tolist()))
        if verbose:
            print(f"{match_id}: {len(tags)} tags {sorted(tags)}, {len(picks)} picks; PnP rms {init_err:.2f}px "
                  f"f {cam.fx:.0f} camera {np.round(cam.center, 2)}", flush=True)
        side = camera_side(cam)
        if side < 0:
            log.append(dict(step="camera on the other long side of the field (PnP centre y < field centre): mirrored "
                                 "position grid, far floor edge traced along y = FIELD_WIDTH"))
        grid = position_search(imgs, fit_pts, x0=float(cam.center[0]), side=side)
        # starts: the best cell in each of FIRST_FIT_STARTS equal camera-distance bands, so a near camera is refined even
        # when far cells outscore it with the lens held rectilinear (2026ontor qm23: true camera 18.8 m with a
        # wide-angle barrel lens ranked 38th behind a 45-60 m ridge); empty bands are filled by the best distinct cells.
        edges = np.linspace(SEARCH_Y[0], SEARCH_Y[1], FIRST_FIT_STARTS + 1)
        cells = []
        for lo, hi in zip(edges[:-1], edges[1:]):
            band = [g for g in grid if lo <= g["yd"] < hi]
            if band:
                cells.append(band[0])
        for g in grid:
            if len(cells) >= FIRST_FIT_STARTS:
                break
            if all(abs(g["yd"] - c["yd"]) > SEARCH_SEP_M for c in cells):
                cells.append(g)
        cells.sort(key=lambda g: (-g["score"], g["tag_rms"]))
        log.append(dict(step="camera position search (centre on a grid, aim + focal from the tags, rectilinear lens; "
                             f"score = line samples within {SEARCH_TOL} px)",
                        top=[[g["y"], g["z"], g["score"], round(g["tag_rms"], 2), round(g["f"])] for g in grid[:12]],
                        n_cells=len(grid)))
        if verbose:
            print("  position search top:", [(g["y"], g["z"], g["score"], round(g["f"])) for g in grid[:8]], flush=True)
        starts = []
        lens_held = dict(prior=F.AUTO_PRIOR_RECT, pin=dict(k=F.RECTILINEAR_K.tolist(), log_aspect=0.0))
        for g in cells:
            name = f"cell y {g['y']:.0f} z {g['z']:.1f}"
            try:
                ca, _, plog, _, _, _ = _passes(imgs, fit_pts, g["cam"], lens_held, verbose, tag=f"[{name}, lens held] ")
            except Exception as e:  # noqa: BLE001
                log.append(dict(step=f"[{name}] lens-held passes failed", error=f"{type(e).__name__}: {e}"))
                continue
            log += plog
            starts.append((name, ca))
        if len(picks) >= MIN_PICKS_START:
            cp = start_from_points(fit_pts, side)
            if cp is not None:
                starts.append(("points read by hand, lens free", cp))
                log.append(dict(step=f"start from {len(fit_pts)} points alone, lens free", f=round(cp.fx, 1), camera_m=np.round(cp.center, 2).tolist(),
                                k=np.round(cp.k, 3).tolist()))
        if not starts:
            starts = [("pnp", cam)]
    hyps = []
    for name, cam0 in starts:
        try:
            cam, lines, plog, prob, free, rms = _passes(imgs, fit_pts, cam0, fit_kw, verbose, tag=f"[{name}] ")
        except Exception as e:  # noqa: BLE001 - one failed hypothesis must not stop the others
            log.append(dict(step=f"[{name}] failed", error=f"{type(e).__name__}: {e}"))
            continue
        al = alignment_score(imgs, cam)
        hyps.append(dict(name=name, start=cam0, cam=cam, lines=lines, rms=rms, align=al))
        log += plog
        log.append(dict(step=f"[{name}] result", alignment=al, fit_rms_px=round(rms, 2), f=round(cam.fx, 1),
                        camera_m=np.round(cam.center, 2).tolist(), k=np.round(cam.k, 3).tolist()))
    if not hyps:
        raise RuntimeError(f"{match_id}: automatic calibration found no camera (see the log in landmarks.json)")
    # most line samples explained within ALIGN_TOL px; near-ties (within 3 %) go to the lower fit rms
    top = max(h["align"]["total"] for h in hyps)
    near = [h for h in hyps if h["align"]["total"] >= 0.97 * top]
    chosen = min(near, key=lambda h: h["rms"])
    cam_init, lines = chosen["start"], chosen["lines"]
    others = [h for h in hyps if h is not chosen]
    log.append(dict(step="chosen hypothesis", name=chosen["name"], alignment_total=chosen["align"]["total"],
                    fit_rms_px=round(chosen["rms"], 2), camera_m=np.round(chosen["cam"].center, 2).tolist(),
                    f=round(chosen["cam"].fx, 1),
                    runner_up=None if not others else dict(
                        name=max(others, key=lambda h: h["align"]["total"])["name"],
                        alignment_total=max(h["align"]["total"] for h in others),
                        camera_m=np.round(max(others, key=lambda h: h["align"]["total"])["cam"].center, 2).tolist())))
    data = dict(match_id=match_id, reference_image="reference_field.png", points=points, lines=lines,
                tag_detection={str(k): v for k, v in tags.items()}, camera_init=cam_init.to_dict(),
                fit_prior=prior_name, auto_log=log,
                method="field_landmarks.build_auto (AprilTags + landmark_picks.json + auto line traces)" +
                       (f"; pinned to {pin['source']}" if pin else "; first fit, focal hypotheses"))
    if pin:
        data["pin"] = pin
    path = od / "landmarks.json"
    path.write_text(json.dumps(data, indent=1, default=float))
    if verbose:
        print(f"wrote {path}: {len(points)} points ({len(picks)} hand picks), "
              f"{sum(len(l['uv']) for l in lines)} line samples", flush=True)
    return data


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--match", default=DEFAULT_MATCH_ID)
    ap.add_argument("--auto", action="store_true",
                    help="new camera position: tags + landmark_picks.json + automatic line traces (build_auto)")
    ap.add_argument("--rebuild-reference", action="store_true", help="with --auto: re-read the video and re-detect tags")
    a = ap.parse_args()
    if a.auto:
        build_auto(a.match, reuse_reference=not a.rebuild_reference)
    else:
        build(a.match)
