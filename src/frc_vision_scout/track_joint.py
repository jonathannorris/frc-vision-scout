"""All camera views as equal witnesses of one robot (experiment 100; on with FRC_VIEWS_TRACKER, the default; FRC_VIEWS_JOINT=0 off).

track_views.py uses the alliance views only where the field camera sees nothing: a view box that a field detection
explains is thrown away, a box cut at the bottom (a robot close to the camera) too. Here every view box is a
measurement and every view piece (one robot followed in one view, in that view's pixels) is tied to the field camera's
track pieces it runs along with:

1. observe: the view boxes on the floor with the error they really have (measured against exact truth): sharp across
   the line of sight (ACROSS_SD), loose along it (ALONG_SD0 + ALONG_SD_R x range), and BIAS_M too near the camera. The
   detector places the bumper point of a box cut at the bottom almost as well as a whole one's, so those count too.
2. ties: a view piece V and a field piece A are the same robot when, over their common frames, the distance measured in
   both errors together is small (TIE_M2) and no other field piece fits V, and no other piece of that view fits A,
   nearly as well at the same moments (TIE_MARGIN).
3. held: field pieces that follow each other along one view piece are one robot, which that view kept in sight while it
   passed behind a hub, a referee or a partner in the field picture. The stitching gets a bonus (HELD_BONUS) for
   joining them, and the name grades do not count such a join as risky. Not where the pieces have different bumper
   reads, are seen at two places at once, or a partner makes the passage doubtful (Crossing).
4. The tied view boxes give the robot's position where the field camera has none, and sharpen it where it has.
5. What is left (a view piece no field detection explains) goes to the stitching as in track_views, with its checks.
"""
from __future__ import annotations

import os

import numpy as np
import pandas as pd

ENV = "FRC_VIEWS_JOINT"
BIAS_M = 0.0              # m the ground point sits too near the view camera: none with detector version 4 (0.17-0.27 with 3)
ACROSS_SD = 0.13          # m across the view camera's line of sight
SIDE_CUT_SD = 0.10        # ... more for a box cut by a side of the view
ALONG_SD0, ALONG_SD_R = 0.22, 0.035   # m along it: ALONG_SD0 + ALONG_SD_R x range
BOTTOM_K = 1.3            # x that for a box cut at the bottom
BOX_M, WIDTH_K = 0.95, 1.4            # a robot's usual width; ground range over WIDTH_K x the range its width gives = doubtful
FIELD_CONF = 0.10         # field detections that can explain or be tied to a view box
FIT_VAR = 0.01            # m^2 per axis added for the smoother: a view camera's place is known to about 0.1 m
CAP = 25.0                # squared distances are capped here (one bad frame does not decide)
TIE_N, TIE_M2, TIE_MARGIN = 3, 3.0, 4.0   # 95 % of 1,518 right ties on simulated matches lie under 2.9; 11 were wrong at 5.0
SHORT_M2, SHORT_MARGIN = 2.0, 8.0     # a tie on one or two frames (only to a piece already tied elsewhere)
RIVAL_M, RIVAL_F = 1.2, 20            # a partner this near a join, within this many frames, puts it in doubt (Crossing)
AGREE_M2 = 4.6           # a view box sharpens a field detection's place only when the two agree this well (90 %)
HELD_BONUS = 30.0        # against link costs of a few units and READ_BONUS 200
CLASH_F, CLASH_M = 3, 0.6             # field pieces seen on more than CLASH_F common frames at places over CLASH_M apart


def enabled() -> bool:
    """FRC_VIEWS_JOINT: on with FRC_VIEWS_TRACKER unless set to 0/off (then track_views alone, as before experiment 100)."""
    from .track_views import _flag, enabled as views_on

    return views_on() and (os.environ.get(ENV, "").strip() == "" or _flag(ENV))


LAYOUTS = ("split",)      # layouts this was measured on; the others keep track_views alone


def active(match_id: str) -> bool:
    """enabled, and the match's layout is one of LAYOUTS."""
    if not enabled():
        return False
    from .views import match_views

    return (match_views(match_id) or {}).get("name") in LAYOUTS


def relaxed() -> bool:
    """FRC_TRACK_RELAX: track_milp.Relax, on unless set to 0/off (the stitching rules before experiment 100)."""
    from .track_views import _flag

    return os.environ.get("FRC_TRACK_RELAX", "").strip() == "" or _flag("FRC_TRACK_RELAX")


DOUBT_W = 0.25           # weight of a doubted read (identity.py: hardly any bumper colour and many dark pixels: often a shirt)
DOUBT_MAX = 0.05         # weight of a label that rests on doubted reads alone, however many: the same shirt is read again and again
SURE_N, SURE_PX = 3, 80  # this many clear reads of one team at places this far apart in the picture: a number that moves
#                          along with the robot is its own. A shirt at the rail stays where it is
LABEL_SHARE = 0.75       # a piece read as several teams takes the one with at least this share of the weight


def weigh_reads(reads: list, tracks: list, d: pd.DataFrame, teams: dict, read_team: dict, source: dict,
                log: dict, more: list | None = None, free: dict | None = None) -> tuple[dict, dict, dict, set]:
    """The labels of the field pieces by weight of evidence, for track_milp.Relax: (read_team, source, weight,
    sure = the pieces whose number moves along with them, which no other robot may have).
    A doubted read weighs DOUBT_W; a piece read as two teams (no label before) takes the team with LABEL_SHARE of the
    weight. Labels from hand reads, the matcher and view pieces stay (weights 3, 1 and 1; the matcher's until a team has at least its weight in
    reads: one doubted read, or one through a tie, does not undo it), and what gave way to a hand
    read (track.merge_auto_reads: the same piece, or the same team at the same time) does not come back; nor does a piece
    whose hand reads name two teams get a label from automatic ones.
    more, free: spread_reads' evidence from the alliance views (a frame and team already read on a piece counts once)."""
    from .track import attach_reads

    W: dict = {}
    clear = set()   # (piece, team) with at least one read that is not doubted
    seen = set()
    at: dict = {}   # (piece, team) -> picture places of its clear reads
    for r, t in zip(reads, attach_reads(reads, tracks, d, teams)):
        if t is not None:
            seen.add((t, int(r["frame"]), int(r["team"])))
            q = W.setdefault(t, {})
            q[int(r["team"])] = q.get(int(r["team"]), 0.0) + (DOUBT_W if r.get("doubt") else 1.0)
            if not r.get("doubt"):
                clear.add((t, int(r["team"])))
                if r.get("u") is not None and r.get("source") != "matcher":
                    at.setdefault((t, int(r["team"])), []).append((float(r["u"]), float(r["v"])))
    tied: dict = {}
    for t, f, tm, dbt in more or []:
        if (t, f, tm) not in seen:
            seen.add((t, f, tm))
            q = tied.setdefault(t, {})
            q[tm] = q.get(tm, 0.0) + (DOUBT_W if dbt else 1.0)
            if not dbt:
                clear.add((t, tm))
    for t, q in tied.items():   # a tie can be wrong (a partner hidden behind the robot in the field picture): one read
        for tm, n in q.items():  # through a tie is a hint, two are little, more are as good as half their number
            if tm in W.get(t, {}):
                W[t][tm] += n
            else:
                W.setdefault(t, {})[tm] = W.get(t, {}).get(tm, 0.0) + (0.05 * n if n < 2 else 0.15 * n if n < 3 else 0.5 * n)
    for t, rs in (free or {}).items():
        for _, tm, dbt in rs:
            q = W.setdefault(t, {})
            q[tm] = q.get(tm, 0.0) + (DOUBT_W if dbt else 1.0)
            if not dbt:
                clear.add((t, tm))
    for t, q in W.items():      # after all the evidence: doubted reads alone stay weak whichever camera has them
        for tm in q:
            if (t, tm) not in clear:
                q[tm] = min(q[tm], DOUBT_MAX)
    out, src, w = dict(read_team), dict(source), {}
    new = 0
    span = lambda t: (tracks[t]["frames"][0], tracks[t]["frames"][-1])      # noqa: E731
    hand = [(tm, *span(t)) for t, tm in read_team.items() if src.get(t) == "hand" and t < len(tracks)]
    barred = set((log.get("auto_reads") or {}).get("dropped_hand_read_on_same_tracklet", []))
    barred |= {int(t) for t in (log.get("bumper_reads") or {}).get("tracklets_with_conflicting_reads", {})}
    for t in out:
        w[t] = 3.0 if src.get(t) == "hand" else 1.0
    for t, q in W.items():
        if src.get(t) == "hand" or t in barred:
            continue
        if t < len(tracks):     # a team that a hand read has on another piece at this time is no candidate
            q = {tm: n for tm, n in q.items() if not any(tm == h and a <= span(t)[1] and span(t)[0] <= b for h, a, b in hand)}
        if not q:
            continue
        tm = max(q, key=q.get)
        if src.get(t) == "matcher" and q[tm] < w[t]:
            continue
        if q[tm] >= LABEL_SHARE * sum(q.values()):
            new += t not in out
            out[t], src[t], w[t] = tm, "auto", q[tm]
        elif src.get(t) == "auto":
            out.pop(t, None)
            src.pop(t, None)
    sure = {t for (t, tm), q in at.items() if out.get(t) == tm and len(q) >= SURE_N
            and np.hypot(*np.ptp(np.array(q), axis=0)) >= SURE_PX}
    log["relaxed_reads"] = {"pieces_sure": len(sure), "pieces_labelled": len(out), "pieces_with_two_teams_settled": new,
                            "doubted_only": int(sum(x < 1 for x in w.values()))}
    return out, src, w, sure


WEAK_LO, WEAK_W, WEAK_MAX = 3.0, 2.0, 10   # lowest margin of a weak crop; cost per vote; most votes that count


def weak_cost(match_id: str, tracks: list, d: pd.DataFrame, teams: dict, fm) -> dict:
    """(piece, team) -> cost from the scored bumper crops that were too unclear for a read (margin WEAK_LO up to the
    reads'): one, two or three votes each, as in the grades (identity_certainty.attach_votes). A soft cost next to the
    appearance's: of two ways to join pieces that fit the motion about equally well, the one the crops agree with wins."""
    from .config import out_dir
    from .identity import reads_from_scores
    from .identity_weak import effective
    from .track import attach_reads

    p = out_dir(match_id) / "auto_read_scores.csv"
    if not p.exists() or WEAK_W <= 0:
        return {}
    S = effective(pd.read_csv(p))
    S = S[(S.margin < 10.0) & ((S.doubt != 1) if "doubt" in S else True)]
    rows = fm.reads_to_match(reads_from_scores(S, WEAK_LO))
    V: dict = {}
    for r, t in zip(rows, attach_reads(rows, tracks, d, teams)):
        if t is not None:
            q = V.setdefault(int(t), {})
            q[int(r["team"])] = q.get(int(r["team"]), 0) + (1 if r["margin"] < 5 else 2 if r["margin"] < 7 else 3)
    out = {}
    for t, q in V.items():
        al = next(a for a in teams if next(iter(q)) in [int(x) for x in teams[a]])
        best = max(q.values())
        for tm in (int(x) for x in teams[al]):
            c = min(best - q.get(tm, 0), WEAK_MAX)
            if c > 0:
                out[t, tm] = WEAK_W * c
    return out


def remeasure(o: pd.DataFrame, cams: dict, lay: dict) -> pd.DataFrame:
    """Field position and covariance of view observations by this module's error model."""
    from . import views as V

    F, C = np.full((len(o), 2), np.nan), np.zeros((len(o), 3))
    for v, po in cams.items():
        k = np.flatnonzero((o["view"] == v).to_numpy())
        if not len(k):
            continue
        g = o.iloc[k]
        x0, y0 = lay["views"][v][:2]
        c = V.camera_xy(po)
        p = V.to_field(po, g[["bx", "by"]].to_numpy(float) - [x0, y0], 0.10) - c
        r = np.maximum(np.hypot(p[:, 0], p[:, 1]), 1e-6)
        u = p / r[:, None]
        F[k] = c + u * (r + BIAS_M)[:, None]
        bot = g.cut_bottom.to_numpy(bool)
        al = (ALONG_SD0 + ALONG_SD_R * r) * np.where(bot, BOTTOM_K, 1.0)
        ac = ACROSS_SD + np.where(g.cut.to_numpy(bool) & ~bot, SIDE_CUT_SD, 0.0)
        # the box's width says how far the robot is, too: where the two ranges differ much, trust neither along the line
        rw = float(po["K"][0][0]) * BOX_M / np.maximum((g.x1 - g.x0).to_numpy(float), 1.0)
        far = (r > WIDTH_K * rw) & ~g.cut.to_numpy(bool) | (r > WIDTH_K * rw) & bot
        al = np.where(far, np.maximum(al, (r - rw) * 0.7), al)
        C[k, 0] = u[:, 0] ** 2 * al ** 2 + u[:, 1] ** 2 * ac ** 2
        C[k, 1] = u[:, 0] * u[:, 1] * (al ** 2 - ac ** 2)
        C[k, 2] = u[:, 1] ** 2 * al ** 2 + u[:, 0] ** 2 * ac ** 2
    o = o.copy()
    o["fx"], o["fy"], o["cxx"], o["cxy"], o["cyy"] = F[:, 0], F[:, 1], C[:, 0], C[:, 1], C[:, 2]
    return o[np.isfinite(o.fx)].reset_index(drop=True)


def maha2(V: np.ndarray, A: np.ndarray, B: np.ndarray) -> np.ndarray:
    """Squared distance of offsets V (n, 2) under covariances A + B (n, 3: xx, xy, yy)."""
    a, b, c = (A + B).T
    det = np.maximum(a * c - b * b, 1e-12)
    return (c * V[:, 0] ** 2 - 2 * b * V[:, 0] * V[:, 1] + a * V[:, 1] ** 2) / det


def pair_table(d: pd.DataFrame, tracks: list, o: pd.DataFrame, vtr: list) -> pd.DataFrame:
    """One row per view box and field detection of the same frame: view piece q, field piece k, frame, row j of o, row i
    of d, m2 (capped)."""
    dt = np.full(len(d), -1)
    for k, t in enumerate(tracks):
        dt[t["dets"]] = k
    ot = np.full(len(o), -1)
    for q, t in enumerate(vtr):
        ot[t["dets"]] = q
    a = pd.DataFrame({"frame": o.frame.to_numpy(int), "j": np.arange(len(o)), "q": ot})
    b = pd.DataFrame({"frame": d.frame.to_numpy(int), "i": np.arange(len(d)), "k": dt})[d.conf.to_numpy() >= FIELD_CONF]
    P = a[a.q >= 0].merge(b[b.k >= 0], on="frame")
    j, i = P.j.to_numpy(), P.i.to_numpy()
    DF, DC = d[["fx", "fy"]].to_numpy(float), d[["cxx", "cxy", "cyy"]].to_numpy(float)
    OF, OC = o[["fx", "fy"]].to_numpy(float), o[["cxx", "cxy", "cyy"]].to_numpy(float)
    m2 = maha2(DF[i] - OF[j], DC[i], OC[j])
    pal = np.where(o.p_red.to_numpy()[j] > 0.5, d.p_red.to_numpy()[i], 1 - d.p_red.to_numpy()[i])
    P["m2"] = np.minimum(np.where(pal < 0.3, CAP, m2), CAP)   # the other alliance's colour: never this robot
    return P


def ties(P: pd.DataFrame, vview: np.ndarray) -> pd.DataFrame:
    """Pairs (q, k) that are one robot (step 2), with n common frames, median m2 and the margin over the best rival."""
    if not len(P):
        return pd.DataFrame(columns=["q", "k", "n", "m2", "margin", "f0", "f1"])
    G = P.groupby(["q", "k"]).agg(n=("m2", "size"), m2=("m2", "median"), f0=("frame", "min"), f1=("frame", "max")).reset_index()
    cand = G[G.m2 <= TIE_M2]
    byq, byk = P.groupby("q").indices, P.groupby("k").indices
    Q, K, FR, M = P.q.to_numpy(), P.k.to_numpy(), P.frame.to_numpy(), P.m2.to_numpy(float)
    rows = []
    for r in cand.itertuples():
        mine, same = byq[r.q], byk[r.k]
        it = K[mine] == r.k
        # rivals at the same moments: other field pieces for this view piece, other pieces of the same view for this one
        beside = same[(Q[same] != r.q) & (vview[Q[same]] == vview[r.q])]
        at = np.unique(FR[mine[it]])
        own, riv = np.full(len(at), np.inf), np.full(len(at), np.inf)
        np.fmin.at(own, np.searchsorted(at, FR[mine[it]]), M[mine[it]])
        for w in (mine[~it], beside):
            j = np.minimum(np.searchsorted(at, FR[w]), len(at) - 1)
            ok = at[j] == FR[w]
            np.fmin.at(riv, j[ok], M[w[ok]])
        gap = (np.where(np.isfinite(riv), riv, CAP) - own)[np.isfinite(own)]
        rows.append((r.q, r.k, r.n, r.m2, float(gap.sum() / len(gap)), r.f0, r.f1))
    T = pd.DataFrame(rows, columns=["q", "k", "n", "m2", "margin", "f0", "f1"])
    ok = (T.n >= TIE_N) & (T.margin >= TIE_MARGIN)
    strong = set(T.q[ok])
    short = (T.n < TIE_N) & (T.m2 <= SHORT_M2) & (T.margin >= SHORT_MARGIN) & T.q.isin(strong)
    return T[ok | short].reset_index(drop=True)


def clash(a: dict, b: dict, F: np.ndarray) -> bool:
    """Two field pieces (frame -> detection row) seen at two places at once."""
    if len(b) < len(a):
        a, b = b, a
    c = [f for f in a if f in b]
    if len(c) <= CLASH_F:
        return False
    return float(np.median(np.hypot(*(F[[a[f] for f in c]] - F[[b[f] for f in c]]).T))) > CLASH_M


class Crossing:
    """Is a join through a view safe where a partner is about? When two robots of one colour meet, the field camera and
    the view may both lose one of them behind the other, and the view's piece can go on with the wrong one. A join is in
    doubt when a third field piece of that colour ends, begins or runs within RIVAL_M of it, up to RIVAL_F frames
    before or after; it then counts only if the view shows both robots side by side through those frames."""

    def __init__(self, d: pd.DataFrame, tracks: list, o: pd.DataFrame, vtr: list):
        self.F, self.tracks, self.vtr = d[["fx", "fy"]].to_numpy(float), tracks, vtr
        self.red = np.array([float(np.mean(d.p_red.to_numpy()[t["dets"]])) for t in tracks])
        self.f0 = np.array([t["frames"][0] for t in tracks])
        self.f1 = np.array([t["frames"][-1] for t in tracks])
        self.big = np.array([len(t["dets"]) >= 5 for t in tracks])
        self.O = o[["fx", "fy"]].to_numpy(float)
        self.ored = o.p_red.to_numpy(float)
        self.at: dict = {}
        for j, (v, f) in enumerate(zip(o["view"], o.frame)):
            self.at.setdefault((v, int(f)), []).append(j)

    def near(self, k: int, f: int, p: np.ndarray) -> bool:
        """Field piece k within RIVAL_M of p at the moment of its frames nearest f (at most RIVAL_F away)."""
        fr = self.tracks[k]["frames"]
        i = int(np.clip(np.searchsorted(fr, f), 0, len(fr) - 1))
        c = min((x for x in (i - 1, i) if 0 <= x < len(fr)), key=lambda x: abs(fr[x] - f))
        return abs(fr[c] - f) <= RIVAL_F and float(np.hypot(*(self.F[self.tracks[k]["dets"][c]] - p))) <= RIVAL_M

    def safe(self, q: int, a: int, b: int) -> bool:
        if self.f0[b] < self.f0[a]:
            a, b = b, a
        t0, t1 = int(self.f1[a]), int(self.f0[b])
        pa, pb = self.F[self.tracks[a]["dets"][-1]], self.F[self.tracks[b]["dets"][0]]
        al = self.red[a] > 0.5
        m = self.big & (self.f0 <= max(t0, t1) + RIVAL_F) & (self.f1 >= min(t0, t1) - RIVAL_F) & ((self.red > 0.5) == al)
        riv = [k for k in np.flatnonzero(m) if k not in (a, b) and (self.near(k, t0, pa) or self.near(k, t1, pb))]
        if not riv:
            return True
        v = self.vtr[q]
        lo, hi = min(t0, t1) - 6, max(t0, t1) + 6
        n = both = 0
        for f, j in zip(v["frames"], v["dets"]):
            if lo <= f <= hi:
                n += 1
                both += any(i != j and (self.ored[i] > 0.5) == al and np.hypot(*(self.O[i] - self.O[j])) <= 2 * RIVAL_M
                            for i in self.at[v["view"], int(f)])
        return n >= 2 and both >= 0.8 * n


def held(d: pd.DataFrame, tracks: list, T: pd.DataFrame, label: dict, cross: Crossing, log: dict) -> list:
    """Pairs of field pieces (a, b), b the next one after a along one view piece: the same robot, held in sight by that
    view (step 3). Not where the two are read as different teams, are seen at two places at once, or a partner makes
    the passage doubtful (Crossing)."""
    F = d[["fx", "fy"]].to_numpy(float)
    mem = {}
    refused = {"read": 0, "two places": 0, "crossing": 0}
    out = set()
    for q, g in T.groupby("q"):
        ks = sorted((int(k) for k in g.k), key=lambda k: tracks[k]["frames"][0])
        for a, b in zip(ks[:-1], ks[1:]):
            if label.get(a, 0) != label.get(b, 0) and a in label and b in label:
                refused["read"] += 1
                continue
            for k in (a, b):
                if k not in mem:
                    mem[k] = dict(zip(tracks[k]["frames"], tracks[k]["dets"]))
            if clash(mem[a], mem[b], F) or tracks[b]["frames"][-1] <= tracks[a]["frames"][-1]:
                refused["two places"] += 1
            elif not cross.safe(int(q), a, b):
                refused["crossing"] += 1
            else:
                out.add((a, b))
    log.update(held_links=len(out), links_refused=refused)
    return sorted(out)


def extensions(d: pd.DataFrame, tracks: list, groups: list, T: pd.DataFrame, P: pd.DataFrame, o: pd.DataFrame,
               vtr: list, stop: tuple | None = None) -> tuple[list, list]:
    """Per group: {frame: [rows of o]} of the view boxes tied to it, and (first, last) (frame, row) where a view saw the
    robot before the group's first or after its last field detection. A view piece tied to several groups (a join was
    refused) gives each of them only the boxes nearer in time to it. An extension stops where a field piece outside the
    group fits the view box as well (the stitching decides there)."""
    of = {k: g for g, ks in enumerate(groups) for k in ks}
    byq: dict = {}
    for r in T.itertuples():
        byq.setdefault(int(r.q), set()).add(of[int(r.k)])
    spans = [(min(tracks[k]["frames"][0] for k in ks), max(tracks[k]["frames"][-1] for k in ks)) for ks in groups]
    near: dict = {}   # row of o -> groups whose field detections fit it at that frame
    for j, k in zip(*(P[P.m2 <= 9.21][c].to_numpy() for c in ("j", "k"))):
        near.setdefault(int(j), set()).add(of[int(k)])
    agree: dict = {}  # group -> rows of o within AGREE_M2 of its own detection
    for j, k in zip(*(P[P.m2 <= AGREE_M2][c].to_numpy() for c in ("j", "k"))):
        agree.setdefault(of[int(k)], set()).add(int(j))
    at = [{f for k in ks for f in tracks[k]["frames"]} for ks in groups]
    tied: list = [{} for _ in groups]
    ext: list = [[None, None] for _ in groups]
    span_t = {(int(r.q), of[int(r.k)]): (int(r.f0), int(r.f1)) for r in T.itertuples()}
    for r in T.itertuples():
        a = span_t[int(r.q), of[int(r.k)]]
        span_t[int(r.q), of[int(r.k)]] = (min(a[0], int(r.f0)), max(a[1], int(r.f1)))
    for q, gs in byq.items():
        fr, ds = vtr[q]["frames"], vtr[q]["dets"]
        for g in gs:
            a, b = span_t[q, g]
            lo, hi = -1, 1 << 60
            for g2 in gs:
                if g2 != g:
                    a2, b2 = span_t[q, g2]
                    if a2 > b:
                        hi = min(hi, (b + a2) // 2)
                    elif b2 < a:
                        lo = max(lo, (a + b2) // 2)
                    else:   # both groups along the same stretch: the piece itself is in doubt there
                        lo, hi = max(lo, a), min(hi, b)
            rows = [(int(f), int(j)) for f, j in zip(fr, ds) if lo < f <= hi]
            s0, s1 = spans[g]
            after = [x for x in rows if x[0] > s1]
            before = [x for x in rows if x[0] < s0][::-1]
            for part, e in ((after, 1), (before, 0)):
                for x in part:
                    if near.get(x[1], set()) - {g} or stop is not None and (x[0] >= stop[1][g] if e else x[0] <= stop[0][g]):
                        break
                    tied[g].setdefault(x[0], []).append(x[1])
                    if ext[g][e] is None or (x[0] > ext[g][e][0]) == bool(e):
                        ext[g][e] = x
            for x in rows:
                # beside a field detection of the piece only where the two agree; between them wherever no other piece fits
                if s0 <= x[0] <= s1 and (x[1] in agree.get(g, ()) if x[0] in at[g] else
                                         not near.get(x[1], set()) - {g}):
                    tied[g].setdefault(x[0], []).append(x[1])
    return tied, ext


def neighbours(d: pd.DataFrame, tracks: list) -> tuple[np.ndarray, np.ndarray]:
    """Per field piece, the last frame before it and the first after it at which another piece of its colour ends or
    begins close enough to be the same robot going on: a view may not carry the piece past that moment."""
    F = d[["fx", "fy"]].to_numpy(float)
    red = np.array([float(np.mean(d.p_red.to_numpy()[t["dets"]])) for t in tracks]) > 0.5
    f0, f1 = (np.array([t["frames"][i] for t in tracks]) for i in (0, -1))
    p0, p1 = (np.array([F[t["dets"][i]] for t in tracks]) for i in (0, -1))
    big = np.array([len(t["dets"]) >= 5 for t in tracks])
    lo, hi = np.full(len(tracks), -1), np.full(len(tracks), 1 << 60)
    for k in range(len(tracks)):
        dt = f0 - f1[k]
        c = big & (red == red[k]) & (dt > 0) & (np.hypot(*(p0 - p1[k]).T) <= 1.0 + 0.1 * dt)
        if c.any():
            hi[k] = f0[c].min()
        dt = f0[k] - f1
        c = big & (red == red[k]) & (dt > 0) & (np.hypot(*(p1 - p0[k]).T) <= 1.0 + 0.1 * dt)
        if c.any():
            lo[k] = f1[c].max()
    return lo, hi


def fuse(F: np.ndarray, C: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """One position from several measured at the same frame (n, 2) with covariances (n, 3)."""
    W = np.linalg.inv(np.stack([np.stack([C[:, 0], C[:, 1]], 1), np.stack([C[:, 1], C[:, 2]], 1)], 1))
    R = np.linalg.inv(W.sum(0))
    return R @ np.einsum("nij,nj->i", W, F), R


class Joint:
    """What track._run needs from this module for one match."""

    def __init__(self, d: pd.DataFrame, tracks: list, o: pd.DataFrame, label: dict, log: dict):
        from .track import split_at_events
        from .track_views import tracklets

        n0 = len(tracks)
        vtr = []
        for v in sorted(o["view"].unique()):   # cut where two robots of one colour meet in the view, as in the field picture
            idx = np.flatnonzero((o["view"] == v).to_numpy())
            sub = o.iloc[idx].reset_index(drop=True)
            slog: dict = {}
            for t in split_at_events([{**t} for t in tracklets(sub, 0)], sub, slog):
                vtr.append({"dets": [int(idx[i]) for i in t["dets"]], "frames": list(t["frames"]), "view": v})
        P = pair_table(d, tracks, o, vtr)
        T = ties(P, np.array([t["view"] for t in vtr]))
        self.held = held(d, tracks, T, label, Crossing(d, tracks, o, vtr), log)
        self.tied, ext = extensions(d, tracks, [[k] for k in range(len(tracks))], T, P, o, vtr, neighbours(d, tracks))
        self.ext, self.o, self.vtr, self.pairs, self.table = ext, o, vtr, T, P
        tq = set(T.q.astype(int))
        # view pieces no field detection explains: free pieces for the stitching (track_views' rules)
        expl = set(P[P.m2 <= 9.21].j.astype(int))
        self.free = []
        for q, t in enumerate(vtr):
            if q in tq:
                continue
            keep = [(f, j) for f, j in zip(t["frames"], t["dets"]) if j not in expl]
            if 2 * len(keep) >= len(t["dets"]) and keep:
                self.free.append({"frames": [f for f, _ in keep], "dets": [j for _, j in keep], "view": t["view"]})
        self.free.sort(key=lambda t: (t["frames"][0], t["dets"][0]))
        log.update(view_boxes=int(len(o)), view_pieces=len(vtr), ties=int(len(T)), field_pieces=n0, boxes_tied=int(sum(len(x) for t in self.tied for x in t.values())),
                   free_pieces=len(self.free))

    def extend(self, tl: pd.DataFrame, n_det: int) -> pd.DataFrame:
        """The tracklet table with each field piece's first and last sight taken from a view where the view saw more."""
        tl = tl.copy()
        O = self.o[["fx", "fy"]].to_numpy(float)
        for g, (a, b) in enumerate(self.ext):
            if a is not None:
                tl.loc[g, ["f0", "x0", "y0", "d0"]] = [a[0], *O[a[1]], n_det + a[1]]
            if b is not None:
                tl.loc[g, ["f1", "x1", "y1", "d1"]] = [b[0], *O[b[1]], n_det + b[1]]
        for c in ("f0", "f1", "d0", "d1"):
            tl[c] = tl[c].astype(int)
        return tl


def observe(match_id: str, f_lo: int, f_hi: int, d: pd.DataFrame, offset_m: float, log: dict,
            dropk: frozenset | None = None, fmap=None) -> pd.DataFrame | None:
    """Every usable view box of the match (track_views.prepare without its claim step), measured by remeasure."""
    from . import offseason, track_views as TV, views as V
    from .config import offseason_match

    vlog: dict = {}
    cams = TV.settled_cameras(match_id, f_lo, f_hi, d, offset_m, log)
    picked = TV.pick_borrowed(match_id, f_lo, f_hi, d, offset_m, log, cams) if TV.borrow_enabled() else None
    obs = V.observations(match_id, f_lo, f_hi, offset_m, vlog, cut_sd=TV.CUT_SD, bottom_ray=True,
                         borrow=TV.borrow_enabled(), borrowed=picked, cams=cams)
    log["observations"] = vlog
    if obs is None or not len(obs):
        return None
    if fmap is not None and not fmap.empty:
        obs = obs[~fmap.dropped(obs.frame.to_numpy())].reset_index(drop=True)
    ag = TV.fit_agreement(obs, d)
    log["fit_agreement"] = ag
    bad = [v for v in (vlog.get("borrowed") or {}) if not ag.get(v, {}).get("pass", False)]
    if bad:
        log["borrowed_fit_refused"] = bad
    if offseason_match(match_id) and (off := offseason.turned_away(ag)):      # its camera was knocked round during the match
        log["offseason_fit_refused"] = off
        bad = [*bad, *(v for v in off if v not in bad)]
    if bad:
        obs = obs[~obs["view"].isin(bad)].reset_index(drop=True)
        if not len(obs):
            return None
    cl = TV.claim(obs, d)
    drop = np.zeros(len(obs), bool)
    fixed = []
    sp = obs.spot.to_numpy()
    for k in np.unique(sp[sp >= 0]):   # a fixed object the field camera almost never explains (track_views)
        m = sp == k
        if cl[m].mean() < TV.STATIC_CLAIMED_MAX and float(obs.spot_conf.to_numpy()[m][0]) < TV.STATIC_CONF_MAX:
            drop |= m
            fixed.append([str(obs["view"][m].iloc[0]), int(obs.bx[m].median()), int(obs.by[m].median()), int(m.sum())])
    log["static_spots_dropped"] = fixed
    if dropk:
        gone = np.array([TV.obs_key(*k) in dropk for k in zip(obs["view"], obs.frame, obs.bx, obs.by)], bool)
        log["dropped_by_first_pass"] = int((gone & ~drop).sum())
        drop |= gone
    TV.FITS = {v: c for v, c in V.LAST_CAMS.items() if v in set(obs["view"])}
    o, lay = obs[~drop].reset_index(drop=True), V.match_views(match_id)
    o = remeasure(o, V.LAST_CAMS, lay)
    if not len(o):
        return None
    o["w"] = (o.x1 - o.x0).clip(30, 250)
    o["p_red"] = np.where(o.alliance == "red", 1.0, 0.0)
    return o.sort_values(["frame", "view", "bx"]).reset_index(drop=True)


LAST_USED: dict = {}      # slot -> [(video frame, observation key)] of the last pass (track._run)
FAST_WINDOW = 15          # frames


def near_fast(t: pd.DataFrame, slot: str) -> set:
    """Keys of the view boxes used within FAST_WINDOW frames of a moment at which the slot is faster than a robot can
    be: they are left out of the next pass. t: frame, slot, speed_mps of the pass (track.Draft)."""
    from .track_views import SPEED_CAP

    f = t.frame[(t.slot == slot) & (t.speed_mps > SPEED_CAP)].to_numpy()
    if not len(f):
        return set()
    return {k for x, k in LAST_USED.get(slot, []) if np.abs(f - x).min() <= FAST_WINDOW}


# ------------------------------------------------------------------------------------------------ bumper reads by view piece
TOUCH = 0.25              # a crop with this share of its box under another robot's box may show the other's number
READ_SPAN = 10            # frames: a view piece's read counts for a field piece it is tied to within the tie, this much wider


def view_reads(match_id: str, joint: Joint, teams: dict, margin: float, log: dict, fmap=None) -> dict:
    """{view piece: [(frame, team, doubted)]}: the reader's alliance-view crops (end_scored.csv.gz) on the view boxes
    they were cut from. The identify stage ties a crop to a
    robot by the interim tracks, only where one robot is near and the field camera sees it; the view piece needs
    neither. Crops partly under another robot's box are left out."""
    from .config import work_dir
    from .identity_weak import effective

    p = work_dir(match_id, "identity") / "end_scored.csv.gz"
    if not p.exists():
        return {}
    sc = effective(pd.read_csv(p))
    sc = sc[sc.margin >= margin]
    if fmap is not None and not fmap.empty:
        sc = fmap.to_match_rows(sc)
    al = {int(t): a for a in teams for t in teams[a]}
    o = joint.o
    B = o[["x0", "y0", "x1", "y1"]].to_numpy(float)
    at: dict = {}
    for j, (v, f) in enumerate(zip(o["view"], o.frame)):
        at.setdefault((v, int(f)), []).append(j)
    piece = {j: q for q, t in enumerate(joint.vtr) for j in t["dets"]}

    def inter(b, k):
        w = np.minimum(b[2], B[k, 2]) - np.maximum(b[0], B[k, 0])
        h = np.minimum(b[3], B[k, 3]) - np.maximum(b[1], B[k, 1])
        return np.clip(w, 0, None) * np.clip(h, 0, None)

    out: dict = {}
    n = touched = 0
    for r in sc.itertuples():
        if al.get(int(r.pred)) != r.alliance:
            continue
        for df in (0, 1, -1, 2, -2):
            k = at.get((r.view, int(r.frame) + df))
            if k:
                break
        else:
            continue
        k = np.array(k)
        b = (r.x0, r.y0, r.x1, r.y1)
        area = max((r.x1 - r.x0) * (r.y1 - r.y0), 1.0)
        it = inter(b, k)
        iou = it / (area + (B[k, 2] - B[k, 0]) * (B[k, 3] - B[k, 1]) - it)
        i = int(np.argmax(iou))
        if iou[i] < 0.5 or k[i] not in piece:
            continue
        if any(it[x] >= TOUCH * area for x in range(len(k)) if x != i):
            touched += 1
            continue
        n += 1
        out.setdefault(piece[k[i]], []).append((int(r.frame), int(r.pred), int(getattr(r, "doubt", 0) == 1)))
    log.update(crops=int(len(sc)), on_view_pieces=n, touched=touched, pieces=len(out))
    return out


def spread_reads(joint: Joint, vr: dict, n_field: int) -> tuple[list, dict]:
    """The view pieces' reads as evidence for the field pieces they are tied to: [(field piece, frame, team, doubted)],
    and for the free view pieces {tracklet id: [(frame, team, doubted)]}."""
    rows = []
    for t in joint.pairs.itertuples():
        rows += [(int(t.k), *x) for x in vr.get(int(t.q), ()) if t.f0 - READ_SPAN <= x[0] <= t.f1 + READ_SPAN]
    by_det = {j: q for q, t in enumerate(joint.vtr) for j in t["dets"]}
    free = {n_field + i: vr[by_det[t["dets"][0]]] for i, t in enumerate(joint.free) if by_det[t["dets"][0]] in vr}
    return rows, free


def reads_on(slot_paths: dict, rows: list, free: dict) -> dict:
    """slot -> [[frame, team, doubted]] of the alliance-view reads on its chain (identity_joins.json, for the grades)."""
    by: dict = {}
    for t, f, tm, dbt in rows:
        by.setdefault(t, set()).add((f, tm, dbt))
    for t, rs in free.items():
        by.setdefault(t, set()).update(rs)
    return {s: [list(x) for x in sorted({x for t in p for x in by.get(t, ())})] for s, p in slot_paths.items()}
