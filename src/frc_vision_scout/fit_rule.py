"""Automatic acceptance of camera fits for composite broadcast layouts (the 2026 FIRST Championship; experiment 50).

OFF by default. Only fits of matches drawn in a composite layout (layout.COMPOSITES) are ever judged; every other
match, and every match while the setting is off, is handled exactly as before (a new automatic fit is flagged
needs_calibration_review until a person or agent runs approve-calibration).

Why: in the Houston broadcast the field camera is re-aimed and re-zoomed between matches, so a later match can almost
never reuse an earlier fit and every match gets its own automatic fit (experiment 48). Within one field and day a
camera stands in one place, though: only its direction and zoom change, so good free fits of different matches agree
on where it is. The rule uses that.

Rule `cmp_consensus_v1` (decide(); numbers in PARAMS):

1. Group: the matches of one event and one local day (TBA schedule time in the event's time zone; without a time,
   quals and playoffs are separate groups).
2. Camera positions of the group (consensus()): clusters of the group's good free fits (own automatic fits, not
   pinned, passed by check_camera, residual RMS at most `max_res_rms_px`), each at least `min_members` fits within
   `cluster_m` of the cluster's median centre. One day can have two positions: the broadcast cuts between cameras
   (2026cmptx: two positions 0.8 m apart in height). No cluster: nothing in the group is accepted.
3. A free fit is accepted as fitted when its camera centre lies within `accept_m` of a position, its residual RMS is
   at most `max_res_rms_px` and check_camera passed: an unconstrained fit that lands where the others did. A pinned
   fit is never accepted as fitted (it holds another fit's lens; 2026cmptx_f1m2 in experiment 48).
4. Otherwise, when the nearest position is within `refit_max_m`, the match is fitted again with the camera centre held
   there and everything else free (refit_at_centre). The re-fit is accepted when check_camera passes it with a
   residual RMS of at most `max_refit_res_rms_px`; the free fit is kept beside it (calibration_free.json,
   landmarks_free.json).
5. Anything else is left for a look (needs_calibration_review, as without the rule), with the reasons recorded.

An accepted fit is recorded in calibration_batch.json as approved by the rule (approved_by "auto rule
cmp_consensus_v1", approved_by_rule true, the rule's numbers under "fit_rule"); it is never recorded as checked by a
person. The robots check after detection (field.check_robots_on_field) still judges every fit, accepted or not, and
stops a match whose robots land where robots cannot be.
"""
from __future__ import annotations

import json
import os
import re
from datetime import datetime
from pathlib import Path

import numpy as np

RULE = "cmp_consensus_v1"
ENV = "FRC_FIT_RULE"   # "cmp_consensus_v1" switches the rule on for `batch run` (also: run --fit-rule)
RULES = (RULE,)
BY = f"auto rule {RULE}"

PARAMS = dict(
    max_res_rms_px=1.5,     # residual RMS of the fit (px) for a consensus member and for an accepted fit: check_camera's
                            # own limit. Residual does not tell a wrong fit from a right one here (experiment 48's wrong
                            # 2026cmptx_f1m2 had 1.18 px; right 2026arc Friday fits up to 1.33 px, experiment 50)
    min_members=5,          # good own fits needed in a group before a consensus exists
    cluster_m=0.4,          # a camera position: at least min_members good free fits within this distance (m)
    accept_m=0.4,           # a fit is accepted as fitted when its camera centre is this close (m) to the consensus
    refit_max_m=1.5,        # a fit farther than this from every consensus position is not re-fitted (review)
    max_refit_res_rms_px=1.5,  # residual RMS (px) of an accepted re-fit
)


def setting() -> str | None:
    """The rule switched on for `batch run` (FRC_FIT_RULE), or None (the default: off)."""
    v = (os.environ.get(ENV) or "").strip()
    if not v or v.lower() in ("0", "off", "no", "none"):
        return None
    if v not in RULES:
        raise SystemExit(f"{ENV}={v!r}: unknown fit rule (known: {', '.join(RULES)})")
    return v


def applies(m: str) -> bool:
    """Only matches drawn in a composite layout are ever judged by the rule."""
    from . import layout as LAYOUT

    return LAYOUT.is_composite(LAYOUT.match_spec(m))


# ---------------------------------------------------------------------------- groups
def _tba_times(ek: str) -> tuple[dict, str | None]:
    from .tba import CACHE_DIR

    def rj(p):
        try:
            return json.loads(Path(p).read_text())
        except Exception:  # noqa: BLE001
            return None
    ms = (rj(CACHE_DIR / f"event__{ek}__matches.json") or {}).get("data") or []
    ev = (rj(CACHE_DIR / f"event__{ek}.json") or {})
    ev = ev.get("data", ev) if isinstance(ev, dict) else {}
    times = {m["key"]: (m.get("actual_time") or m.get("time") or m.get("predicted_time"))
             for m in ms if isinstance(m, dict) and m.get("key")}
    return times, (ev or {}).get("timezone")


def group_of(m: str, times: dict, tz: str | None) -> str:
    """'<event> <local date>' from the TBA schedule time, else '<event> quals' / '<event> playoffs'."""
    ek = m.split("_")[0]
    t = times.get(m)
    if t:
        try:
            from zoneinfo import ZoneInfo

            zone = ZoneInfo(tz) if tz else None
        except Exception:  # noqa: BLE001
            zone = None
        d = datetime.fromtimestamp(int(t), zone) if zone else datetime.utcfromtimestamp(int(t) - 5 * 3600)
        return f"{ek} {d.date().isoformat()}"
    return f"{ek} {'quals' if '_qm' in m else 'playoffs'}"


# ---------------------------------------------------------------------------- the decision (pure)
def _good(f: dict, p: dict) -> bool:
    """A free fit that may vote for a camera position: check_camera passed, not pinned, residual low."""
    r = f.get("res_rms")
    return bool(f.get("check_ok") and not f.get("pinned") and r is not None and np.isfinite(r)
                and r <= p["max_res_rms_px"] and np.isfinite(np.asarray(f["centre"], float)).all())


def consensus(fits: dict, p: dict = PARAMS) -> dict:
    """fits: {match: {"centre": [x, y, z], "res_rms": float, "check_ok": bool, "pinned": bool}} (own automatic fits of
    one group). The group's camera positions: clusters of good free fits (_good), each at least `min_members` fits
    within `cluster_m` of the cluster's median centre, found greedily (the densest first). A broadcast may cut between
    two cameras within one day (2026cmptx: two positions 0.8 m apart in height, experiment 50), so there can be more
    than one. Returns {"clusters": [{"centre", "members"}], "centre": the largest cluster's centre or None,
    "members": good fits, "n_members", "reason"}."""
    mem = {m: np.asarray(f["centre"], float) for m, f in fits.items() if _good(f, p)}
    out = dict(clusters=[], centre=None, members=sorted(mem), n_members=len(mem))
    left = dict(mem)
    while len(left) >= p["min_members"]:
        names = sorted(left)
        X = np.array([left[m] for m in names])
        D = np.linalg.norm(X[:, None] - X[None], axis=2)
        cnt = (D <= p["cluster_m"]).sum(1)
        i = int(np.argmax(cnt))
        if cnt[i] < p["min_members"]:
            break
        C = np.median(X[D[i] <= p["cluster_m"]], axis=0)
        for _ in range(3):   # settle: members within cluster_m of the median, median of those
            inc = [m for m in names if np.linalg.norm(left[m] - C) <= p["cluster_m"]]
            if len(inc) < p["min_members"]:
                break
            C = np.median(np.array([left[m] for m in inc]), axis=0)
        inc = [m for m in names if np.linalg.norm(left[m] - C) <= p["cluster_m"]]
        if len(inc) < p["min_members"]:
            break
        spread = float(np.median([np.linalg.norm(left[m] - C) for m in inc]))
        out["clusters"].append(dict(centre=[round(float(v), 4) for v in C], members=inc, spread_m=round(spread, 3)))
        for m in inc:
            left.pop(m)
    if out["clusters"]:
        out["centre"] = out["clusters"][0]["centre"]
        out["reason"] = "ok"
    else:
        out["reason"] = (f"no camera position with {p['min_members']} good own fits within {p['cluster_m']} m "
                         f"({len(mem)} good own fits in the group)")
    return out


def nearest_cluster(centre, cons: dict) -> tuple[dict | None, float]:
    best, bd = None, float("inf")
    for c in cons.get("clusters") or []:
        d = float(np.linalg.norm(np.asarray(centre, float) - np.asarray(c["centre"], float)))
        if d < bd:
            best, bd = c, d
    return best, bd


def decide_fit(f: dict, cons: dict, p: dict = PARAMS) -> tuple[str, list[str], dict]:
    """('accept' | 'refit' | 'review', reasons, numbers) for one own fit f (as in consensus()) of a group. Only a free
    fit can be accepted as fitted; a fit that is not accepted is re-fitted at its nearest camera position when that is
    within `refit_max_m`."""
    cl, d = nearest_cluster(f["centre"], cons)
    if cl is None:
        return "review", [f"no consensus camera position: {cons.get('reason')}"], {}
    num = dict(from_consensus_m=round(d, 3), res_rms_px=f.get("res_rms"), cluster_centre_m=cl["centre"],
               cluster_size=len(cl["members"]))
    why = []
    if not f.get("check_ok"):
        why.append("check_camera refused the free fit")
    if f.get("res_rms") is None or not np.isfinite(f["res_rms"]) or f["res_rms"] > p["max_res_rms_px"]:
        why.append(f"residual RMS {f.get('res_rms')} px > {p['max_res_rms_px']} px")
    if d > p["accept_m"]:
        why.append(f"camera {d:.2f} m from the nearest consensus position (limit {p['accept_m']} m)")
    if f.get("pinned"):
        why.append("pinned to another fit's camera, lens and principal point")
    if not why:
        return "accept", why, num
    if d > p["refit_max_m"]:
        return "review", why + [f"too far from every consensus position to re-fit there (limit {p['refit_max_m']} m)"], \
            num
    return "refit", why, num


def judge_refit(res_rms: float | None, check_ok: bool, p: dict = PARAMS) -> tuple[bool, list[str]]:
    why = []
    if not check_ok:
        why.append("check_camera refused the re-fit")
    if res_rms is None or not np.isfinite(res_rms) or res_rms > p["max_refit_res_rms_px"]:
        why.append(f"re-fit residual RMS {res_rms} px > {p['max_refit_res_rms_px']} px")
    return not why, why


# ---------------------------------------------------------------------------- reading the fits
def _rj(p: Path, default=None):
    try:
        return json.loads(Path(p).read_text())
    except Exception:  # noqa: BLE001
        return default


def fit_record(m: str) -> dict | None:
    """The own automatic fit of m as consensus()/decide_fit() read it, or None (no own batch fit: a reuse, a hand fit,
    or nothing). A fit check_camera refused (calibration_refused.json only) is included with check_ok False."""
    from .config import OUT_DIR

    od = OUT_DIR / m
    cb = _rj(od / "calibration_batch.json")
    c = _rj(od / "calibration.json")
    check_ok = c is not None
    if c is None:
        c = _rj(od / "calibration_refused.json")
    if c is None or c.get("reused_from"):
        return None
    if cb is None and check_ok:
        return None   # a hand fit: never judged by the rule
    cc = c.get("camera_check") or {}
    res = ((c.get("fit_summary") or {}).get("all") or {}).get("residual_px") or {}
    return dict(centre=c["camera"]["camera_position_m"], res_rms=res.get("rms"),
                check_ok=check_ok and not cc.get("problems") and not c.get("event_camera_check", {}).get("problems"),
                pinned=bool(c.get("pinned_to")), approved=bool((cb or {}).get("approved")),
                approved_by=(cb or {}).get("approved_by"), rule=(cb or {}).get("fit_rule"))


# ---------------------------------------------------------------------------- the re-fit at the consensus position
FREE_FILES = (("calibration.json", "calibration_free.json"), ("landmarks.json", "landmarks_free.json"),
              ("calibration_overlay.png", "calibration_overlay_free.png"),
              ("calibration_topdown.png", "calibration_topdown_free.png"),
              ("calibration_refused.json", "calibration_free_refused.json"))


def refit_at_centre(m: str, centre, source: str, p: dict = PARAMS) -> dict:
    """Fit m's camera again with its centre held at `centre` (aim, focal length, lens, aspect and principal point free,
    with the same lens prior as the free fit), from the free fit's aim. The free fit's files are kept beside it
    (FREE_FILES). Returns {"ok": bool, "res_rms": ..., "check_ok": ..., "problems": [...]}; on a refusal the free
    fit's files are put back as they were."""
    from . import field as F
    from . import field_landmarks as FL
    from .config import OUT_DIR

    od = OUT_DIR / m
    src = od / "calibration.json" if (od / "calibration.json").exists() else od / "calibration_refused.json"
    own = F.Camera.from_dict(json.loads(src.read_text())["camera"])
    prior = (_rj(od / "landmarks.json", {}) or {}).get("fit_prior") or "rectilinear"
    for a, b in FREE_FILES:
        (od / b).unlink(missing_ok=True)
        if (od / a).exists():
            (od / a).replace(od / b)
    f = F.centre_form(own)
    f["center"] = np.asarray(centre, float)
    start = F.camera_from_form(f)
    out = dict(ok=False, res_rms=None, check_ok=False, problems=[])
    try:
        FL.build_auto(m, trusted=start, trusted_source=source, pin_free=("k", "log_aspect", "cx", "cy"),
                      fit_prior=prior, verbose=False)
        c = F.run(m)
        out.update(check_ok=True, res_rms=((c["fit_summary"]["all"].get("residual_px") or {}).get("rms")),
                   camera=c["camera"])
        ok, why = judge_refit(out["res_rms"], True, p)
        if not ok:   # check_camera passed it, the rule does not: the free fit goes back
            (od / "calibration.json").replace(od / "calibration_refused.json")
            raise RuntimeError("; ".join(why))
        out["ok"] = True
    except Exception as e:  # noqa: BLE001 - CalibrationRefused or a failed fit: the free fit stays
        out["problems"] = [f"{type(e).__name__}: {e}"[:400]]
        rf = _rj(od / "calibration_refused.json")
        if rf:
            out["res_rms"] = ((rf.get("fit_summary") or {}).get("all") or {}).get("residual_px", {}).get("rms")
            out["refit_refused"] = (rf.get("camera_check") or {}).get("problems")
            (od / "calibration_refused.json").replace(od / "calibration_refit_refused.json")
            out["problems"] = [re.sub(r" \(fit kept in [^)]*\)", "", q) + " (the re-fit is kept as calibration_refit_refused"
                               ".json; calibration.json is the free fit again)" for q in out["problems"]]
        for name in ("landmarks.json", "calibration_overlay.png", "calibration_topdown.png"):
            if (od / name).exists():
                (od / name).replace(od / name.replace(".", "_refit.", 1))
        for a, b in FREE_FILES:   # the free fit back in place
            if (od / b).exists():
                (od / b).replace(od / a)
    return out


# ---------------------------------------------------------------------------- applying the rule to an event
def _detect_done(m: str) -> bool:
    from .config import OUT_DIR

    if (OUT_DIR / m / "detections.csv").exists():      # also a detection run by hand, which no status.json tells of
        return True
    st = _rj(OUT_DIR / m / "status.json", {}) or {}
    return ((st.get("stages") or {}).get("detect") or {}).get("status") in ("ok", "adopted")


def _copies_of(root: str, names: list[str]) -> list[str]:
    from .config import OUT_DIR

    out = []
    for m in names:
        c = _rj(OUT_DIR / m / "calibration.json")
        if c and c.get("reused_from") == root:
            out.append(m)
    return out


def _now() -> str:
    from datetime import timezone

    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def record(m: str, decision: str, reasons: list[str], numbers: dict, cons: dict, group: str, p: dict,
           refit: dict | None = None) -> dict:
    """Write the rule's outcome into calibration_batch.json (created for a free fit check_camera refused)."""
    from .config import OUT_DIR, write_atomic

    path = OUT_DIR / m / "calibration_batch.json"
    cb = _rj(path, {}) or {}
    if not cb:
        cb = {"method": "batch automatic calibration (refused by check_camera; fit_rule re-fit)", "needs_review": True,
              "approved": False, "at": _now()}
    rec = dict(rule=RULE, at=_now(), group=group, decision=decision, reasons=reasons, **numbers,
               group_good_fits=cons.get("n_members"),
               group_positions=[dict(centre_m=c["centre"], fits=len(c["members"]), spread_m=c["spread_m"])
                                for c in cons.get("clusters") or []],
               params=dict(p))
    if refit:
        rec["refit"] = {k: v for k, v in refit.items() if k != "camera"}
    cb["fit_rule"] = rec
    if decision in ("accept", "accept_refit"):
        cb.update(approved=True, needs_review=False, approved_at=rec["at"], approved_by=BY, approved_by_rule=True)
        if decision == "accept_refit":
            c = _rj(OUT_DIR / m / "calibration.json") or {}
            fs = (c.get("fit_summary") or {}).get("all") or {}
            cb["free_fit"] = {k: cb.get(k) for k in ("method", "camera_position_m", "fx", "residual_px", "heldout_px")}
            cb.update(method=(cb.get("method") or "batch automatic calibration") +
                      f"; re-fit with the camera centre held at the {group} consensus ({RULE})",
                      camera_position_m=c["camera"]["camera_position_m"], fx=c["camera"]["fx"],
                      residual_px=fs.get("residual_px"), heldout_px=fs.get("heldout_px"),
                      camera_check=c.get("camera_check"), pinned_to=None)
    write_atomic(path, json.dumps(cb, indent=1, default=float))      # a record cut off in the middle would read as none: a hand fit, trusted
    return rec


def _update_copies(root: str, copies: list[str]) -> None:
    """Matches that reuse `root` get its new calibration (their own reuse check kept)."""
    from .config import OUT_DIR, write_atomic

    new = _rj(OUT_DIR / root / "calibration.json")
    for m in copies:
        old = _rj(OUT_DIR / m / "calibration.json") or {}
        d = dict(new, reused_from=root, reuse_check=old.get("reuse_check"),
                 reuse_note=f"root re-fitted by {RULE} at {_now()}; the reuse check was made against the free fit")
        write_atomic(OUT_DIR / m / "calibration.json", json.dumps(d, indent=1, default=float))


def apply(ek: str, matches: list[str] | None = None, p: dict = PARAMS, refit: bool = True, dry_run: bool = False,
          log=print) -> dict:
    """Judge the own automatic fits of event ek with the rule (matches: only the fits these matches use; None: every
    unapproved own fit of the event). Consensus positions are taken over all own fits of the event in OUT_DIR.
    A fit is re-fitted only when neither it nor a match reusing it has been through detection. Returns
    {root: outcome}, outcome = {"decision": accept | accept_refit | review | approved_before | ..., "reasons", ...}."""
    from collections import defaultdict

    from .config import OUT_DIR

    times, tz = _tba_times(ek)
    names = sorted(d.name for d in OUT_DIR.iterdir() if d.is_dir() and d.name.startswith(ek + "_")) \
        if OUT_DIR.exists() else []
    names = [m for m in names if applies(m)]
    recs = {m: r for m in names if (r := fit_record(m)) is not None}
    groups: dict[str, dict] = defaultdict(dict)
    for m, r in recs.items():
        groups[group_of(m, times, tz)][m] = r
    if matches is None:
        targets = set(recs)
    else:
        targets = set()
        for m in matches:
            c = _rj(OUT_DIR / m / "calibration.json") or {}
            root = c.get("reused_from") or m
            if root in recs:
                targets.add(root)
    out = {}
    for g, fits in sorted(groups.items()):
        cons = consensus(fits, p)
        log(f"{RULE} {g}: {cons['n_members']} good own fits of {len(fits)}, camera positions "
            + ("; ".join(f"{c['centre']} ({len(c['members'])} fits, spread {c['spread_m']} m)" for c in cons["clusters"])
               if cons["clusters"] else f"none ({cons['reason']})"))
        for m in sorted(fits):
            if m not in targets:
                continue
            r = fits[m]
            if r["approved"]:
                out[m] = dict(decision="approved_before", by=r.get("approved_by"), group=g)
                continue
            dec, why, num = decide_fit(r, cons, p)
            res = None
            if dec == "refit":
                copies = _copies_of(m, names)
                if not refit:
                    dec, why = "review", why + ["re-fit switched off"]
                elif any(_detect_done(x) for x in [m] + copies):
                    dec, why = "review", why + ["not re-fitted: detection already ran on this fit"]
                elif dry_run:
                    dec = "would_refit"
                else:
                    res = refit_at_centre(m, num["cluster_centre_m"], f"{RULE} consensus {g}", p)
                    if res["ok"]:
                        dec = "accept_refit"
                        _update_copies(m, copies)
                    else:
                        dec, why = "review", why + ["re-fit at the consensus position not accepted: "
                                                    + "; ".join(res.get("problems") or [])]
            rec = dict(decision=dec, reasons=why, group=g, **num)
            if res:
                rec["refit"] = {k: v for k, v in res.items() if k != "camera"}
            if not dry_run:
                record(m, dec, why, num, cons, g, p, res)
            out[m] = rec
            log(f"  {m}: {dec}" + (f" ({'; '.join(why)})" if why else ""))
    return out
