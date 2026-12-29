"""A stretch in which a robot carries a partner's number is named again (29 Dec 2026; on by default with combined naming, FRC_NAMES_AGAIN=0 = off).

After a collision the tracker can follow the partner under the first robot's number. When no bumper is read there, or a number is misread
once, nothing in the reads undoes it: a piece with a bumper read of another team gives no matcher label (identity_combine), so photos that
name the partner for ten seconds were left unused. In about one match of 500 a robot had 15 or more of a partner's fuel that way.

look() reads the finished tracks.csv against everything seen of the names: the matcher's answers for pieces it gives to one team with a middle slot margin of
MARGIN or more, and the reader's numbers. A stretch is at least MIN_S seconds with at least MIN_N sights of one partner's name on a robot's track, none further apart
than GAP_S, and at most OWN of that number of the name it carries. settle() then tracks the match again with the sights of these stretches
(and those of the partner's own track in the same time, which mostly shows the exchange) as firm labels, up to GOES times while stretches are left, and
keeps the result with the least of such time. A match without a stretch is not touched: its files are those of the first go.

MARGIN: in eleven matches where pictures proved the wrong name the answers had a middle margin of 0.23 to 1.0. In two where two robots stood one behind the
other and the name was right they had 0.13 and 0.17.

track_report.json pipeline_log.names_again: the stretches, the seconds of them after each go, and which go was kept (0 = the first). Slots named by these labels have
named_by "matcher"; nothing here is a read by a person."""
from __future__ import annotations

import json
import os
from collections import defaultdict

import pandas as pd

from .config import out_dir

ENV = "FRC_NAMES_AGAIN"
MARGIN, MIN_N, MIN_S, GAP_S, OWN = 0.2, 8, 4.0, 4.0, 0.25
GOES = 3                 # at most this many more goes
SAME_PX = 3.0            # a sight belongs to the track whose box is this close on every side
NUMBER_MARGIN, DOUBT_MARGIN = 10.0, 15.0      # numbers that count; a doubted one (dark bumper, identity.mark_doubt) needs more
_LABELS: dict = {}       # match -> the sights that are firm labels in the go that is running


def enabled() -> bool:
    return os.environ.get(ENV, "").strip().lower() not in ("0", "off", "false", "no")


def labels(match_id: str) -> list[dict]:
    """The extra reads of this go (frame, u, v, team), video frames; [] in the first."""
    return _LABELS.get(match_id, [])


def middle_labels(D: pd.DataFrame, tau: float) -> dict[tuple[str, int], int]:
    """(slot, piece) -> team for pieces whose answers all name one team with a middle slot margin of tau or more
    (identity_combine.piece_labels asks it of every answer)."""
    q = D[(D.stretch >= 0) & D.team.notna()]
    return {(str(s), int(k)): int(g.team.iloc[0]) for (s, k), g in q.groupby(["slot", "stretch"])
            if g.team.nunique() == 1 and g.smargin.median() >= tau}


def sights(match_id: str) -> list[dict]:
    """Every sight of a name: the matcher's (NoMatcherReads when it was not used) and the reader's numbers."""
    from .identity_combine import load_matcher_reads

    keys = ("frame", "u", "v", "team", "box")
    out = [{k: r[k] for k in keys} for r in load_matcher_reads(match_id, MARGIN, middle_labels)["reads"]]
    p = out_dir(match_id) / "auto_reads.json"
    for r in json.loads(p.read_text())["reads"] if p.exists() else []:
        least = DOUBT_MARGIN if r.get("doubt") else NUMBER_MARGIN
        if "box" in r and "view" not in r and r.get("source") != "weak" and r.get("margin", 0) >= least:
            out.append({k: r[k] for k in keys})
    return out


def _teams(tr: pd.DataFrame) -> dict[str, int]:
    return {s: int(t) for s, t in tr.dropna(subset=["team"]).groupby("slot").team.first().items()}


def on_tracks(tr: pd.DataFrame, seen: list[dict]) -> dict:
    """{slot: [sight, ...]} in time order: tr rows with a box, the alliance's own names only."""
    side = {t: s[0] for s, t in _teams(tr).items()}
    at = defaultdict(list)
    for r in tr[tr.frame.isin({int(r["frame"]) for r in seen}) & tr.x0.notna()].itertuples(index=False):
        at[int(r.frame)].append((r.slot, (r.x0, r.y0, r.x1, r.y1)))
    out = defaultdict(list)
    for r in sorted(seen, key=lambda r: r["frame"]):
        for s, b in at.get(int(r["frame"]), ()):
            if side.get(int(r["team"])) == s[0] and max(abs(p - q) for p, q in zip(b, r["box"])) < SAME_PX:
                out[s].append(r)
    return dict(out)


def stretches(tr: pd.DataFrame, on: dict, fps: float) -> list[dict]:
    """The stretches of a match (module docstring): {slot, named, seen, first, last, sights, own, seconds}."""
    team, out = _teams(tr), []
    for s, rs in on.items():
        if s not in team:
            continue
        for other in sorted({int(r["team"]) for r in rs} - {team[s]}):
            run: list = []
            for f in [*(int(r["frame"]) for r in rs if int(r["team"]) == other), None]:
                if run and (f is None or f - run[-1] > GAP_S * fps):
                    a, b = run[0], run[-1]
                    own = sum(a <= r["frame"] <= b and int(r["team"]) == team[s] for r in rs)
                    if len(run) >= MIN_N and b - a >= MIN_S * fps and own <= OWN * len(run):
                        out.append({"slot": s, "named": team[s], "seen": other, "first": a, "last": b,
                                    "sights": len(run), "own": own, "seconds": round((b - a) / fps, 1)})
                    run = []
                run.append(f)
    return sorted(out, key=lambda x: (x["first"], x["slot"]))


def firm(found: list[dict], on: dict, tr: pd.DataFrame, fps: float) -> list[dict]:
    """The sights that become labels: those of the stretches, and on the track of the robot really there, in the same time,
    those of the name the stretch carries."""
    slot, out = {t: s for s, t in _teams(tr).items()}, []
    for x in found:
        out += [r for r in on[x["slot"]] if x["first"] <= r["frame"] <= x["last"] and int(r["team"]) == x["seen"]]
        out += [r for r in on.get(slot.get(x["seen"]), ())
                if x["first"] - fps <= r["frame"] <= x["last"] + fps and int(r["team"]) == x["named"]]
    return _once(out)


def _once(reads: list[dict]) -> list[dict]:
    return list({(r["frame"], r["team"], r["u"], r["v"]): {k: r[k] for k in ("frame", "u", "v", "team")} for r in reads}.values())


def look(match_id: str, seen: list[dict]) -> tuple[list[dict], list[dict]]:
    """(stretches, their firm labels) of the tracks as they are now."""
    from . import config as cfg

    tr = pd.read_csv(out_dir(match_id) / "tracks.csv", usecols=["frame", "slot", "team", "x0", "y0", "x1", "y1"])
    on = on_tracks(tr, seen)
    found = stretches(tr, on, cfg.FPS)
    return found, firm(found, on, tr, cfg.FPS) if found else []


def settle(match_id: str, rep: dict, again) -> dict:
    """rep, the report of the first go, or that of the go that is kept. again(): the same go once more."""
    try:
        seen = sights(match_id)
    except FileNotFoundError:      # NoMatcherReads: named by the reader alone
        return rep
    found, extra = look(match_id, seen)
    if not found:
        return rep
    total = lambda q: round(sum(x["seconds"] for x in q), 1)      # noqa: E731
    use, tried = extra, [(total(found), [])]
    try:
        for _ in range(GOES):      # an exchange put right can show the next one: its sights join the labels
            _LABELS[match_id] = use
            rep = again()
            left, more = look(match_id, seen)
            tried.append((total(left), use))
            if not left:
                break
            use = _once([*use, *more])
        kept = min(range(len(tried)), key=lambda k: tried[k][0])
        if kept < len(tried) - 1:
            _LABELS[match_id] = tried[kept][1]
            rep = again()
    finally:
        _LABELS.pop(match_id, None)
    rep.setdefault("pipeline_log", {})["names_again"] = {
        "stretches": found, "labels": len(tried[kept][1]), "seconds_by_go": [x[0] for x in tried], "kept_go": kept}
    from .track import _json_default

    (out_dir(match_id) / "track_report.json").write_text(json.dumps(rep, indent=2, default=_json_default))
    print(f"names again: {len(found)} stretches with a partner's name, seconds by go {[x[0] for x in tried]}, "
          f"go {kept} kept", flush=True)
    return rep
