"""Tests for the match window (match_window.py): records cover the match only, from the start of autonomous to the
final buzzer. The rule and its edge cases, the trim of a published match (nothing outside the window remains, totals
recomputed or marked, a second run changes nothing, a match without events is left alone, a video that starts late),
agreement with the fuel stage's own grade / evidence code, and that the exporter's output equals an old export
trimmed in place.
Run: python tests/test_match_window.py (prints ok) or with pytest."""
import copy
import csv
import json
import tempfile
import types
from pathlib import Path

from frc_vision_scout import dashboard_export as E
from frc_vision_scout import match_window as MW

SLOTS = MW.SLOTS
FPS = 1.0                 # one analysis frame per second keeps the synthetic match small (300 frames)
MS, AE, TS, ME, N = 30, 50, 55, 200, 300


# ============================================================================ the rule
def test_window_is_match_start_to_the_frame_before_the_buzzer():
    w, why = MW.match_window({"match_start": 248, "match_end": 5190}, 5721, 30.0)
    assert why == "" and w["first_frame"] == 248 and w["last_frame"] == 5189 and w["rule"] == MW.RULE


def test_window_edge_cases():
    # the video starts during autonomous: nothing before frame 0
    w, _ = MW.match_window({"match_start": -59, "match_end": 4865}, 5705, 30.0)
    assert w["first_frame"] == 0 and w["match_start"] == -59 and w["last_frame"] == 4864
    # the video ends before the buzzer: the last video frame
    w, _ = MW.match_window({"match_start": 100, "match_end": 5000}, 4000, 30.0)
    assert w["last_frame"] == 3999
    # an event missing, or a window that is not a match
    assert MW.match_window({"match_start": 248}, 5721, 30.0)[0] is None
    assert "match_end" in MW.match_window({"match_start": 248, "match_end": None}, 5721, 30.0)[1]
    assert MW.match_window({}, 5721)[0] is None
    assert MW.match_window({"match_start": 500, "match_end": 400}, 5721)[0] is None
    assert MW.match_window({"match_start": 0, "match_end": 30 * 60}, 5721, 30.0)[0] is None      # 60 s: not a match
    assert MW.match_window({"match_start": 0, "match_end": 30 * 300}, 9721, 30.0)[0] is None     # 300 s
    assert MW.match_window({"match_start": 0, "match_end": 30 * 165}, 9721, 30.0)[0] is not None
    assert MW.match_window({"match_start": 6000, "match_end": 6000 + 30 * 165}, 5721, 30.0)[0] is None


# ============================================================================ agreement with the fuel stage
def test_grade_and_reason_follow_fuel_confidence():
    from frc_vision_scout import fuel
    assert (fuel.GRADE_WIDTH, fuel.GRADE_SMALL, fuel.GRADE_MIN_BALLS, fuel.GRADE_COAST) == \
        (MW.GRADE_WIDTH, MW.GRADE_SMALL, MW.GRADE_MIN_BALLS, MW.GRADE_COAST)
    for est, lo, hi, counted in ((100, 85, 115, 200), (20, 19, 21, 60), (3, 0, 8, 120), (50, 10, 140, 300)):
        for coast in (0.0, 0.25, 0.31, 0.6):
            for split in (0.0, 0.2, 0.45):
                for lowprec in (False, True):
                    g, why = fuel.confidence("R1", est, lo, hi, 0.5, "254", coast, split, lowprec, counted=counted)
                    assert MW.grade_letter(est, lo, hi, coast, lowprec, counted) == g
                    for c2, s2 in ((0.0, 0.0), (0.33, 0.21), (0.19, 0.5)):
                        g2, why2 = fuel.confidence("R1", est, lo, hi, 0.5, "254", c2, s2, lowprec, counted=counted)
                        assert MW.reason_with(why, c2, s2) == why2


def test_launch_evidence_matches_fuel_contributions():
    import pandas as pd
    from frc_vision_scout import fuel
    rows = [dict(launch_frame=10, slot="R1", best_slot="R1", candidates="", target="own_hub", unassigned_reason="",
                 launcher_status="detected"),
            dict(launch_frame=12, slot="", best_slot="R2", candidates="R2;R3", target="own_hub",
                 unassigned_reason="coasted", launcher_status="detected"),
            dict(launch_frame=14, slot="", best_slot="HP_red", candidates="HP_red", target="own_hub",
                 unassigned_reason="human_player", launcher_status=""),
            dict(launch_frame=15, slot="", best_slot="HP_red", candidates="HP_red;R1;R3", target="own_hub",
                 unassigned_reason="human_player", launcher_status="coasted"),
            dict(launch_frame=16, slot="B3", best_slot="B3", candidates="", target="own_hub", unassigned_reason="",
                 launcher_status="coasted"),
            dict(launch_frame=17, slot="", best_slot="HUBX_blue", candidates="B1;B2", target="own_hub",
                 unassigned_reason="hub", launcher_status=""),
            dict(launch_frame=18, slot="B1", best_slot="B1", candidates="", target="pass", unassigned_reason="",
                 launcher_status="detected"),
            dict(launch_frame=19, slot="", best_slot="B1", candidates="B1;B2", target="own_hub",
                 unassigned_reason="robots_disabled", launcher_status="")]
    inp = types.SimpleNamespace(launches=pd.DataFrame(rows).query("target == 'own_hub' and "
                                                                  "unassigned_reason != 'robots_disabled'")
                                .reset_index(drop=True), lowprec=["B3"], events={"teleop_start": 100})
    want = fuel.contributions(inp, fuel.Config())
    pub = [{k: (v or None) for k, v in r.items()} for r in rows]     # published rows carry None for empty text
    got = MW.contributions(pub, 0, 100, {"B3"})
    assert [(r.src, round(r.w, 6), r.frame, bool(r.coasted), bool(r.split)) for r in want.itertuples()] == \
        [(s, round(w, 6), f, c, sp) for s, w, f, c, sp in got]


# ============================================================================ a synthetic published match
def _launch(lf, slot, target="own_hub", status="detected", best=None, cands=None, reason=None):
    return dict(launch_frame=lf, end_frame=lf + 3, slot=slot, best_slot=best or slot, candidates=cands,
                alliance="red" if (best or slot or "R")[0] == "R" else "blue", target=target, u0=1.0, v0=2.0,
                u1=3.0, v1=4.0, conf=0.9, launch_x=5.0, launch_y=4.0, land_x=6.0, land_y=4.0,
                unassigned_reason=reason, launcher_status=status)


LAUNCHES = [_launch(20, "R1"),                                   # before the start
            _launch(40, "R1"), _launch(60, "R1"), _launch(70, "R1"),
            _launch(80, "B1", status="coasted"), _launch(90, "B1"),
            _launch(110, None, best="R2", cands="R2;R3", reason="coasted"),
            _launch(255, "R1", status="coasted"), _launch(260, "R1", status="coasted"),   # after the buzzer
            _launch(262, "B1"), _launch(270, "R2", target="pass")]


def _fuel_rows():
    periods = [("auto", MS, TS), ("shift1", TS, 150), ("shift6", 150, ME), ("post", ME, N), ("total", MS, N)]
    rows = []
    for s in SLOTS:
        al = "red" if s[0] == "R" else "blue"
        for p, a, b in periods:
            r = dict(slot=s, team=int(1000 + SLOTS.index(s)), alliance=al, period=p, start_frame=a, end_frame=b,
                     fuel_est=0, fuel_low=0, fuel_high=0, alliance_counted=0, share=0.0, share_low=0.0,
                     share_high=0.0, hub_launches_detected=0, hub_launches_shared=0.0, wasted_hub_launches=0,
                     after_buzzer_hub_launches=0, seconds_shooting=0.0, shot_alone_frac=0.0,
                     coasted_launcher_frac=0.0, confidence="-", confidence_reason="no hub shooting detected",
                     range_method="odds_unseen_v1", grade_method="range_width_v1")
            rows.append(r)
    by = {(r["slot"], r["period"]): r for r in rows}
    # R1: 3 hub launches in the match + 2 coasted ones after the buzzer; shooting 10 s in, 5 s after
    by[("R1", "shift1")].update(fuel_est=20, fuel_low=19, fuel_high=21, alliance_counted=30, hub_launches_detected=3,
                                seconds_shooting=10.0)
    by[("R1", "post")].update(hub_launches_detected=2, after_buzzer_hub_launches=2, seconds_shooting=5.0)
    by[("R1", "total")].update(fuel_est=20, fuel_low=19, fuel_high=21, alliance_counted=30, share=0.667,
                               share_low=0.633, share_high=0.7, hub_launches_detected=5, after_buzzer_hub_launches=2,
                               seconds_shooting=15.0, shot_alone_frac=0.9, coasted_launcher_frac=0.4, confidence="B",
                               confidence_reason="shot alone for 90% of its credited balls; launcher position "
                                                 "estimated (coasted) for 40% of its launches; range 19-21 is 2 balls "
                                                 "wide, 10% of the estimate")
    # B1: balls counted after the buzzer for blue (the counter rises at 262): its range cannot be recomputed
    by[("B1", "total")].update(fuel_est=8, fuel_low=4, fuel_high=12, alliance_counted=12, share=0.667,
                               share_low=0.333, share_high=1.0, hub_launches_detected=3, after_buzzer_hub_launches=1,
                               coasted_launcher_frac=0.33, confidence="C",
                               confidence_reason="shot alone for 80% of its credited balls; launcher position "
                                                 "estimated (coasted) for 33% of its launches; range 4-12 is 8 balls "
                                                 "wide, 100% of the estimate")
    by[("B1", "post")].update(alliance_counted=2, fuel_high=2, hub_launches_detected=1, after_buzzer_hub_launches=1)
    by[("B1", "total")]["alliance_counted"] = 14
    af = []
    for al, post_c in (("red", 0), ("blue", 2)):
        for p in ("auto", "shift1", "shift6", "post", "total"):
            c = {"total": 30 if al == "red" else 14, "shift1": 30 if al == "red" else 12,
                 "post": post_c}.get(p, 0)
            af.append(dict(alliance=al, period=p, counter_balls=c, robots_est=c, human_player=0, human_player_low=0,
                           human_player_high=0, unattributed=0, unattributed_low=0,
                           unattributed_high=2 if (al == "blue" and p in ("post", "total")) else 0))
    return rows, af


def _write_csv(path, rows):
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def make_source(od: Path, match_start=MS):
    """data/out/<match>/ files for a 300-frame synthetic match at 1 frame per second"""
    od.mkdir(parents=True, exist_ok=True)
    f_first = match_start
    tr = []
    for f in range(f_first, N):
        for k, s in enumerate(SLOTS):
            x = 2.0 + k + 0.01 * (f % 50)
            tr.append(dict(frame=f, t=f / FPS, slot=s, team=1000 + k, alliance="red" if s[0] == "R" else "blue",
                           x_m=x, y_m=4.0, speed_mps=0.5, u_px=100.0 + k, v_px=200.0, x0=90, y0=190, x1=110, y1=210,
                           status="detected" if f % 7 else "coasted", zone="neutral_zone"))
    _write_csv(od / "tracks.csv", tr)
    ov = []
    for f in range(0, N):
        ph = "pre" if f < match_start else "auto" if f < AE else "transition" if f < TS else "teleop" if f < ME \
            else "post"
        ov.append(dict(frame=f, t=f / FPS, phase=ph, timer_s=max(0, ME - f) if f >= TS else 20,
                       shift_num=(1 if f < 150 else 6) if TS <= f < ME else "", red_fuel=min(30, max(0, f - 60)),
                       blue_fuel=min(12, max(0, f - 100)) + (2 if f >= 262 else 0), red_arrow=True, blue_arrow=True))
    _write_csv(od / "overlay.csv", ov)
    (od / "overlay_summary.json").write_text(json.dumps({
        "events": {"match_start": match_start, "auto_end": AE, "teleop_start": TS, "match_end": ME},
        "events_t": {"match_start": match_start / FPS, "auto_end": AE / FPS, "teleop_start": TS / FPS,
                     "match_end": ME / FPS},
        "shift_changes": [{"frame": TS, "t": TS, "shift": 1}, {"frame": 150, "t": 150, "shift": 6}],
        "final": {"red_fuel": 30, "blue_fuel": 14}}))
    _write_csv(od / "launches.csv", [{k: ("" if v is None else v) for k, v in r.items()} for r in LAUNCHES])
    sh = []
    for f in range(f_first, N):
        for s in SLOTS:
            on = s == "R1" and (40 <= f < 50 or 255 <= f < 260)
            sh.append(dict(frame=f, slot=s, team=1000 + SLOTS.index(s), shooting=on))
    _write_csv(od / "shooting.csv", sh)
    rf, af = _fuel_rows()
    _write_csv(od / "robot_fuel.csv", rf)
    _write_csv(od / "alliance_fuel.csv", af)
    sc = [dict(team=1000 + k, slot=s, alliance="red" if s[0] == "R" else "blue", distance_m=10.0, detected_frac=0.86,
               seconds_shooting=next(r for r in rf if r["slot"] == s and r["period"] == "total")["seconds_shooting"],
               total_fuel_est=0, total_fuel_low=0, total_fuel_high=0, share_of_alliance_fuel=0.0, share_low=0.0,
               share_high=0.0, hub_launches_detected=0, wasted_hub_launches=0, after_buzzer_hub_launches=0,
               confidence="-") for k, s in enumerate(SLOTS)]
    for r in sc:
        t = next(x for x in rf if x["slot"] == r["slot"] and x["period"] == "total")
        for k, tk in MW.SCOUT_OF_TOTAL.items():
            if k in r:
                r[k] = t[tk]
    _write_csv(od / "scouting_summary.csv", sc)
    at = []
    for f in range(f_first, N):
        for al in ("red", "blue"):
            c = ov[f][f"{al}_fuel"] if f >= 0 else 0
            at.append(dict(frame=f, t=f / FPS, alliance=al, counter=c, robots_est=c, human_player=0, unattributed=0))
    _write_csv(od / "fuel_alliance_timeline.csv", at)
    ft = [dict(frame=f, t=f / FPS, slot=s, team=1000 + SLOTS.index(s), alliance="red" if s[0] == "R" else "blue",
               fuel_est=min(20, max(0, f - 60)) if s == "R1" else 0, fuel_low=0, fuel_high=21 if s == "R1" else 0)
          for f in range(f_first, N) for s in SLOTS]
    _write_csv(od / "fuel_timeline.csv", ft)
    (od / "fuel_report.json").write_text(json.dumps({"low_precision_slots": [],
                                                     "estimate_config": "eff=none, lowprec=false"}))
    (od / "match.json").write_text(json.dumps({"video_frame_step": 1}))


def _export(tmp: Path, mid: str, monkey, trim: bool, match_start=MS):
    """export a synthetic match: with the match window (export_match), or as before it (build() only, like an old
    published match)"""
    make_source(tmp / "out" / mid, match_start)
    monkey(E, "OUT_DIR", tmp / "out")
    monkey(E, "DASH_DIR", tmp / "dash")
    monkey(E, "VIDEO_DIR", tmp / "videos")
    monkey(E, "_settle", lambda p, min_age_s=0: None)
    if trim:
        E.export_match(mid, 0, 0)
    else:
        src, sig = E.load_sources(mid, 0, 0)
        meta, frames = E.build(mid, src, sig)
        d = tmp / "dash" / mid
        d.mkdir(parents=True, exist_ok=True)
        E.write_json(d / "meta.json", meta)
        E.write_json(d / "frames.json", frames)
    d = tmp / "dash" / mid
    return json.loads((d / "meta.json").read_text()), json.loads((d / "frames.json").read_text())


class _Monkey:
    def __init__(self):
        self.undo = []

    def __call__(self, obj, name, value):
        self.undo.append((obj, name, getattr(obj, name)))
        setattr(obj, name, value)

    def restore(self):
        for obj, name, v in reversed(self.undo):
            setattr(obj, name, v)


def _with_old_export(fn, match_start=MS):
    mk = _Monkey()
    try:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            meta, frames = _export(tmp, "qm1", mk, trim=False, match_start=match_start)
            return fn(tmp, meta, frames, mk)
    finally:
        mk.restore()


def test_nothing_outside_the_window_remains_and_totals_are_recomputed():
    def check(tmp, meta, frames, mk):
        # the old export carries data after the buzzer
        assert frames["tracks_f1"] == N - 1 and any(r[0] >= ME for r in frames["launches"]["rows"])
        m, fr, info = MW.match_trim(meta, frames)
        assert info["applied"] and info["changed"] and m["exported_at"] >= meta["exported_at"]
        w = m["match_window"]
        assert (w["rule"], w["first_frame"], w["last_frame"], w["match_start"], w["match_end"]) == \
            (MW.RULE, MS, ME - 1, MS, ME)
        assert fr["tracks_f0"] == MS and fr["tracks_f1"] == ME - 1 and m["track_frames"] == [MS, ME - 1]
        assert all(len(t["status"]) == ME - MS and len(t["x"]) == ME - MS for t in fr["tracks"].values())
        ix = fr["launches"]["fields"].index("launch_frame")
        assert sorted(r[ix] for r in fr["launches"]["rows"]) == [40, 60, 70, 80, 90, 110]
        assert w["removed"]["launches_before"] == 1 and w["removed"]["launches_after"] == 4
        assert all(v[:MS].strip("-") == "" and v[ME:].strip("-") == "" for v in fr["shooting"].values())
        for series in list(fr["fuel"].values()) + list(fr["alliance_fuel"].values()):
            assert all(v is None for f, v in series if f < MS or f >= ME)
        assert fr["frames"] == frames["frames"] and fr["overlay"] == frames["overlay"]   # bar and frame count kept
        rows = {(r["slot"], r["period"]): r for r in m["tables"]["robot_fuel"]}
        assert not any(p == "post" for _, p in rows) and not any(
            r["period"] == "post" for r in m["tables"]["alliance_fuel"])
        r1 = rows[("R1", "total")]
        assert r1["hub_launches_detected"] == 3 and r1["after_buzzer_hub_launches"] == 0
        assert r1["seconds_shooting"] == 10.0 and r1["end_frame"] == ME
        assert r1["coasted_launcher_frac"] == 0.0 and r1["confidence"] == "A"          # was B only for the coasting
        assert r1["confidence_reason"] == "shot alone for 90% of its credited balls; range 19-21 is 2 balls wide, " \
                                          "10% of the estimate"
        sc = {r["slot"]: r for r in m["tables"]["scouting_summary"]}
        assert sc["R1"]["seconds_shooting"] == 10.0 and sc["R1"]["hub_launches_detected"] == 3
        assert sc["R1"]["confidence"] == "A" and sc["R1"]["after_buzzer_hub_launches"] == 0
        b1 = rows[("B1", "total")]
        assert b1["hub_launches_detected"] == 2 and b1["alliance_counted"] == 12 and b1["share"] == 0.667
        assert (b1["fuel_low"], b1["fuel_high"], b1["confidence"]) == (4, 12, "C")     # kept, and marked
        nr = {(x["table"], x["row"]): x for x in w["not_recomputed"]}
        assert "fuel_high" in nr[("robot_fuel", "B1 total")]["fields"]
        assert ("robot_fuel", "R1 total") not in nr and ("alliance_fuel", "blue total") in nr
        af = {(r["alliance"], r["period"]): r for r in m["tables"]["alliance_fuel"]}
        assert af[("blue", "total")]["counter_balls"] == 12 and af[("red", "total")]["counter_balls"] == 30
        # the Auto view and the robot sections are the exporter's, from the trimmed frames
        assert m["auto"]["a0"] == MS and all(r["path"]["f0"] == MS for r in m["robots"].values())
        assert sum(m["robots"]["R1"]["heat"]["frames"]) == ME - MS
        # inputs untouched
        assert frames["tracks_f1"] == N - 1 and any(r["period"] == "post" for r in meta["tables"]["robot_fuel"])
    _with_old_export(check)


def test_a_second_run_changes_nothing():
    def check(tmp, meta, frames, mk):
        m, fr, _ = MW.match_trim(meta, frames)
        m, fr = json.loads(json.dumps(m)), json.loads(json.dumps(fr))
        m2, fr2, info = MW.match_trim(m, fr)
        assert info["applied"] and not info["changed"] and m2 == m and fr2 == fr
    _with_old_export(check)


def test_a_match_without_a_usable_event_is_skipped_unchanged():
    def check(tmp, meta, frames, mk):
        for ev in ({**meta["events"], "match_end": None}, {k: v for k, v in meta["events"].items()
                                                           if k != "match_start"}):
            bad = {**copy.deepcopy(meta), "events": ev}
            m, fr, info = MW.match_trim(bad, frames)
            assert not info["applied"] and not info["changed"] and m is bad and fr is frames
            assert "event" in info["reason"]
    _with_old_export(check)


def test_video_that_starts_after_the_match_did():
    def check(tmp, meta, frames, mk):
        m, fr, info = MW.match_trim(meta, frames)
        w = m["match_window"]
        assert w["match_start"] == -5 and w["first_frame"] == 0 and fr["tracks_f0"] == 0
        r1 = {(r["slot"], r["period"]): r for r in m["tables"]["robot_fuel"]}[("R1", "total")]
        assert r1["seconds_shooting"] == 10.0 and r1["hub_launches_detected"] == 3
        assert m["auto"]["a0"] == 0
    _with_old_export(check, match_start=-5)


def test_fresh_export_equals_an_old_export_trimmed_in_place():
    mk = _Monkey()
    try:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            fresh_m, fresh_f = _export(tmp, "qm1", mk, trim=True)
            mk.restore()
            mk = _Monkey()
            old_m, old_f = _export(tmp, "qm1", mk, trim=False)    # the same match, exported the old way
            mk(MW, "_dash_dir", lambda: tmp / "dash")
            rep = MW.trim_one("qm1")
            assert rep["applied"] and rep["changed"]
            got_m = json.loads((tmp / "dash" / "qm1" / "meta.json").read_text())
            got_f = json.loads((tmp / "dash" / "qm1" / "frames.json").read_text())
            drop = ("exported_at", "sources")
            assert {k: v for k, v in got_m.items() if k not in drop} == {k: v for k, v in fresh_m.items()
                                                                         if k not in drop}
            assert got_f == fresh_f
            assert not MW.trim_one("qm1")["changed"]                   # and again: nothing to do
    finally:
        mk.restore()


def test_install_puts_staged_matches_in_place_and_rebuilds_the_index():
    """match_window install --from <staged>: each staged match replaces its published folder whole, the index is
    rebuilt in the same run, --dry-run writes nothing, and the published folder cannot be its own source"""
    import shutil
    mk = _Monkey()
    try:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            staged_m, staged_f = _export(tmp, "qm1", mk, trim=True)        # a fresh export, made elsewhere
            staged = tmp / "staged"
            staged.mkdir()
            shutil.move(str(tmp / "dash" / "qm1"), str(staged / "qm1"))
            staged_m["robots"]["R1"]["team"] = "9999"                       # the re-run names R1 differently
            staged_m["auto"]["robots"]["R1"]["team"] = "9999"
            E.write_json(staged / "qm1" / "meta.json", staged_m)
            mk.restore()
            mk = _Monkey()
            old_m, old_f = _export(tmp, "qm1", mk, trim=False)              # what is published now
            pub = tmp / "dash" / "qm1"
            before = {f: (pub / f).read_bytes() for f in ("meta.json", "frames.json")}
            assert MW.main(["install", "--from", str(staged), "--dry-run"]) == 0
            assert {f: (pub / f).read_bytes() for f in before} == before and not (tmp / "dash" / "index.json").exists()
            rc = MW.main(["install", "--from", str(staged), "--report", str(tmp / "rep" / "install.csv")])
            assert rc == 0
            got_m = json.loads((pub / "meta.json").read_text())
            assert got_m == staged_m and json.loads((pub / "frames.json").read_text()) == staged_f
            assert sorted(q.name for q in (tmp / "dash").iterdir() if q.name.startswith(".")) == []  # no leftovers
            idx = json.loads((tmp / "dash" / "index.json").read_text())
            assert [m["id"] for m in idx["matches"]] == ["qm1"] and idx["matches"][0]["teams"]["R1"] == "9999"
            assert "9999" in idx["teams"]
            rows = list(csv.DictReader(open(tmp / "rep" / "install.csv")))
            assert rows[0]["match"] == "qm1" and rows[0]["replaces_published"] == "True"
            assert "R1:9999" in rows[0]["teams_after"] and "R1:9999" not in rows[0]["teams_before"]
            assert (staged / "qm1" / "meta.json").is_file()                 # the staged copy is left alone
            try:
                MW.main(["install", "--from", str(tmp / "dash")])
                raise AssertionError("installed the published folder onto itself")
            except SystemExit:
                pass
            try:
                MW.main(["install", "--from", str(staged), "--match", "qm2"])
                raise AssertionError("installed a match that is not staged")
            except SystemExit:
                pass
    finally:
        mk.restore()


if __name__ == "__main__":
    for k, v in list(globals().items()):
        if k.startswith("test_"):
            v()
    print("ok")
