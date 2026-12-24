"""No-show rule for the robot tracker (see track.py): an alliance may have fewer than three robots.

The tracker is a closed world: it builds one chain per scheduled team. When a team does not show up, the
third chain is stitched from scraps (duplicate boxes of the other two robots, false positives) and the
missing team's number lands on a phantom track. This module decides, from detector evidence only, when an
alliance played with two robots and which scheduled team is missing.

Evidence per alliance (match start to match end, detections with confidence >= COUNT_CONF, prepared the
same way as for tracking; a detection counts for red when p_red >= 0.5, else for blue):
  ge3   share of frames with at least three such detections of the alliance's colour
  ge2   share of frames with at least two
Evidence per team, from the first stitching (all six chains):
  read      the team's chain carries a bumper-number read (hand or automatic)
  share     share of frames from match start to the end frame where the chain has a detection

Other evidence:
  dq        the official record (The Blue Alliance cache, data/tba/event__<event>__matches.json, red.dq_team_keys /
            blue.dq_team_keys; match.json "disqualified" overrides it) lists the team as disqualified. Strong support
            for a no-show but not proof: a disqualified robot can still have played.
  listed    data/out/<match>/no_show_checks.json names the team as not having played, with who checked it and when
            (an agent or a person looked at the video). Read by track.py.

Rule (tuned on official 2026 Ontario events, data/work/exp21_noshow_20261212, against eye checks of 66
candidate alliances made by Claude agents, not a person), first match wins:
  listed   the team is in no_show_checks.json: absent, whatever the detector says (basis "checked_list"; the
           reason also records what the rule alone would decide). Two teams of one alliance may be listed: both are
           absent and one chain is left ("absent_teams", with a reason and note each). The rule itself never empties
           more than one slot of an alliance.
  empty    ge3 < EMPTY_GE3 and ge2 >= MIN_GE2 and exactly one team of the alliance has no read and that team's
           chain has share < EMPTY_MAX_SHARE: that team is absent (basis "rule", or "rule_dq" when it is also
           disqualified).
  dq       exactly one team of the alliance is disqualified, it has no read, ge3 < FLAG_GE3, ge2 >= MIN_GE2 and the
           weakest chain without a read has share < MAX_SHARE: the disqualified team is absent (basis "rule_dq").
           This also settles which team is missing when two teams have no read.
  flag     otherwise, ge3 < FLAG_GE3 and some team without a read has share < MAX_SHARE: tracking is left as
           before and identity.json gets the reason "possible_no_show" (needs_check). Every team of the alliance
           without a read is "doubtful" (doubtful_teams): it may not have played. Its track stays, drawn as
           doubtful, but its numbers are kept out of the site's match tables, averages and rankings (identities.json
           "doubtful"; the exporter withholds them). With two or more teams without a read the rule cannot tell which
           one is missing, and the chain that is a real robot may carry either number, so all of them are doubtful.
  none     everything else (the tracker output is unchanged byte for byte).
  played   no_show_checks.json "played" names the alliance: someone looked at the video and saw all three robots.
           A flag (and an emptying by the rule alone) is cleared; a team listed as absent still wins.
  doubtful no_show_checks.json "doubtful" names a team: someone looked at the video and could not settle whether it
           played, or it stood hidden all match. Flagged with exactly the named teams as doubtful, whatever the rule
           says (basis "checked_doubtful"): their numbers stay out, those of the alliance's other robots stay in.
           Wins over "played"; a team listed as absent still wins.
An absent team's chain is dropped and its alliance stitched again with two chains.
Otherwise, two teams without reads never empty a slot: the rule does not guess which of them is missing.
A robot that is on the field but rarely detected (dark bumpers, hidden behind a hub) can look like a
no-show; the thresholds are set so that no robot the eye checks saw on the field was emptied.
Standard library only (the detections passed to alliance_presence are a pandas DataFrame, but this module does not
import pandas), so the dashboard exporter can import doubtful_teams() and doubt_note().
"""
from __future__ import annotations

import json
from pathlib import Path

COUNT_CONF = 0.30   # detection confidence that counts as a robot seen
EMPTY_GE3 = 0.010   # below this share of frames with three robots seen, the alliance may be short
FLAG_GE3 = 0.045    # below this, an alliance with a weak unread chain is flagged for a person
MIN_GE2 = 0.30      # two robots must be seen clearly (so a camera or detector failure does not empty a slot)
MAX_SHARE = 0.35    # flag (and the disqualified-team rule): an unread chain detected in fewer than this share of frames
EMPTY_MAX_SHARE = 0.30   # empty by the detector alone: the unread team's chain detected in fewer than this share
LIST_FILE = "no_show_checks.json"
MAX_LISTED = 2      # robots of one alliance the checked list may drop
ABSENT_STATUS = "absent"
DOUBT_LABEL = "may not have played"   # the page's words for a doubtful robot (no "?" anywhere on the site)


def alliance_presence(d: "pd.DataFrame", m_start: int, m_end: int) -> dict:
    """{alliance: {"ge3": share, "ge2": share, "frames": n}} from prepared detections d."""
    out = {}
    n = int(m_end - m_start + 1)
    for al in ("red", "blue"):
        isal = (d.p_red >= 0.5) if al == "red" else (d.p_red < 0.5)
        dd = d[isal & (d.conf >= COUNT_CONF) & (d.frame >= m_start) & (d.frame <= m_end)]
        c = dd.groupby("frame").size().reindex(range(m_start, m_end + 1), fill_value=0).to_numpy()
        out[al] = {"ge3": round(float((c >= 3).mean()), 4) if n > 0 else 0.0,
                   "ge2": round(float((c >= 2).mean()), 4) if n > 0 else 0.0, "frames": n}
    return out


def chain_share(dets: dict, m_start: int, f_end: int) -> float:
    """Share of frames m_start..f_end where a chain (frame -> detection) has a detection."""
    n = f_end - m_start + 1
    return round(sum(1 for f in dets if m_start <= f <= f_end) / n, 4) if n > 0 else 0.0


def _ints(v) -> set:
    out = set()
    for x in v or []:
        try:
            out.add(int(str(x).removeprefix("frc")))
        except ValueError:
            pass
    return out


def disqualified(info: dict, cache_dir: Path) -> dict:
    """{alliance: {team, ...}} disqualified in this match by the official record: match.json "disqualified"
    ({"red": [...], "blue": [...]}) when present, else the cached TBA event match list (read only; no key, no
    request). Empty sets when neither has the match."""
    if isinstance(info.get("disqualified"), dict):
        return {al: _ints(info["disqualified"].get(al)) for al in ("red", "blue")}
    mk, ek = info.get("tba_match_key"), info.get("event_key")
    out = {"red": set(), "blue": set()}
    if not (isinstance(mk, str) and isinstance(ek, str)):
        return out
    try:
        c = json.loads((Path(cache_dir) / f"event__{ek}__matches.json").read_text())
    except (OSError, json.JSONDecodeError):
        return out
    for m in (c.get("data") if isinstance(c, dict) else None) or []:
        if isinstance(m, dict) and m.get("key") == mk:
            for al in ("red", "blue"):
                out[al] = _ints(((m.get("alliances") or {}).get(al) or {}).get("dq_team_keys"))
    return out


def checked_list(path: Path) -> dict:
    """{team: entry} from data/out/<match>/no_show_checks.json; {} when there is no file. Format (same labelling
    style as the hand reads: who entered it, when, from what):
      {"_doc": "...", "absent": [{"team": 6725, "alliance": "blue", "checked_by": "a Claude agent",
        "date": "12 Dec 2026", "method": "four full-size video stills",
        "confirmation": "not confirmed by a person",       # optional; this is the default
        "page_note": "...",                                # optional; replaces the short sentence on the page
        "note": "what was seen"}]}"""
    try:
        d = json.loads(Path(path).read_text())
    except FileNotFoundError:
        return {}
    return {int(e["team"]): e for e in d.get("absent", []) if isinstance(e, dict) and e.get("team") is not None}


def checked_played(path: Path) -> dict:
    """{alliance: entry} from the "played" part of no_show_checks.json: alliances where someone looked at the video and
    saw all three robots on the field, which clears a possible_no_show flag. {} when there is no file. Entry format
    (labelled like the absent entries): {"alliance": "blue", "checked_by": "a Claude agent", "date": "14 Dec 2026",
    "method": "six full-size video stills with the tracked boxes drawn", "confirmation": "not confirmed by a person",
    "note": "what was seen"}."""
    try:
        d = json.loads(Path(path).read_text())
    except FileNotFoundError:
        return {}
    return {str(e["alliance"]): e for e in d.get("played", []) if isinstance(e, dict)
            and str(e.get("alliance")) in ("red", "blue")}


def checked_doubtful(path: Path) -> dict:
    """{alliance: [entry, ...]} from the "doubtful" part of no_show_checks.json: teams a look at the video could not settle.
    Entries as in "absent" (team, alliance, checked_by, date, method, confirmation, page_note, note), and "hidden": true for a robot that stood on
    the field but was never seen (dashboard_export.hidden_slots)."""
    try:
        d = json.loads(Path(path).read_text())
    except FileNotFoundError:
        return {}
    out: dict = {}
    for e in d.get("doubtful", []):
        if isinstance(e, dict) and e.get("team") is not None and str(e.get("alliance")) in ("red", "blue"):
            out.setdefault(str(e["alliance"]), []).append(e)
    return out


def doubtful_teams(unread: list) -> list[int]:
    """the teams of a flagged alliance that may not have played: every team without a bumper read. One: that team.
    Two or more: all of them, because the rule cannot tell which is missing and the chain that is a real robot may
    carry either number (named by elimination or a vote, not a read)."""
    return sorted(int(t) for t in unread)


def doubt_note(al: str, n_doubtful: int) -> str:
    """one plain sentence for the page: why a robot's numbers are left out (possible no-show)"""
    if n_doubtful > 1:
        return (f"May not have played: the software rarely saw three {al} robots together and read neither of "
                f"{n_doubtful} teams' numbers, so it cannot tell which one was missing. Its numbers are left out "
                f"until the video is checked.")
    return (f"May not have played: the software rarely saw three {al} robots together and never read this team's "
            f"number. Its numbers are left out until the video is checked.")


def short_note(al: str, basis: str, entry: dict | None = None) -> str:
    """one plain sentence for the page: why the team is shown as not having played"""
    if basis == "checked_list":
        e = entry or {}
        if e.get("page_note"):
            return str(e["page_note"])
        return (f"Not on the field. Checked by {e.get('checked_by') or 'a Claude agent'} on "
                f"{e.get('method') or 'video stills'}{', ' + e['date'] if e.get('date') else ''}; "
                f"{e.get('confirmation') or 'not confirmed by a person'}.")
    if basis == "rule_dq":
        return (f"Not on the field: the software saw only two {al} robots, and the official record lists the team as "
                f"disqualified.")
    return f"Not on the field: the software saw only two {al} robots, and none carried this team's number."


def absent_teams(r: dict) -> dict:
    """{team: {"reason", "note"}} of one alliance's decide() record; {} unless its decision is "empty"."""
    if r.get("decision") != "empty":
        return {}
    return r.get("absent_teams") or {r["absent_team"]: {"reason": r["reason"], "note": r.get("note")}}


def decide(presence: dict, teams: dict, read_teams: set, shares: dict, dq: dict | None = None,
           listed: dict | None = None, played: dict | None = None, unsure: dict | None = None) -> dict:
    """presence: alliance_presence(); teams: {alliance: [team, ...]}; read_teams: teams whose chain carries a
    read; shares: {team: chain_share}; dq: {alliance: {team, ...}} disqualified (official record); listed:
    {team: entry} from no_show_checks.json "absent"; played: {alliance: entry} from its "played" part; unsure:
    {alliance: [entry, ...]} from its "doubtful" part. Returns
    {alliance: {"decision": "empty"|"flag"|"none", "absent_team", "basis", "evidence", "reason", "note"}}; a flag also
    carries "doubtful_teams" (the teams that may not have played) and "note"; an alliance cleared by "played" carries
    "cleared" (the entry and what the rule alone gave). With two listed teams of an alliance there is also "absent_teams":
    {team: {"reason", "note"}}; "absent_team", "reason" and "note" are then the first one's."""
    dq, listed, played, unsure = dq or {}, listed or {}, played or {}, unsure or {}
    out = {}
    for al in ("red", "blue"):
        p = presence[al]
        unread = [int(t) for t in teams[al] if int(t) not in read_teams]
        weak = [t for t in unread if shares.get(t, 1.0) < MAX_SHARE]
        al_dq = sorted(int(t) for t in teams[al] if int(t) in dq.get(al, set()))
        al_listed = [int(t) for t in teams[al] if int(t) in listed]
        ev = {"ge3": p["ge3"], "ge2": p["ge2"], "teams_without_reads": unread,
              "chain_share": {str(int(t)): shares.get(int(t)) for t in teams[al]}}
        if al_dq:   # added key only where the official record has a disqualification
            ev["disqualified"] = al_dq
        r = {"decision": "none", "absent_team": None, "evidence": ev, "reason": ""}
        min_unread = min((shares.get(t, 1.0) for t in unread), default=1.0)
        if len(unread) == 1 and shares.get(unread[0], 1.0) < EMPTY_MAX_SHARE and p["ge3"] < EMPTY_GE3 \
                and p["ge2"] >= MIN_GE2:
            t = unread[0]
            basis = "rule_dq" if t in al_dq else "rule"
            r.update(decision="empty", absent_team=t, basis=basis, note=short_note(al, basis),
                     reason=(f"no_show: team {t} judged absent (three {al} robots seen together in {p['ge3']:.1%} "
                             f"of match frames, < {EMPTY_GE3:.1%}; two in {p['ge2']:.0%}; no bumper read of {t}; "
                             f"its chain was detected in {shares.get(t, 0):.0%} of frames"
                             f"{'; the official record lists it as disqualified' if basis == 'rule_dq' else ''})"))
        elif len(al_dq) == 1 and al_dq[0] in unread and p["ge3"] < FLAG_GE3 and p["ge2"] >= MIN_GE2 \
                and min_unread < MAX_SHARE:
            t = al_dq[0]
            r.update(decision="empty", absent_team=t, basis="rule_dq", note=short_note(al, "rule_dq"),
                     reason=(f"no_show: team {t} judged absent (disqualified in the official record; no bumper read of "
                             f"{t}; three {al} robots seen together in {p['ge3']:.1%} of match frames, < {FLAG_GE3:.1%}; "
                             f"two in {p['ge2']:.0%}; the weakest chain without a read was detected in "
                             f"{min_unread:.0%} of frames)"))
        elif weak and p["ge3"] < FLAG_GE3:
            why = "two or more teams without reads" if len(unread) > 1 else (
                f"three robots seen in {p['ge3']:.1%} of frames (not below {EMPTY_GE3:.1%})"
                if p["ge3"] >= EMPTY_GE3 else f"two robots seen in only {p['ge2']:.0%} of frames"
                if p["ge2"] < MIN_GE2 else
                f"its chain was detected in {shares.get(unread[0], 0):.0%} of frames (not below {EMPTY_MAX_SHARE:.0%})")
            dt = doubtful_teams(unread)
            r.update(decision="flag", doubtful_teams=dt, note=doubt_note(al, len(dt)),
                     reason=(f"possible_no_show: {', '.join(str(t) for t in weak)} weakly tracked without a read "
                             f"and three {al} robots seen together in only {p['ge3']:.1%} of match frames; "
                             f"not emptied ({why}); may not have played: {', '.join(str(t) for t in dt)}"))
        if al in played and not al_listed and r["decision"] in ("flag", "empty"):
            e = played[al]
            r = {"decision": "none", "absent_team": None, "evidence": ev,
                 "cleared": {"rule_alone": r["decision"], "rule_reason": r["reason"], "check": e},
                 "reason": (f"no_show cleared: {LIST_FILE} says all three {al} robots played (checked by "
                            f"{e.get('checked_by') or '?'} on {e.get('method') or 'video stills'}, "
                            f"{e.get('date') or 'no date'}; {e.get('confirmation') or 'not confirmed by a person'}"
                            f"{'; ' + e['note'] if e.get('note') else ''}); the rule alone gives '{r['decision']}'")}
        al_unsure = [e for e in unsure.get(al, []) if int(e["team"]) in {int(t) for t in teams[al]}]
        if al_unsure and not al_listed:
            dt, e, rule = sorted({int(e["team"]) for e in al_unsure}), al_unsure[0], r["cleared"]["rule_alone"] if "cleared" in r else r["decision"]
            r = {"decision": "flag", "absent_team": None, "basis": "checked_doubtful", "evidence": ev, "doubtful_teams": dt,
                 "note": e.get("page_note") or (f"May not have played: a look at the video could not settle it (checked by "
                                                f"{e.get('checked_by') or 'a Claude agent'}). Its numbers are left out."),
                 "reason": (f"possible_no_show: {', '.join(map(str, dt))} listed as doubtful in {LIST_FILE} (checked by "
                            f"{e.get('checked_by') or '?'} on {e.get('method') or 'video stills'}, {e.get('date') or 'no date'}; "
                            f"{e.get('confirmation') or 'not confirmed by a person'}{'; ' + e['note'] if e.get('note') else ''}); "
                            f"the rule alone gives '{rule}'")}
        if al_listed:   # the list wins; the rule's own outcome is kept in the reason for the record
            rule, rule_team = r["decision"], r["absent_team"]

            def why(t):
                e = listed[t]
                alone = (f"the no-show rule alone also empties {rule_team}" if rule == "empty" and rule_team == t
                         else f"the no-show rule alone gives '{rule}'")
                return (f"no_show: team {t} listed as not having played in {LIST_FILE} (checked by "
                        f"{e.get('checked_by') or '?'} on {e.get('method') or 'video stills'}, "
                        f"{e.get('date') or 'no date'}; {e.get('confirmation') or 'not confirmed by a person'}"
                        f"{'; ' + e['note'] if e.get('note') else ''}; {alone})")
            r.pop("doubtful_teams", None)
            out_teams, over = al_listed[:MAX_LISTED], al_listed[MAX_LISTED:]
            t = out_teams[0]
            r.update(decision="empty", absent_team=t, basis="checked_list", note=short_note(al, "checked_list", listed[t]),
                     reason=why(t))
            if len(out_teams) > 1:
                r["absent_teams"] = {q: {"reason": why(q), "note": short_note(al, "checked_list", listed[q])}
                                     for q in out_teams}
            if over:
                r["reason"] += f"; also listed but not emptied ({MAX_LISTED} per alliance at most): {over}"
        out[al] = r
    return out
