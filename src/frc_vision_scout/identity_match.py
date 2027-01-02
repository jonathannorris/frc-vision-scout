"""Matcher first, reader as fallback (FRC_IDENTITY_MODE=matcher_first; experiments 28 and 41, built in experiment 44).

With automatic identity on (FRC_IDENTITY_AUTO=1 / `batch run --identity`) and this mode chosen, the batch names robots
with the same-robot matcher and runs the bumper-number reader (identity.py) only when a fixed rule says the matcher's
answer is not good enough. Chosen by name only: FRC_IDENTITY_MODE unset or empty means "combined" (identity_combine.py,
the default since 19 Dec 2026), "reader" is the reader alone as before.

Steps per match (the batch runs them; batch_matcher.py):
  track_noreads  the tracker with no automatic reads (hand reads still count); its tracks are where the matcher looks
  match          GPU: crops twice a second on those tracks, matcher embedding, gate, stretches (identity_match_model.py)
  match_decide   each stretch's crops are compared with the event's photo library as it stood after every earlier
                 match of the event (identity_library.py); the alliance's three stretches are assigned jointly; a
                 confident stretch (slot margin >= TAU) becomes "matcher reads" in data/out/<m>/match_reads.json.
                 Also here: the reasons to call the reader that are known before the second tracker pass (seed,
                 failed, short alliance by the detector) -- when one holds, track_matched is skipped
  track_matched  the tracker with the matcher reads as constraints (no vote fill); named_by "matcher"
  rule           RULE_DOC: does the reader run? If not, track_matched IS the final track and identify is "skipped"
  identify       (rule fired) the reader as today, end views tied to its own tracker pre-pass
  track          (rule fired) the tracker with the reader's reads, as today
  library        this match's own photos go into the event library for later matches

Files: data/work/<m>/matcher/ (track_noreads/, crops.csv.gz, emb.npz, stretch_frames.csv.gz, timing.json,
decide.csv.gz, stretch_labels.json, decision.json, track_matched/, rule.json); data/out/<m>/match_reads.json (matcher
answers as reads; auto_reads.json stays the reader's own file).

The decision functions (stretch_scores, joint, decide_match, pseudo_reads, stretch_labels, map_to_tracks) and the rule
are experiment 28's d28.py, unchanged; the rule's thresholds are the ones frozen before experiment 28's runs.
Settings (environment; defaults = experiment 28):
  FRC_IDENTITY_MODE          combined (default) | reader | matcher_first | matcher_only
  FRC_MATCHER_MODEL          folder of a trained matcher run (config.json + checkpoint; default
                             data/work/models/matcher/v2_a when that folder exists)
  FRC_MATCHER_CKPT           checkpoint file in that folder (default: config.json "ckpt", else the step experiment 28
                             chose for the two known runs, KNOWN_CKPT)
  FRC_MATCHER_GATE           gate_model.npz (default <model folder>/gate_model.npz)
  FRC_MATCHER_BASE_LIBRARY   folder with library.csv + library.npz: photos of earlier events embedded with THIS model
                             (default data/work/models/matcher/base_library when that folder exists)
  FRC_MATCHER_EARLIER_EVENTS which events' base photos may be used: "season" (default: every other event of the same year with
                             dates in the TBA cache, data/tba), "earlier" (events that ended before this one began), or a comma list
  FRC_MATCHER_LIBRARY        store root (default data/work/library_match)
  FRC_MATCHER_DEVICE         auto (default) | cuda | cpu | mps
  FRC_NEURAL_MATCHER         on a Mac with MPS the matcher uses Core ML, checked against PyTorch first (default). 0 or off: PyTorch on MPS
  FRC_MATCHER_SEED 10, FRC_MATCHER_TAU 0.10, FRC_MATCHER_COVER_MIN 0.50, FRC_MATCHER_DISAGREE_S 5,
  FRC_MATCHER_DISAGREE_SHARE 0.10, FRC_MATCHER_RATE 2 (crops per second), FRC_MATCHER_PER_MATCH 10,
  FRC_MATCHER_SELF_MAX 40
No torch here (the decision runs in the batch's main process); the GPU pass is identity_match_model.py.
"""
from __future__ import annotations

import hashlib
import itertools
import json
import os
import shutil
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from . import config as cfg
from . import track_gaps as TG

MODE_ENV = "FRC_IDENTITY_MODE"
MODES = ("reader", "matcher_first", "matcher_only", "combined")
FPS = 30
PERMS = list(itertools.permutations(range(3)))
MATCH_READS_FILE = "match_reads.json"
# the step experiment 28 chose per trained run (exp19 best_ckpt()); used when the run's config.json names none
KNOWN_CKPT = {"r4d_base_onwin": "ckpt_step001500_ema.pt", "r4d_base_onbar": "ckpt_step002000_ema.pt",
              "v2_a": "ckpt_step001000_raw.pt"}   # v2_a: experiment 56's run, the one experiment 71 combined with
# default places of the matcher's files (used when the settings are not given and the folders exist)
DEFAULT_MODEL_DIR = cfg.WORK_DIR / "models" / "matcher" / "v2_a"
DEFAULT_BASE_LIBRARY = cfg.WORK_DIR / "models" / "matcher" / "base_library"
# the stages only matcher first has (status.json); "soft": a failure sends the match to the reader, not to failed:
MATCHER_STAGES = ("track_noreads", "match", "match_decide", "track_matched")
SOFT_STAGES = MATCHER_STAGES
TRACK_COPY = ("tracks.csv", "identities.json", "identity.json", "robot_summary.csv", "track_report.json",
              "identity_sheet.png", TG.FILE)
JOINS_FILE = "identity_joins.json"   # kept with a pass for risky_cut and the grades (not in files.json: it does not count in restore's comparison)
RISKY_CUT_ENV = "FRC_MATCHER_RISKY_CUT"


def neural_requested(device: str) -> bool:
    """Core ML for the matcher: on by default on a Mac, like the finder's. FRC_NEURAL_MATCHER=0 or off is the way back; unset, FRC_NEURAL_ENGINE=0 or off turns both off."""
    own, both = (os.environ.get(k, "").strip().lower() for k in ("FRC_NEURAL_MATCHER", "FRC_NEURAL_ENGINE"))
    return sys.platform == "darwin" and device in ("auto", "mps") and (own in ("1", "on", "true", "yes") if own else both not in ("0", "off", "false", "no"))


def identity_mode() -> str:
    """FRC_IDENTITY_MODE: combined (the default, also when unset or empty; experiment 71: the reader on every match,
    the matcher's steps as well, and the final tracker pass uses both by identity_combine.py's rule; where the matcher
    cannot run the match is named by the reader alone and the reason recorded, identity_combine.naming_plan), reader
    (the reader alone, as before 19 Dec 2026), matcher_first, matcher_only (experiment 56: the matcher-first chain
    with the reader never called; for comparing the two naming methods); anything else is an error."""
    v = os.environ.get(MODE_ENV, "").strip().lower().replace("-", "_")
    if not v:
        return "combined"
    if v not in MODES:
        raise ValueError(f"{MODE_ENV}={v!r}: must be one of {', '.join(MODES)}")
    return v


def matcher_chain() -> bool:
    """The matcher's chain of steps runs: matcher_first, matcher_only or combined."""
    return identity_mode() in ("matcher_first", "matcher_only", "combined")


def combined_mode() -> bool:
    """FRC_IDENTITY_MODE=combined (experiment 71): the reader always runs and the final track merges both."""
    return identity_mode() == "combined"


def reader_allowed() -> bool:
    """False only for matcher_only: the rule is still worked out and recorded, but the reader is never called and the
    pass with the matcher's names is always the final track (also on the event's first matches)."""
    return identity_mode() != "matcher_only"


@dataclass(frozen=True)
class Settings:
    seed: int = 10
    tau: float = 0.10
    cover_min: float = 0.50
    disagree_s: int = 5
    disagree_share: float = 0.10
    rate: float = 2.0
    per_match: int = 10
    self_max: int = 40
    flag_ge3: float = 0.045   # track_noshow.FLAG_GE3 (the detector part of the no-show flag test)
    min_ge2: float = 0.30     # track_noshow.MIN_GE2


def settings() -> Settings:
    from .track_noshow import FLAG_GE3, MIN_GE2

    def num(k, typ, d):
        v = os.environ.get(k, "").strip()
        return typ(v) if v else d
    return Settings(seed=num("FRC_MATCHER_SEED", int, 10), tau=num("FRC_MATCHER_TAU", float, 0.10),
                    cover_min=num("FRC_MATCHER_COVER_MIN", float, 0.50),
                    disagree_s=num("FRC_MATCHER_DISAGREE_S", int, 5),
                    disagree_share=num("FRC_MATCHER_DISAGREE_SHARE", float, 0.10),
                    rate=num("FRC_MATCHER_RATE", float, 2.0), per_match=num("FRC_MATCHER_PER_MATCH", int, 10),
                    self_max=num("FRC_MATCHER_SELF_MAX", int, 40), flag_ge3=FLAG_GE3, min_ge2=MIN_GE2)


def rule_doc(s: Settings | None = None) -> str:
    """The rule as written to every record (experiment 28's d28.rule_doc with the settings in use)."""
    s = s or settings()
    return (
        "The reader runs on a match when ANY of: "
        f"(seed) it is among the event's first {s.seed} qualification matches in schedule order (counted from the "
        "event's photo library store: earlier qualification matches that went through matcher first); "
        "(unnamed) after the second tracker pass (matcher answers as reads) a robot slot that is not absent has no team, "
        "or its team came only from the tracker's vote fill; "
        f"(weak) a slot's team is backed by confident matcher answers (slot margin >= {s.tau}) in fewer than "
        f"{s.cover_min:.0%} of the slot's in-match robot-seconds; "
        f"(disagree) confident matcher answers name another team for the slot in >= {s.disagree_s} robot-seconds and "
        f">= {s.disagree_share:.0%} of its answered robot-seconds (this covers slots named by elimination that the "
        "matcher contradicts); "
        f"(short) the detector sees a short-handed alliance: three of its robots together in < {s.flag_ge3:.1%} of match "
        f"frames and two in >= {s.min_ge2:.0%} (track_noshow.py's flag test, detector part), or the second pass's no-show "
        "rule emptied or flagged an alliance; "
        "(failed) a matcher or tracker step failed. "
        "Matcher seconds are mapped onto the second pass's tracks by position (same alliance, nearest within 1.0 m). "
        "Seed, failed and the detector part of short are known before the second pass; when one holds, that pass is "
        "skipped.")


# ------------------------------------------------------------------ files and model
def matcher_path(m: str, *parts: str) -> Path:
    """data/work/<m>/matcher/<parts...> (not created)."""
    return cfg.WORK_DIR.joinpath(m, "matcher", *parts)


def match_dir(m: str, *sub: str) -> Path:
    d = cfg.WORK_DIR / m / "matcher"
    for s_ in sub:
        d = d / s_
    d.mkdir(parents=True, exist_ok=True)
    return d


def _sha_file(p: Path, n: int = 16) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for b in iter(lambda: fh.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()[:n]


_FILES: dict = {}


def matcher_files() -> dict:
    """The matcher's files from the settings: {run_dir, ckpt, gate, base_library, model_id, ...}. Raises a readable
    error when a setting is missing or a file does not exist. model_id names the checkpoint by its own bytes, so the
    photo library store never mixes embeddings of two models."""
    key = tuple(os.environ.get(k, "") for k in ("FRC_MATCHER_MODEL", "FRC_MATCHER_CKPT", "FRC_MATCHER_GATE",
                                                 "FRC_MATCHER_BASE_LIBRARY"))
    if key in _FILES:
        return _FILES[key]
    run_dir, ckpt, gate, base = key
    if not run_dir and DEFAULT_MODEL_DIR.is_dir():
        run_dir = str(DEFAULT_MODEL_DIR)
    if not base and DEFAULT_BASE_LIBRARY.is_dir():
        base = str(DEFAULT_BASE_LIBRARY)
    if not run_dir:
        raise RuntimeError(f"the matcher needs FRC_MATCHER_MODEL=<folder of a trained matcher run (config.json + "
                           f"checkpoint)>, or that folder at {DEFAULT_MODEL_DIR}; see docs/identity.md")
    rd = Path(run_dir)
    if not (rd / "config.json").exists():
        raise RuntimeError(f"FRC_MATCHER_MODEL={rd}: no config.json there")
    conf = json.loads((rd / "config.json").read_text())
    ckpt = ckpt or conf.get("ckpt") or KNOWN_CKPT.get(rd.name)
    if not ckpt or not (rd / ckpt).exists():
        raise RuntimeError(f"FRC_MATCHER_MODEL={rd}: checkpoint {ckpt!r} not found (set FRC_MATCHER_CKPT)")
    gp = Path(gate) if gate else rd / "gate_model.npz"
    if not gp.exists():
        raise RuntimeError(f"matcher gate {gp} not found (set FRC_MATCHER_GATE)")
    if not base:
        raise RuntimeError(f"the matcher needs FRC_MATCHER_BASE_LIBRARY=<folder with library.csv and library.npz "
                           f"embedded with this matcher>, or that folder at {DEFAULT_BASE_LIBRARY}")
    bp = Path(base)
    for f in ("library.csv", "library.npz"):
        if not (bp / f).exists():
            raise RuntimeError(f"FRC_MATCHER_BASE_LIBRARY={bp}: no {f}")
    sha = _sha_file(rd / ckpt, 12)
    out = {"run_dir": str(rd), "ckpt": ckpt, "gate": str(gp), "base_library": str(bp),
           "model_id": f"{rd.name}__{Path(ckpt).stem}__{sha}", "ckpt_sha": sha,
           "gate_sha": _sha_file(gp, 12), "base_library_sha": _sha_file(bp / "library.npz", 12)}
    _FILES[key] = out
    return out


def check_setup() -> dict:
    """matcher_files() plus the Hugging Face cache check for DINOv2 (offline): used before a batch starts."""
    f = matcher_files()
    hf = Path(os.environ.get("HF_HOME") or Path.home() / ".cache" / "huggingface")
    if not any((hf / "hub").glob("models--facebook--dinov2-base/snapshots/*/config.json")):
        raise RuntimeError(f"DINOv2-base is not in the Hugging Face cache {hf} (HF_HOME); the matcher runs offline")
    return f


# ------------------------------------------------------------------ track pass copies
TRACK_CHECK = ("tracks.csv", "identities.json", "robot_summary.csv", "track_report.json", TG.FILE)   # restore compares these


def save_track_pass(m: str, name: str) -> dict:
    """Copy the tracker's published files of the pass just run (data/out/<m>/) to data/work/<m>/matcher/<name>/, byte
    for byte (the next pass overwrites them), plus the no-show block of its log. Returns {file: sha}."""
    od, dd = cfg.out_dir(m), match_dir(m, name)
    for f in dd.iterdir():
        f.unlink()
    shas = {}
    for f in TRACK_COPY:
        if (od / f).exists():
            shutil.copyfile(od / f, dd / f)
            shas[f] = _sha_file(od / f)
    if (od / JOINS_FILE).exists():
        shutil.copyfile(od / JOINS_FILE, dd / JOINS_FILE)
    sd = cfg.WORK_DIR / m / "track" / "slot_dets.json"
    if sd.exists():
        shutil.copyfile(sd, dd / "slot_dets.json")
    rep = json.loads((od / "track_report.json").read_text())
    lg = rep.get("pipeline_log", {})
    (dd / "track_log.json").write_text(json.dumps(
        {k: lg.get(k) for k in ("no_show", "solver_status", "milp_status", "tracklets", "tracklets_seeded",
                                "auto_reads", "bumper_reads", "end_frame")}, default=str, indent=1))
    (dd / "files.json").write_text(json.dumps(shas))
    return shas


def restore_track_pass(m: str, name: str) -> bool:
    """Put a saved pass's files back into data/out/<m>/ when its tracks differ from what is there (another tracker
    run, e.g. the reader's, overwrote them). identity.json is rewritten afterwards (finalise_identity) and the identity
    sheet may have been turned into a JPEG by trim, so neither counts in the comparison. True when restored."""
    od, dd = cfg.out_dir(m), match_dir(m, name)
    shas = json.loads((dd / "files.json").read_text())
    if all((od / f).exists() and _sha_file(od / f) == s for f, s in shas.items() if f in TRACK_CHECK):
        return False
    for f in shas:
        shutil.copyfile(dd / f, od / f)
    for f in {"identity.json", TG.FILE} - set(shas):   # the saved pass wrote none: one from another run must not survive
        (od / f).unlink(missing_ok=True)
    if (dd / JOINS_FILE).exists():
        shutil.copyfile(dd / JOINS_FILE, od / JOINS_FILE)
    else:      # the grades take the joins for those of these tracks
        (od / JOINS_FILE).unlink(missing_ok=True)
    (od / "identity_sheet.jpg").unlink(missing_ok=True)   # trim makes it again from the restored PNG
    if (dd / "slot_dets.json").exists():
        shutil.copyfile(dd / "slot_dets.json", cfg.WORK_DIR / m / "track" / "slot_dets.json")
    return True


def pass_tracks_path(m: str, name: str) -> Path:
    return match_dir(m, name) / "tracks.csv"


# ------------------------------------------------------------------ experiment 22/28 decision (verbatim)
def stretch_scores(X, protos):
    C = X.C
    S3 = np.zeros((len(C), 3))
    for al in ("red", "blue"):
        a = (C.slot.str[0] == al[0].upper()).to_numpy()
        for j, v in enumerate(protos[al]):
            if v is None:
                continue
            u = v / (np.linalg.norm(v) + 1e-9)
            S3[a, j] = X.e[a] @ u
    sc = {}
    q = C[C.stretch >= 0]
    for (s, k), g in q.groupby(["slot", "stretch"]):
        u = g[g.gate_pass] if g.gate_pass.any() else g
        sc[(s, int(k))] = S3[u.index.to_numpy()].mean(0)
    return sc, S3


def joint(M, ks, slots, teams, sc):
    tot = sorted(((sum(M[i, p[i]] for i in range(3)), p) for p in PERMS), key=lambda x: -x[0])
    best, bp = tot[0]
    margin = float(best - tot[1][0])
    ans, smg = {}, {}
    for i, s in enumerate(slots):
        ok = ks[i] >= 0 and (s, ks[i]) in sc
        ans[s] = teams[bp[i]] if ok else None
        alt = max(t for t, p in tot if p[i] != bp[i])
        smg[s] = float(best - alt) if ok else 0.0
    return ans, margin, smg


def decide_match(X, sc):
    rows, cache = [], {}
    tr = X.tr[X.tr.frame.between(X.m0, X.m1) & ((X.tr.frame - X.m0) % FPS == 0) & (X.tr.status != "absent")]
    for f, g in tr.groupby("frame"):
        for al in ("red", "blue"):
            slots = [f"{al[0].upper()}{i}" for i in (1, 2, 3)]
            ks = tuple(int(X.sid[s].get(f, -1)) if s in X.sid else -1 for s in slots)
            if (al, ks) not in cache:
                M = np.array([sc.get((s, k), np.zeros(3)) if k >= 0 else np.zeros(3) for s, k in zip(slots, ks)])
                ans, margin, smg = joint(M, ks, slots, X.teams[al], sc)
                cache[(al, ks)] = (ans, margin, dict(zip(slots, ks)), smg)
            ans, margin, kd, smg = cache[(al, ks)]
            for r in g[g.alliance == al].itertuples():
                rows.append(dict(frame=int(f), slot=r.slot, x_m=r.x_m, y_m=r.y_m, status=r.status,
                                 team=ans.get(r.slot), margin=round(margin, 4), smargin=round(smg.get(r.slot, 0.0), 4),
                                 stretch=kd.get(r.slot, -1)))
    R = pd.DataFrame(rows)
    R["bridged"] = False
    if len(R):
        R = R.sort_values(["slot", "frame"]).reset_index(drop=True)
        for s, idx in R.groupby("slot").indices.items():
            st, tm, mg = R.stretch.to_numpy()[idx], R.team.to_numpy()[idx], R.smargin.to_numpy()[idx]
            i = 0
            while i < len(idx):
                if st[i] >= 0:
                    i += 1
                    continue
                j = i
                while j < len(idx) and st[j] < 0:
                    j += 1
                if i > 0 and j < len(idx) and tm[i - 1] is not None and tm[j] is not None and tm[i - 1] == tm[j] \
                        and pd.notna(tm[i - 1]):
                    R.loc[idx[i:j], "team"] = tm[i - 1]
                    R.loc[idx[i:j], "smargin"] = min(mg[i - 1], mg[j])
                    R.loc[idx[i:j], "bridged"] = True
                i = j
    return R, cache


def pseudo_reads(X, cache_rows, tau, det):
    C = X.C
    lab = {}
    for (al, ks), (ans, margin, kd, smg) in cache_rows.items():
        for s, k in kd.items():
            if k < 0 or ans.get(s) is None:
                continue
            key = (s, k)
            if smg[s] < tau:
                lab[key] = lab.get(key, set()) | {None}
            else:
                lab[key] = lab.get(key, set()) | {ans[s]}
    reads = []
    Cg = C[C.gate_pass & (C.stretch >= 0)]
    if not len(Cg):
        return reads
    need_f = frozenset(Cg.frame.astype(int).tolist())
    det_w = det[det.frame.isin(need_f)]
    dfr = {int(f): (g[["x0", "y0", "x1", "y1"]].to_numpy(float), g.bx.to_numpy(float), g.by.to_numpy(float),
                    g.conf.to_numpy(float)) for f, g in det_w.groupby("frame")}
    for r in Cg.itertuples():
        v = lab.get((r.slot, int(r.stretch)))
        if not v or len(v) != 1 or None in v:
            continue
        t = next(iter(v))
        ent = dfr.get(int(r.frame))
        if ent is None:
            continue
        b, bx, by, cf = ent
        dd = np.abs(b - np.array([r.x0, r.y0, r.x1, r.y1])).sum(1)
        i = int(dd.argmin())
        if dd[i] > 2.0:
            continue
        al = "red" if r.slot[0] == "R" else "blue"
        reads.append({"frame": int(r.frame), "u": round(float(bx[i]), 1), "v": round(float(by[i]), 1),
                      "team": int(t), "margin": 99.0, "alliance": al, "det_conf": round(float(cf[i]), 3),
                      "box": [round(float(x), 1) for x in b[i]], "source": "matcher"})
    return reads


def stretch_labels(cache_rows, tau):
    """(slot, stretch) -> team when every epoch of the stretch answered the same team with slot margin >= tau."""
    lab = {}
    for (al, ks), (ans, margin, kd, smg) in cache_rows.items():
        for s, k in kd.items():
            if k >= 0 and ans.get(s) is not None:
                lab.setdefault((s, k), set()).add(ans[s] if smg[s] >= tau else None)
    return {k: next(iter(v)) for k, v in lab.items() if len(v) == 1 and None not in v}


def map_to_tracks(R, T, m0):
    """Each confident matcher robot-second -> the slot of T (same alliance, nearest within 1.0 m, same frame)."""
    T = T[T.frame.between(m0, R.frame.max() if len(R) else m0) & ((T.frame - m0) % FPS == 0) & (T.status != "absent")
          & T.x_m.notna()]
    Tf = {f: g for f, g in T.groupby("frame")}
    out = []
    for r in R.itertuples():
        g = Tf.get(r.frame)
        if g is None or pd.isna(r.x_m):
            out.append(None)
            continue
        al = "red" if r.slot[0] == "R" else "blue"
        g = g[g.alliance == al]
        if not len(g):
            out.append(None)
            continue
        dd = np.hypot(g.x_m.to_numpy() - r.x_m, g.y_m.to_numpy() - r.y_m)
        i = int(dd.argmin())
        out.append(g.slot.iloc[i] if dd[i] <= 1.0 else None)
    return out


# ------------------------------------------------------------------ inputs
def events_of(m: str) -> tuple[int, int]:
    ev = json.loads((cfg.out_dir(m) / "overlay_summary.json").read_text())["events"]
    return int(ev["match_start"]), int(ev["match_end"])


class MatchData:
    def __init__(self, m):
        from .stalls import frame_map

        self.m = m
        self.m0, self.m1 = events_of(m)
        md = match_dir(m)
        self.C = pd.read_csv(md / "crops.csv.gz")
        self.was_cut = "stretch_uncut" in self.C
        if self.was_cut:      # an earlier decision's cuts and scores (risky_cut); the stretches of the frames below are the match step's own
            self.C["stretch"] = self.C.pop("stretch_uncut")
            self.C = self.C.drop(columns=["score0", "score1", "score2"], errors="ignore")
        self.e = np.load(md / "emb.npz")["e"].astype(np.float32)
        sf = pd.read_csv(md / "stretch_frames.csv.gz")
        self.sid = {s: g.set_index("frame").stretch for s, g in sf.groupby("slot")}
        fm = frame_map(m)
        if not fm.empty:      # a broadcast stall: the tracks repeat the last box over a frozen or replayed picture; no crop and no second of it counts
            self.C["stretch_uncut"] = self.C.stretch
            self.C.loc[fm.dropped(self.C.frame), "stretch"] = -1
            self.sid = {s: x.where(~fm.dropped(x.index), -1) for s, x in self.sid.items()}
        mj = json.loads((cfg.out_dir(m) / "match.json").read_text())
        self.teams = {al: [int(x) for x in mj["teams"][al]] for al in ("red", "blue")}
        self.tr = pd.read_csv(pass_tracks_path(m, "track_noreads"), low_memory=False)


# ------------------------------------------------------------------ steps (batch main process)
def risky_cut_on() -> bool:
    """FRC_MATCHER_RISKY_CUT (experiment 99): 1 cuts the matcher's stretches at risky joins too, 0 does not. Unset or
    empty: on with combined naming (where it was tested), off with matcher first and matcher only."""
    v = os.environ.get(RISKY_CUT_ENV, "").strip().lower()
    if v == "":
        return combined_mode()
    if v in ("0", "off", "false", "no"):
        return False
    if v in ("1", "on", "true", "yes"):
        return True
    raise ValueError(f"{RISKY_CUT_ENV}={v!r}: must be 1 or 0")


def risky_cut(X: MatchData) -> dict:
    """Cut X's stretches wherever the no-reads chain has a risky join (experiment 99).

    A stretch used to end only at a coast of 0.5 s or a box overlap with a partner. Two partners that vanish behind a
    referee for 0.4 s and come out joined the wrong way round then share one stretch each, and the few pictures from
    before are averaged with the many from after. The definition of a risky join is the name grades' own
    (identity_certainty.segments: a gap of 0.5 s or more, or a partner within 2 m at the join; the partner is cut
    too), on the joins the no-reads pass wrote. Changes X.sid and X.C.stretch (the stretch as the match step made it
    stays in C.stretch_uncut); returns counts."""
    from . import identity_certainty as IC

    jp = match_dir(X.m, "track_noreads") / JOINS_FILE
    joins = json.loads(jp.read_text())["slots"] if jp.exists() else None
    T = X.tr[X.tr.x_m.notna() & (X.tr.status != "absent")]
    T = T[["frame", "slot", "alliance", "x_m", "y_m", "status"]].copy()
    G = IC.segments(T, joins if joins is not None else IC.fallback_joins(T))
    seg = {s: g.set_index("frame").seg for s, g in G.groupby("slot")}
    n0 = n1 = 0
    for s, sid in list(X.sid.items()):
        k = sid.to_numpy()
        g = seg[s].reindex(sid.index).ffill().bfill().to_numpy() if s in seg else np.zeros(len(k))
        new = np.full(len(k), -1)
        live = np.where(k >= 0)[0]
        if len(live):
            pair = np.stack([k[live], g[live]], 1)
            new[live] = np.r_[0, np.cumsum((pair[1:] != pair[:-1]).any(1))]
            n0 += len(np.unique(k[live]))
            n1 += int(new.max()) + 1
        X.sid[s] = pd.Series(new, index=sid.index)
    C = X.C
    if "stretch_uncut" not in C:
        C["stretch_uncut"] = C.stretch
    C["stretch"] = [int(X.sid[s].get(f, -1)) if s in X.sid else -1 for s, f in zip(C.slot, C.frame)]
    return {"stretches_before": n0, "stretches_after": n1, "joins": "identity_joins.json" if joins is not None else
            "fallback (first detected frame after a coast)"}


def short_by_detector(log: dict, s: Settings) -> dict:
    """The detector part of the short-alliance test from a tracker pass's no_show block: {alliance: {...}}."""
    out = {}
    ns = (log or {}).get("no_show") or {}
    for al in ("red", "blue"):
        r = ns.get(al) if isinstance(ns, dict) else None
        if not isinstance(r, dict):
            continue
        evd = r.get("evidence") or {}
        ge3, ge2 = evd.get("ge3"), evd.get("ge2")
        hit = ge3 is not None and ge2 is not None and ge3 < s.flag_ge3 and ge2 >= s.min_ge2
        out[al] = {"ge3": ge3, "ge2": ge2, "short": bool(hit)}
    return out


def decide(m: str, lib, seed_index: int | None, failed: list | None = None) -> dict:
    """Matcher answers and matcher reads for m against `lib` (identity_library.Library as of m). Writes decide.csv.gz,
    stretch_labels.json, decision.json (data/work/<m>/matcher/) and data/out/<m>/match_reads.json. Also the reasons to
    call the reader known before the second tracker pass ("pre_rule"). Returns decision.json's content."""
    s = settings()
    X = MatchData(m)
    tj = json.loads((match_dir(m) / "timing.json").read_text())
    if tj.get("model_id") != lib.model_id:
        raise RuntimeError(f"{m}: the matcher pass used model {tj.get('model_id')}, the library holds {lib.model_id}; "
                           f"re-run the match stage")
    protos, ngal = {}, {}
    for al in ("red", "blue"):
        protos[al] = []
        for t in X.teams[al]:
            v, n, k = lib.proto(t, al)
            protos[al].append(v)
            ngal[t] = (n, k)
    cut = risky_cut(X) if risky_cut_on() else None
    sc, S3 = stretch_scores(X, protos)
    if cut is not None:   # the combined naming reads each crop's stretch, and its score for each team of its alliance
        for j in range(3):
            X.C[f"score{j}"] = np.round(S3[:, j], 4)
    if "stretch_uncut" in X.C or X.was_cut:
        X.C.to_csv(match_dir(m) / "crops.csv.gz", index=False)
    R, cache = decide_match(X, sc)
    R["match"] = m
    R["gallery_base"] = R.team.map(lambda t: ngal.get(int(t), (None, None))[0] if pd.notna(t) else None)
    R["gallery_own"] = R.team.map(lambda t: ngal.get(int(t), (None, None))[1] if pd.notna(t) else None)
    md = match_dir(m)
    R.to_csv(md / "decide.csv.gz", index=False)
    det = pd.read_csv(cfg.out_dir(m) / "detections.csv")
    pr = pseudo_reads(X, cache, s.tau, det)
    doc = {"_doc": ("Matcher answers as reads for the tracker (matcher first, identity_match.py): NOT bumper-number "
                    "reads and NOT checked by a person; each is a crop of a stretch the same-robot matcher named with "
                    "slot margin >= tau against the event's photo library."),
           "automatic": True, "source": "matcher", "model": lib.model_id, "teams": X.teams,
           "settings": {"read_margin": 10.0, "fill_margin": 4.0, "tau": s.tau}, "n_reads": len(pr), "reads": pr}
    (cfg.out_dir(m) / MATCH_READS_FILE).write_text(json.dumps(doc))
    labs = stretch_labels(cache, s.tau)
    (md / "stretch_labels.json").write_text(json.dumps({f"{sl}|{k}": int(t) for (sl, k), t in labs.items()}))
    conf = R[R.team.notna() & (R.smargin >= s.tau)]
    pre = []
    if seed_index is not None and seed_index <= s.seed:
        pre.append("seed")
    if failed:
        pre.append("failed")
    noreads_log = json.loads((match_dir(m, "track_noreads") / "track_log.json").read_text())
    short = short_by_detector(noreads_log, s)
    if any(v["short"] for v in short.values()):
        pre.append("short")
    out = {"match": m, "matcher_reads": len(pr), "robot_seconds": int(len(R)), "confident_seconds": int(len(conf)),
           "gallery": {str(t): list(v) for t, v in ngal.items()}, "seed_index": seed_index,
           **({"other_events": {str(t): v for t, v in lib.sources.items() if ngal.get(t, (0, 0))[0]}, "season": bool(getattr(lib, "season", False))} if getattr(lib, "sources", None) else {}),      # where the photos came from
           "library": lib.version(), "pre_rule": {"fire": bool(pre), "reasons": pre, "short_by_detector": short},
           "settings": asdict(s)}
    if cut is not None:
        out["risky_cut"] = cut
    (md / "decision.json").write_text(json.dumps(out, indent=1, default=str))
    return out


def rule(m: str, decision: dict | None, failed: list | None = None, full: bool = False) -> dict:
    """The reader-fallback decision for m (experiment 28's d28.rule). When the decision already holds a reason
    (pre_rule: seed, failed, short by the detector) the second tracker pass was skipped and those reasons stand.
    Writes data/work/<m>/matcher/rule.json; returns {"fire", "reasons", "slots", "short", ...}.
    full=True (matcher_only, where the second pass always runs): the pre-pass reasons are kept and the slot checks are
    worked out as well."""
    s = settings()
    reasons, slots, short = [], {}, {}
    pre = (decision or {}).get("pre_rule") or {}
    qual_index = (decision or {}).get("seed_index")
    if pre.get("reasons") and not full:
        reasons = list(pre["reasons"])
        if failed and "failed" not in reasons:
            reasons.append("failed")
        short = {al: dict(v, decision=None) for al, v in (pre.get("short_by_detector") or {}).items()}
        doc = {"match": m, "qual_index": qual_index, "fire": True, "reasons": reasons, "slots": {}, "short": short,
               "second_pass": "skipped (a reason to read was known before it)", "rule": rule_doc(s)}
        (match_dir(m) / "rule.json").write_text(json.dumps(doc, indent=1, default=str))
        return doc
    if qual_index is not None and qual_index <= s.seed:
        reasons.append("seed")
    if failed:
        reasons.append("failed")
    if full:
        reasons += [r for r in (pre.get("reasons") or []) if r not in reasons]
    try:
        if decision is None:
            raise RuntimeError("no matcher decision")
        m0, m1 = events_of(m)
        T = pd.read_csv(pass_tracks_path(m, "track_matched"), low_memory=False)
        ids = json.loads((match_dir(m, "track_matched") / "identities.json").read_text())
        rep = json.loads((match_dir(m, "track_matched") / "track_log.json").read_text())
        R = pd.read_csv(match_dir(m) / "decide.csv.gz")
        Rc = R[R.team.notna() & (R.smargin >= s.tau)].copy()
        Rc["t1slot"] = map_to_tracks(Rc, T, m0)
        Tk = T[T.frame.between(m0, m1) & ((T.frame - m0) % FPS == 0)]
        for sl, g in Tk.groupby("slot"):
            if (g.status == "absent").all():
                slots[sl] = {"absent": True}
                continue
            info = ids.get(sl) or {}
            team = info.get("team")
            meth = info.get("method")
            n = int((g.status != "absent").sum())
            a = Rc[Rc.t1slot == sl]
            agree = int((a.team.astype(int) == (int(team) if team is not None else -1)).sum())
            dis = int(len(a) - agree)
            rec = {"team": team, "method": meth, "seconds": n, "agree_s": agree, "disagree_s": dis,
                   "cover": round(agree / n, 3) if n else 0.0}
            why = []
            if team is None or meth in (None, "fill"):
                why.append("unnamed")
            if rec["cover"] < s.cover_min:
                why.append("weak")
            if dis >= s.disagree_s and dis >= s.disagree_share * max(1, len(a)):
                why.append("disagree")
            rec["why"] = why
            slots[sl] = rec
            reasons += [w for w in why if w not in reasons]
        ns = rep.get("no_show") or {}
        for al in ("red", "blue"):
            r = ns.get(al) if isinstance(ns, dict) else None
            if not isinstance(r, dict):
                continue
            evd = r.get("evidence") or {}
            ge3, ge2 = evd.get("ge3"), evd.get("ge2")
            hit = (ge3 is not None and ge2 is not None and ge3 < s.flag_ge3 and ge2 >= s.min_ge2) or \
                r.get("decision") in ("empty", "flag")
            short[al] = {"ge3": ge3, "ge2": ge2, "decision": r.get("decision"), "short": bool(hit)}
            if hit and "short" not in reasons:
                reasons.append("short")
    except Exception as e:  # noqa: BLE001 - a missing input is itself a reason to read
        if "failed" not in reasons:
            reasons.append("failed")
        short["error"] = f"{type(e).__name__}: {e}"
    doc = {"match": m, "qual_index": qual_index, "fire": bool(reasons), "reasons": reasons, "slots": slots,
           "short": short, "second_pass": "ran", "rule": rule_doc(s)}
    (match_dir(m) / "rule.json").write_text(json.dumps(doc, indent=1, default=str))
    return doc


def lowest_cover(rule_doc_: dict) -> dict:
    """{alliance: (cover, slot)} of the slot with the lowest matcher cover (slots that played only)."""
    out = {}
    for sl, v in sorted((rule_doc_.get("slots") or {}).items()):
        if v.get("absent") or "cover" not in v:
            continue
        al = "red" if sl[0] == "R" else "blue"
        if al not in out or v["cover"] < out[al][0]:
            out[al] = (v["cover"], sl)
    return out


def finalise_identity(m: str, rule_: dict) -> None:
    """The rule did not fire: the pass with matcher names is published. identity.json's per-alliance check flag comes
    from the rule (it did not fire, so no alliance needs a check by it); the number-read flag rule's reasons are kept
    under "reasons_number_read_rule"; each slot gets the rule's cover and disagree_s. Idempotent (starts from the
    saved copy of the pass)."""
    src = match_dir(m, "track_matched") / "identity.json"
    if not src.exists():
        return
    ij = json.loads(src.read_text())
    only = bool(rule_.get("fire"))   # matcher_only: the rule fired but the reader was not allowed
    for al, a in (ij.get("alliances") or {}).items():
        a["reasons_number_read_rule"] = a.get("reasons") or []
        why = []
        if only:
            for sl, r in sorted((rule_.get("slots") or {}).items()):
                if sl[0] == al[0].upper():
                    why += [f"matcher only: {w} {sl}" for w in (r.get("why") or [])]
            sh = (rule_.get("short") or {}).get(al)
            if isinstance(sh, dict) and sh.get("short"):
                why.append("matcher only: short-handed alliance")
        a["needs_check"] = bool(why)
        a["reasons"] = why
    for sl, v in (ij.get("slots") or {}).items():
        r = (rule_.get("slots") or {}).get(sl) or {}
        if "cover" in r:
            v["matcher_cover"] = r["cover"]
            v["matcher_disagree_s"] = r["disagree_s"]
    ij["needs_check"] = any(a.get("needs_check") for a in (ij.get("alliances") or {}).values())
    note = ("Named by the same-robot matcher against the event's photo library; the bumper number reader was not "
            "called because no reason in the rule held. Matcher names mean 'looks like', not 'read'.")
    if only:
        note = ("Named by the same-robot matcher against the event's photo library (FRC_IDENTITY_MODE=matcher_only): "
                "the rule would have called the bumper number reader (" + ", ".join(rule_.get("reasons") or []) +
                ") but the reader is not allowed in this mode. Matcher names mean 'looks like', not 'read'.")
    ij["matcher_first"] = {"named_by": "matcher", "reader_called": False, "rule": rule_.get("rule"),
                           "mode": identity_mode(), "rule_fired": only, "rule_reasons": rule_.get("reasons") or [],
                           "note": note}
    (cfg.out_dir(m) / "identity.json").write_text(json.dumps(ij, indent=2, default=str))


# ------------------------------------------------------------------ used by the tracker (track.run identity_source)
def load_match_reads(match_id: str) -> dict | None:
    """The matcher reads for the tracker, in identity.load_auto's shape ({"reads", "scores": None, "settings", "file",
    "model", "source": "matcher"}); None when match_reads.json is missing. No scores file: the tracker does no vote
    fill with these."""
    p = cfg.out_dir(match_id) / MATCH_READS_FILE
    if not p.exists():
        return None
    doc = json.loads(p.read_text())
    st = dict(doc.get("settings") or {})
    v = os.environ.get("FRC_IDENTITY_MARGIN")
    read_margin = float(v) if v not in (None, "") else float(st.get("read_margin", 10.0))
    st["read_margin_used"] = read_margin
    st["fill_margin"] = float(st.get("fill_margin", 4.0))
    reads = [r for r in doc["reads"] if r["margin"] >= read_margin]
    return {"reads": reads, "scores": None, "settings": st, "file": str(p), "model": doc.get("model"),
            "source": "matcher"}
