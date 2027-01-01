"""The event photo library of "matcher first" (identity_match.py): what the matcher compares each robot with.

Two parts:
  base   photos of EARLIER events, already embedded with the matcher in use (FRC_MATCHER_BASE_LIBRARY: library.csv with
         team, event, alliance per row, and library.npz "e" in the same order; experiment 22 made these from the
         published robot photo library). Only events that ended before this event began are used (TBA cache dates,
         data/tba/event__<event>.json; FRC_MATCHER_EARLIER_EVENTS overrides the list).
  own    this event's own photos, added after each match (library_update), kept in a store per event and per matcher
         model: <FRC_MATCHER_LIBRARY, default data/work/library_match>/<event>/<model id>/matches/<match>.csv.gz
         (+ .npy embeddings in the same row order, + .json record). One file set per match: a re-run of a match
         replaces its own photos and nothing else.

Order matters: the decision for match X uses the own photos of the matches BEFORE X in schedule order that are in the
store, never its own or later ones ("photos as of X"), so a re-run of one match is reproducible. The newest SELF_MAX
own photos per team are used, base photos all (same alliance colour preferred). A team's prototype is the sum of its
photo embeddings. Store records carry the model id; photos of another model are never mixed in (another folder).

Own-photo rules (experiment 28's d28.library_update, unchanged):
  reader ran   gate-passed crops on a final-track slot whose team has a confident read (margin >= 10) on the same slot
               within 2 s (source "read")
  reader off   gate-passed crops of a stretch whose every answer is the same team with slot margin >= TAU (source
               "matcher": the library then grows from the matcher's own answers; the source is kept so such photos
               can be dropped later)
  At most PER_MATCH photos per team and match, evenly spread over the match.
  Not taken: a crop on whose box the number reader itself, in the nearest frame it scored, clearly read another team of the
  match (number_guard; the path was wrong for a moment, or a second robot stands in the box). FRC_PHOTO_NUMBER_GUARD=0: off.
The library is not the site's training-page library and must never be published as approved photos.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import os
import time
from pathlib import Path

import numpy as np
import pandas as pd

from . import config as cfg
from .config import after_season, offseason_event
from .offseason import not_official

FPS = 30
STORE_ENV = "FRC_MATCHER_LIBRARY"


def base_match_only() -> bool:
    """FRC_MATCHER_BASE_MATCH_ONLY=1 (experiment 64, off by default): base photos are used only for the match named in
    their `match` column. For simulated matches, whose robots wear real team numbers but are not those teams: each
    simulated match brings its own reference pictures and no other match's pictures may name its robots."""
    return os.environ.get("FRC_MATCHER_BASE_MATCH_ONLY", "").strip().lower() in ("1", "true", "yes", "on")


def whole_event() -> bool:
    """FRC_MATCHER_WHOLE_EVENT=1 (off by default): a match is compared with the photos of every other match of its event, later ones
    too. For a second pass over the first matches of a finished event, which had few photos to compare with (first_matches.py)."""
    return os.environ.get("FRC_MATCHER_WHOLE_EVENT", "").strip().lower() in ("1", "true", "yes", "on")


def store_root() -> Path:
    v = os.environ.get(STORE_ENV, "").strip()
    return Path(v) if v else cfg.WORK_DIR / "library_match"


def order_key(m: str) -> tuple:
    """Schedule order within an event (the batch's own ordering: quals, then playoffs)."""
    from .batch import match_order_key

    return match_order_key(m)


def is_qual(m: str) -> bool:
    return "_qm" in m


def _event_dates(ek: str) -> tuple[str | None, str | None]:
    for name in (f"event__{ek}.json",):
        try:
            d = json.loads((cfg.DATA_DIR / "tba" / name).read_text())
        except (OSError, ValueError):
            continue
        d = d.get("data", d) if isinstance(d, dict) else d
        if isinstance(d, dict):
            return d.get("start_date"), d.get("end_date")
    return None, None


def earlier_events(ev: str, candidates) -> set:
    """Events among `candidates` that ended before `ev` began (TBA cache dates). FRC_MATCHER_EARLIER_EVENTS (comma
    list) overrides; "season" = every other real event of the same year. An event without cached dates is never counted: simulated ones have none."""
    v = os.environ.get("FRC_MATCHER_EARLIER_EVENTS", "").strip()
    if season_mode():
        return {e for e in set(candidates) if e != ev and str(e)[:4] == ev[:4] and _event_dates(e)[0]}
    if v and v.lower() != "earlier":
        return {x.strip() for x in v.split(",") if x.strip()}
    start, _ = _event_dates(ev)
    out = set()
    if not start:
        return out
    for e in set(candidates):
        if e == ev:
            continue
        _, end = _event_dates(e)
        if end and end < start:
            out.add(e)
    return out


class Store:
    """The own-photo store of one event and one matcher model."""

    def __init__(self, ev: str, model_id: str, root: Path | None = None):
        self.ev, self.model_id = ev, model_id
        self.dir = (root or store_root()) / ev / model_id / "matches"

    def matches(self) -> list[str]:
        """Matches with a record, in schedule order."""
        if not self.dir.exists():
            return []
        return sorted((p.name[:-5] for p in self.dir.glob("*.json") if not p.name.startswith(".")), key=order_key)

    def record(self, m: str) -> dict | None:
        p = self.dir / f"{m}.json"
        return json.loads(p.read_text()) if p.exists() else None

    def load(self, m: str) -> tuple[pd.DataFrame, np.ndarray]:
        P = pd.read_csv(self.dir / f"{m}.csv.gz")
        e = np.load(self.dir / f"{m}.npy")
        return P, e

    def write(self, m: str, P: pd.DataFrame, e: np.ndarray, rec: dict) -> dict:
        """Replace m's photos (atomic per file; the .json record goes first and comes last, so a record always has its photos: stopped in
        between, the match has none and gets them again, never the new teams with the old embeddings)."""
        self.dir.mkdir(parents=True, exist_ok=True)
        tmp = self.dir / f".{m}.tmp-{os.getpid()}"
        P.to_csv(f"{tmp}.csv.gz", index=False, compression={"method": "gzip", "mtime": 0})
        (self.dir / f"{m}.json").unlink(missing_ok=True)
        os.replace(f"{tmp}.csv.gz", self.dir / f"{m}.csv.gz")
        with open(f"{tmp}.npy", "wb") as fh:
            np.save(fh, e)
        os.replace(f"{tmp}.npy", self.dir / f"{m}.npy")
        rec = {**rec, "match": m, "event": self.ev, "model_id": self.model_id, "photos": int(len(P)),
               "csv_sha": _sha(self.dir / f"{m}.csv.gz", content=True), "emb_sha": _sha(self.dir / f"{m}.npy"),
               "written_at": time.strftime("%Y-%m-%dT%H:%M:%S")}
        (self.dir / f".{m}.json.tmp").write_text(json.dumps(rec, indent=1, default=str))
        os.replace(self.dir / f".{m}.json.tmp", self.dir / f"{m}.json")
        return rec

    def before(self, m: str) -> list[str]:
        k = order_key(m)
        return [x for x in self.matches() if order_key(x) < k]

    def others(self, m: str) -> list[str]:
        """Every match of the event but m, in schedule order."""
        return [x for x in self.matches() if x != m]

    def seed_index(self, m: str) -> int | None:
        """1 + the number of this event's qualification matches before m that have a record; None for a playoff."""
        if not is_qual(m):
            return None
        return 1 + sum(1 for x in self.before(m) if is_qual(x))


def _sha(p: Path, content: bool = False) -> str:
    """First 16 hex of the file's sha256; content=True hashes a .gz file's decompressed bytes (the gzip header holds
    the temporary file name, which carries the writing process's id, so the same photos gave different file bytes)."""
    b = Path(p).read_bytes()
    if content:
        b = gzip.decompress(b)
    return hashlib.sha256(b).hexdigest()[:16]


SEASON = "season"      # every other event of the same season in the base library, before or after this one
SEASON_MAX = 24        # photos a team then brings at most, from the events nearest in time first


def season_mode() -> bool:
    """FRC_MATCHER_EARLIER_EVENTS: "season" (the default), "earlier" (only events that ended before this one began, of any year: the rule until 24 Dec 2026) or a list of events."""
    return os.environ.get("FRC_MATCHER_EARLIER_EVENTS", "").strip().lower() in ("", SEASON)


def own_first() -> bool:
    """A team's photos of other events stop counting once it has one of this event: a robot may have been rebuilt in between. Always with "season"; FRC_MATCHER_OWN_FIRST=1 / 0
    sets it for the rest (off: photos of earlier events are added to the own ones, as ever)."""
    v = os.environ.get("FRC_MATCHER_OWN_FIRST", "").strip().lower()
    return season_mode() if v == "" else v not in ("0", "off", "no", "false")


class Library:
    """Base photos (earlier events) + own photos as of match `as_of` (store matches before it)."""

    def __init__(self, ev: str, files: dict, as_of: str | None = None, self_max: int = 40, store: Store | None = None):
        self.ev = ev
        self.model_id = files["model_id"]
        self.self_max = self_max
        bp = Path(files["base_library"])
        self.G = pd.read_csv(bp / "library.csv")
        self.e = np.load(bp / "library.npz")["e"].astype(np.float32)
        self.G["team"] = self.G.team.astype(int)
        if base_match_only() and as_of is not None:
            # experiment 64: simulated reference pictures are per match (one simulated robot per team and match);
            # only base rows whose `match` is the match being decided are used. The row index stays the embedding row.
            self.G = self.G[self.G["match"].astype(str) == str(as_of)]
        self.allowed = earlier_events(ev, self.G.event.unique())
        if not after_season(ev):      # an official match never sees a photo of an off-season event, whatever the library holds or the setting names
            self.allowed = {e for e in self.allowed if not after_season(str(e))}
        self.base_sha = files.get("base_library_sha")
        self.season = season_mode()
        self.sources: dict[int, dict] = {}      # team -> {event: photos} of the other events' photos used
        self.own: dict[int, list] = {}   # team -> [(match, source, embedding)] in schedule order
        self.store = store or Store(ev, self.model_id)
        self.used: list[tuple[str, str | None]] = []
        if as_of is not None:
            for x in (self.store.others if whole_event() else self.store.before)(as_of):
                P, e = self.store.load(x)
                self.add(x, P, e)
                rec = self.store.record(x) or {}
                self.used.append((x, f"{rec.get('csv_sha')}/{rec.get('emb_sha')}"))

    def days(self, e: str) -> int:
        """Days between another event and this one (TBA cache dates); unknown = far."""
        from datetime import date

        a, b = _event_dates(self.ev)[0], _event_dates(e)[0]
        return abs((date.fromisoformat(a) - date.fromisoformat(b)).days) if a and b else 9999

    def base(self, team, alliance):
        if offseason_event(self.ev) and not_official(team):      # a demo number: another robot at every event
            return None, 0
        g = self.G[(self.G.team == team) & self.G.event.isin(self.allowed)]
        if not len(g):
            return None, 0
        sc = g[g.alliance == alliance]
        g = sc if len(sc) else g
        if self.season and len(g) > SEASON_MAX:
            g = g.iloc[np.argsort([self.days(e) for e in g.event], kind="stable")[:SEASON_MAX]]
        self.sources[int(team)] = g.event.value_counts().to_dict()
        return self.e[g.index.to_numpy()].sum(0), len(g)

    def proto(self, team, alliance):
        """(sum of the photos' embeddings, base photos, own photos). FRC_MATCHER_OWN_FIRST=1: other events' photos only for a team without any of this event."""
        own = self.own.get(team, [])[-self.self_max:]
        v, n = (None, 0) if own and own_first() else self.base(team, alliance)
        if own:
            sv = np.sum([e for _, _, e in own], 0)
            v = sv if v is None else v + sv
        return v, n, len(own)

    def add(self, m, P: pd.DataFrame, e: np.ndarray):
        """P: this match's photos (team, source, ...) with e[i] the embedding of row i; appended in row order."""
        e = np.asarray(e, np.float32)
        for i, r in enumerate(P.itertuples()):
            self.own.setdefault(int(r.team), []).append((m, r.source, e[i]))

    def version(self) -> dict:
        """What this library holds, for the decision record: a hash of the base and the own matches used."""
        h = hashlib.sha256(f"{self.model_id};{self.base_sha};{sorted(self.allowed)};".encode())
        for x, sha in self.used:
            h.update(f"{x}:{sha};".encode())
        own = sum(len(v) for v in self.own.values())
        return {"hash": h.hexdigest()[:16], "model_id": self.model_id, "base_events": sorted(self.allowed),
                "own_matches": len(self.used), "own_photos": int(own),
                "own_last_match": self.used[-1][0] if self.used else None}


def spread(idx, k):
    if len(idx) <= k:
        return list(idx)
    pos = np.linspace(0, len(idx) - 1, k).round().astype(int)
    return [idx[i] for i in pos]


def iou1(a, b):
    ix = max(0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    i = ix * iy
    return i / max(1e-9, (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - i)


def box_slot(Tf, frame, box, thr=0.5):
    g = Tf.get(frame)
    if g is None:
        return None
    best, bs = 0.0, None
    for q in g.itertuples():
        v = iou1(box, (q.x0, q.y0, q.x1, q.y1))
        if v > best:
            best, bs = v, q.slot
    return bs if best >= thr else None


def library_update(m: str, store: Store, reader_ran: bool, per_match: int = 10, extra: dict | None = None) -> dict:
    """This match's own photos for later matches (module docstring), written to the store. reader_ran: the final
    tracks (data/out/<m>/tracks.csv, identities.json) and reads (auto_reads.json) come from the reader path."""
    from .identity_match import match_dir, pass_tracks_path
    from .stalls import frame_map

    md, fm = match_dir(m), frame_map(m)
    od = cfg.out_dir(m)
    C = pd.read_csv(md / "crops.csv.gz")
    e = np.load(md / "emb.npz")["e"]
    T0 = pd.read_csv(pass_tracks_path(m, "track_noreads"), low_memory=False, usecols=["frame", "slot", "x_m", "y_m"])
    pos = T0.set_index(["slot", "frame"])
    rows = []
    if reader_ran:
        rows = photos_from_reads(C, pd.read_csv(od / "tracks.csv", low_memory=False),
                                 json.loads((od / "identities.json").read_text()),
                                 fm.reads_kept(json.loads((od / "auto_reads.json").read_text()).get("reads", [])))
    else:
        labs = {tuple(k.split("|")): v for k, v in json.loads((md / "stretch_labels.json").read_text()).items()}
        for r in C[C.gate_pass & (C.stretch >= 0)].itertuples():
            t = labs.get((r.slot, str(int(r.stretch))))
            if t is None:
                continue
            rows.append(dict(crop=r.Index, team=int(t), source="matcher", slot0=r.slot, frame=int(r.frame)))
    rows = fm.reads_kept(rows)      # none from a broadcast stall: the box is the last one before it, the picture may be a replay
    rows, guard = number_guard(rows, C, od / "auto_read_scores.csv", _own_counts(store, m), fm)
    return _write_photos(m, store, C, e, rows, pos, per_match, {"source": "read" if reader_ran else "matcher",
                                                                **({"number_guard": guard} if guard else {}), **(extra or {})})


def photos_from_reads(C: pd.DataFrame, T: pd.DataFrame, ids: dict, reads: list) -> list[dict]:
    """library_update's "reader ran" rule: gate-passed crops (C) on a slot of the final tracks (T, identities.json
    `ids`) whose team has a confident read (margin >= 10) on the same slot within 2 s. A weak read (identity_weak) counts only
    when no crop of its piece named another team ("clean") and no read of another team lies on the slot within the piece. A photo beside weak reads
    alone has the source "weak"; a team with photos beside ordinary reads in this match gets none of these."""
    team_of = {s: v.get("team") for s, v in ids.items() if not s.startswith("_") and isinstance(v, dict)}
    Tb = T[T.x0.notna() & T.slot.notna()]
    Tf = {f: g for f, g in Tb.groupby("frame")}
    backed = {}   # slot -> frames of confident reads agreeing with the slot's team
    weak, against = {}, {}   # slot -> weak reads that agree; slot -> frames of reads of another team
    for r in reads:
        if r.get("margin", 0) < 10 or not r.get("box") or "frame" not in r:
            continue
        s = box_slot(Tf, int(r["frame"]), r["box"])
        if s is not None and team_of.get(s) is not None and int(team_of[s]) == int(r["team"]):
            if r.get("source") != "weak":
                backed.setdefault(s, []).append(int(r["frame"]))
            elif r.get("clean"):
                weak.setdefault(s, []).append(r)
        elif s is not None:
            against.setdefault(s, []).append(int(r["frame"]))
    weak = {s: np.array([int(r["frame"]) for r in v if not any(r["piece"][0] <= f <= r["piece"][1] for f in against.get(s, ()))])
            for s, v in weak.items()}
    backed = {s: np.array(sorted(v)) for s, v in backed.items()}
    near = lambda q, s, f: s in q and len(q[s]) > 0 and np.abs(q[s] - f).min() <= 2 * FPS   # noqa: E731
    rows = []
    for r in C[C.gate_pass].itertuples():
        s = box_slot(Tf, int(r.frame), (r.x0, r.y0, r.x1, r.y1))
        src = "read" if near(backed, s, int(r.frame)) else "weak" if near(weak, s, int(r.frame)) else None
        if src is None:
            continue
        rows.append(dict(crop=r.Index, team=int(team_of[s]), source=src, slot0=r.slot, frame=int(r.frame)))
    read = {x["team"] for x in rows if x["source"] == "read"}
    return [x for x in rows if x["source"] == "read" or x["team"] not in read]


def number_guard_on() -> bool:
    """FRC_PHOTO_NUMBER_GUARD: on unless 0/off/false/no."""
    return os.environ.get("FRC_PHOTO_NUMBER_GUARD", "").strip().lower() not in ("0", "off", "false", "no")


GUARD_FRAMES = 10      # the reader scores every 20th frame, crops come every 15th: a read this near is about the same moment
GUARD_IOU = 0.5        # the scored box lies on the photo's box
GUARD_MARGIN = 3.0     # best team's score over the second's
GUARD_KEEP = 5         # a team with fewer photos than this keeps the refused ones, marked


def number_guard(rows: list[dict], C: pd.DataFrame, scores: Path, have: dict | None = None, fm=None) -> tuple[list[dict], dict | None]:
    """(rows without the crops the number reader saw as another team, record). scores: the match's auto_read_scores.csv (every scored box). Used before
    the photos are spread over the match, so another crop of the team takes the place. have: team -> its photos in the store: a team that would stay
    below GUARD_KEEP keeps the refused ones, marked "reads_as" (the other team). Without the file or a read near a crop nothing is refused.
    fm: the match's stalls.FrameMap: what was read in a broadcast stall refuses nothing."""
    if not number_guard_on() or not rows or not Path(scores).exists():
        return rows, None
    from .identity_weak import effective

    S = pd.read_csv(scores, usecols=lambda c: c in ("frame", "x0", "y0", "x1", "y1", "pred", "margin", "counts_as"))
    S = effective(S)
    S = fm.drop_rows(S) if fm is not None else S
    S = S[S.margin.notna() & S.pred.notna()] if {"margin", "pred"} <= set(S) else S.iloc[:0]
    at = {int(f): g for f, g in S.groupby("frame")}
    good, bad = [], []
    for r in rows:
        w, near = C.iloc[int(r["crop"])], []
        for d in sorted(range(-GUARD_FRAMES, GUARD_FRAMES + 1), key=abs):
            if near and abs(d) > near[0][0]:
                break
            for q in at[r["frame"] + d].itertuples() if r["frame"] + d in at else ():
                v = iou1((w.x0, w.y0, w.x1, w.y1), (q.x0, q.y0, q.x1, q.y1))
                if v >= GUARD_IOU:
                    near.append((abs(d), -v, int(q.pred) != r["team"], float(q.margin), int(q.pred)))
        n = min(near) if near else None
        if n and n[2] and n[3] > GUARD_MARGIN:
            bad.append({**r, "reads_as": n[4]})
        else:
            good.append(r)
    count = pd.Series([r["team"] for r in good], dtype=int).value_counts().to_dict()
    few = {r["team"] for r in bad if count.get(r["team"], 0) + (have or {}).get(r["team"], 0) < GUARD_KEEP}
    kept = [r for r in bad if r["team"] in few]
    rec = {"refused": len(bad) - len(kept), "kept_marked": len(kept), "refused_by_team": {str(t): int(n) for t, n in
           pd.Series([r["team"] for r in bad if r["team"] not in few], dtype=int).value_counts().sort_index().items()}}
    return sorted(good + kept, key=lambda r: r["crop"]), rec


def _own_counts(store: Store, m: str) -> dict[int, int]:
    """team -> photos in the store of the matches before m."""
    n: dict[int, int] = {}
    for x in store.before(m):
        for t, k in pd.read_csv(store.dir / f"{x}.csv.gz", usecols=["team"]).team.value_counts().items():
            n[int(t)] = n.get(int(t), 0) + int(k)
    return n


def seed_from_reads(m: str, store: Store, C: pd.DataFrame, e: np.ndarray, out_dir: Path, per_match: int = 10,
                    extra: dict | None = None) -> dict:
    """Experiment 56: a match's own photos for the store from STORED reader outputs (out_dir: tracks.csv,
    identities.json, auto_reads.json of an earlier reader run of the match, read only), with the "reader ran" rule of
    library_update. C / e: the matcher pass's crops and embeddings cut on those same stored tracks (slot0 = the stored
    slot; positions from the stored tracks). Used to fill an event's store with the matches before a test match as if
    the reader had run on them; such records carry seeded_from (the folder) so they can be told apart."""
    from .stalls import frame_map

    od = Path(out_dir)
    T, fm = pd.read_csv(od / "tracks.csv", low_memory=False), frame_map(m, od)
    rows = fm.reads_kept(photos_from_reads(C, T, json.loads((od / "identities.json").read_text()),
                                           fm.reads_kept(json.loads((od / "auto_reads.json").read_text()).get("reads", []))))
    rows, guard = number_guard(rows, C, od / "auto_read_scores.csv", _own_counts(store, m), fm)
    pos = T[["slot", "frame", "x_m", "y_m"]].drop_duplicates(["slot", "frame"]).set_index(["slot", "frame"])[["x_m", "y_m"]]
    return _write_photos(m, store, C, e, rows, pos, per_match,
                         {"source": "read", "reader_ran": True, "seeded_from": str(od), **({"number_guard": guard} if guard else {}), **(extra or {})})


def add_weak_photos(m: str, store: Store, per_match: int = 10) -> dict:
    """Photos beside weak reads (identity_weak) for a match already in the store, of teams it has no photo of; the photos it has stay as they are.
    From the final tracks as they are: a robot must already carry the team's name there."""
    from .identity_match import match_dir, pass_tracks_path
    from .stalls import frame_map

    rec, md, od, fm = store.record(m), match_dir(m), cfg.out_dir(m), frame_map(m)
    if rec is None or not (md / "emb.npz").exists():
        return {"skipped": "the match has no photos in the store" if rec is None else "no emb.npz (packed?)"}
    P, e0 = store.load(m)
    have = {int(t) for t in P.team}
    C = pd.read_csv(md / "crops.csv.gz")
    rows = [r for r in fm.reads_kept(photos_from_reads(C, pd.read_csv(od / "tracks.csv", low_memory=False), json.loads((od / "identities.json").read_text()),
                                                       fm.reads_kept(json.loads((od / "auto_reads.json").read_text()).get("reads", []))))
            if r["source"] == "weak" and r["team"] not in have]
    rows, _ = number_guard(rows, C, od / "auto_read_scores.csv", _own_counts(store, m), fm)
    if not rows:
        return {"photos": 0}
    pos = pd.read_csv(pass_tracks_path(m, "track_noreads"), low_memory=False, usecols=["frame", "slot", "x_m", "y_m"]).set_index(["slot", "frame"])
    old = {k: v for k, v in rec.items() if k not in ("match", "event", "model_id", "photos", "csv_sha", "emb_sha", "written_at", "candidates")}
    out = _write_photos(m, store, C, np.load(md / "emb.npz")["e"], rows, pos, per_match, {**old, "weak_teams": sorted({r["team"] for r in rows})}, (P, e0))
    return {"photos": out["photos"] - len(P), "teams": sorted({r["team"] for r in rows})}


def _write_photos(m, store, C, e, rows, pos, per_match, rec_extra, keep_too: tuple | None = None) -> dict:
    P = pd.DataFrame(rows, columns=["crop", "team", "source", "slot0", "frame", *(["reads_as"] if any("reads_as" in r for r in rows) else [])])
    keep = []
    for t, g in P.groupby("team"):
        keep += spread(list(g.sort_values("frame").index), per_match)
    P = P.loc[sorted(keep)].copy()
    xy = [pos.loc[(s, f)].to_numpy() if (s, f) in pos.index else (np.nan, np.nan) for s, f in zip(P.slot0, P.frame)]
    P["x_m"] = [float(a[0]) for a in xy]
    P["y_m"] = [float(a[1]) for a in xy]
    P["match"] = m
    emb = e[P.crop.to_numpy(int)] if len(P) else np.zeros((0, e.shape[1] if e.ndim == 2 else 0), e.dtype)
    if keep_too is not None:   # photos and embeddings the match has already
        P, emb = pd.concat([keep_too[0], P], ignore_index=True), np.concatenate([keep_too[1], emb.astype(keep_too[1].dtype)])
    rec = store.write(m, P.reset_index(drop=True), emb, {"source": rec_extra.get("source"), "candidates": int(len(rows)),
                                                         **{k: v for k, v in rec_extra.items() if k != "source"}})
    return {"photos": int(len(P)), "teams": int(P.team.nunique()) if len(P) else 0,
            "source": rec_extra.get("source"), "candidates": int(len(rows)), "csv_sha": rec["csv_sha"]}
