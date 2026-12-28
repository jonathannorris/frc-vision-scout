"""Validation of the per-robot fuel split (used by fuel.run; numbers go to fuel_report.json 'validation').

1. Solo-shooter windows (ground truth for free). Seeds: hand-labelled 1 s clips (data/work/<match>/shots/truth.json)
   where exactly one robot of an alliance is labelled shooting at its hub and both partners are labelled NOT
   shooting. Launch window L = [start - 20, start + 30) (labels count flights launched up to ~0.7 s before the
   clip). The window is extended on each side (at most EXT_MAX) only over frames where the detector has no
   evidence for the partners or the human player; that extension is NOT hand-verified. Every ball counted in
   C = [E0 + lag_hi, E1 + lag_lo] (lag_lo/hi = the kernel's plausible launch window) must have been launched
   inside E, hence by the shooter. Windows where C is empty (E too short) are listed but not scored. The
   human player counts as a partner. A clip whose note mentions human-player throws ('HP') is skipped; in the
   other clips the labeller described every flight and saw none from the human player, so detected
   human-player launches inside L are treated as false, like partner launches labelled not shooting.
   Score: the share of C's counted balls the method gives the true shooter (fractional), per scenario.
2. Two-shooter windows: eye-judged fractions in data/work/<match>/fuel/eye_checks.json compared with the
   method's split of the balls whose estimated launch frame lies in the window, among the robots judged
   (balls the method gives to anyone else, e.g. the human player, are reported as other_share).
3. Thin evidence: counted balls far exceeding what the detected evidence predicts (diagnostic for balls
   from undetected shooters being given to a robot that has only a little evidence).
"""
from __future__ import annotations

import json

import numpy as np

from ...config import work_dir
from ... import config as cfg

EXT_MAX = 180       # frames each side
THIN_RATIO = 0.3    # expected / counted below this (2 s windows) -> thin evidence


def _partner_evidence(inp, al: str, shooter: str) -> np.ndarray:
    from .fuel import Config, contributions, evidence, sources

    C = contributions(inp, Config(eff="none", r2b3="real", cand="split"))
    E = evidence(inp, C, al)
    S = sources(al)
    return np.stack([E[j] for j, s in enumerate(S) if s != shooter]).sum(0), E[S.index("HP")]


def _m(inp, f: int) -> int:
    """a hand-labelled video frame as the frame the fuel model works on (match frames when a broadcast stall was cut,
    fuel.load_inputs)"""
    fm = inp.extra.get("fm")
    return int(f) if fm is None or fm.empty else int(fm.to_m(int(f)))


def solo_windows(inp, K: np.ndarray) -> tuple[list, list]:
    from .fuel import AL_SLOTS

    path = work_dir(inp.match_id, "shots") / "truth.json"
    if not path.exists():
        return [], [dict(reason="no truth.json")]
    T = json.loads(path.read_text())
    nz = np.flatnonzero(K > 0)
    lag_lo, lag_hi = int(nz.min()), int(nz.max())
    wins, skipped = [], []
    for c in T["clips"]:
        a = _m(inp, int(c["start"]))
        for al, slots in AL_SLOTS.items():
            lab = {s: c["robots"].get(s, {}) for s in slots}
            sh = [s for s in slots if lab[s].get("shooting") is True and lab[s].get("target", "own_hub") in ("own_hub", "")]
            no = [s for s in slots if lab[s].get("shooting") is False]
            if len(sh) != 1 or len(no) != 2:
                continue
            s = sh[0]
            if lab[s].get("target", "") != "own_hub":
                skipped.append(dict(clip=c["id"], slot=s, reason="labelled target not own_hub"))
                continue
            pe, hp = _partner_evidence(inp, al, s)
            L0, L1 = a - 20 - inp.f0, a + 30 - inp.f0
            if "HP" in c.get("note", "") and hp[max(0, L0):L1].sum() > 0:
                skipped.append(dict(clip=c["id"], slot=s, reason="clip note mentions human-player throws and "
                                                                  "human-player launches were detected in it"))
                continue
            other = pe + hp
            other[max(0, L0):L1] = 0          # inside the clip partners are labelled not shooting
            e0 = L0
            while e0 > 0 and L0 - e0 < EXT_MAX and other[e0 - 1] == 0:
                e0 -= 1
            e1 = L1
            while e1 < inp.n and e1 - L1 < EXT_MAX and other[e1] == 0:
                e1 += 1
            c0, c1 = e0 + lag_hi, e1 - 1 + lag_lo
            rec = dict(clip=c["id"], alliance=al, slot=s, team=inp.teams[s], labelled_launch_frames=[a - 20, a + 29],
                       sure=lab[s].get("sure"), launch_window=[int(e0 + inp.f0), int(e1 - 1 + inp.f0)],
                       extension_s=[round((L0 - e0) / cfg.FPS, 1), round((e1 - L1) / cfg.FPS, 1)],
                       partner_false_launches_in_clip=round(float(pe[max(0, L0):L1].sum()), 1),
                       hp_false_launches_in_clip=round(float(hp[max(0, L0):L1].sum()), 1))
            if c1 < c0 or c1 >= inp.n:
                rec["reason"] = "window too short for the lag spread (no counter frame is isolated)"
                skipped.append(rec)
                continue
            rec["counter_window"] = [int(c0 + inp.f0), int(c1 + inp.f0)]
            rec["counted"] = int(inp.inc[al][c0:c1 + 1].sum())
            wins.append(rec)
    return wins, skipped


def score_solo(inp, results: dict, wins: list) -> dict:
    from .fuel import sources

    out = {}
    for k, r in results.items():
        rows = []
        for w in wins:
            al, s = w["alliance"], w["slot"]
            S = sources(al)
            c0, c1 = w["counter_window"][0] - inp.f0, w["counter_window"][1] - inp.f0
            y = float(inp.inc[al][c0:c1 + 1].sum())
            if y == 0:
                continue
            fr = r.frac[al][:, c0:c1 + 1].sum(1)
            un = float(r.unattr[al][c0:c1 + 1].sum())
            rows.append(dict(clip=w["clip"], slot=s, counted=int(y), shooter=round(fr[S.index(s)] / y, 3),
                             partners=round(sum(fr[j] for j, x in enumerate(S) if x not in (s, "HP")) / y, 3),
                             hp=round(fr[S.index("HP")] / y, 3), unattributed=round(un / y, 3)))
        tot = sum(x["counted"] for x in rows)
        out[k] = dict(windows=rows, balls=tot,
                      pooled_shooter_share=round(sum(x["shooter"] * x["counted"] for x in rows) / tot, 3) if tot else None,
                      min_shooter_share=min((x["shooter"] for x in rows), default=None))
    return out


def two_shooter(inp, results: dict) -> dict:
    path = work_dir(inp.match_id, "fuel") / "eye_checks.json"
    if not path.exists():
        return dict(available=False)
    E = json.loads(path.read_text())
    out = dict(available=True, method=E.get("method", ""), windows=[])
    for w in E["windows"]:
        al = w["alliance"]
        a, b = (_m(inp, x) for x in w["launch_frames"])
        rec = dict(id=w["id"], alliance=al, launch_frames=[a, b], eye=w["eye_fraction"], eye_note=w.get("note", ""),
                   eye_uncertainty=w.get("uncertainty"), method={})
        for k, r in results.items():
            B = r.balls[al]
            x = B[(B.launch_est >= a) & (B.launch_est <= b)]
            xr = x[x.src.isin(list(w["eye_fraction"]))]
            n = len(xr)
            rec["method"][k] = dict(balls=len(x), balls_listed_robots=n,
                                    other_share=round(1 - n / len(x), 3) if len(x) else None,
                                    **{s: round(float((xr.src == s).mean()), 3) if n else None
                                       for s in w["eye_fraction"]})
        est = rec["method"]["est"]
        rec["abs_diff_est"] = {s: (round(abs(est[s] - w["eye_fraction"][s]), 3) if est[s] is not None else None)
                               for s in w["eye_fraction"]}
        out["windows"].append(rec)
    d = [max(v for v in r["abs_diff_est"].values() if v is not None) for r in out["windows"]
         if any(v is not None for v in r["abs_diff_est"].values())]
    out["est_max_abs_diff_per_window"] = d
    out["est_mean_abs_diff"] = round(float(np.mean(d)), 3) if d else None
    for k in results:
        dd = []
        for r in out["windows"]:
            m = r["method"][k]
            vals = [abs(m[s] - r["eye"][s]) for s in r["eye"] if m[s] is not None]
            if vals:
                dd.append(max(vals))
        out.setdefault("mean_abs_diff_by_scenario", {})[k] = round(float(np.mean(dd)), 3) if dd else None
    return out


def thin_evidence(inp, res) -> dict:
    from .fuel import ALLIANCES

    out = {}
    for al in ALLIANCES:
        y = inp.inc[al].astype(float)
        # expected counted balls from the evidence: frac already sums to y; use the raw weighted evidence instead
        B = res.balls[al]
        two_s = 2 * int(round(cfg.FPS))
        ys = np.convolve(y, np.ones(two_s), "same")
        # evidence mass (launch-equivalents) in the plausible window of each counter frame
        from .fuel import contributions, evidence

        C = contributions(inp, res.cfg)
        E = evidence(inp, C, al).sum(0)
        Kbox = (res.K > 0).astype(float)
        ev = np.convolve(E, Kbox)[:inp.n] / max(Kbox.sum(), 1) * two_s   # launches per 2 s in the window
        thin = (ys >= 3) & (ev < THIN_RATIO * ys) & (y > 0)
        idx = np.flatnonzero(thin)
        eps = []
        if len(idx):
            cut = np.flatnonzero(np.diff(idx) > 30) + 1
            for g in np.split(idx, cut):
                eps.append(dict(counter_frames=[int(g.min() + inp.f0), int(g.max() + inp.f0)],
                                balls=int(y[g].sum())))
        tb = B[np.isin(B.c.to_numpy() - inp.f0, idx)]
        out[al] = dict(balls=int(y[thin].sum()), episodes=eps, credited_to=tb.src.value_counts().to_dict())
    out["definition"] = (f"counter frames where the balls counted in a 2 s window exceed 1/{THIN_RATIO:g} x the "
                         "detected launches (est evidence, before efficiency) per 2 s in the plausible launch window; "
                         "such balls are still credited (some evidence exists) but rest on thin evidence")
    return out


def validate_all(inp, results: dict, kparams) -> dict:
    est = results["est"]
    wins, skipped = solo_windows(inp, est.K)
    v = dict(solo=dict(definition=__doc__.split("1. ")[1].split("2. ")[0].strip(), windows=wins, skipped=skipped,
                       scores=score_solo(inp, results, wins)))
    v["two_shooter"] = two_shooter(inp, results)
    v["thin_evidence"] = thin_evidence(inp, est)
    notes = {}
    ts = v["two_shooter"]
    if ts.get("available"):
        per = {}
        for w in ts["windows"]:
            for s, e in w["eye"].items():
                m = w["method"]["est"][s]
                if m is not None:
                    per.setdefault(s, []).append((w["id"], e, m))
        for s, lst in per.items():
            d = max(abs(e - m) for _, e, m in lst)
            notes[s] = (f"split with its partner checked by eye in {len(lst)} co-shooting windows: method within "
                        f"{d:.2f} of the eye share (eye judgement +-0.15-0.2)")
    for al in ("red", "blue"):
        for src, n in v["thin_evidence"][al]["credited_to"].items():
            if src in notes and n >= 10:
                notes[src] += (f"; {n} of its balls were counted while its detected launches were far fewer than the "
                               "counted balls (dense stream undercounted by the detector; credited because it was the "
                               "only shooter with evidence)")
    v["notes"] = notes
    return v
