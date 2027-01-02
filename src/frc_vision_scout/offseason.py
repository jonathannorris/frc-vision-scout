"""Off-season events (1 Jan 2027): the looser rules for the events named in config.OFFSEASON_EVENTS, and what is said about their robots.

At an official event the colour of a bumper is the alliance and the number on it is on the match's list. At an off-season event neither is certain: a
robot keeps the bumpers it came with, a second robot of a team drives under a demo number, somebody fills in for somebody else. Everything here is asked
for only where config.offseason_match() says yes, so that an official match takes the same steps as before, byte for byte.

  numbers   The reader compares a crop with the six numbers of the match only. Here it also says which number it would read freely (free_numbers). Where
            that number is on nobody's list and as clear against the listed ones as a read has to be, the crop is no read of a listed team (mark_unlisted).
            The small bumper reader with its floor is required: the big text model gives the least bad of the six for every picture.
            A listed robot that carries another number on some sides is entered by hand: match.json "also_worn" (count_worn).
  colours   box_colours.py turns boxes to the other alliance. Here it runs by itself at the end of the reading (colours), with three more rules (worn,
            at_start, same_robot), and the side views' boxes follow (settle_views).
  names     A robot without a read gets the last number of its alliance only when the other five robots of the match are certain
            (last_names); a vote of the crops counts only when it is clear (clear_vote). Otherwise it stays without a name, with the reason (WHY).
  photos    A demo number (NOT_OFFICIAL) is another robot at every event: no photo of another event is used for it (identity_library.Library.base).
  notes     For the site: which robots wear the other alliance's colour, carry another number, or are no official team (robot_notes).
"""
from __future__ import annotations

import hashlib
import json
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd

from .config import offseason_match

NOT_OFFICIAL = range(9970, 10000)      # The Blue Alliance's "Off-Season Demo Team" numbers; official events use them for stand-ins as well
CLEAR = 10.0               # the freely read number leads every listed one by this (a read's margin): the bumper says something else
UNSURE, SURE = 3.0, -2.0   # a lead of this much by a number the reader is sure of (free_score): too close to one of the listed numbers to be a read of it. On ten real
#                            matches this takes one read in eight, misread ones of the right team, spread over many different numbers
ANOTHER, ANOTHER_SHARE = 3, 0.5      # a robot whose crops say the same unlisted number this often, more often than the team's own and in this share of all
#                            that say a number, does not get the team from its reads. Misread numbers were many different ones (5468, 9468, 9488 for 9408)
WORN_READS = 3             # reads of a team on boxes of the other colour, over the whole match, before the team counts as wearing it
WORN_SHARE = 0.8           # ... and this share of all its reads
WORN_AGAINST = 0.1         # reads of a number of the box's own colour on the same piece, for each read of the team: one in ten is a misread, more is a contradiction
WORN_SHORT = 0.5           # with the piece turned, its alliance has three robots in sight or fewer, this share of the piece
WEAK_CROPS, WEAK_SUM = 3, 20.0      # so many crops that lean to the number of a robot already found, by so much together, need no neighbour
WORN_MANY, WORN_S = 8, 10.0      # so many reads over so many seconds need no other sign
FOURTH = 0.1               # share of a piece in which three more robots of its colour are in sight
ONCE_S, ONCE_M, APART_M = 0.2, 0.5, 1.5      # ... and is that one alone, when it begins so soon and so near, and no other piece ends within APART_M
NEXT_S, NEXT_M, NEXT_MPS = 2.0, 1.0, 3.5      # a piece that begins this soon after another ends, within this reach (metres, and metres a second), may be the same robot
START_S, START_MIN = 1.5, 10      # the line-up: pieces in sight this early, on so many sure boxes
OWN_AGAIN = 2              # reads of a number of its own colour on what follows the line-up piece: it is no robot of the other alliance
CLEAR_START, DROVE_M = 20, 1.0      # sure boxes of a piece that stands in the other line-up, and how far it got
DIFFERS = 0.6              # share of a robot's boxes in the other alliance's colour: it wears that colour
SHOWN, SHOWN_MIN = 0.3, 3      # ... and its pixels have the colour: this share of the best strip of the bumper, the middle one of so many crops at least
SEEN_MIN = 300             # boxes (10 s) before anything is said about the colour
# another number on the bumper is a sentence on a page, so it takes much: so many crops, sure of themselves (free_score), over so many seconds, this share of all crops
# that say a number, and two digits or more away from every listed one. On eight real matches (1 Jan 2027) what the reader reads freely and is on nobody's list is
# nearly always a listed number misread, the same way again and again: 3045 as 3642 in two matches, 8229 as 1729.
PAINT_READS, PAINT_SURE, PAINT_S, PAINT_SHARE, PAINT_DIGITS = 12, -2.0, 10.0, 0.7, 2
SEEN_GAP_S, TOGETHER = 1.0, 0.5      # the last name: gaps this short do not count, and the other five are in sight this share of the time
NEAR_M, NEAR_FRAMES = 1.0, 2      # a side-view box this near a turned robot, so many frames apart, is that robot
AGREE_N = 100                     # side-view boxes beside field-camera ones that a camera fit is judged by
FAINT_READS, FAINT_SHARE = 5, 0.35      # fewer reads than this and seen for less of the match than this (the share of track_noshow.MAX_SHARE): hardly_seen
# ... and on pieces with its name (from reads in either picture or from photos) for less than this. Robots that were not there had up to 7 % by photos (2026onham2_qm21 R2)
FAINT_NAMED = 0.15
WHY = {"five": "no number read; the last number of the alliance is given only when the other five robots of the match are certain",
       "number": "its bumper is read as another number, which is not on the match's list, more often than as the team's",
       "faint": "hardly seen in this match, so nothing says which robot it is",
       "vote": "no number read, and the weak reads along its path do not agree on one of the alliance's numbers"}


def not_official(team) -> bool:
    try:
        return int(team) in NOT_OFFICIAL
    except (TypeError, ValueError):
        return False


# ============================================================================ numbers
def free_numbers(lp: np.ndarray, digits: int, blank: int) -> np.ndarray:
    """The number each strip says by itself, 0 for none: lp (strips, places, 11) of identity_small. Look-and-read network: the digits up to the first end;
    CTC: repeated places count once, blanks fall out."""
    best, out = lp.argmax(2), np.zeros(len(lp), int)
    for i, row in enumerate(best):
        if lp.shape[1] == digits:
            end = np.flatnonzero(row == blank)
            s = row[:end[0]] if len(end) else row
        else:
            s = row[np.r_[True, row[1:] != row[:-1]] & (row != blank)]
        if 0 < len(s) <= digits and s[0] != 0:
            out[i] = int("".join(map(str, s)))
    return out


def free_scores(lp: np.ndarray, numbers: np.ndarray, score) -> np.ndarray:
    """score(lp, [number]) of every strip's own free number, -inf without one."""
    out = np.full(len(lp), -np.inf)
    for n in np.unique(numbers[numbers > 0]):
        i = np.flatnonzero(numbers == n)
        out[i] = score(lp[i], [int(n)])[:, 0]
    return out


def arm(reader, match_id: str) -> bool:
    """Is this an off-season match? Then the reader has to say what it reads freely as well; for any other match it does as ever."""
    loose = offseason_match(match_id)
    if loose:
        need_floor(reader, match_id)
    if hasattr(reader, "want_free"):
        reader.want_free = loose
    return loose


def need_floor(reader, match_id: str) -> None:
    if getattr(reader, "floor", None) is None or not hasattr(reader, "want_free"):
        raise RuntimeError(f"{match_id}: an off-season match needs the small bumper reader of the look-and-read kind (FRC_IDENTITY_SMALL); this reader "
                           "would put one of the listed numbers on every robot")


def add_free(sc: pd.DataFrame, free: tuple | None) -> pd.DataFrame:
    """Columns free (the number read freely, 0: none) and free_score on the rows of read_scores; free: SmallReader.free, (crop rows, numbers, scores)."""
    if free is None or not len(sc):
        return sc.assign(free=0, free_score=np.nan)
    num, val = pd.Series(free[1], index=free[0]), pd.Series(free[2], index=free[0])
    return sc.assign(free=num.reindex(sc.index).fillna(0).astype(int), free_score=val.reindex(sc.index).round(3))


def unlisted(sc: pd.DataFrame, teams: dict, lead_min: float = CLEAR) -> np.ndarray:
    """Which crops clearly carry a number that is not on the match's list."""
    six = [int(t) for t in teams["red"] + teams["blue"]]
    lead = sc.free_score.fillna(-np.inf).to_numpy(float) - sc[[f"s{t}" for t in six]].max(axis=1).to_numpy(float)
    return (sc.free > 0).to_numpy() & ~sc.free.isin(six).to_numpy() & (lead >= lead_min)


def also_worn(match_id: str) -> dict[int, int]:
    """match.json "also_worn", entered by hand: [{"team", "number", "why", "checked_by"}], a listed robot that carries another number on some sides of its
    bumper (9990 with 7520 on three sides, 2026onsca1_sf2m1). {number: team}."""
    from .config import load_match_info
    from .identity import match_teams

    rows = load_match_info(match_id).get("also_worn")
    if not rows:
        return {}
    six, out = {int(t) for v in match_teams(match_id).values() for t in v}, {}
    for e in rows:
        if not isinstance(e, dict) or not all(e.get(k) for k in ("team", "number", "why", "checked_by")):
            raise ValueError(f"also_worn: team, number, why and checked_by are needed: {e}")
        team, number = int(e["team"]), int(e["number"])
        if team not in six or number in six or number in out:
            raise ValueError(f"also_worn: a listed team and one number that is on nobody's list: {e}")
        if like := [t for t in sorted(six) if str(number) in str(t) or edits(str(number), str(t)) < 2]:      # 752 is also a 7520 that is half hidden
            raise ValueError(f"also_worn: {number} is a part of a listed number or one digit from it ({like}), a crop that says it may mean that robot: {e}")
        out[number] = team
    return out


def worn_when_read(match_id: str) -> dict[int, int]:
    """also_worn for what comes after the reading. An entry made, changed or taken out since then would be used by some steps and not by others: the kept answers
    are the old ones. That stops the match with what to do."""
    from .config import out_dir
    from .identity import READS_FILE, SCORES_FILE

    now, od = also_worn(match_id), out_dir(match_id)
    if not (od / READS_FILE).exists():      # nothing was read by the program
        return now
    doc = json.loads((od / READS_FILE).read_text())
    if "also_worn" in doc:
        then = {int(k): int(v) for k, v in doc["also_worn"].items()}
    else:      # no entry at the reading, or a reading from before it was written down (1 Jan 2027): its answers have a column of the numbers
        sp = od / SCORES_FILE
        said = pd.read_csv(sp, usecols=lambda c: c == "worn_number") if sp.exists() else pd.DataFrame()
        then = {int(n): now.get(int(n), 0) for n in said.get("worn_number", pd.Series(dtype=float)).dropna().unique() if n > 0}
    if then != now:
        raise RuntimeError(f"{match_id}: match.json also_worn is {now or 'empty'} now and was {then or 'empty'} when the bumpers were read. Read them again: "
                           f"`batch run --identity --from identify --matches {match_id}` (needs the card), or put the entry back")
    return now


def count_worn(sc: pd.DataFrame, teams: dict, worn_by: dict[int, int], floor: float | None = None) -> pd.DataFrame:
    """A crop that says a number of also_worn speaks for that team, as surely as it says the number: every later rule goes by the team. Column worn_number: what it said.
    floor: the reader's (identity.mark_unlikely); a number said less surely is no read here either."""
    hit = sc.free.isin(list(worn_by)).to_numpy() if worn_by and "free" in sc else np.zeros(len(sc), bool)
    if not hit.any():
        return sc
    sc = sc.copy()
    sc["worn_number"] = np.where(hit, sc.free, 0)
    for i in sc.index[hit]:
        team, said = worn_by[int(sc.at[i, "free"])], float(sc.at[i, "free_score"])
        sc.at[i, "free"], sc.at[i, f"s{team}"] = team, max(said, float(sc.at[i, f"s{team}"]))
        three = [int(t) for t in teams[sc.at[i, "alliance"]]]
        if team in three:      # on a box of the other colour it is no read, as for any robot of the other alliance
            by = sorted(three, key=lambda t: -float(sc.at[i, f"s{t}"]))
            lead = float(sc.at[i, f"s{by[0]}"]) - float(sc.at[i, f"s{by[1]}"])
            sc.loc[i, ["pred", "second", "margin"]] = by[0], by[1], round(lead, 3)
            for k, t in enumerate(three):
                if f"cand{k + 1}_score" in sc:
                    sc.at[i, f"cand{k + 1}_score"] = float(sc.at[i, f"s{t}"])
            low = floor is not None and float(sc.at[i, f"s{by[0]}"]) < floor
            if low:
                sc.at[i, "margin"] = 0.0
            if "unlikely" in sc:
                sc.at[i, "unlikely"] = int(low)
    return sc


def mark_unlisted(sc: pd.DataFrame, teams: dict) -> pd.DataFrame:
    """No read (margin 0) where the bumper says a number that is not on the list: clearly (unlisted = the number), or surely enough that the listed number
    like it (9980 on the bumper, 9990 on the list) cannot be told from it."""
    if "free" not in sc or not len(sc):
        return sc
    hit, close, sc = unlisted(sc, teams), unlisted(sc, teams, UNSURE) & (sc.free_score >= SURE).to_numpy(), sc.copy()
    sc["unlisted"] = np.where(hit, sc.free, 0)
    sc.loc[hit | close, "margin"] = 0.0
    return sc


def evidence(crops: pd.DataFrame, teams: dict, floor: float | None) -> pd.DataFrame:
    """The crops that may speak for a colour: not those that say a number nobody has here, nor those no listed number is likely for."""
    low = crops[[f"s{t}" for t in teams["red"] + teams["blue"]]].max(axis=1).to_numpy(float) < (-np.inf if floor is None else floor)
    return crops[~low & ~(unlisted(crops, teams) if "free" in crops else False)]


# ============================================================================ colours
def _other(al: str) -> str:
    return "blue" if al == "red" else "red"


def settle(P: pd.DataFrame, al: pd.Series, cand: list) -> list:
    """Of the pieces that should be turned, those that can be turned together: with all of them turned, the alliance a piece goes to has no more than three
    robots in sight for most of it. Taken together because of two swaps at once, one each way: counted one by one, neither alliance is a robot short.
    al: the colours that count so far."""
    from .box_colours import _count

    n, cand = int(max((r.max() for r in P.frames if len(r)), default=0)) + 1, list(cand)
    while cand:
        now = al.copy()
        now[cand] = [_other(al[i]) for i in cand]
        N = _count(P.assign(alliance=now), n)
        fits = {i: float((N[now[i]][P.frames[i]] <= 3).mean()) for i in cand}
        bad = min(cand, key=lambda i: (fits[i] >= WORN_SHORT, P.sure[i], fits[i]))
        if fits[bad] >= WORN_SHORT:
            return cand
        cand.remove(bad)      # one at a time, the shortest first: without it the others may fit
    return []


def elsewhere_too(P: pd.DataFrame, i, team: int) -> bool:
    """Is this team's number read on a box of its own colour while this piece is in sight? Then the piece is not that robot."""
    own = P[(P.alliance == _other(P.alliance[i])) & (P.own == team) & (P.read_own > 0)]
    return any(len(np.intersect1d(P.frames[i], f)) >= START_MIN for f in own.frames)


def worn(P: pd.DataFrame, teams: dict, fps: float = 30.0) -> pd.DataFrame:
    """box_colours.decide's pieces of a team that wears the other alliance's colour all match: its number was read on boxes of that colour WORN_READS times
    or more, and hardly ever on boxes of its own. The reader misreads a number the same way again and again, so the reads alone are not enough: hardly
    a number of the box's own colour on these pieces (WORN_AGAINST), and something else that says so (the line-up, a fourth robot of the colour, or many reads far apart). Then every
    piece of that colour that says the number belongs to it, also where the detector is certain of its colour. P: box_colours.pieces."""
    take = []
    for al in ("red", "blue"):
        for t in teams[al]:
            say = P[(P.alliance == _other(al)) & (P.number == t) & (P.read_other > 0)]
            on = say[(say.agree >= 0.8) & (say.read_own <= WORN_AGAINST * say.read_other) & (say["sum"] < 0) & (say.sure > 0)]
            away, home = int(on.read_other.sum()), int(P.read_own[(P.alliance == al) & (P.own == t)].sum())
            against = int(say.read_own.sum())
            if away < WORN_READS or away < WORN_SHARE * (away + home + against):
                continue
            when = np.concatenate([np.asarray(w, int) for w in on["when"]]) if "when" in on and len(on) else np.zeros(0, int)
            far = len(when) >= WORN_MANY and np.ptp(when) >= WORN_S * fps
            if not (far or (on.home == al).any() or (on.three >= FOURTH).any()):
                continue
            take += [i for i in on.index if not elsewhere_too(P, i, t)]
    return P.loc[settle(P, P.alliance, take)]


def _between(p, q, fps: float) -> tuple[float, float]:
    """Seconds and metres from the end of one piece to the beginning of the other."""
    a, b = (p, q) if p.f0 <= q.f0 else (q, p)
    return (b.f0 - a.f1) / fps, float(np.hypot(*(np.subtract(a.ends[1], b.ends[0]))))


def _touch(p, q, fps: float) -> bool:
    """p and q follow each other in time, close in time and place."""
    gap, far = _between(p, q, fps)
    return -0.1 <= gap <= NEXT_S and far < NEXT_M + NEXT_MPS * max(gap, 0)


def _nearest(r, side: list, fps: float) -> list:
    """Where a piece goes on at once at the same place, those further off have no say: the robot did not jump to them."""
    at = {q.Index: _between(r, q, fps) for q in side}
    return [q for q in side if at[q.Index][1] <= APART_M] if any(t <= ONCE_S and far <= ONCE_M for t, far in at.values()) else side


def _read_elsewhere(q, r, rows: dict) -> bool:
    """Is q's own number read on another piece of its colour while r is in sight? Then r is not that robot, however near it is where r ends."""
    return any(p.Index not in (q.Index, r.Index) and p.read_own and p.own == q.own and p.alliance == q.alliance
               and len(np.intersect1d(p.frames, r.frames)) >= START_MIN for p in rows.values())


def goes_on_as_read(P: pd.DataFrame, i, fps: float) -> bool:
    """Is the robot of piece i read OWN_AGAIN times or more as a robot of its own colour on the piece that goes on where i ends? Pieces nobody could read in between are
    passed, as long as there is only one way to go on."""
    rows = {r.Index: r for r in P.itertuples()}
    r, been = rows[i], {i}
    while True:
        on = _nearest(r, [q for j, q in rows.items() if j not in been and q.sure and q.alliance == r.alliance and q.f0 > r.f0 and _touch(r, q, fps)
                          and not (q.read_own and _read_elsewhere(q, rows[i], rows))], fps)
        if len(on) != 1:
            return bool(on) and all(q.read_own >= OWN_AGAIN and q.read_own > q.read_other for q in on)
        r = on[0]
        if r.read_own or r.read_other:
            return r.read_own >= OWN_AGAIN and r.read_own > r.read_other
        been.add(r.Index)


def at_start(P: pd.DataFrame, fps: float = 30.0) -> pd.DataFrame:
    """The pieces that stand in the line-up of one alliance in the colour of the other, one at most on each half: no robot starts on the other alliance's half. P.home
    is the alliance on whose half the piece stood when the match began, "" when it was not in sight then. Not all six have to be in sight (a hub hides one
    in most matches). The piece has to be clear: enough sure boxes, no number of its own colour, and either the other alliance's number on it or a way it drove,
    which a referee or a post that the detector takes for a robot does not have. And the robot must not be read as one of its colour right after (goes_on_as_read)."""
    S = P[P.home != ""]
    odd = S[S.home != S.alliance]
    if odd.home.duplicated().any():
        return P.iloc[:0]
    drove = np.array([float(np.hypot(*np.subtract(*e))) >= DROVE_M for e in odd.ends], bool) if "ends" in odd else True
    odd = odd[(odd.read_own == 0) & (odd.sure >= CLEAR_START) & ((odd.read_other > 0) | drove)]
    return odd[np.array([not (t and elsewhere_too(P, i, t)) and not ("ends" in P and goes_on_as_read(P, i, fps)) for i, t in zip(odd.index, odd.number)], bool)]


def same_robot(P: pd.DataFrame, turned: pd.DataFrame, fps: float) -> list:
    """The pieces nobody could read of a robot that wears the other colour: where worn or at_start has found one (turned: all pieces turned so far), a piece of
    that colour with nothing said for it is the same robot when it stood on the own half at the start, or goes on where a turned piece ends, with no other
    piece of the colour there and none beside it that was read as a robot of the colour (unless that robot is seen elsewhere meanwhile). Only while its alliance has room for it (settle). P.ends: ends()."""
    from .box_colours import AGREE, OWN_MAX

    al, new = P.alliance.copy(), []
    al[turned.index] = [_other(a) for a in turned.alliance]
    teams = {a: {int(x) for x in turned.number[turned.alliance == a] if x} for a in ("red", "blue")}
    known = {a for a, w in zip(turned.alliance, turned.why) if w in ("worn", "start")}

    rows = {r.Index: r for r in P.itertuples()}
    while True:
        got = []
        for i, r in rows.items():
            if al[i] != r.alliance or r.alliance not in known or r.read_own or not r.sure or i in new:
                continue
            if r.number and r.number not in teams[r.alliance]:
                continue
            mine = [q for j, q in rows.items() if j != i and q.sure and q.alliance == r.alliance and _touch(r, q, fps)
                    and not (q.read_own and _read_elsewhere(q, r, rows))]
            mine = _nearest(r, [q for q in mine if q.f0 < r.f0], fps) + _nearest(r, [q for q in mine if q.f0 >= r.f0], fps)
            before, after = ([al[q.Index] != q.alliance for q in mine if (q.f0 < r.f0) == w] for w in (True, False))
            follows = (before and all(before) or after and all(after)) and not any(q.read_own for q in mine)
            says = r.number != 0 and r.agree >= AGREE and r.sum < 0      # weakly, in crops too poor to count as reads, the number of a robot that is turned
            if r.home == _other(r.alliance) or (r.home == "" and ((follows and (says or r.top < OWN_MAX and r.sum <= OWN_MAX))
                                                                  or (says and r.crops >= WEAK_CROPS and r.sum <= -WEAK_SUM))):
                got.append(i)
        got = settle(P, al, got)
        if not got:
            return new
        al[got] = [_other(al[i]) for i in got]
        new += got


def ends(d: pd.DataFrame, tracks: list) -> list[tuple]:
    """Where every piece begins and ends on the field: ((x, y), (x, y))."""
    fr, xy = d.frame.to_numpy(int), d[["fx", "fy"]].to_numpy(float)
    out = []
    for t in tracks:
        i = np.asarray(t["dets"])
        out.append(tuple(tuple(np.median(xy[i[np.abs(fr[i] - f) <= 3]], axis=0)) for f in (fr[i].min(), fr[i].max())))
    return out


def homes(d: pd.DataFrame, tracks: list, start: int, fps: float, mid: float) -> list[str]:
    """P.home of every piece: the half of the field (red beyond mid) where it stood in the first START_S seconds of the match."""
    fr, x, cf, out = d.frame.to_numpy(int), d.fx.to_numpy(float), d.conf.to_numpy(float), []
    for t in tracks:
        i = np.asarray(t["dets"])
        i = i[(fr[i] < start + START_S * fps) & (cf[i] >= 0.5)]
        out.append("" if len(i) < START_MIN else "red" if np.median(x[i]) > mid else "blue")
    return out


def colours(match_id: str) -> dict:
    """box_colours.apply at the end of the reading of an off-season match: {"pieces", "boxes", "changed"}."""
    from . import box_colours as BC

    r = BC.apply(match_id)
    print(f"[offseason] {match_id}: {len(r.get('pieces') or [])} pieces of robots in the other alliance's colour, {r.get('boxes', 0)} boxes", flush=True)
    return {"pieces": r.get("pieces") or [], "boxes": r.get("boxes", 0), "changed": bool(r.get("changed")), "now": colours_now(match_id)}


def colours_now(match_id: str) -> str | None:
    """Which boxes are turned at this moment, as a short hash (None: none). Every pass that goes by the colours notes it, so that a later turn shows, in whichever
    of the reading's two tracker passes it was made (batch_matcher.mf_recoloured)."""
    from .box_colours import FILE
    from .config import out_dir

    p = out_dir(match_id) / FILE
    rows = json.loads(p.read_text()).get("rows") if p.exists() else None
    return hashlib.sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest()[:16] if rows else None


def settle_views(match_id: str, o: pd.DataFrame, log: dict) -> pd.DataFrame:
    """views.observations of an off-season match with a robot in the other alliance's colour: a side view's box of that colour beside the turned robot is
    the robot and gets its alliance. While the field camera does not see that robot, no box of that colour can say whose it is, and none is used."""
    from .box_colours import FILE, correct
    from .config import out_dir
    from .headings import Z_POINT, Cam

    od = out_dir(match_id)
    if not (od / FILE).exists() or not len(o):
        return o
    raw = pd.read_csv(od / "detections.csv")
    now = correct(raw, od)
    r = raw[now.alliance != raw.alliance]
    if not len(r):
        return o
    P = Cam(json.loads((od / "calibration.json").read_text())["camera"]).to_plane(r[["bx", "by"]].to_numpy(float), Z_POINT).reshape(-1, 2)
    return turn_views(o, r.frame.to_numpy(int), r.alliance.to_numpy(str), P, log)


def turn_views(o: pd.DataFrame, frame: np.ndarray, colour: np.ndarray, xy: np.ndarray, log: dict) -> pd.DataFrame:
    """settle_views on plain arrays: the turned boxes' frames, the colour the detector gave them, and where they stand."""
    at: dict = {}
    for f, a, p in zip(frame, colour, xy):
        for k in range(-NEAR_FRAMES, NEAR_FRAMES + 1):
            at.setdefault((int(f) + k, a), []).append(p)
    odd, al, keep = set(colour), o.alliance.to_numpy(object).copy(), np.ones(len(o), bool)
    for i, (f, a, x, y) in enumerate(zip(o.frame, o.alliance, o.fx, o.fy)):
        if a not in odd:
            continue
        q = at.get((int(f), a))
        if q is None:
            keep[i] = False
        elif min(np.hypot(p[0] - x, p[1] - y) for p in q) < NEAR_M:
            al[i] = _other(a)
    log["offseason_colour"] = {"turned": int((al != o.alliance.to_numpy(object)).sum()), "left_out": int((~keep).sum())}
    return o.assign(alliance=al)[keep].reset_index(drop=True)


def turned_away(agreement: dict) -> list[str]:
    """The side views whose own camera fit puts robots where the field camera sees none (track_views.fit_agreement): at some off-season events a robot knocks the
    camera round during the match, and one fit then stands for both ways it looks. 2026onham2_qm8, red: 58 of 100 boxes near a robot, 90 to 98 elsewhere."""
    from .track_views import BORROW_PAIRED_MIN

    return [v for v, a in agreement.items() if a["n"] >= AGREE_N and a["paired"] < BORROW_PAIRED_MIN]


def refused_views(match_id: str) -> set[str]:
    """The side views the tracker left out for that reason, as it noted them in track_report.json: the scoring counter goes by the same answer."""
    from .config import offseason_match, out_dir

    p = out_dir(match_id) / "track_report.json"
    if not offseason_match(match_id) or not p.exists():
        return set()
    return set(((json.loads(p.read_text()).get("pipeline_log") or {}).get("views_tracker") or {}).get("offseason_fit_refused") or ())


# ============================================================================ names
def another_number(sc: pd.DataFrame | None, tr: pd.DataFrame) -> dict:
    """{slot: {number: crops that say it}}: what the crops on each robot say freely and surely. tr: the tracks' rows."""
    if sc is None or not len(sc) or "free" not in sc:
        return {}
    t = tr[(tr.status == "detected") & tr.x0.notna()]
    box = {(int(f), round(x), round(y)): s for f, x, y, s in zip(t.frame, t.x0, t.y0, t.slot)}
    near, said = [(a, b) for a in (0, 1, -1) for b in (0, 1, -1)], {}
    for r in sc[(sc.free > 0) & (sc.free_score >= SURE)].itertuples():
        s = next((box[q] for a, b in near if (q := (int(r.frame), round(r.x0) + a, round(r.y0) + b)) in box), None)
        if s is not None:
            said.setdefault(s, Counter())[int(r.free)] += 1
    return said


def not_this_team(say: Counter | None, team: int, teams: dict) -> bool:
    """another_number's entry of a robot against the team its reads gave it: is one other number on it, again and again, that nobody here has? A number one digit away from the team's is the
    team's, misread (9990 as 3990 twenty times in 2026onsca1_qm13), and a piece of it is the number half hidden."""
    if not say:
        return False
    six = {int(t) for t in teams["red"] + teams["blue"]}
    odd = [(n, k) for k, n in say.items() if k not in six and str(k) not in str(team) and edits(str(k), str(team)) >= PAINT_DIGITS]
    n, _ = max(odd, default=(0, 0))
    return n >= ANOTHER and n > say.get(int(team), 0) and n >= ANOTHER_SHARE * sum(say.values())


def near_number(say: Counter | None, team, teams: dict) -> dict | None:
    """{"number", "crops"}: a number on nobody's list, one digit away from the robot's team, that its crops say again and again and more often than the team's. Mostly the
    team's, misread; but two demo robots can differ by that digit (9991 on the field for a listed 9992), so it is noted and changes nothing."""
    six = {int(t) for t in teams["red"] + teams["blue"]}
    near = [(n, k) for k, n in (say or {}).items() if team is not None and k not in six and len(str(k)) == len(str(team)) and edits(str(k), str(team)) < PAINT_DIGITS]
    n, k = max(near, default=(0, 0))
    return {"number": int(k), "crops": int(n)} if n >= ANOTHER and n > say.get(int(team), 0) else None


def hardly_seen(out: dict, summary: dict | None, tr: pd.DataFrame, checks: Path | None = None) -> None:
    """A track that is hardly ever on a box and was hardly ever read is no robot's: it is guesses, a referee, pieces of other robots, while the robot stands behind a hub or
    is not there. It gets no name, and its numbers are left out (doubtful, as by the no-show rule, which asks for no read at all and for three robots hardly
    ever seen together). Seen is seen in any picture: by the field camera or by a side view that the tracker followed it in. What somebody gave or looked up stays: a name, and what
    the match's no_show_checks.json (checks) says of a team ("doubtful") or of an alliance ("played"). Changes out and summary (identity.json) in place."""
    from .track_noshow import checked_doubtful, checked_played

    if summary is None or not len(tr):
        return
    n = tr.frame.nunique()
    on = (tr.status == "detected") | (tr.pos_state == "v") if "pos_state" in tr else tr.status == "detected"
    looked = {al: {int(e["team"]) for e in v} for al, v in checked_doubtful(checks).items()} if checks else {}
    played = checked_played(checks) if checks else {}
    for s, o in out.items():
        if s.startswith("_") or o["method"] in ("absent", "override", "bumper_read"):
            continue
        if o["alliance"] in played or o["team"] is not None and int(o["team"]) in looked.get(o["alliance"], ()):
            continue
        r, share = summary["slots"][s], int(((tr.slot == s) & on).sum()) / n
        with_name = (o.get("frames_on_read_tracklets") or [0])[-1] / n if o["team"] is not None else 0.0
        if r.get("confident_reads", 0) >= FAINT_READS or share >= FAINT_SHARE or with_name >= FAINT_NAMED:
            continue
        why = f"hardly seen: on a box in {share:.0%} of the match, its number read {r.get('confident_reads', 0)} times; it may have been hidden, or not there"
        o.update(team=None, method="unassigned", chain_team=None, why_unnamed=WHY["faint"], note=why + "; team left empty", doubtful=True,
                 doubt_note=o.get("doubt_note") or "Hardly seen in this match: it may have been hidden, or not there. Its numbers are left out.",
                 doubt_reason=o.get("doubt_reason") or why)
        r.update(team=None, named_by="unassigned", why_unnamed=WHY["faint"], doubtful=True)


def last_names(out: dict, summary: dict | None, tr: pd.DataFrame, teams: dict, named: tuple, conflict_s: float, min_reads: int, fps: float) -> None:
    """The name left over, given last of all: after the reads, the votes, the overrides and the doubts, to a robot without a name whose five others are certain.
    Certain is a robot named by reads or photos that has enough of them, no longer stretch of reads of another team and no doubt on it, or one that is known not to
    have played. All five have to be seen (gaps of SEEN_GAP_S do not count) during half the time the unnamed one is seen: while one of them is out of sight, the box
    may be that one. Changes out and summary (identity.json) in place."""
    slots = {s: o for s, o in out.items() if not s.startswith("_")}
    f0, n = int(tr.frame.min()), int(tr.frame.max() - tr.frame.min()) + 1
    seen = {}
    for s in slots:
        on = np.zeros(n + 1, int)
        f = tr.frame[(tr.slot == s) & (tr.status == "detected")].to_numpy(int) - f0
        k = int(SEEN_GAP_S * fps)
        np.add.at(on, np.maximum(f - k, 0), 1)
        np.add.at(on, np.minimum(f + k + 1, n), -1)
        mine = np.zeros(n, bool)
        mine[f] = True
        seen[s] = (mine, on.cumsum()[:n] > 0)

    def certain(s: str) -> bool:
        o, r = slots[s], ((summary or {}).get("slots") or {}).get(s) or {}
        if o["method"] == "absent":
            return True
        if o["team"] is None or o.get("doubtful") or o["method"] not in (*named, "override"):
            return False
        c = r.get("auto_conflict_longest")
        return not (c and c["seconds"] >= conflict_s) and (o["method"] in ("override", "bumper_read", "matcher") or summary is None or r.get("confident_reads", 0) >= min_reads)

    for s, o in slots.items():
        if o["method"] != "unassigned" or o.get("doubtful") or o.get("why_unnamed") == WHY["number"]:      # a robot with another number may be anybody's
            continue
        rest = [x for x in slots if x != s]
        left = {int(t) for t in teams[o["alliance"]]} - {int(slots[x]["team"]) for x in rest if slots[x]["team"] is not None}
        mine = seen[s][0]
        there = [seen[x][1] for x in rest if slots[x]["method"] != "absent"]
        together = float(np.mean(np.logical_and.reduce(there)[mine])) if mine.any() and there else 0.0
        if len(left) != 1 or not all(certain(x) for x in rest) or together < TOGETHER:
            o["why_unnamed"] = o.get("why_unnamed") or WHY["five"]
            o["note"] = o["why_unnamed"] + "; team left empty"
            if summary is not None:
                summary["slots"][s]["why_unnamed"] = o["why_unnamed"]
            continue
        o.pop("why_unnamed", None)
        o.update(team=left.pop(), method="elimination", note="no number read on this robot; the other five robots of the match are certain, so this is the remaining team")
        if summary is not None:
            summary["slots"][s].pop("why_unnamed", None)
            summary["slots"][s].update(team=o["team"], named_by="elimination")
            a = summary["alliances"][o["alliance"]]
            a["reasons"] = [x.replace(f"{s} unassigned", f"{s} elimination") for x in a["reasons"]]


def clear_vote(votes: dict, team: int, need: int) -> bool:
    """Do the weak reads along a robot's path name this team, `need` times or more and ahead of every other by as much?"""
    return votes.get(team, 0) - max([n for t, n in votes.items() if t != team] or [0]) >= need


# ============================================================================ notes
def edits(a: str, b: str) -> int:
    """Digits to change, add or leave out to make one number of the other."""
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        last, row[0] = row[0], i
        for j, y in enumerate(b, 1):
            last, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, last + (x != y))
    return row[-1]


def shows(strip: dict, g: pd.DataFrame, wore: dict, colour: str) -> bool:
    """Do the pixels of the bumper have that colour? strip: {(frame, x0, y0): identity.bumper_colour's share of pixels in the colour the detector named}, for the crops that
    were read; g: the robot's boxes; wore: the detector's colour of every box."""
    v = [strip[q] for f, x, y in zip(g.frame, g.x0, g.y0) if wore.get((int(f), round(x, 1), round(y, 1))) == colour
         for a in (0, 1, -1) for b in (0, 1, -1) if (q := (int(f), round(x) + a, round(y) + b)) in strip]
    return len(v) >= SHOWN_MIN and float(np.median(v)) >= SHOWN


def painted(free: pd.DataFrame, slot_of: list, teams: dict, fps: float) -> dict[str, dict]:
    """{slot: {"number", "crops"}}: the number that is on a robot's bumper when it is none of the listed ones. free: the scored crops with unlisted, free_score
    and margin; slot_of: each crop's robot or None. A piece of a listed number (610 seen as 10) is the listed number, half hidden."""
    out, six = {}, [str(t) for t in teams["red"] + teams["blue"]]
    for s, g in free.assign(slot=slot_of).dropna(subset=["slot"]).groupby("slot"):
        n = g.unlisted[(g.unlisted > 0) & (g.free_score >= PAINT_SURE)]
        n = n[[not any(str(k) in t or edits(str(k), t) < PAINT_DIGITS for t in six) for k in n]]
        if not len(n):
            continue
        k = int(n.mode().iloc[0])
        fr = g.frame.loc[n.index[n == k]]
        clear = int((g.unlisted > 0).sum() + (g.margin >= CLEAR).sum())
        if len(fr) >= PAINT_READS and (fr.max() - fr.min()) >= PAINT_S * fps and len(fr) >= PAINT_SHARE * clear:
            out[s] = {"number": k, "crops": int(len(fr))}
    return out


def robot_notes(match_id: str, slots: dict, od: Path | None = None, fps: float | None = None) -> dict[str, dict]:
    """What the site can say about the robots of an off-season match, {slot: notes}, only keys that hold:
      not_official   True: a demo number, no official team
      bumper_colour  "red" or "blue": the colour it wears, where that is not its alliance's
      bumper_number  the number on its bumper, where that is another one than the listed number (or the robot has no name)
      unnamed        why it has no name
    slots: {slot: {"team", "alliance"}}."""
    from . import config as cfg
    from .box_colours import correct

    od = Path(od) if od is not None else cfg.out_dir(match_id)
    out: dict[str, dict] = {s: {} for s in slots}
    for s, r in slots.items():
        if not_official(r.get("team")):
            out[s]["not_official"] = True
    for number, team in worn_when_read(match_id).items():
        for s, r in slots.items():
            if str(r.get("team") or "") == str(team):
                out[s]["bumper_number"] = number
    ids = json.loads((od / "identities.json").read_text()) if (od / "identities.json").exists() else {}
    for s, r in slots.items():
        if r.get("team") in (None, "") and (ids.get(s) or {}).get("why_unnamed"):
            out[s]["unnamed"] = ids[s]["why_unnamed"]
    tp, dp = od / "tracks.csv", od / "detections.csv"
    if not tp.exists() or not dp.exists():
        return {s: v for s, v in out.items() if v}
    T = pd.read_csv(tp, usecols=["frame", "slot", "alliance", "status", "x0", "y0", "x1", "y1"], low_memory=False)
    T = T[(T.status == "detected") & T.x0.notna()]
    raw = pd.read_csv(dp, usecols=["frame", "x0", "y0", "alliance"])
    key = lambda q: zip(q.frame.astype(int), q.x0.round(1), q.y0.round(1))  # noqa: E731
    wore = dict(zip(key(raw), raw.alliance))
    now = correct(raw, od)
    turned = set(key(raw[now.alliance != raw.alliance]))
    sp = od / "auto_read_scores.csv"
    sc = pd.read_csv(sp) if sp.exists() else None
    strip = {} if sc is None or "strip" not in sc else {(int(f), round(x), round(y)): v for f, x, y, v in zip(sc.frame, sc.x0, sc.y0, sc.strip) if v == v}
    for s, g in T.groupby("slot"):
        c = [wore.get(k) for k in key(g)]
        odd = [a is not None and a != al for a, al in zip(c, g.alliance)]
        al = g.alliance.iloc[0]
        # the detector mistakes dark bumpers now and then: only a robot that had to be turned wears the wrong colour
        # and the pixels have to show it: black bumpers (67 in 2026iri_qm60) and two-coloured ones (9785 in 2026onham2) are taken for red as well
        if s in out and len(c) >= SEEN_MIN and np.mean(odd) >= DIFFERS and any(k in turned for k in key(g)) and shows(strip, g, wore, _other(al)):
            out[s]["bumper_colour"] = _other(al)
    if sc is not None:
        if "unlisted" in sc:
            box = {(int(f), round(x), round(y)): k for f, x, y, k in zip(T.frame, T.x0, T.y0, T.slot)}
            of = [next((box[q] for a in (0, 1, -1) for b in (0, 1, -1) if (q := (int(f), round(x) + a, round(y) + b)) in box), None)
                  for f, x, y in zip(sc.frame, sc.x0, sc.y0)]
            from .identity import match_teams

            for s, v in painted(sc, of, match_teams(match_id), fps or cfg.FPS).items():
                if s in out and str(v["number"]) != str(slots[s].get("team") or ""):
                    out[s]["bumper_number"] = v["number"]
    return {s: v for s, v in out.items() if v}
