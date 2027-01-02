"""Per-robot fuel estimates: split each alliance's counted fuel among its robots from the shot detector's evidence.

    uv run python -m frc_vision_scout.fuel --match qm31

Inputs (data/out/<match>/): overlay.csv / overlay_summary.json (alliance fuel counters, hub arrows, phases),
launches.csv / shooting.csv / shots_report.json (shot detector), tracks.csv, robot_summary.csv.
Optional hand-made inputs: data/work/<match>/shots/truth.json (labelled 1 s clips, for validation) and
data/work/<match>/fuel/eye_checks.json (eye-judged splits of two-shooter windows, for validation).
Outputs (data/out/<match>/):
  fuel_timeline.csv           six rows per frame (frames of tracks.csv): cumulative scored-fuel estimate per robot
                              (fuel_est, fuel_low, fuel_high: see Range), in COUNTER time (balls counted so far)
  fuel_alliance_timeline.csv  two rows per frame: counter, robots_est (sum of the three robots), human_player,
                              unattributed. robots_est + human_player + unattributed == counter at every frame.
  robot_fuel.csv              per robot x period (auto, shift1..6, post, total): estimate, range, share, launches,
                              wasted launches, seconds shooting, confidence grade and reason (see Grade)
  alliance_fuel.csv           per alliance x period: counter balls = robots + human player + unattributed
  scouting_summary.csv / .md  one row per team
  fuel_report.json            method, parameters, scenarios, validation
  fuel.png                    counters with stacked per-robot estimates, and per-robot bars per period
API: run(match_id), load_robot_fuel(match_id), load_fuel_timeline(match_id), load_alliance_timeline(match_id)

Model (per alliance a; frames f; all launches are rows of launches.csv with target own_hub)
  n_a(c)    counter increase at frame c (overlay; integer balls).
  e_j(f)    evidence that source j launched a ball at hub a at frame f. Sources j: the alliance's three robots
            and its human player (HP). Built from own_hub launches: an attributed launch adds 1 to its robot; a
            human_player launch adds 1 to HP; an unattributed launch with several candidates adds 1/k to each of
            its k candidates of the best candidate's alliance (a hub-exit candidate takes its share away), or is
            ignored (assumption d). Launches of robots whose detected hub shooting failed the hand-label check
            (precision < LOWPREC on >= 3 detections, from shots_report.json: R2 and B3 in qm31) are kept or
            dropped (assumption c). Each source's evidence is multiplied by an efficiency beta (assumption b).
  K(tau)    distribution of the lag between a launch and the counter increase it causes: a discretised gamma
            density fitted to the whole match (both alliances pooled; least squares between the counter
            increase and sum_j beta_j (K * e_j), betas by NNLS for each trial kernel), truncated to its
            KQ_LO..KQ_HI quantiles = the plausible launch window. Flight times (0.8-1.0 s) differ little between
            robots compared with the spread of the hub's own delay; per-robot and per-distance offsets are
            tested and reported (fuel_report.json kernel.checks), and the kernel is shifted by +-LAG_SHIFT s
            (assumption e).
  w_j(c)  = beta_j * sum_tau K(tau) e_j(c - tau)          expected counted balls at frame c from source j
  Each counted ball at frame c goes to source j with probability p_j(c) = w_j(c) / sum_k w_k(c) (the posterior
  responsibility in a mixture model). If sum_k w_k(c) = 0 (no evidence of any source in the plausible launch
  window), the ball is 'unattributed'. Never is a ball given to a source without evidence in its window.
  Integers: balls are handed out one at a time in counter order, each to the source (among those with
  p_j(c) > 0) whose fractional running total most exceeds its integer running total, so per alliance and at
  every frame robots + HP + unattributed == counter exactly, and every period sums exactly too.
  Period of a ball: its expected launch frame c - E[tau | j, c] (unattributed: c - median lag); periods are auto
  (match start .. teleop start, incl. the disabled transition, like the official auto fuel), shift 1..6, post. What the bar counts from
  the start of teleop on is never auto, even if it was launched there (period_of_ball): the first teleop period has it.
  Before the first possible supply each robot can score at most eight fuel across all periods. Excess
  goes to partners explaining the same counter increase in that period, otherwise to unattributed.
  beta_j ('eff=robot'): maximum a-posteriori Poisson mixture fit on the counter (EM), on frames where the hub
  counts, with launches whose balls could not be counted removed, and a prior pulling beta_j toward the
  alliance's counted/detected ratio with the weight of BETA_PRIOR launches (stabilises sources with few
  launches). 'eff=density' instead fits beta per detected-stream-density bin (DENS_EDGES launches/s).
  The choice between them is made by blocked cross-validation on the counter (fuel_report.json efficiency).
  Range (fuel_low / fuel_high; method 'odds_unseen_v1', range_bounds(); since 2026-12-14, experiment 40). The
  software does not see every launch, and it sees some robots' launches better than others'. For each counted
  ball at frame c, with N(c) the seen launches expected to count within +-RANGE_WIN_S of c, p_j(c) the estimate's
  share, s(c) = min(1, N / balls counted in that window) and u(c) = RANGE_UNSEEN * (1 - s(c)) launches that a robot
  within RANGE_REACH_M of its hub (at c - median lag) may have made unseen:
    low_j  = N p_j / (N p_j + RANGE_ODDS * (N (1 - p_j) + u [a partner is in reach]))
    high_j = RANGE_ODDS * (N p_j + u [j is in reach]) / (RANGE_ODDS * (N p_j + u [j is in reach]) + N (1 - p_j))
  i.e. low: every seen launch of the others (partners, human player) stands for RANGE_ODDS times as many counted
  balls as one of j's, and launches nobody saw were a partner's; high: the reverse. A ball with no seen launch in
  its window (unattributed) is in the high of every robot in reach and in nobody's low. Sums over balls are
  rounded outward and kept within low <= fuel_est <= high <= the alliance's counted balls, per period (by
  expected launch frame, as the estimate), in total and at every frame of the timeline. So the range is narrow for
  a robot that shoots alone with about as many seen launches as counted balls, and wide where partners shoot
  together, where few launches were seen for the balls counted, or where a ball has no launch at all.
  RANGE_ODDS = 2 and RANGE_UNSEEN = 1 were chosen on the one match with exact per-robot truth (simulated match 5,
  experiment 40: the true count is inside the range for 6 of 6 robots and 22 of 27 robot-periods; before, 0 of 6
  and 12 of 27). It is a calibrated allowance, not a confidence interval, and rests on that single match.
  Grade (confidence, confidence_reason; method 'range_width_v1', confidence(); since 2026-12-14, experiment 42):
  the grade follows the published range, so the two cannot disagree. width = fuel_high - fuel_low is compared with
  the estimate, or with a tenth of the alliance's counted balls where the estimate is smaller than that (and never
  with less than 5 balls), so a robot that scored next to nothing is not marked down for a range of 0 to 8:
    A  width at most 30% of that yardstick      B  at most 60%
    C  at most 100% (no wider than the estimate itself)      D  wider
  A becomes B where 30% or more of the robot's launches have an estimated (coasted) launcher position, which the
  range does not know about; D always where its launches failed the hand-label check (LOWPREC); '-' where no hub
  shooting was detected for it under any assumption. Shooting alone or together with a partner no longer sets the
  grade directly (it already widens the range) but is still named in the reason, which ends with the range.
  Until 2026-12-14 the range was the spread over named alternative assumptions, and the grade came from that
  spread. The spread is still computed and reported (fuel_report.json scenarios, scenario_totals, sensitivity;
  alliance_fuel.csv human-player and unattributed low/high, which are NOT the kind of range the robots have); it
  was too narrow as a range because the alternatives are variations of one attribution of the launches that
  were seen and say nothing about launches that were not. Every named
  alternative assumption is computed in full (kernel, betas, attribution, integers):
    a_raw          raw detected rates: no efficiency, low-precision robots' launches real, candidates ignored
    b_eff_robot    per-robot efficiency (MAP fit on the counter); b_eff_density: efficiency by stream density
    c_lowprec_*    low-precision robots' (R2, B3) launches real instead of false (or vice versa)
    d_cand_*       unassigned launches with candidates ignored instead of split (or vice versa)
    e_lag_short / e_lag_long   kernel shifted by -/+ LAG_SHIFT
    f_hp_*         teleop human-player launches given to the alliance robot nearest the outpost (the red
                   outpost is in the corner where R1/R3 shoot), or kept as human player
  Best estimate (Config defaults): eff=none, R2/B3 launches false, candidates split, fitted lag, human-player
  launches as detected. Chosen on qm31 because (fuel_report.json): per-robot efficiency lost in blocked
  cross-validation on the counter and matched the eye-judged two-shooter splits worst; the density bins were
  not monotone (no sign that dense streams are undercounted more) and also matched the eye worse; R2/B3 hub
  launches had hand-label precision 0/4 and 1/8; splitting candidates and the fitted lag matched the eye best.
Wasted hub launches: own_hub launches whose expected counting time (launch + median lag) falls when the hub
  cannot count (arrow off for longer than the measured post-arrow counting tail). Launches whose expected
  counting time is after the buzzer (the bar stops counting there) are reported separately ('after_buzzer').
Launches from the alliance views (on by default, FRC_FUEL_FROM_VIEWS=0 = off; fuel_views.py, experiment 103): for an
  alliance whose own alliance camera was placed, e_j comes from the launch counter's view_launches.csv instead of
  launches.csv (human throws still from launches.csv), and no robot gets more balls than the high of its launch count.
  The rest of the model is the same. Rows gain launch_source, fuel_report.json gains launch_source and robot_launches.
"""
from __future__ import annotations

import argparse
import json
import resource
import sys
import time
from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from scipy.optimize import minimize, nnls
from scipy.stats import gamma as gamma_dist

from ...config import DEFAULT_MATCH_ID, out_dir
from ... import config as cfg
from ... import timing as TM
from . import fuel_lost as LOST
from . import fuel_range as FR
from . import results_screen as RS
from . import clock_gap as CG
from . import standstill as SS
from . import fuel_views as FV
from ...units import ft
from ...version import RESULTS

SLOTS = ["R1", "R2", "R3", "B1", "B2", "B3"]
AL_SLOTS = {"red": ["R1", "R2", "R3"], "blue": ["B1", "B2", "B3"]}
ALLIANCES = ("red", "blue")
NL = 240                 # frames: longest lag considered (8 s)
KQ_LO, KQ_HI = 0.01, 0.99  # kernel quantiles bounding the plausible launch window
MIN_SPREAD_S = 0.4         # s: least standard deviation of the fitted lag. Of 66 real matches with 200 launches or more and a
#                            clear fit one had less than 0.43 s (0.06 s, a spike on noise); the median is 0.75 s
BIN = 3                  # frames per bin for the least-squares kernel fit
LAG_SHIFT = 0.5          # s: assumption (e) shifts the kernel by +- this
BETA_PRIOR = 15.0        # launches: weight of the prior in the MAP efficiency fit
LOWPREC = 0.3            # hand-label precision below which a robot's detected hub launches are suspect
DENS_EDGES = (0.0, 4.0, 8.0, np.inf)  # launches/s (detected, 1 s window) bins for the density model
CV_BLOCK = 300           # frames per cross-validation block
CV_FOLDS = 5
TAIL_MAX = 180           # frames: search window for counter increases after an arrow turns off
BAR_SLACK = 6            # frames after match end the bar still updates
PERIODS_EXTRA = ("post", "total")
# range (fuel_low / fuel_high): see "Range" in the module docstring and range_bounds(); alliances whose attempts were counted
# in their own view have fuel_range.py's instead (not said in the docstring: fuel_report.json quotes it)
RANGE_METHOD = "odds_unseen_v1"
RANGE_ODDS = 2.0         # a robot's seen launches may stand for up to this many times more, or fewer, counted balls
                         # than a partner's (calibrated on the one simulated match with truth, experiment 40)
LOST_SAID = 3            # balls: from so many that rest on a robot the tracker had lost, the grade says so and is at most B
RANGE_UNSEEN = 1.0       # launches: what a robot in reach of its hub may have launched unseen in a window where
                         # seen launches explain none of the counted balls (less in proportion where they explain some)
RANGE_WIN_S = 1.5        # s: half-width of the window in which seen launches are counted
# grade (confidence): see "Grade" in the module docstring and confidence()
GRADE_METHOD = "range_width_v1"
GRADE_WIDTH = (0.3, 0.6, 1.0)   # A, B, C: range width at most this share of the yardstick; wider is D (experiment 42)
GRADE_SMALL = 0.10       # yardstick = the estimate, or this share of the alliance's counted balls if that is more
GRADE_MIN_BALLS = 5      # ... and never less than this many balls
GRADE_COAST = 0.3        # A becomes B at this share of launches with an estimated launcher position
RANGE_REACH_M = 5.5      # m: a robot this close to its own hub could have launched balls nobody saw (99% of the
                         # attributed hub launches of 35 site matches start within 5.2 m, experiment 40)


# ============================================================================ inputs
UNREAD_S = 0.2             # a score bar not read for longer around the start of teleop: when its fuel was counted is not known
START_FUEL = 8             # G303-I
STILL_M = 1.5            # autonomous distance and spread
ACCEL_MPS2 = 16.0         # assumed upper bound for travel while unseen
SUPPLY_M = 1.2             # bumper and intake plus position error, from the edge of a supply
STAND_M = 0.5              # a robot that stays this close to a place has not left it (hits by partners, position error)
LOAD_S = 1.0               # a shorter gap in the track hides no loading
STAND_GAP_S = 15.0         # unseen for this long at most, at rest in the same place before and after: hidden there by partners, not away


def _left(f: np.ndarray, leaves, i: np.ndarray, stop: int) -> int:
    """The frame at which a robot that is beside loose fuel at the sightings i first moves; stop if it never does."""
    k = leaves(int(i[0])) if len(i) else None
    return stop if k is None else int(f[k])


def start_limits(tr: pd.DataFrame, summary: pd.DataFrame, launches: pd.DataFrame, ev: dict,
                 gaps=(), identities=None, auto_until=None) -> dict[str, int]:
    """Slot -> first possible resupply in launch frames, or the end of post if none.

    A robot that stands where it was gets nothing new (29 Dec 2026). Before, the limit also ended for one that never moved: when it began the match within
    SUPPLY_M of the neutral zone's edge (every robot at the starting line beside the hub), when a partner's attempt that came down near it was taken for a pass,
    or when a partner hid it for longer than a trip takes. All three now count only once it has moved STAND_M from there. The depot and
    the outpost end the limit at once as before: there a robot is loaded where it stands."""
    from . import field as G
    from ...track_views import BRIDGE_TOL_M, SPEED_CAP

    if "status" not in tr or ev.get("match_end") is None:
        return {}
    a, b = ev["match_start"], ev["match_end"]
    stop = min([b] + [g["frame"] for g in gaps])
    limits = {}
    passes = launches[(launches.target == "pass") & (launches.launch_frame >= a)]
    seen = tr[(tr.frame >= a) & (tr.frame < stop) & (tr.status == "detected")].sort_values("frame")
    for r in summary.itertuples():
        s = r.slot
        name = (identities or {}).get(s, {})
        if (name.get("doubtful") or name.get("absent") or name.get("conflicting_read_votes") or
                name.get("method") in ("fill", "unassigned") or getattr(r, "doubtful", False)):
            continue
        t = seen[seen.slot == s]
        if t.empty:
            continue
        if "team" in t:
            team = t.team.iloc[0]
            if not t.team.eq(team).all() or getattr(r, "team", team) != team or name.get("team", team) != team:
                continue
        f, x, y = t.frame.to_numpy(), t.x_m.to_numpy(), t.y_m.to_numpy()
        # Both alliances in the blue frame, with the outpost at low y.
        if s.startswith("R"):
            x, y = G.FIELD_LENGTH - x, G.FIELD_WIDTH - y
        px, py = t.x_m.to_numpy(), t.y_m.to_numpy()

        def leaves(i):      # the first sighting from i on away from where it stood then
            k = np.flatnonzero(np.hypot(px[i:] - px[i], py[i:] - py[i]) > STAND_M)
            return i + int(k[0]) if len(k) else None

        def stood(k):       # at rest in the second up to sighting k and in the one from the next on (or the 10 nearest sightings)
            for q in (slice(max(0, min(f.searchsorted(f[k] - cfg.FPS), k - 9)), k + 1),
                      slice(k + 1, max(f.searchsorted(f[k + 1] + cfg.FPS, "right"), k + 11))):
                if len(px[q]) < 10 or np.hypot(*(np.ptp(np.percentile(v[q], [10, 90])) for v in (px, py))) > STAND_M / 2:
                    return False
            return True

        same = np.r_[(np.hypot(np.diff(px), np.diff(py)) <= STAND_M) & (np.diff(f) <= STAND_GAP_S * cfg.FPS), False]
        for k in np.flatnonzero(same[:-1] & (np.diff(f) > LOAD_S * cfg.FPS)):
            same[k] = stood(k)
        depot = np.hypot(np.maximum(0, x - G.DEPOT_D), np.maximum(0, abs(y - G.DEPOT_BLUE_Y) - G.DEPOT_W / 2))
        chute = np.hypot(x, np.maximum(0, abs(y - G.OUTPOST_BLUE_Y) - G.OUTPOST_OPEN_W / 2))
        neutral = G.CENTER_X - G.NEUTRAL_HALF - x - SUPPLY_M
        d = np.minimum(depot, chute) - SUPPLY_M
        # Keep the short, well-observed autonomous rule through its scoring period.
        b_auto = ev.get("auto_end") or a
        n = f.searchsorted(b_auto)
        floor = a
        if (stop > b_auto and getattr(r, "distance_auto_m", np.inf) < STILL_M and
                getattr(r, "detected_frac_auto", 0.) >= 0.8 and n >= 0.8 * max(b_auto - a, SS.AUTO_S * cfg.FPS) and
                np.diff(np.r_[a - 1, f[:n], b_auto]).max() - 1 <= 4 * cfg.FPS and
                np.hypot(np.ptp(x[:n]), np.ptp(y[:n])) < STILL_M and np.minimum(d[:n], neutral[:n]).min() > 0):
            floor = auto_until or ev.get("teleop_start") or b_auto
        prior = d.copy()  # distance at each sighting to supplies available at the preceding sighting
        end = stop
        feed = stop
        near, far = [], d.copy()       # sightings beside a pass that has landed; distance to the nearest supply, passes too
        # A pass may still be there when the robot arrives. Earlier visits do not count.
        partners = set(AL_SLOTS[alliance_of(s)]) - {s}
        for p in passes[passes.slot.isin(partners)].itertuples():
            land = p.end_frame + round(getattr(p, "extrap_s", 0.) * cfg.FPS)
            j = f.searchsorted(land)
            if j < len(f):
                dist = np.hypot(t.x_m.to_numpy()[j:] - p.land_x, t.y_m.to_numpy()[j:] - p.land_y) - SUPPLY_M
                if floor > a:
                    feed = min(feed, _left(f, leaves, np.flatnonzero(dist <= 0) + j, stop))
                near.append(np.flatnonzero(dist <= 0) + j)
                far[j:] = np.minimum(far[j:], dist)
                prior[j + 1:] = np.minimum(prior[j + 1:], dist[1:])
                if f[j] > land and dist[0] <= SPEED_CAP * (f[j] - land) / cfg.FPS and not (j and same[j - 1]):
                    feed = min(feed, land)
        # A missing stretch may hide a trip to a supply and back.
        dt = np.diff(f) / cfg.FPS
        step = np.hypot(np.diff(x), np.diff(y))
        jump = step > SPEED_CAP * dt + BRIDGE_TOL_M
        # To drive around the hub the centre must also clear its side by about half a bumper.
        side = np.maximum(0, G.HUB_SIZE / 2 + 0.4 - abs(y - G.CENTER_Y))
        around = np.hypot(np.maximum(0, neutral), side)
        if f[0] > a:
            # Held positions before the first sighting cannot tell us the start. Use the sighting
            # for both ends of the shortest trip: start at rest, reverse at the supply, return at speed.
            leg = max(0., min(prior[0], around[0]))

            def from_rest(m):
                ramp = min(np.sqrt(2 * m / ACCEL_MPS2), SPEED_CAP / ACCEL_MPS2)
                return ramp + (m - ACCEL_MPS2 * ramp ** 2 / 2) / SPEED_CAP

            if 2 * from_rest(leg / 2) + from_rest(leg) <= (f[0] - a) / cfg.FPS:
                end = a
        trip = np.minimum(far, around)[:-1] + np.minimum(prior, around)[1:]
        # At 16 m/s² a hidden path can deviate from its chord by at most a * dt² / 8.
        reach = np.minimum(SPEED_CAP * dt, step + 2 * ACCEL_MPS2 * dt ** 2 / 8)
        hidden = (np.diff(f) > LOAD_S * cfg.FPS) & (trip <= reach) & ~same[:-1]
        end = min(end, f[(d <= 0) | ~np.isfinite(np.minimum(d, neutral))].min(initial=stop),
                  *(_left(f, leaves, i, stop) for i in (np.flatnonzero(neutral <= 0), *near)),
                  (f[:-1][jump | hidden] + 1).min(initial=stop))
        if f[-1] < stop - 1:
            end = min(end, f[-1] + 1)
        end = min(feed, max(end, floor))
        if end > a:
            limits[s] = int(end) if end < b else 10 ** 9  # include delayed scoring after the buzzer
    return limits


@dataclass
class Inputs:
    match_id: str
    f0: int
    f1: int
    frames: np.ndarray
    inc: dict                 # alliance -> counter increase per frame (n,)
    counter: dict             # alliance -> counter value per frame (n,)
    arrow: dict               # alliance -> bool (n,)
    counting: dict            # alliance -> bool (n,): the hub can count at this counter frame
    tail: int                 # frames the counter keeps counting after the arrow turns off
    events: dict
    periods: list             # (name, start, end) in launch-frame time
    launches: pd.DataFrame    # own_hub launches usable as evidence
    all_launches: pd.DataFrame
    shooting: pd.DataFrame
    tracks_meta: pd.DataFrame  # frame, t, slot, team, alliance
    teams: dict
    lowprec: list
    shots_report: dict
    extra: dict = field(default_factory=dict)

    @property
    def n(self) -> int:
        return len(self.frames)


def _periods(ev: dict, summ: dict, teleop: bool = False) -> list[tuple[str, int, int]]:
    """teleop: without any shift read from the bar, the time after auto is one period "teleop" (else in no period)."""
    ch = {c["shift"]: c["frame"] for c in summ["shift_changes"] if c["shift"] >= 1}
    ks = sorted(ch)
    out = [("auto", ev["match_start"], ch[ks[0]] if ks else ev["teleop_start"])]
    for i, k in enumerate(ks):
        out.append((f"shift{k}", ch[k], ch[ks[i + 1]] if i + 1 < len(ks) else ev["match_end"]))
    if teleop and not ks:
        out.append(("teleop", ev["teleop_start"], ev["match_end"]))
    out.append(("post", ev["match_end"], 10 ** 9))
    return out


def held(xy: np.ndarray, n: int) -> np.ndarray:
    """positions per frame padded to n frames with the last one (a robot after the tracked window stands still);
    no positions at all (a no-show slot) stay NaN"""
    if len(xy) >= n:
        return xy
    if not len(xy):
        return np.full((n, 2), np.nan)
    return np.vstack([xy, np.repeat(xy[-1:], n - len(xy), axis=0)])


def load_inputs(match_id: str) -> Inputs:
    """The model's inputs. Broadcast stalls (stalls.py; FRC_STALL_CUT=0 off): the model works on MATCH frames, the
    cut frames left out (the score bar held at its reading before each cut, so the increase across a cut is counted
    once, on the first match frame after it); extra["fm"] is the FrameMap and run() writes video frames."""
    from ...overlay import load_overlay, load_summary
    from .shots import load_launches, load_shooting
    from ... import stalls as ST

    from ...match_window import FINAL_MAX_S

    od = out_dir(match_id)
    fm = ST.frame_map(match_id)
    use_views = FV.enabled()   # FRC_FUEL_FROM_VIEWS: the robots' launches from the alliance views (fuel_views.py)
    tr = pd.read_csv(od / "tracks.csv", usecols=lambda c: c in ("frame", "t", "slot", "team", "alliance", "x_m", "y_m", "status"))
    ov = load_overlay(match_id).drop_duplicates("frame")
    summ = load_summary(match_id)
    ev = summ["events"]
    if not fm.empty:
        ov = fm.to_match_rows(ST.hold_overlay(ov.sort_values("frame"), fm), keep_unseen=True).reset_index(drop=True)
        tr = fm.to_match_rows(tr, keep_unseen=True).reset_index(drop=True)
        ev = {k: (int(fm.to_m(v)) if isinstance(v, (int, np.integer)) and not isinstance(v, bool) else v)
              for k, v in ev.items()}
        summ = {**summ, "events": ev,
                "shift_changes": [{**c, "frame": int(fm.to_m(c["frame"]))}
                                  for c in ST.clean_shift_changes(summ.get("shift_changes"), fm)]}
    ov = ov.set_index("frame")
    gaps = CG.find(ov["timer_s"], ev, cfg.FPS) if CG.enabled() and "timer_s" in ov else []      # seconds missing from the recording
    stood = SS.find(ov["timer_s"], ev, cfg.FPS) if SS.enabled() and "timer_s" in ov else []      # the graphic held while the match went on
    shown = ov
    for s in stood:                                    # what comes in over a gap is no catch-up of a graphic that held just before it
        s.update({"until": g["frame"] for g in gaps[::-1] if g["frame"] >= s["to"]})
    if stood:
        ov, changes = SS.mend(ov, summ.get("shift_changes") or [], ev, cfg.FPS, stood)
        if changes == (summ.get("shift_changes") or []) and all(ov[f"{al}_fuel"].equals(shown[f"{al}_fuel"]) for al in ALLIANCES):
            stood, ov = [], shown          # nothing was caught up and no shift began meanwhile: nothing to mend
        summ = {**summ, "shift_changes": changes}
    f0, f_tr = int(tr.frame.min()), int(tr.frame.max())
    # The tracks end at the last frame before the buzzer (track.track_window, since 18 Dec 2026). The score bar still
    # counts balls after it: in flight or draining (2026oncmp2 sf6m1: blue +14 on the buzzer frame itself), or all at
    # once when the bar was frozen or hidden before the buzzer (2026onwat qm10: 52 red and 175 blue balls 26 frames
    # after it). They are the match's (match_window.py, match_time_v2), so the counter is read through the bar's
    # final reading, at most FINAL_MAX_S past the buzzer (the latest seen in the published matches: 5.0 s,
    # 2026ontor qm15 blue, which the 5 s read of 18 Dec would miss by one frame), and the robots hold their last tracked
    # positions there (they are disabled). Before 18 Dec the tracks ran on past the buzzer and covered this. The
    # per-frame timelines written still cover the frames of tracks.csv only (timelines()); the balls counted after
    # the buzzer are in the tables' totals, from which the export adds the closing step.
    f1 = max(f_tr, min(int(ov.index.max()), int(ev["match_end"]) - 1 + int(round(FINAL_MAX_S * cfg.FPS))))
    frames = np.arange(f0, f1 + 1)
    inc, counter, arrow, shown_inc = {}, {}, {}, {}
    for al in ALLIANCES:
        if stood:
            c = np.maximum.accumulate(shown[f"{al}_fuel"].reindex(np.arange(f0 - 1, f1 + 1)).ffill().fillna(0).to_numpy(float))
            c[0] = 0.0
            shown_inc[al] = np.diff(c).round().astype(int)
        c = ov[f"{al}_fuel"].reindex(np.arange(f0 - 1, f1 + 1)).ffill().fillna(0).to_numpy(float)
        c = np.maximum.accumulate(c)           # counters never go down (guards a stray misread)
        # balls the counter shows before the first tracked frame (match start) are handed out as an increase at
        # that frame: the increments must add up to the counter (conservation check in run()). Until 2026-12-05 the
        # baseline was the reading at f0 - 1, so 2026onwat qm46 (blue 1 at frame 217, match start 223) and sf12m1
        # (red 1 at frame 23, match start 32) failed that check. Matches whose counter is 0 there are unchanged.
        c[0] = 0.0
        counter[al] = c[1:]
        inc[al] = np.diff(c).round().astype(int)
        a = ov[f"{al}_arrow"].reindex(frames)
        arrow[al] = a.map(lambda v: str(v).strip().lower() in ("true", "1", "1.0")).to_numpy(bool)
    # counting tail: the longest delay of a counter increase after the arrow turned off
    tails = []
    for al in ALLIANCES:
        a = arrow[al]
        offs = np.flatnonzero(a[:-1] & ~a[1:]) + 1
        for i in offs:
            seg = inc[al][i:i + TAIL_MAX][~np.logical_or.accumulate(a[i:i + TAIL_MAX])]      # up to where it turns on again
            nz = np.flatnonzero(seg > 0)
            if len(nz):
                tails.append(int(nz.max()))
    tail = int(max(tails)) if tails else 90
    counting = {}
    end_bar = ev["match_end"] + BAR_SLACK
    for al in ALLIANCES:
        a = arrow[al]
        since_on = np.full(len(a), 10 ** 6)
        last = -10 ** 6
        for i in range(len(a)):
            if a[i]:
                last = i
            since_on[i] = i - last
        counting[al] = (since_on <= tail) & (frames >= ev["match_start"]) & (frames <= end_bar)
    over = {al: CG.jumped(inc[al], f0, gaps, cfg.FPS) for al in ALLIANCES} if gaps else {}
    for al, x in over.items():
        counting[al] &= ~x                     # the jump is no example of the usual delay
    sure = {al: int(np.where(over[al], 0, inc[al]).sum() if gaps else inc[al].sum()) for al in ALLIANCES}
    L = load_launches(match_id)
    if not fm.empty:   # launches in a cut were dropped by the shots stage; frames as match frames
        L = fm.to_match_rows(L, "launch_frame")
        for c in ("first_frame", "end_frame"):
            if c in L:
                L[c] = fm.to_m(L[c].to_numpy(np.int64))
        L = L.reset_index(drop=True)
    hub = L[(L.target == "own_hub") & (L.unassigned_reason != "robots_disabled") &
            (L.launch_frame >= f0) & (L.launch_frame <= f1)].copy().reset_index(drop=True)
    views, older = FV.read(match_id, fm, f0, f1) if use_views else None, hub
    hub, people = FV.human_rows(match_id, older, fm, f0, f1, views["alliances"]) if use_views else (hub, {})
    caps = {}          # the most balls a robot can have scored: the high of its launch count (fuel_views.py)
    if use_views and views["alliances"]:
        human = {al: int(((hub.unassigned_reason == "human_player") & (hub.best_slot == f"HP_{al}")).sum()) for al in ALLIANCES}
        views["many"] = FV.too_many(views, _periods(ev, summ, True), {al: (sure[al], human[al]) for al in ALLIANCES})
        views["alliances"] = [al for al in views["alliances"] if al not in views["many"]]
        views["low"] = FV.too_few(views, _periods(ev, summ, True), {al: (sure[al], human[al]) for al in ALLIANCES})
        views["few"] = FV.still_better(views, views["low"], {al: older.launch_frame[FV.side_of(older) == al] for al in ALLIANCES}, inc, f0)
        views["low"] = [al for al in views["low"] if al not in views["few"]]
        views["alliances"] = [al for al in views["alliances"] if al not in views["low"]]
        hub, people = FV.human_rows(match_id, older, fm, f0, f1, views["alliances"])      # an alliance split by the older launches gets their throws back
        if views["source"] != FV.FIELD_SOURCE:      # measured for the alliance cameras only
            e = views["events"]
            views["events"] = e.assign(seen=FV.seen_share(match_id, e.slot.tolist(), e.launch_frame.to_numpy(), tr))
            if "field" in e:      # the alliance camera's picture stood still
                views["events"].loc[e.field.astype(bool), "seen"] = min(FV.SEEN)
        hub, caps = FV.evidence_rows(hub, views, tr), FV.caps(views, _periods(ev, summ, True))
    sh = load_shooting(match_id)
    if use_views and (views["alliances"] or views.get("low")):
        sh = FV.launch_tables(match_id, FV.read(match_id, None, 0, 10 ** 9, without=views["many"]))[1]
    if not fm.empty:
        sh = fm.to_match_rows(sh, keep_unseen=True).reset_index(drop=True)
    rep = json.loads((od / "shots_report.json").read_text()) if (od / "shots_report.json").exists() else {}
    lowprec = []
    pr = rep.get("verification", {}).get("truth", {}).get("per_robot", {})
    for s, d in pr.items():
        if d.get("tp", 0) + d.get("fp", 0) >= 3 and d.get("precision", 1.0) < LOWPREC:
            lowprec.append(s)
    xy = {s: held(tr[tr.slot == s].sort_values("frame")[["x_m", "y_m"]].to_numpy(float), len(frames)) for s in SLOTS}
    found = {s: held((tr[tr.slot == s].sort_values("frame")[["status"]] == "detected").to_numpy(float), len(frames))[:, 0] > 0.5 for s in SLOTS} if "status" in tr else None
    meta = tr[["frame", "t", "slot", "team", "alliance"]].copy()
    if f1 > f_tr:   # the frames past the tracks: each slot as on its last tracked frame
        last = meta[meta.frame == f_tr]
        tail_f = np.arange(f_tr + 1, f1 + 1)
        pad = last.loc[last.index.repeat(len(tail_f))].reset_index(drop=True)
        pad["frame"] = np.tile(tail_f, len(last))
        pad["t"] = np.round(pad.frame / cfg.FPS, 4)
        meta = pd.concat([meta, pad], ignore_index=True)
    teams = {}
    for s in SLOTS:
        t = meta.loc[meta.slot == s, "team"].dropna()
        teams[s] = int(t.mode().iloc[0]) if len(t) else None
    inp = Inputs(match_id, f0, f1, frames, inc, counter, arrow, counting, tail, ev, _periods(ev, summ, use_views), hub, L,
                 sh, meta, teams, sorted(lowprec), rep, extra=dict(xy=xy, tracks_last=f_tr, fm=fm, views=views, caps=caps, found=found))
    summary = od / "robot_summary.csv"
    if summary.exists():
        path = od / "identities.json"
        identities = json.loads(path.read_text()) if path.exists() else {}
        inp.extra["start_limits"] = start_limits(tr, pd.read_csv(summary), L, ev, gaps, identities, inp.periods[0][2])
    if gaps:
        inp.extra.update(over=over, gaps=gaps)
    inp.extra["human_streams"] = _human_streams(inp)
    if use_views and views["alliances"]:
        inp.extra["throws_seen"] = FV.throws_seen(match_id, views, fm, f0, len(frames))
    screen = RS.load(od)          # the match's results shown after it: the fuel that still counted after the bar stopped at 0:00
    end, tele = int(ev["match_end"]) - f0, int(ev["teleop_start"]) if ev.get("teleop_start") is not None else None
    tried = None
    if people:
        inp.extra["people"] = people
    if stood or screen:
        C = contributions(inp, Config())
        tried = {al: np.where(np.arange(len(frames)) < end, evidence(inp, C, al).sum(0), 0.0) for al in ALLIANCES}
    if screen and tele is not None:
        across = {al: any(s["from"] < tele <= s["to"] and SS.catch_up(shown_inc[al], f0, s, cfg.FPS, SS.counts(arrow[al], cfg.FPS)) for s in stood) for al in ALLIANCES}
        why = RS.agrees(screen, {al: (screen[al]["auto_fuel"] if across[al] and al in screen else int(inc[al][:tele - f0].sum()), int(inc[al].sum()))
                                 for al in ALLIANCES})
        inp.extra["screen"] = {"why": why} if why else {al: dict(screen[al], bar=int(inc[al].sum())) for al in ALLIANCES}
    fits = "red" in inp.extra.get("screen", {})
    if stood:                     # what the bar caught up goes where the attempts of the stretch would have counted
        moved = {}
        for al in ALLIANCES:
            inp.inc[al] = SS.by_attempts(inc[al], shown_inc[al], f0, tried[al], arrow[al], cfg.FPS, stood, tele, screen[al]["auto_fuel"] if fits else None)
            inp.counter[al] = np.cumsum(inp.inc[al]).astype(float)
            moved[al] = sum(c[2] for s in stood if (c := SS.catch_up(shown_inc[al], f0, s, cfg.FPS, SS.counts(arrow[al], cfg.FPS))))
        for s in stood:
            ends = [f0 + c[1] for al in ALLIANCES if (c := SS.catch_up(shown_inc[al], f0, s, cfg.FPS, SS.counts(arrow[al], cfg.FPS)))]
            s["last"] = max([s["to"] - 1, *ends])
        inp.extra["bar"] = dict(ov=ov, changes=summ["shift_changes"], stretches=stood, moved=moved)
    seen = {c: shown[c].reindex(frames).to_numpy(float) for c in ("timer_s", "red_fuel", "blue_fuel") if c in shown}
    if tele is not None:
        inp.extra["teleop"] = {al: counted_in_teleop(shown[c if (c := f"{al}_fuel_raw") in shown else f"{al}_fuel"].reindex(frames).to_numpy(float), tele - f0, over.get(al),
                                                     [] if fits else [(s["from"] - f0, s["last"] - f0) for s in stood]) for al in ALLIANCES}
    fell = {al: k for al in ALLIANCES if (k := RS.fell_back(seen[f"{al}_fuel"], end, cfg.FPS)) is not None}
    if fits:
        for al in ALLIANCES:
            x = inp.extra["screen"][al]
            inp.inc[al], x["added"], no = RS.tail(x["auto_fuel"] + x["teleop_fuel"], inp.inc[al], SS.expected(tried[al], arrow[al], cfg.FPS),
                                                  RS.bar_lost(seen["timer_s"], seen[f"{al}_fuel"], end, cfg.FPS), end, cfg.FPS, BAR_SLACK)
            if no:
                x["why"] = no
            inp.counter[al] = np.cumsum(inp.inc[al]).astype(float)
            if not no:
                fell.pop(al, None)
    if fell:                      # what was scored from there on is not known, and nothing else in the video says it
        inp.extra["bar_fell"] = {al: dict(frame=f0 + k, had=int(np.nanmax(seen[f"{al}_fuel"][:k])), auto_ok=tele is not None and f0 + k > tele) for al, k in fell.items()}
    return inp


def counted_in_teleop(shown: np.ndarray, tele: int, jumped: np.ndarray | None = None, stood: list = ()) -> np.ndarray:
    """Per match frame: what the bar counts here was scored in teleop, whenever it was launched. From frame tele on, but not where nobody knows
    when it was counted: a bar that could not be read for over UNREAD_S around the start of teleop (shown: its readings, NaN without one), fuel that
    came in over a gap of the recording (jumped), a bar that stood still since autonomous (stood: first and last frame). There the launch time says it, as before."""
    out = np.arange(len(shown)) >= tele
    read = np.flatnonzero(~np.isnan(shown))
    k = read.searchsorted(tele)
    before, after = read[k - 1] if k else -1, read[k] if k < len(read) else len(shown)
    settle = int(round(UNREAD_S * cfg.FPS))
    if after - before > settle:
        out[:after + settle] = False
    if jumped is not None:
        out &= ~jumped
    for a, b in stood:
        if a < tele:
            out[:b + 1] = False
    return out


def alliance_of(src: str) -> str:
    if src.startswith("HP_") or src.startswith("HUBX_"):
        return src.split("_")[1]
    return "red" if src[0] == "R" else "blue"


# ============================================================================ evidence
@dataclass(frozen=True)
class Config:
    eff: str = "none"         # none | robot | density
    r2b3: str = "false"       # real | false  (robots whose detected hub launches failed the hand-label check)
    cand: str = "split"       # split | ignore (unassigned launches with candidates)
    lag_shift: int = 0        # frames added to the kernel
    hp: str = "detected"      # detected | teleop_robot (teleop human-player launches -> robot nearest the outpost)

    def label(self) -> str:
        return (f"eff={self.eff}, lowprec={self.r2b3}, cand={self.cand}, lag_shift={self.lag_shift / cfg.FPS:+.1f}s, "
                f"hp={self.hp}")


def contributions(inp: Inputs, cfg: Config) -> pd.DataFrame:
    """One row per (launch, source) with its evidence weight (before efficiency)."""
    rows = []
    for i, r in inp.launches.iterrows():
        lf = int(r.launch_frame)
        coasted = r.launcher_status == "coasted"
        if r.slot:
            rows.append((i, alliance_of(r.slot), r.slot, float(r.get("balls", 1.0)) * float(w if (w := r.get("weight", 1.0)) == w else 1.0), lf, coasted, False))
            continue
        best = r.best_slot
        if not best or best.startswith("HUBX"):
            continue
        al = alliance_of(best)
        cands = [c for c in str(r.candidates).split(";") if c and alliance_of(c) == al]
        if r.unassigned_reason == "human_player" and (cfg.cand == "ignore" or len(cands) <= 1):
            rows.append((i, al, "HP", 1.0, lf, False, False))
            continue
        if cfg.cand == "ignore":
            continue
        k = len(cands)
        for c in cands:
            if c.startswith("HUBX"):
                continue
            src = "HP" if c.startswith("HP_") else c
            rows.append((i, al, src, 1.0 / k, lf, coasted or r.unassigned_reason == "coasted", True))
    df = pd.DataFrame(rows, columns=["launch", "alliance", "src", "w", "frame", "coasted", "split"])
    if not rows:                               # no attempt in the match: columns that can still be masks and weights
        df = df.astype({"w": float, "frame": int, "coasted": bool, "split": bool})
    if cfg.hp == "teleop_robot":
        from .shots import HP_XY

        m = (df.src == "HP") & (df.frame >= inp.events["teleop_start"])
        for i in np.flatnonzero(m.to_numpy()):
            al, f = df.alliance.iat[i], int(df.frame.iat[i])
            ox, oy = HP_XY[f"HP_{al}"]
            cand = [s for s in AL_SLOTS[al] if not (cfg.r2b3 == "false" and s in inp.lowprec)]
            # a no-show slot (track_noshow.py) has no position (NaN) and cannot take the launch
            cand = [s for s in cand if np.isfinite(inp.extra["xy"][s][f - inp.f0]).all()] or cand
            d = [np.hypot(*(inp.extra["xy"][s][f - inp.f0] - (ox, oy))) for s in cand]
            df.iat[i, df.columns.get_loc("src")] = cand[int(np.argmin(d))]
    if cfg.r2b3 == "false" and inp.lowprec:
        df = df[~df.src.isin(inp.lowprec)]
    return df.reset_index(drop=True)


def sources(al: str) -> list[str]:
    return AL_SLOTS[al] + ["HP"]


def evidence(inp: Inputs, C: pd.DataFrame, al: str, keep: np.ndarray | None = None) -> np.ndarray:
    """(S, n) evidence per source; keep = boolean mask over C rows."""
    S = sources(al)
    E = np.zeros((len(S), inp.n))
    d = C[(C.alliance == al)] if keep is None else C[(C.alliance == al) & keep]
    for j, s in enumerate(S):
        x = d[d.src == s]
        np.add.at(E[j], x.frame.to_numpy(int) - inp.f0, x.w.to_numpy(float))
    return E


def conv_k(E: np.ndarray, K: np.ndarray) -> np.ndarray:
    n = E.shape[-1]
    if E.ndim == 1:
        return np.convolve(E, K)[:n]
    return np.stack([np.convolve(e, K)[:n] for e in E])


# ============================================================================ kernel
def gamma_kernel(shape: float, scale: float, loc: float, shift: int = 0, trunc: bool = True) -> np.ndarray:
    t = np.arange(NL) + 0.5 - shift
    k = gamma_dist.pdf(t, shape, loc=loc, scale=scale)
    if k.sum() <= 0:
        k = np.zeros(NL)
        k[int(np.clip(loc + shape * scale + shift, 0, NL - 1))] = 1
    k = k / k.sum()
    if trunc:
        cs = np.cumsum(k)
        lo, hi = int(np.searchsorted(cs, KQ_LO)), int(np.searchsorted(cs, KQ_HI))
        k[:lo] = 0
        k[hi + 1:] = 0
        k = k / k.sum()
    return k


def kernel_stats(K: np.ndarray) -> dict:
    cs = np.cumsum(K)
    nz = np.flatnonzero(K > 0)
    q = {f"q{int(p * 100):02d}_s": round(float(np.searchsorted(cs, p)) / cfg.FPS, 3) for p in (0.05, 0.25, 0.5, 0.75, 0.95)}
    return dict(mean_s=round(float((K * np.arange(NL)).sum()) / cfg.FPS, 3), window_s=[round(nz.min() / cfg.FPS, 3),
                round(nz.max() / cfg.FPS, 3)], **q)


def _binned(x: np.ndarray, B: int = BIN) -> np.ndarray:
    m = (x.shape[-1] // B) * B
    return x[..., :m].reshape(*x.shape[:-1], -1, B).sum(-1)


def launch_countable(inp: Inputs, frames: np.ndarray, al: str, med_lag: int) -> np.ndarray:
    """True when a launch at these frames would be counted at launch + med_lag (hub counting, bar running)."""
    c = np.asarray(frames, int) + med_lag - inp.f0
    ok = (c >= 0) & (c < inp.n)
    out = np.zeros(len(c), bool)
    out[ok] = inp.counting[al][c[ok]]
    return out


def kernel_loss(params, inp: Inputs, E_by_al: dict, groups=None, offsets=None) -> float:
    shape, scale, loc = params
    if shape < 1.0 or scale < 1.0 or loc < 0 or shape * scale + loc > NL * 0.8:
        return 1e12
    tot = 0.0
    for al in ALLIANCES:
        E = E_by_al[al]
        cols = []
        for j in range(E.shape[0]):
            sh = 0 if offsets is None else offsets.get((al, j), 0)
            K = gamma_kernel(shape, scale, loc, shift=sh, trunc=False)
            cols.append(CG.explained(conv_k, E[j], K, CG.over(inp, al)))
        X = np.stack(cols)
        m = inp.counting[al]
        Xb = _binned(X * m)
        yb = _binned(CG.told(inp, al) * m)
        _, res = nnls(Xb.T, yb.astype(float))
        tot += res ** 2
    return float(tot)


def fit_kernel(inp: Inputs, C: pd.DataFrame, med_lag_guess: int = 80) -> tuple[tuple, dict]:
    """Gamma lag kernel from the whole match (both alliances), evidence = all own_hub launches whose balls could
    be counted; betas per source by NNLS inside the loss.

    In a few matches the search settles on a spike that fits noise in the 0.1 s bins (2026onwin_qm9: a window of 0.27 s,
    which left 79 of 405 balls without a launch, for 2 % less loss than a usual lag). Such a match is fitted again with a
    spread of at least MIN_SPREAD_S; every other match keeps its fit."""
    E_by_al = {}
    for al in ALLIANCES:
        keep = (C.alliance == al).to_numpy() & launch_countable(inp, C.frame.to_numpy(), al, med_lag_guess)
        E_by_al[al] = evidence(inp, C, al, keep)
    least, narrow = MIN_SPREAD_S * cfg.FPS, None

    def search(loss):
        best = None
        for x0 in ((4.0, 15.0, 15.0), (8.0, 10.0, 0.0), (2.5, 25.0, 30.0)):
            r = minimize(loss, np.array(x0), args=(inp, E_by_al), method="Nelder-Mead",
                         options=dict(maxiter=600, xatol=0.05, fatol=0.05))
            if best is None or r.fun < best.fun:
                best = r
        return best

    best = search(kernel_loss)
    spread = float(best.x[0] ** 0.5 * best.x[1])
    if best.fun < 1e12 and spread < least:
        narrow = round(spread / cfg.FPS, 3)
        best = search(lambda q, *a: kernel_loss(q, *a) if q[0] > 0 and q[0] ** 0.5 * q[1] >= least else 1e12)
    params = tuple(float(v) for v in best.x)
    yy = sum(float((_binned(inp.inc[al] * inp.counting[al]) ** 2).sum()) for al in ALLIANCES)
    info = dict(shape=round(params[0], 3), scale_frames=round(params[1], 3), loc_frames=round(params[2], 3),
                loss=round(best.fun, 2), r2_binned=round(1 - best.fun / yy, 4) if yy > 0 else None,      # (no fuel in the whole match)
                **kernel_stats(gamma_kernel(*params)))
    if narrow is not None:   # only then: the spread of the first fit, a spike
        info["refitted_from_spread_s"] = narrow
    return params, dict(fit=info, E_by_al=E_by_al)


def kernel_checks(inp: Inputs, params: tuple, C: pd.DataFrame, E_by_al: dict) -> dict:
    """Does the lag differ by robot or by shooting distance / flight time? Offsets with the pooled kernel."""
    from ... import field_geometry as GEO
    from .shots import HUB_Z

    base = kernel_loss(params, inp, E_by_al)
    out = dict(base_loss=round(base, 2), per_source_offset={}, method=(
        "pooled gamma kernel and NNLS betas; one source's kernel shifted by d frames (-30..30 step 3), others "
        "fixed; best d and the loss reduction it buys (loss = squared error of 0.1 s counter bins)"))
    for al in ALLIANCES:
        for j, s in enumerate(sources(al)):
            if E_by_al[al][j].sum() < 5:
                continue
            res = []
            for d in range(-30, 31, 3):
                res.append((kernel_loss(params, inp, E_by_al, offsets={(al, j): d}), d))
            res.sort()
            out["per_source_offset"][s] = dict(best_offset_s=round(res[0][1] / cfg.FPS, 2),
                                               loss_reduction=round(base - res[0][0], 2),
                                               launches=round(float(E_by_al[al][j].sum()), 1))
    # flight time / distance classes
    L = inp.launches
    if not len(L):
        return out
    disc = L.vz ** 2 - 2 * 9.81 * (HUB_Z - L.launch_z)
    flight = np.where(disc >= 0, (L.vz + np.sqrt(disc.clip(lower=0))) / 9.81, np.nan)
    red = FV.side_of(L) == "red"
    hx, hy = np.where(red, GEO.HUB_RED[0], GEO.HUB_BLUE[0]), np.where(red, GEO.HUB_RED[1], GEO.HUB_BLUE[1])
    dist = np.hypot(L.launch_x - hx, L.launch_y - hy)
    out["flight_time_s_by_slot"] = {s: round(float(np.nanmedian(flight[(L.slot == s).to_numpy()])), 3)
                                    for s in SLOTS if (L.slot == s).sum() >= 5 and np.isfinite(flight[(L.slot == s).to_numpy()]).any()}
    out["hub_distance_m_by_slot"] = {s: round(float(np.nanmedian(dist[(L.slot == s).to_numpy()])), 2)
                                     for s in SLOTS if (L.slot == s).sum() >= 5}
    # near/far split as separate sources: offset of the far class
    far_launch = set(L.index[(dist >= 3.5)])
    Cn = C.copy()
    Cn["far"] = Cn.launch.isin(far_launch)
    E2 = {}
    for al in ALLIANCES:
        keep = (Cn.alliance == al).to_numpy() & launch_countable(inp, Cn.frame.to_numpy(), al, 80)
        near = evidence(inp, Cn, al, keep & ~Cn.far.to_numpy())
        far = evidence(inp, Cn, al, keep & Cn.far.to_numpy())
        E2[al] = np.vstack([near.sum(0), far.sum(0)])
    b2 = kernel_loss(params, inp, E2)
    res = []
    for d in range(-30, 31, 3):
        res.append((kernel_loss(params, inp, E2, offsets={("red", 1): d, ("blue", 1): d}), d))
    res.sort()
    out["far_vs_near"] = dict(definition="far = fitted launch point >= 3.5 m from the hub centre",
                              far_launches=int(len(far_launch)), near_launches=int(len(L) - len(far_launch)),
                              best_far_offset_s=round(res[0][1] / cfg.FPS, 2), loss_reduction=round(b2 - res[0][0], 2))
    if not np.isfinite(flight).any():         # attempts from the own side that never come up to the hub's height (own_zone_rule), or none at all
        out["flight_time_aligned"] = None
        return out
    # flight-time aligned evidence (launch frame + flight time - median flight)
    fl = pd.Series(flight, index=L.index).fillna(np.nanmedian(flight))
    med = float(np.nanmedian(flight))
    Ca = C.copy()
    Ca["frame"] = (Ca.frame + ((fl.reindex(Ca.launch).to_numpy() - med) * cfg.FPS).round()).astype(int).clip(inp.f0, inp.f1)
    E3 = {}
    for al in ALLIANCES:
        keep = (Ca.alliance == al).to_numpy() & launch_countable(inp, Ca.frame.to_numpy(), al, 80)
        E3[al] = evidence(inp, Ca, al, keep)
    out["flight_time_aligned"] = dict(loss=round(kernel_loss(params, inp, E3), 2), loss_plain=round(base, 2),
                                      median_flight_s=round(med, 3))
    return out


# ============================================================================ efficiency
def _em_betas(W: np.ndarray, y: np.ndarray, mask: np.ndarray, prior_w: float = BETA_PRIOR,
              groups: np.ndarray | None = None, iters: int = 300) -> np.ndarray:
    """MAP Poisson mixture weights: y(c) ~ Poisson(sum_g beta_g W_g(c)); W (G, n) already grouped."""
    Wm, ym = W[:, mask], y[mask].astype(float)
    tot_w = Wm.sum(1)
    bbar = ym.sum() / max(tot_w.sum(), 1e-9)
    b = np.full(W.shape[0], bbar)
    for _ in range(iters):
        mu = (b[:, None] * Wm).sum(0)
        ok = mu > 1e-9
        r = np.zeros_like(Wm)
        r[:, ok] = b[:, None] * Wm[:, ok] / mu[ok]
        nb = ((r * ym).sum(1) + prior_w * bbar) / (tot_w + prior_w)
        if np.allclose(nb, b, rtol=1e-6, atol=1e-8):
            b = nb
            break
        b = nb
    return b


def density_bins(E_raw_counts: np.ndarray) -> np.ndarray:
    """Per source and frame: index of the detected-launch-density bin (1 s centred window)."""
    rate = np.stack([np.convolve(e, np.ones(int(cfg.FPS)), "same") for e in E_raw_counts])
    return np.digitize(rate, DENS_EDGES[1:-1])


def betas_for(inp: Inputs, C: pd.DataFrame, K: np.ndarray, al: str, eff: str, med_lag: int,
              fit_mask_extra: np.ndarray | None = None) -> dict:
    """Efficiency multipliers for one alliance. Returns dict(kind, beta (per source) or beta_bin, ...)."""
    S = sources(al)
    keep = (C.alliance == al).to_numpy() & launch_countable(inp, C.frame.to_numpy(), al, med_lag)
    E = evidence(inp, C, al, keep)
    mask = inp.counting[al].copy()
    if fit_mask_extra is not None:
        mask &= fit_mask_extra
    if eff == "none":
        return dict(kind="none", beta={s: 1.0 for s in S})
    if eff == "robot":
        W = conv_k(E, K)
        b = _em_betas(W, inp.inc[al], mask)
        return dict(kind="robot", beta={s: round(float(v), 4) for s, v in zip(S, b)})
    if eff == "density":
        bins = density_bins(E)
        nb = len(DENS_EDGES) - 1
        W = np.zeros((nb, inp.n))
        for k in range(nb):
            W[k] = conv_k((E * (bins == k)).sum(0), K)
        b = _em_betas(W, inp.inc[al], mask)
        return dict(kind="density", beta_bin={f"{DENS_EDGES[k]:g}-{DENS_EDGES[k + 1]:g}/s": round(float(b[k]), 4)
                                              for k in range(nb)}, _b=b)
    raise ValueError(eff)


def weighted_evidence(inp: Inputs, C: pd.DataFrame, al: str, betas: dict) -> np.ndarray:
    E = evidence(inp, C, al)
    if betas["kind"] == "density":
        bins = density_bins(E)
        return E * betas["_b"][bins]
    S = sources(al)
    return E * np.array([betas["beta"][s] for s in S])[:, None]


# ============================================================================ attribution
@dataclass
class Result:
    cfg: Config
    kernel: tuple
    K: np.ndarray
    med_lag: int
    betas: dict
    frac: dict           # al -> (S, n) fractional balls per source at counter frame
    unattr: dict         # al -> (n,) fractional (== integer) unattributed balls
    balls: dict          # al -> DataFrame: c, src, launch_est, p (prob. of the chosen source), solo flag
    cum: dict            # al -> (S+1, n) integer cumulative per source (+ unattributed last)
    W: dict = field(default_factory=dict)    # al -> (S, n) expected counted balls per source at counter frame
    Wt: dict = field(default_factory=dict)   # al -> (S, n) the same weighted by lag (frames): Wt / W = expected lag
    cells: dict = field(default_factory=dict)   # al -> (S, periods, n) W by the period of the launches (counted views only)


def attribute(inp: Inputs, cfg: Config, kparams: tuple, C: pd.DataFrame | None = None) -> Result:
    C = contributions(inp, cfg) if C is None else C
    K = gamma_kernel(*kparams, shift=cfg.lag_shift)
    med_lag = int(np.searchsorted(np.cumsum(K), 0.5))
    Kt = K * np.arange(NL)
    frac, unattr, balls, cum, betas, Wd, Wtd = {}, {}, {}, {}, {}, {}, {}
    caps, cells = inp.extra.get("caps", {}), {}
    seen_als = views["alliances"] if (views := inp.extra.get("views")) else []
    for al in ALLIANCES:
        S = sources(al)
        b = betas_for(inp, C, K, al, cfg.eff, med_lag)
        betas[al] = {k: v for k, v in b.items() if k != "_b"}
        E = weighted_evidence(inp, C, al, b)
        W = CG.explained(conv_k, E, K, CG.over(inp, al))
        Wt = CG.explained(conv_k, E, Kt, CG.over(inp, al))
        Wd[al], Wtd[al] = W, Wt
        Ws = W.sum(0)
        y = inp.inc[al]
        has = Ws > 1e-12
        P = np.zeros_like(W)
        P[:, has] = W[:, has] / Ws[has]
        frac[al] = P * y
        unattr[al] = np.where(has, 0, y).astype(float)
        # integer hand-out
        nS = len(S)
        cf = np.zeros(nS + 1)
        ci = np.zeros(nS + 1, int)
        rows = []
        inc_int = np.zeros((nS + 1, inp.n), int)
        for i in np.flatnonzero(y > 0) if al not in seen_als else ():
            p = np.r_[P[:, i], 0.0] if has[i] else np.r_[np.zeros(nS), 1.0]
            for _ in range(int(y[i])):
                cf += p
                cand = np.flatnonzero(p > 0)
                j = int(cand[np.argmax((cf - ci)[cand])])
                ci[j] += 1
                inc_int[j, i] += 1
                lag = Wt[j, i] / W[j, i] if j < nS and W[j, i] > 0 else med_lag
                rows.append((int(inp.frames[i]), S[j] if j < nS else "unattributed", int(round(inp.frames[i] - lag)),
                             float(p[j]), float(p.max())))
        if al in seen_als:       # the counter's launches: a ball goes to a robot and a period together (_by_period)
            cells[al], rows, inc_int = _by_period(inp, al, E, K, Kt, P, caps, med_lag)
        # Correct only the integer split. A change of source must not move a counter increase or refit its delay.
        if inp.extra.get("human_streams"):
            _split_human(inp, al, C, K, rows, inc_int)
        if al in (thrown := inp.extra.get("throws_seen", {})):
            rows, inc_int = _thrown(inp, S, thrown[al], K, rows, inc_int, CG.over(inp, al))
        _limit_throws(inp, al, C, K, rows, inc_int)
        if inp.extra.get("start_limits"):
            _limit_start(inp, al, rows, inc_int, E, K, cells.get(al))
        balls[al] = pd.DataFrame(rows, columns=["c", "src", "launch_est", "p", "p_max"])
        cum[al] = np.cumsum(inc_int, axis=1)
        assert (cum[al].sum(0) == np.cumsum(y)).all()
    return Result(cfg, kparams, K, med_lag, betas, frac, unattr, balls, cum, Wd, Wtd, cells)


def _human_streams(inp: Inputs) -> dict:
    """Human-labelled flights repeatedly starting inside the field. Look for one robot in that lane
    at the edges of a gap. Its interpolated position can be metres from the scoring attempts."""
    from . import field as G

    t, found = inp.launches, inp.extra.get("found")
    if not found or not {"launch_x", "launch_y", "first_frame"} <= set(t):
        return {}
    result = {}
    for al in ALLIANCES:
        h = t[(t.unassigned_reason == "human_player") & (t.best_slot == f"HP_{al}")]
        x = h.launch_x if al == "blue" else G.FIELD_LENGTH - h.launch_x
        h = h[(x >= 0.8) & (h.first_frame - h.launch_frame <= 0.4 * cfg.FPS)]
        if len(h) < 3:
            continue
        seen = {s: np.flatnonzero(found[s]) for s in AL_SLOTS[al]}
        for r in h.itertuples():
            near = np.hypot(h.launch_x - r.launch_x, h.launch_y - r.launch_y) <= 1.2
            if (near & ((h.launch_frame - r.launch_frame).abs() <= 1.5 * cfg.FPS)).sum() < 3:
                continue
            i = int(r.launch_frame) - inp.f0
            candidates = []
            for s, frames in seen.items():
                j = frames.searchsorted(i)
                ends = frames[max(0, j - 1):j + 1]
                if not len(ends) or s in inp.lowprec:
                    continue
                if any(ends[0] <= gap["frame"] - inp.f0 <= ends[-1] for gap in inp.extra.get("gaps", ())):
                    continue
                dx, dy = (inp.extra["xy"][s][ends] - [r.launch_x, r.launch_y]).T
                dt = np.abs(ends - i) / cfg.FPS
                close = (dt <= 1) & (np.hypot(dx, dy) <= 1.2)
                lane = (np.abs(dy) <= 1.5) & (np.abs(dx) <= 1.2 + 4 * dt)
                if close.any() or (not found[s][i] and len(ends) == 2 and dt.sum() <= 20 and lane.all()):
                    candidates.append(s)
            result[r.Index] = candidates[0] if len(candidates) == 1 else "unattributed"
    return result


def _split_human(inp: Inputs, al: str, C: pd.DataFrame, K: np.ndarray, rows: list, inc: np.ndarray) -> None:
    """Split only human credit, with the original delay and period. Retain genuine throws in a mixed stream."""
    h = C[(C.src == "HP") & (C.alliance == al)]
    dest = h.launch.map(inp.extra["human_streams"])
    if dest.isna().all():
        return
    names = sources(al) + ["unattributed"]
    E = np.zeros_like(inc, dtype=float)
    np.add.at(E, (dest.fillna("HP").map(names.index), h.frame - inp.f0), h.w)
    W = CG.explained(conv_k, E, K, CG.over(inp, al))
    due = np.zeros(len(names))
    for k, (c, s, launch, *_) in enumerate(rows):
        i = c - inp.f0
        if s != "HP" or W[:, i].sum() <= 1e-12:
            continue
        p = W[:, i] / W[:, i].sum()
        due += p
        j = int(np.argmax(np.where(p > 0, due, -np.inf)))
        due[j] -= 1
        if names[j] != "HP":
            inc[names.index("HP"), i] -= 1
            inc[j, i] += 1
            rows[k] = (c, names[j], launch, float(p[j]), float(p.max()))


def _limit_throws(inp: Inputs, al: str, C: pd.DataFrame, K: np.ndarray, rows: list, inc: np.ndarray) -> None:
    """One throw must not explain an entire scoring stream. Allow one missed throw per observation.
    Use the oldest still plausible attempt first so it cannot be spent again after the next increase."""
    h = C[(C.alliance == al) & (C.src == "HP")]
    frames = h.frame[~h.launch.isin(inp.extra.get("human_streams", {}))].to_numpy(int)
    extra = inp.extra.get("throws_seen", {}).get(al)
    if extra is not None:
        frames = np.r_[frames, inp.f0 + np.flatnonzero(extra)]
    frames = np.repeat(np.sort(frames), 2)
    lag = np.flatnonzero(K > 0)
    j = 0
    for k, (c, s, launch, *_) in enumerate(rows):
        if s != "HP":
            continue
        while j < len(frames) and frames[j] < c - lag[-1]:
            j += 1
        if j < len(frames) and frames[j] <= c - lag[0]:
            j += 1
            continue
        inc[-2, c - inp.f0] -= 1
        inc[-1, c - inp.f0] += 1
        rows[k] = (c, "unattributed", launch, 1., 1.)


def _limit_start(inp: Inputs, al: str, rows: list, inc: np.ndarray, E, K, cells) -> None:
    """Reserve the original split first, then share only excess among partners explaining that period."""
    slots = AL_SLOTS[al]
    ends = inp.extra["start_limits"]
    room = {s: START_FUEL for s in slots if s in ends}
    excess = []
    for k, (_, s, launch, *_) in enumerate(rows):
        if s in room and launch < ends[s]:
            if room[s]:
                room[s] -= 1
            else:
                excess.append(k)
    due = np.zeros(3)
    weights = {}
    for k in excess:
        c, s, launch, _, _ = rows[k]
        i = c - inp.f0
        q = next(j for j, (_, _, b) in enumerate(inp.periods) if launch < b)
        if cells is None and q not in weights:
            _, a, b = inp.periods[q]
            keep = (inp.frames >= a) & (inp.frames < b)
            weights[q] = CG.explained(conv_k, E * keep, K, CG.over(inp, al))
        w = (cells[:3, q, i] if cells is not None else weights[q][:3, i]).copy()
        for partner, left in room.items():
            if not left and launch < ends[partner]:
                w[slots.index(partner)] = 0
        inc[slots.index(s), i] -= 1
        if w.sum() <= 1e-12:
            inc[-1, i] += 1
            rows[k] = (c, "unattributed", launch, 1., 1.)
            continue
        p = w / w.sum()
        due += p
        j = int(np.argmax(np.where(w > 0, due, -np.inf)))
        due[j] -= 1
        if slots[j] in room and launch < ends[slots[j]]:
            room[slots[j]] -= 1
        inc[j, i] += 1
        rows[k] = (c, slots[j], launch, float(p[j]), float(p.max()))


def limits(inp: Inputs, est: Result) -> dict:
    """slot -> {period or "total": (balls more than its counted launches, the most it can have scored)} for robots whose
    launches were counted. More fuel than launches: the bar proves that some were missed, and the high goes up with them."""
    views, out = inp.extra.get("views"), {}
    caps = FV.caps(views | dict(alliances=views["alliances"] + views.get("low", [])), inp.periods) if views else {}
    for s, c in caps.items():
        B = est.balls[alliance_of(s)]
        per = pd.Series(period_of_frame(inp, B[B.src == s].launch_est.to_numpy())).value_counts()
        more = {n: max(int(per.get(n, 0)) - c[n][0], 0) for n in c if n != "total"}
        more["total"] = sum(more.values())
        out[s] = {n: (more[n], c[n][1] + more[n]) for n in c}
        if k := moved(inp, B[B.src == s]):      # launched in autonomous, counted in teleop: its room goes with it
            for n, d in ((inp.periods[0][0], -k), (inp.periods[1][0], k)):
                out[s][n] = (more[n], out[s][n][1] + d)
    return out


def _limits_split(inp: Inputs, est: Result) -> dict:
    """limits() of the robots whose fuel is split by their counted launches."""
    return {s: c for s, c in limits(inp, est).items() if alliance_of(s) in inp.extra["views"]["alliances"]}


def _by_period(inp: Inputs, al: str, E: np.ndarray, K: np.ndarray, Kt: np.ndarray, P: np.ndarray, caps: dict, med_lag: int):
    """The integer hand-out for an alliance whose launches were counted (fuel_views.py): each ball goes to a source and the
    period of the launches that explain it, so that "fuel in auto" and "attempts in auto" mean the same balls
    (what the bar counts after the start of teleop leaves auto afterwards, with its attempt: period_of_ball, late_auto).
    Of the pairs whose launches explain the ball the furthest behind its share gets it, first among those with fewer balls
    than counted launches, then among those under the high of their count (in the period and in the match), then among all:
    the bar is exact, so there launches were missed. -> (expected balls (S, periods, n), rows, balls (S + 1, n))"""
    S, y, f = sources(al), inp.inc[al], inp.frames
    names = [p[0] for p in inp.periods]
    at = np.array([names.index(n) for n in period_of_frame(inp, f)])
    W, Wt = np.zeros((len(S), len(names), inp.n)), np.zeros((len(S), len(names), inp.n))
    for q in range(len(names)):
        if (E[:, at == q] > 0).any():
            W[:, q], Wt[:, q] = (CG.explained(conv_k, E * (at == q), k, CG.over(inp, al)) for k in (K, Kt))
    Ws = W.sum((0, 1))
    human = [FV.throws(E[S.index("HP"), at == q].sum()) for q in range(len(names))]
    full = np.array([[caps[s][n] for n in names] for s in S if s != "HP"] + [human])      # (S, periods, 2): count, high
    whole = np.array([caps[s]["total"] for s in S if s != "HP"] + [np.sum(human, 0)])
    cf, ci = np.zeros(W.shape[:2]), np.zeros(W.shape[:2], int)
    # throws seen one by one in the alliance view: a throw is one ball, so people get no more than were seen and, at that rate, missed. Without this
    # one throw took a whole robot's stream that the counter had called passes (2026onnob_qm48)
    one_each = S.index("HP") if al in inp.extra.get("people", {}) else None
    if one_each is not None:
        most = [int(np.ceil(E[one_each, at == q].sum() / FV.THROWS_FOUND - 1e-9)) for q in range(len(names))]
    rows, inc = [], np.zeros((len(S) + 1, inp.n), int)
    for i in np.flatnonzero(y > 0):
        if Ws[i] <= 1e-12:
            inc[len(S), i] = y[i]
            rows += [(int(f[i]), "unattributed", int(f[i] - med_lag), 1.0, 1.0)] * int(y[i])
            continue
        p = W[:, :, i] / Ws[i]
        for _ in range(int(y[i])):
            cf += p
            for level in (0, 1, 2):
                room = p > 0
                if level < 2:
                    room = room & (ci < full[:, :, level]) & (ci.sum(1) < whole[:, level])[:, None]
                if one_each is not None:
                    room[one_each] &= ci[one_each] < most
                if room.any():
                    break
            else:                                                 # no throw is left to explain it, and no robot fired
                inc[len(S), i] += 1
                rows.append((int(f[i]), "unattributed", int(f[i] - med_lag), 1.0, 1.0))
                continue
            j, q = np.unravel_index(int(np.argmax(np.where(room, cf - ci, -np.inf))), p.shape)
            ci[j, q] += 1
            inc[j, i] += 1
            rows.append((int(f[i]), S[j], int(round(f[i] - Wt[j, q, i] / W[j, q, i])), float(P[j, i]), float(P[:, i].max())))
    return W, rows, inc


def _thrown(inp: Inputs, names: list, throws: np.ndarray, K: np.ndarray, rows: list, inc: np.ndarray, over: np.ndarray | None = None) -> tuple[list, np.ndarray]:
    """Fuel that no attempt explains (unattributed) goes to the human player where the counter saw one of its throws in the time that fits (fuel_views.throws_seen).
    All other fuel stays where it is, so no robot gains or loses any."""
    near = CG.explained(lambda t, k: np.convolve(t, k)[:len(t)], np.asarray(throws, float), (K > 0).astype(float), over) > 0.5
    out, inc = [], inc.copy()
    for r in rows:
        i = r[0] - int(inp.frames[0])
        if r[1] == "unattributed" and near[i]:
            inc[len(names), i] -= 1
            inc[names.index("HP"), i] += 1
            r = (r[0], "HP", *r[2:])
        out.append(r)
    return out, inc


def period_of_frame(inp: Inputs, f) -> np.ndarray:
    f = np.asarray(f)
    out = np.full(f.shape, "", dtype=object)
    for name, a, b in inp.periods:
        out[(f >= a) & (f < b)] = name
    out[f < inp.periods[0][1]] = inp.periods[0][0]   # (lag noise) before match start -> auto
    return out


def period_of_ball(inp: Inputs, al: str, launch, i) -> np.ndarray:
    """The period of fuel launched at frame launch and counted at index i of inp.frames: that of its launch, but what the bar counts from the start
    of teleop on is never autonomous (counted_in_teleop). The first teleop period has it then ("" when the bar showed none)."""
    out = period_of_frame(inp, launch)
    late = (getattr(inp, "extra", None) or {}).get("teleop", {}).get(al)
    if late is not None:
        n = inp.periods[1][0]
        out[(out == inp.periods[0][0]) & late[np.asarray(i, int)]] = n if n != "post" else ""
    return out


def cells_of_ball(inp: Inputs, al: str, w: np.ndarray) -> np.ndarray:
    """One robot's est.cells (periods, n), by the launches, with what explains a ball in the period period_of_ball() gives it."""
    late = (getattr(inp, "extra", None) or {}).get("teleop", {}).get(al)
    if late is None:
        return w
    w = w.copy()
    w[1, late] += w[0, late]
    w[0, late] = 0
    return w


def moved(inp: Inputs, B: pd.DataFrame) -> int:
    """Balls of one source that were launched in autonomous and counted in teleop."""
    if not len(B):
        return 0
    auto = inp.periods[0][0]
    return int(((period_of_frame(inp, B.launch_est.to_numpy()) == auto) &
                (period_of_ball(inp, alliance_of(B.src.iloc[0]), B.launch_est.to_numpy(), B.c.to_numpy() - inp.f0) != auto)).sum())


def late_auto(inp: Inputs, est: Result) -> dict:
    """{robot: moved()}"""
    return {s: moved(inp, B[B.src == s]) for al in ALLIANCES for B in [est.balls[al]] for s in AL_SLOTS[al]}


def per_period(inp: Inputs, res: Result) -> pd.DataFrame:
    """Integer balls per alliance x source x period (by estimated launch frame and the frame counted, period_of_ball)."""
    out = []
    names = [p[0] for p in inp.periods]
    for al in ALLIANCES:
        B = res.balls[al].assign(period=lambda d: period_of_ball(inp, al, d.launch_est.to_numpy(), d.c.to_numpy() - inp.f0))
        for src in sources(al) + ["unattributed"]:
            x = B[B.src == src]
            for pn in names:
                out.append((al, src, pn, int((x.period == pn).sum())))
            out.append((al, src, "total", int(len(x))))
    return pd.DataFrame(out, columns=["alliance", "src", "period", "balls"])


# ============================================================================ range
def _boxsum(x: np.ndarray, h: int) -> np.ndarray:
    """Sum of x over frames i-h .. i+h."""
    c = np.r_[0.0, np.cumsum(x, dtype=float)]
    i = np.arange(len(x))
    return c[np.minimum(i + h + 1, len(x))] - c[np.maximum(i - h, 0)]


def range_bounds(inp: Inputs, est: Result, odds: float = RANGE_ODDS, unseen: float = RANGE_UNSEEN) -> dict:
    """Low and high share of every counted ball per robot (method RANGE_METHOD; module docstring, 'Range').

    Returns al -> dict(lo, hi: (3, n) fractional balls per robot at counter frame; lag: (3, n) expected lag in
    frames (launch frame = counter frame - lag); seen: (n,) seen launches per counted ball around each frame, at
    most 1; reach: (3, n) bool, robot within RANGE_REACH_M of its own hub at the launch time)."""
    from ... import field_geometry as GEO

    h = int(round(RANGE_WIN_S * cfg.FPS))
    out = {}
    for al in ALLIANCES:
        W, Wt, y = est.W[al], est.Wt[al], CG.told(inp, al).astype(float)
        Ws = W.sum(0)
        has = Ws > 1e-12
        P = np.zeros_like(W)
        P[:, has] = W[:, has] / Ws[has]
        ysm, nwin = _boxsum(y, h), _boxsum(Ws, h)                 # balls counted / seen launches, per window
        seen = np.where(has, np.minimum(1.0, nwin / np.maximum(ysm, 1e-9)), 0.0)   # no launch in the window: 0
        un = unseen * (1.0 - seen)                                # room for launches nobody saw, in launches
        hub = np.array(GEO.HUB_RED if al == "red" else GEO.HUB_BLUE)
        li = np.maximum(np.arange(inp.n) - est.med_lag, 0)       # index of the launch frame of a ball counted at c
        reach = np.zeros((3, inp.n), bool)
        on_field = np.zeros((3, inp.n), bool)
        for j, s in enumerate(AL_SLOTS[al]):
            d = np.hypot(*(inp.extra["xy"][s][li] - hub).T)      # NaN (no-show slot: no position) compares False
            on_field[j] = np.isfinite(d)
            reach[j] = d <= RANGE_REACH_M
        none = ~reach.any(0)                                      # nobody in reach: any robot on the field may have
        reach[:, none] = on_field[:, none]
        lo, hi, lag = np.zeros((3, inp.n)), np.zeros((3, inp.n)), np.full((3, inp.n), float(est.med_lag))
        for j in range(3):
            a = nwin * P[j]                                       # seen launches in the window: this robot's
            oth = nwin * (1.0 - P[j]) * has                       # ... its partners' and the human player's
            mine = un * reach[j]                                  # unseen launches this robot may have made
            theirs = un * np.delete(reach, j, axis=0).any(0)      # ... or a partner in reach of the hub
            dh = odds * (a + mine) + oth
            dl = a + odds * (oth + theirs)
            hi[j] = y * np.divide(odds * (a + mine), dh, out=np.zeros(inp.n), where=dh > 1e-12)
            lo[j] = y * np.divide(a, dl, out=np.zeros(inp.n), where=dl > 1e-12)
            ok = W[j] > 1e-12
            lag[j, ok] = Wt[j, ok] / W[j, ok]
            end = inp.extra.get("start_limits", {}).get(AL_SLOTS[al][j])
            if end is not None:
                early = np.rint(inp.frames - lag[j]) < end
                hi[j, early] = np.diff(np.minimum(START_FUEL, np.cumsum(hi[j, early])), prepend=0.)
                lo[j] = np.minimum(lo[j], hi[j])
        out[al] = dict(lo=lo, hi=hi, lag=lag, seen=seen, reach=reach)
    return out


def _floor(x) -> int:
    return int(np.floor(float(x) + 1e-6))


def _ceil(x) -> int:
    return int(np.ceil(float(x) - 1e-6))


def range_periods(inp: Inputs, rb: dict, est: Result | None = None) -> dict:
    """(slot, period) -> (low, high) fractional balls, periods by expected launch frame as in per_period(); where the
    launches were counted (est.cells) by the periods of the launches that explain each ball."""
    out = {}
    names = [p[0] for p in inp.periods]
    for al in ALLIANCES:
        for j, s in enumerate(AL_SLOTS[al]):
            lo, hi, lag = rb[al]["lo"][j], rb[al]["hi"][j], rb[al]["lag"][j]
            if est is not None and al in est.cells:
                w = cells_of_ball(inp, al, est.cells[al][j])
                rest = w.sum(0) <= 1e-12                              # no launch of its own explains the ball: the expected one
                per = period_of_ball(inp, al, np.round(inp.frames - lag).astype(int), np.arange(inp.n))
                part = np.where(rest, np.array([per == n for n in names]), w / np.where(rest, 1.0, w.sum(0)))
                for q, pn in enumerate(names):
                    out[(s, pn)] = (float((lo * part[q]).sum()), float((hi * part[q]).sum()))
                out[(s, "total")] = (float(lo.sum()), float(hi.sum()))
                continue
            idx = np.flatnonzero(inp.inc[al] > 0)
            per = period_of_ball(inp, al, np.round(inp.frames[idx] - lag[idx]).astype(int), idx)
            for pn in names:
                m = per == pn
                out[(s, pn)] = (float(lo[idx][m].sum()), float(hi[idx][m].sum()))
            out[(s, "total")] = (float(lo.sum()), float(hi.sum()))
    return out


def range_diagnostics(inp: Inputs, est: Result, rb: dict) -> dict:
    """What the range rests on, per alliance: counted balls, seen own-hub launches and how many carry no robot,
    balls no seen launch explains, and the share of counted balls for which each robot was in reach of its hub."""
    out = {}
    C = contributions(inp, est.cfg)
    for al in ALLIANCES:
        y = inp.inc[al].astype(float)
        tot = float(y.sum())
        c = C[C.alliance == al]
        unexplained = float((y * (1.0 - rb[al]["seen"])).sum())
        out[al] = dict(
            counted_balls=int(tot), seen_hub_launches=round(float(c.w.sum()), 1),
            seen_hub_launches_no_robot=round(float(c[c.split].w.sum()), 1),
            seen_per_counted=round(float(c.w.sum()) / tot, 3) if tot else None,
            balls_not_explained_by_seen_launches=round(unexplained, 1),
            in_reach_of_hub_share={s: round(float((y * rb[al]["reach"][j]).sum() / tot), 3) if tot else None
                                   for j, s in enumerate(AL_SLOTS[al])})
    return out


# ============================================================================ scenarios
def scenario_set(est: Config) -> dict[str, Config]:
    """Best estimate, raw detector rates, and one-at-a-time flips of each assumption (each computed in full)."""
    sh = int(round(LAG_SHIFT * cfg.FPS))
    sc = {"est": est, "a_raw": Config(eff="none", r2b3="real", cand="ignore", lag_shift=0)}
    for e in ("none", "robot", "density"):
        if e != est.eff:
            sc[f"b_eff_{e}"] = Config(e, est.r2b3, est.cand, est.lag_shift, est.hp)
    sc["c_lowprec_" + ("real" if est.r2b3 == "false" else "false")] = Config(
        est.eff, "real" if est.r2b3 == "false" else "false", est.cand, est.lag_shift, est.hp)
    sc["d_cand_" + ("ignore" if est.cand == "split" else "split")] = Config(
        est.eff, est.r2b3, "ignore" if est.cand == "split" else "split", est.lag_shift, est.hp)
    sc["e_lag_short"] = Config(est.eff, est.r2b3, est.cand, est.lag_shift - sh, est.hp)
    sc["e_lag_long"] = Config(est.eff, est.r2b3, est.cand, est.lag_shift + sh, est.hp)
    sc["f_hp_" + ("teleop_robot" if est.hp == "detected" else "detected")] = Config(
        est.eff, est.r2b3, est.cand, est.lag_shift, "teleop_robot" if est.hp == "detected" else "detected")
    return sc


def cross_validate_eff(inp: Inputs, kparams: tuple, conf: Config) -> dict:
    """Blocked CV of the efficiency models on the counter: Poisson deviance of held-out 0.5 s bins."""
    C = contributions(inp, conf)
    K = gamma_kernel(*kparams, shift=conf.lag_shift)
    med = int(np.searchsorted(np.cumsum(K), 0.5))
    block = (np.arange(inp.n) // CV_BLOCK) % CV_FOLDS
    out = {}
    for eff in ("none", "robot", "density"):
        dev = 0.0
        nb = 0
        for k in range(CV_FOLDS):
            for al in ALLIANCES:
                b = betas_for(inp, C, K, al, eff, med, fit_mask_extra=block != k)
                if eff == "none":   # one scale per alliance (the split does not depend on it; the deviance does)
                    E0 = weighted_evidence(inp, C, al, b)
                    W0 = conv_k(E0, K).sum(0)
                    m = inp.counting[al] & (block != k)
                    sc = inp.inc[al][m].sum() / max(W0[m].sum(), 1e-9)
                else:
                    sc = 1.0
                E = weighted_evidence(inp, C, al, b) * sc
                mu = conv_k(E, K).sum(0)
                m = inp.counting[al] & (block == k)
                yb = _binned(np.where(m, inp.inc[al], 0), 15).astype(float)
                mb = _binned(np.where(m, mu, 0), 15)
                use = _binned(m.astype(int), 15) > 0
                yb, mb = yb[use], np.maximum(mb[use], 0.05)
                ll = yb * np.log(np.maximum(yb, 1e-12) / mb)
                dev += float(2 * np.sum(np.where(yb > 0, ll, 0) - (yb - mb)))
                nb += int(use.sum())
        out[eff] = round(dev, 1)
    best = min(out, key=out.get)
    return dict(method=f"{CV_FOLDS}-fold blocked CV ({CV_BLOCK / cfg.FPS:.0f} s blocks interleaved); betas fitted on the "
                       "other folds; Poisson deviance of held-out 0.5 s counter bins where the hub counts "
                       "(lower is better); 'none' gets one scale per alliance",
                deviance=out, best=best)


# ============================================================================ tables
def wasted_flags(inp: Inputs, med_lag: int) -> pd.DataFrame:
    L = inp.launches.copy()
    al = FV.side_of(L)
    cnt = np.zeros(len(L), bool)
    after = np.zeros(len(L), bool)
    for a in ALLIANCES:
        m = (al == a).to_numpy()
        cnt[m] = launch_countable(inp, L.launch_frame[m].to_numpy(), a, med_lag)
        after[m] = L.launch_frame[m].to_numpy() + med_lag > inp.events["match_end"] + BAR_SLACK
    L["countable"] = cnt
    L["after_buzzer"] = after
    L["wasted"] = ~cnt & ~after
    return L


def seconds_shooting(inp: Inputs, slot: str, a: int, b: int) -> float:
    sh = inp.shooting
    x = sh[(sh.slot == slot) & (sh.frame >= a) & (sh.frame < b)]
    return round(float(x.shooting.astype(bool).sum()) / cfg.FPS, 1)


def confidence(slot: str, est: int, low: int, high: int, solo: float, partner: str, coast: float, split: float,
               lowprec: bool, counted: int = 0, seen: bool = True) -> tuple[str, str]:
    """Grade and reason of one robot's estimate from its published range low..high (method GRADE_METHOD; see Grade
    in the module docstring). counted = the alliance's counted balls in the same period; seen = False where no
    assumption credits the robot with any ball (no hub shooting detected)."""
    if est == 0 and not seen:
        return ("-", "no hub shooting detected" + (f"; range 0-{high} allows for launches the software did not see"
                                                    if high > 0 else ""))
    reasons = []
    if lowprec:
        reasons.append("detected hub launches mostly false in hand-labelled clips (defender next to a hub)")
    if solo >= 0.6:
        reasons.append(f"shot alone for {solo:.0%} of its credited balls")
    else:
        reasons.append(f"{1 - solo:.0%} of its credited balls from windows shared with {partner}")
    if coast >= 0.2:
        reasons.append(f"launcher position estimated (coasted) for {coast:.0%} of its launches")
    if split >= 0.2:
        reasons.append(f"{split:.0%} of its evidence is shared ambiguous launches")
    width = high - low
    small = max(GRADE_SMALL * counted, GRADE_MIN_BALLS)
    rel = width / max(est, small)
    if est >= small:
        reasons.append(f"range {low}-{high} is {width} balls wide, {rel:.0%} of the estimate")
    else:
        reasons.append(f"range {low}-{high} is {width} balls wide; a small scorer, so judged against a tenth of "
                       f"the alliance's {counted} balls")
    g = "A" if rel <= GRADE_WIDTH[0] else "B" if rel <= GRADE_WIDTH[1] else "C" if rel <= GRADE_WIDTH[2] else "D"
    if g == "A" and coast >= GRADE_COAST:
        g = "B"
    if lowprec:
        g = "D"
    return g, "; ".join(reasons)


def robot_tables(inp: Inputs, results: dict, med_lag: int, rb: dict | None = None
                 ) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    est = results["est"]
    rb = rb if rb is not None else range_bounds(inp, est)
    rper = range_periods(inp, rb, est)
    pp = {k: per_period(inp, r) for k, r in results.items()}
    names = [p[0] for p in inp.periods] + ["total"]
    bounds = {p[0]: (p[1], p[2]) for p in inp.periods}
    bounds["total"] = (inp.f0, 10 ** 9)
    W = wasted_flags(inp, med_lag)
    Cest = contributions(inp, est.cfg)
    views = inp.extra.get("views")
    seen_als, caps = views["alliances"] if views else [], _limits_split(inp, est)
    few = views.get("few", []) if views else []
    low_als, many = views.get("low", []) if views else [], (views.get("many") or {}) if views else {}
    shared = FR.published(inp, est, rb, caps)[0]      # fuel_range.py: robots whose attempts were counted in their view
    bare, lost = FR.bare(inp, est), LOST.ranges(inp, est, rb)
    n_balls = lambda x: int(round(x.balls.sum())) if "balls" in x else len(x)   # a flight may stand for two balls
    rows, arows = [], []
    for al in ALLIANCES:
        Best = est.balls[al]
        for pn in names:
            a, b = bounds[pn]
            pe = pp["est"]
            tot_al = int(pe[(pe.alliance == al) & (pe.period == pn)].balls.sum())
            for src in sources(al):
                vals = {k: int(v[(v.alliance == al) & (v.src == src) & (v.period == pn)].balls.iloc[0])
                        for k, v in pp.items()}
                e, lo, hi = vals["est"], min(vals.values()), max(vals.values())
                if src == "HP":
                    continue
                L = W[(W.slot == src) & (W.launch_frame >= a) & (W.launch_frame < b)]
                Bp = Best[Best.src == src]
                Bp = Bp[np.isin(period_of_ball(inp, al, Bp.launch_est.to_numpy(), Bp.c.to_numpy() - inp.f0), [pn] if pn != "total" else names)]
                solo = float((Bp.p >= 0.9).mean()) if len(Bp) else 0.0
                # partner sharing: the partner with most posterior mass on this robot's balls
                Pm = est.frac[al]
                S = sources(al)
                j = S.index(src)
                idx = Bp.c.to_numpy() - inp.f0
                share = {S[k]: float(Pm[k, idx].sum()) for k in range(len(S)) if k != j} if len(idx) else {}
                partner = max(share, key=share.get) if share and max(share.values()) > 0 else "-"
                cc = Cest[(Cest.src == src) & (Cest.frame >= a) & (Cest.frame < b)]
                coast = float(cc[cc.coasted].w.sum() / cc.w.sum()) if cc.w.sum() > 0 else 0.0
                split = float(cc[cc.split].w.sum() / cc.w.sum()) if cc.w.sum() > 0 else 0.0
                # published range (RANGE_METHOD): never narrower than the estimate, never above the alliance's balls
                flo, fhi = rper[(src, pn)]
                rlo, rhi = max(0, min(e, _floor(flo))), min(tot_al, max(e, _ceil(fhi)), caps[src][pn][1] if src in caps else tot_al)
                rlo, rhi = shared.get((src, pn), (rlo, rhi))
                rlo, rhi = LOST.widen(e, rlo, rhi, lost.get((src, pn)), tot_al)      # attempts while the tracker had lost it: maybe a partner's
                end = inp.extra.get("start_limits", {}).get(src, a)
                if a < end:
                    # Earlier periods have already spent part of the eight. A period may straddle resupply.
                    spent = int(((Best.src == src) & (Best.launch_est < a)).sum()) if pn != "total" else 0
                    spent -= moved(inp, Best[Best.src == src]) if pn == inp.periods[1][0] else 0
                    later = int(((Best.launch_est >= end) & (Best.launch_est < b)).sum()) if end < b else 0
                    rhi = max(e, min(rhi, START_FUEL - spent + later))
                    rlo = min(rlo, rhi)
                # the grade and its reason follow the published range (GRADE_METHOD); lo, hi (the spread over the
                # named alternative assumptions) only say whether any assumption credits this robot at all
                g, why = confidence(src, e, rlo, rhi, solo, inp.teams.get(partner, partner) if partner != "-" else "-",
                                    coast, split, src in inp.lowprec, counted=tot_al, seen=e + hi > 0)
                if b <= end:
                    why += f". At most {START_FUEL} starting fuel across all periods before possible resupply"
                if (n := int(round(lost.get((src, pn), (0, 0))[0]))) >= LOST_SAID:
                    g = "B" if g == "A" else g
                    why += f"; {n} of its balls were scored while the tracker had lost it and may be a partner's"
                if al in many:
                    g = "B" if g == "A" else g
                    why += f"; {many[al][0]} scoring attempts were counted for {many[al][1]} fuel, which cannot be, so split by the field camera"
                if al in few:
                    g = "B" if g == "A" else g
                    why += "; fewer scoring attempts were seen than balls scored"
                if al in low_als:
                    g = "B" if g == "A" else g
                    why += "; fewer scoring attempts were seen than balls scored, so split by the field camera"
                if al in bare:
                    why += f"; the score bar rose by {bare[al]} while hardly any scoring attempt was seen, so the range is wider"
                rows.append(dict(
                    slot=src, team=inp.teams[src], alliance=al, period=pn,
                    start_frame=a if pn != "total" else inp.periods[0][1],
                    end_frame=min(b, inp.f1 + 1) if pn != "total" else inp.f1 + 1,
                    fuel_est=e, fuel_low=rlo, fuel_high=rhi,
                    alliance_counted=tot_al, share=round(e / tot_al, 3) if tot_al else 0.0,
                    share_low=round(rlo / tot_al, 3) if tot_al else 0.0,
                    share_high=round(rhi / tot_al, 3) if tot_al else 0.0,
                    hub_launches_detected=n_balls(L),
                    hub_launches_shared=round(float(cc[cc.split].w.sum()), 1),
                    wasted_hub_launches=n_balls(L[L.wasted]),
                    after_buzzer_hub_launches=n_balls(L[L.after_buzzer]),
                    seconds_shooting=seconds_shooting(inp, src, a, b),
                    shot_alone_frac=round(solo, 2),
                    coasted_launcher_frac=round(coast, 2),
                    confidence=g, confidence_reason=why, range_method=FR.METHOD if (src, pn) in shared else RANGE_METHOD,
                    grade_method=GRADE_METHOD,
                    **({"launch_source": views.get("source", "alliance_view") if al in seen_als else "field_camera"} if views else {}),
                    **{"_moved": moved(inp, Best[Best.src == src]), "_range_lo": flo, "_range_hi": fhi, "_range_teleop": shared.get((src, "teleop")), "_lost_teleop": lost.get((src, "teleop"))}, **{f"sc_{k}": v for k, v in vals.items()}))
            hp = {k: int(v[(v.alliance == al) & (v.src == "HP") & (v.period == pn)].balls.iloc[0]) for k, v in pp.items()}
            un = {k: int(v[(v.alliance == al) & (v.src == "unattributed") & (v.period == pn)].balls.iloc[0])
                  for k, v in pp.items()}
            rob = tot_al - hp["est"] - un["est"]
            arows.append(dict(alliance=al, period=pn, counter_balls=tot_al, robots_est=rob, human_player=hp["est"],
                              human_player_low=min(hp.values()), human_player_high=max(hp.values()),
                              unattributed=un["est"], unattributed_low=min(un.values()),
                              unattributed_high=max(un.values()),
                              check_sum_ok=bool(rob + hp["est"] + un["est"] == tot_al)))
    return pd.DataFrame(rows), pd.DataFrame(arows), pp


def timelines(inp: Inputs, results: dict, rb: dict | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    est = results["est"]
    rb = rb if rb is not None else range_bounds(inp, est)
    caps = _limits_split(inp, est)
    running = FR.published(inp, est, rb, caps)[1]
    lost = LOST.balls(inp, est, rb)
    meta = inp.tracks_meta.copy()
    meta["fuel_est"] = 0
    meta["fuel_low"] = 0
    meta["fuel_high"] = 0
    out = []
    arows = []
    t = inp.frames / cfg.FPS
    for al in ALLIANCES:
        S = sources(al)
        for j, s in enumerate(S):
            e = est.cum[al][j]
            if s == "HP":
                hp = e
                continue
            # running range (RANGE_METHOD), kept around the estimate and at or below the counter
            lo = np.minimum(e, np.floor(np.cumsum(rb[al]["lo"][j]) + 1e-6).astype(int))
            hi = np.maximum(e, np.ceil(np.cumsum(rb[al]["hi"][j]) - 1e-6).astype(int))
            hi = np.minimum(hi, np.cumsum(inp.inc[al]))
            if s in caps:
                hi = np.minimum(hi, caps[s]["total"][1])
            lo, hi = running.get(s, (lo, hi))
            if al in lost:
                lo, hi = LOST.widen(e, lo, hi, tuple(np.cumsum(x[j]) for x in lost[al]), np.cumsum(inp.inc[al]))
            end = inp.extra.get("start_limits", {}).get(s)
            if end is not None:
                later = np.cumsum(np.where(inp.frames < end, 0, inp.inc[al]))
                hi = np.minimum(hi, START_FUEL + later)
                lo = np.minimum(lo, hi)
            out.append(pd.DataFrame(dict(frame=inp.frames, slot=s, fuel_est=e, fuel_low=lo, fuel_high=hi)))
        un = est.cum[al][len(S)]
        rob = est.cum[al][:3].sum(0)
        arows.append(pd.DataFrame(dict(frame=inp.frames, t=np.round(t, 4), alliance=al,
                                       counter=inp.counter[al].astype(int), robots_est=rob, human_player=hp,
                                       unattributed=un)))
    tl = pd.concat(out)
    m = inp.tracks_meta.merge(tl, on=["frame", "slot"], how="left")
    m["slot"] = pd.Categorical(m.slot, SLOTS, ordered=True)
    m = m.sort_values(["frame", "slot"]).reset_index(drop=True)
    m["slot"] = m.slot.astype(str)
    m["team"] = m.team.astype("Int64")
    at = pd.concat(arows).sort_values(["frame", "alliance"], key=lambda s: s.map({"red": 0, "blue": 1})
                                      if s.name == "alliance" else s).reset_index(drop=True)
    last = inp.extra.get("tracks_last", inp.f1)   # the per-frame files keep the frames of tracks.csv
    m, at = m[m.frame <= last].reset_index(drop=True), at[at.frame <= last].reset_index(drop=True)
    return m[["frame", "t", "slot", "team", "alliance", "fuel_est", "fuel_low", "fuel_high"]], at


def bursts(inp: Inputs, res: Result, gap: int = 60, top: int = 3) -> dict:
    """Each robot's biggest scoring bursts: clusters of credited balls by estimated launch frame (gap > 2 s splits).
    launch_frames span the expected launch frames (they cluster at the detected launches); counter_frames span
    the frames where those balls were counted on the score bar."""
    out = {}
    for al in ALLIANCES:
        B = res.balls[al]
        for s in AL_SLOTS[al]:
            d = B[B.src == s].sort_values("launch_est")
            x, c = d.launch_est.to_numpy(), d.c.to_numpy()
            if not len(x):
                out[s] = []
                continue
            cut = np.flatnonzero(np.diff(x) > gap) + 1
            cl = [(int(g.min()), int(g.max()), int(len(g)), int(cc.min()), int(cc.max()))
                  for g, cc in zip(np.split(x, cut), np.split(c, cut))]
            cl.sort(key=lambda r: -r[2])
            out[s] = [dict(launch_frames=[a, b], counter_frames=[c0, c1], balls=n) for a, b, n, c0, c1 in cl[:top]]
    return out


def teleop_range(inp: Inputs, rf: pd.DataFrame, s: str, caps: dict | None = None) -> tuple[int, int, int]:
    """(estimate, low, high) of a robot's fuel in teleop: the range of the teleop sum, not the sum of per-shift rounded lows and
    highs. caps (_limits_split()): never above the high of its scoring attempts in teleop."""
    x = rf[rf.slot == s].set_index("period")
    names = [p[0] for p in inp.periods if p[0].startswith("shift") or p[0] == "teleop"]
    te, best = x.loc[names], x.loc["total", "_range_teleop"]
    e = int(te.fuel_est.sum())
    lo = max(0, min(e, _floor(te["_range_lo"].sum())))
    hi = min(int(te.alliance_counted.sum()), max(e, _ceil(te["_range_hi"].sum())))
    if isinstance(best, tuple):      # fuel_range.py
        lo, hi = best
    if caps and s in caps:
        top = FV.teleop_high(inp.extra["views"], s, inp.periods, {n: c[0] for n, c in caps[s].items()}) + int(x.loc["total"].get("_moved", 0))
        hi = max(e, min(hi, caps[s]["total"][1], top))
    lo, hi = LOST.widen(e, lo, hi, x.loc["total", "_lost_teleop"], int(te.alliance_counted.sum()))
    if inp.extra.get("start_limits", {}).get(s, 0) >= inp.events["match_end"]:
        hi = min(hi, START_FUEL - int(x.loc["auto", "fuel_est"]))
        lo = min(lo, hi)
    return e, lo, hi


def scouting_summary(inp: Inputs, rf: pd.DataFrame, caps: dict | None = None) -> pd.DataFrame:
    rs = pd.read_csv(out_dir(inp.match_id) / "robot_summary.csv").set_index("slot")
    rows = []
    for s in SLOTS:
        r = rs.loc[s]
        x = rf[rf.slot == s].set_index("period")
        t = x.loc["total"]
        te_e, te_lo, te_hi = teleop_range(inp, rf, s, caps)
        a = x.loc["auto"]
        notes = note_for(s, x, inp, r)
        rows.append(dict(
            team=inp.teams[s], slot=s, alliance=r.alliance,
            distance_m=round(float(r.distance_m), 1), detected_frac=float(r.detected_frac),
            s_red_alliance_zone=r.s_red_alliance_zone, s_red_hub_bump_trench=r.s_red_hub_bump_trench,
            s_neutral_zone=r.s_neutral_zone, s_blue_hub_bump_trench=r.s_blue_hub_bump_trench,
            s_blue_alliance_zone=r.s_blue_alliance_zone, s_outside=r.s_outside,
            seconds_shooting=float(t.seconds_shooting),
            auto_fuel_est=int(a.fuel_est), auto_fuel_low=int(a.fuel_low), auto_fuel_high=int(a.fuel_high),
            teleop_fuel_est=te_e, teleop_fuel_low=te_lo, teleop_fuel_high=te_hi,
            total_fuel_est=int(t.fuel_est), total_fuel_low=int(t.fuel_low), total_fuel_high=int(t.fuel_high),
            share_of_alliance_fuel=float(t.share), share_low=float(t.share_low), share_high=float(t.share_high),
            hub_launches_detected=int(t.hub_launches_detected), wasted_hub_launches=int(t.wasted_hub_launches),
            after_buzzer_hub_launches=int(t.after_buzzer_hub_launches),
            confidence=t.confidence, notes=notes))
        if "absent" in rs.columns:   # only in matches where the no-show rule emptied a slot (track_noshow.py)
            rows[-1]["absent"] = bool(r.absent)
            if r.absent:
                rows[-1]["notes"] = "did not play (no-show rule: robot not on the field); no track, no fuel"
        if "doubtful" in rs.columns:   # only in matches with a possible no-show (track_noshow.py)
            rows[-1]["doubtful"] = bool(r.doubtful)
            if r.doubtful:   # the split is unchanged (it may have played); the site leaves this robot's share out
                rows[-1]["notes"] = ("may not have played (possible no-show: alliance seen with two robots nearly all "
                                     "match, no bumper read of this team); estimate kept for review, not published. "
                                     + rows[-1]["notes"])
        rows[-1]["fuel_range_method"] = t.range_method   # last two columns: how the low and high, and the grade,
        rows[-1]["fuel_grade_method"] = GRADE_METHOD   # were made
    return pd.DataFrame(rows)


NOTES = {}   # filled by run() from the validation (slot -> extra caveat)


def note_for(s: str, x: pd.DataFrame, inp: Inputs, r) -> str:
    t = x.loc["total"]
    parts = []
    if s in inp.lowprec:
        parts.append("mostly pushing/defending; its detected launches are largely balls bouncing off or "
                     "falling out of a hub nearby, so its fuel estimate is near zero and soft")
    else:
        if t.shot_alone_frac < 0.6:
            parts.append(f"{1 - t.shot_alone_frac:.0%} of its balls were scored while a partner was also shooting, "
                         "so they are split by detected-launch ratio")
        if r.detected_frac < 0.75:
            parts.append(f"seen directly only {r.detected_frac:.0%} of the time (hidden behind people), so some "
                         "launches have estimated launcher positions")
    if s in NOTES:
        parts.append(NOTES[s])
    if not parts:
        parts.append(t.confidence_reason)
    return "; ".join(parts)


def summary_md(df: pd.DataFrame, af: pd.DataFrame, rep: dict) -> str:
    lines = [f"# Scouting summary: {rep['match_id']}", "",
             "Fuel = balls counted by the alliance hub counter, split among the robots from detected shots "
             "(estimate, range low-high: how far the split could move given what was seen; the software does not "
             "see every launch; see fuel_report.json, range). Alliance totals are exact (score-bar counter); "
             "per-robot numbers are estimates.", "",
             "| Team | Slot | Dist. ft | Seen % | Shooting s | Auto fuel | Teleop fuel | Total fuel | Share | "
             "Wasted launches | Conf. | Notes |",
             "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for _, r in df.iterrows():
        lines.append(
            f"| {r.team} | {r.slot} | {ft(r.distance_m):.0f} | {r.detected_frac:.0%} | {r.seconds_shooting:.0f} | "
            f"{r.auto_fuel_est} ({r.auto_fuel_low}-{r.auto_fuel_high}) | "
            f"{r.teleop_fuel_est} ({r.teleop_fuel_low}-{r.teleop_fuel_high}) | "
            f"{r.total_fuel_est} ({r.total_fuel_low}-{r.total_fuel_high}) | {r.share_of_alliance_fuel:.0%} | "
            f"{r.wasted_hub_launches} | {r.confidence} | {r.notes} |")
    lines += ["", "Zone seconds over the match (auto + transition + teleop):", "",
              "| Team | red AZ | red band | neutral | blue band | blue AZ |", "|---|---|---|---|---|---|"]
    for _, r in df.iterrows():
        lines.append(f"| {r.team} | {r.s_red_alliance_zone:.0f} | {r.s_red_hub_bump_trench:.0f} | "
                     f"{r.s_neutral_zone:.0f} | {r.s_blue_hub_bump_trench:.0f} | {r.s_blue_alliance_zone:.0f} |")
    lines += ["", "Alliance fuel (counter) = robots + human player + unattributed:", "",
              "| Alliance | Period | Counter | Robots | Human player | Unattributed |", "|---|---|---|---|---|---|"]
    for _, r in af[af.period.isin(["auto", "total"])].iterrows():
        lines.append(f"| {r.alliance} | {r.period} | {r.counter_balls} | {r.robots_est} | {r.human_player} | "
                     f"{r.unattributed} |")
    g = rep.get("bar_vs_official", {})
    if g:
        lines += ["", g.get("note", "")]
    return "\n".join(lines) + "\n"


# ============================================================================ run
def _peak_rss_mb() -> float:
    r = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return round(r / 2 ** 20 if sys.platform == "darwin" else r / 2 ** 10, 1)


def _jd(o):
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating,)):
        return float(o)
    if isinstance(o, np.ndarray):
        return o.tolist()
    if isinstance(o, (np.bool_,)):
        return bool(o)
    return str(o)


def official_fuel(match_id: str) -> dict | None:
    """Results-screen FUEL read by eye, from data/out/<match>/match.json "official" (None when not given)."""
    return cfg.load_match_info(match_id).get("official")


@TM.part("split: inputs")
def run(match_id: str = DEFAULT_MATCH_ID, est: Config | None = None, validate: bool = True) -> dict:
    cfg.use_match(match_id)
    from ...overlay import require_events

    require_events(match_id)   # clear error when the score bar gave no match period
    t0 = time.time()
    NOTES.clear()              # those of the match before, in a process that works on several
    od = out_dir(match_id)
    inp = load_inputs(match_id)
    TM.mark("split: delay and efficiency")
    C0 = contributions(inp, Config(eff="none", r2b3="real", cand="split"))
    kparams, kinfo = fit_kernel(inp, C0)
    K = gamma_kernel(*kparams)
    med_lag = int(np.searchsorted(np.cumsum(K), 0.5))
    views = inp.extra.get("views")
    checks = (kernel_checks(inp, kparams, C0, kinfo["E_by_al"]) if not (views and views["alliances"]) else
              dict(note="not run: the counter of the alliance views stores no flight paths"))
    est = est or Config()
    cv = cross_validate_eff(inp, kparams, est)
    scen = scenario_set(est)
    TM.mark("split: the estimate and its alternatives")
    results = {k: attribute(inp, c, kparams) for k, c in scen.items()}
    TM.mark("split: ranges, tables and report")
    rb = range_bounds(inp, results["est"])
    rf, af, pp = robot_tables(inp, results, med_lag, rb)
    tl, atl = timelines(inp, results, rb)
    # conservation checks
    for al in ALLIANCES:
        a = atl[atl.alliance == al]
        assert (a.robots_est + a.human_player + a.unattributed == a.counter).all()
        r = tl[tl.alliance == al].groupby("frame").fuel_est.sum().to_numpy()
        assert (r == a.robots_est.to_numpy()).all()
    assert af.check_sum_ok.all()
    W = wasted_flags(inp, med_lag)
    rep = dict(
        match_id=match_id, frames=[inp.f0, inp.f1],
        model=__doc__.split("Model (per alliance a")[1].split("Wasted hub launches")[0].strip(),
        parameters=dict(NL=NL, KQ_LO=KQ_LO, KQ_HI=KQ_HI, LAG_SHIFT_s=LAG_SHIFT, BETA_PRIOR=BETA_PRIOR,
                        LOWPREC=LOWPREC, DENS_EDGES=list(DENS_EDGES[:-1]) + ["inf"], CV_BLOCK=CV_BLOCK,
                        CV_FOLDS=CV_FOLDS, BAR_SLACK=BAR_SLACK),
        counting=dict(tail_frames=inp.tail, tail_s=round(inp.tail / cfg.FPS, 2),
                      definition="the hub counts at counter frame c when its arrow is on, or turned off at most "
                                 "tail frames before c (tail = longest delay of a counter increase after an arrow "
                                 "turned off and before it is on again, measured on this match); the bar stops at match end + BAR_SLACK"),
        low_precision_slots=inp.lowprec, start_fuel_limited=sorted(inp.extra.get("start_limits", ())),
        start_fuel_until={s: min(end, inp.events["match_end"]) for s, end in inp.extra.get("start_limits", {}).items()},
        kernel=dict(fit=kinfo["fit"], median_lag_frames=med_lag, checks=checks),
        efficiency=dict(cv=cv),
        estimate_config=est.label(),
        scenarios={k: dict(config=c.label(), betas=results[k].betas,
                           kernel_median_lag_s=round(results[k].med_lag / cfg.FPS, 3)) for k, c in scen.items()},
        scenario_totals={k: {s: int(v[(v.src == s) & (v.period == "total")].balls.sum())
                             for s in SLOTS} | {f"HP_{al}": int(v[(v.src == "HP") & (v.alliance == al) &
                                                                  (v.period == "total")].balls.sum())
                                                for al in ALLIANCES}
                         | {f"unattributed_{al}": int(v[(v.src == "unattributed") & (v.alliance == al) &
                                                        (v.period == "total")].balls.sum()) for al in ALLIANCES}
                         for k, v in pp.items()},
    )
    # sensitivity: how far each robot moves under each alternative
    sens = {}
    for s in SLOTS:
        e = rep["scenario_totals"]["est"][s]
        d = {k: v[s] - e for k, v in rep["scenario_totals"].items() if k != "est"}
        big = max(d, key=lambda k: abs(d[k]))
        sens[s] = dict(est=e, low=e + min(0, min(d.values())), high=e + max(0, max(d.values())),
                       delta_by_scenario=d, biggest_driver=big)
    rep["sensitivity"] = sens
    rep["range"] = dict(
        method=RANGE_METHOD,
        parameters=dict(RANGE_ODDS=RANGE_ODDS, RANGE_UNSEEN=RANGE_UNSEEN, RANGE_WIN_S=RANGE_WIN_S,
                        RANGE_REACH_M=RANGE_REACH_M),
        how="fuel_low / fuel_high of robot_fuel.csv, scouting_summary.csv and fuel_timeline.csv. For every counted "
            "ball: low = the robot's share if each seen launch of the others stood for RANGE_ODDS times as many "
            "counted balls as one of its own and launches nobody saw (up to RANGE_UNSEEN per window, less where "
            "seen launches account for the counted balls) were made by a partner within RANGE_REACH_M of the hub; "
            "high = the reverse. The software does not see every launch. 'sensitivity' (the spread over the "
            "named alternative assumptions) is kept for reference; it is not the published range and no longer "
            "sets the confidence grade.",
        calibration="RANGE_ODDS and RANGE_UNSEEN chosen on one simulated match with exact per-robot truth "
                    "(experiment 40: truth inside the range for 6 of 6 robots, 22 of 27 robot-periods); an "
                    "allowance, not a confidence interval",
        alliances=range_diagnostics(inp, results["est"], rb))
    if any(FR.used(inp, results["est"], al) for al in ALLIANCES):
        rep["range"]["alliance_views"] = FR.about(inp, results["est"])
    rep["grade"] = dict(
        method=GRADE_METHOD,
        parameters=dict(GRADE_WIDTH=list(GRADE_WIDTH), GRADE_SMALL=GRADE_SMALL, GRADE_MIN_BALLS=GRADE_MIN_BALLS,
                        GRADE_COAST=GRADE_COAST),
        how="confidence of robot_fuel.csv and scouting_summary.csv: width of the published range (fuel_high - "
            "fuel_low) as a share of the estimate, or of GRADE_SMALL of the alliance's counted balls where the "
            "estimate is smaller (at least GRADE_MIN_BALLS): A up to GRADE_WIDTH[0], B up to [1], C up to [2], D "
            "wider. A becomes B at GRADE_COAST of launches with an estimated launcher position; D where the "
            "robot's launches failed the hand-label check; '-' where no hub shooting was detected.",
        calibration="thresholds are a judgement, set by looking at 209 robots of 35 real matches and one "
                    "simulated match (experiment 42); the grade says how wide the range is, not how likely the "
                    "estimate is to be right")
    if views is not None:   # FRC_FUEL_FROM_VIEWS (fuel_views.py)
        if views.get("many"):
            rep["attempts_impossible"] = views["many"]
        rep["launch_source"] = dict(method=FV.METHOD, alliances={
            al: views.get("source", "alliance_view") if al in views["alliances"] else "field_camera" for al in ALLIANCES})
        if views.get("still"):                 # video frames in which an alliance camera's picture stood still (view_launches.still)
            rep["alliance_view_still"] = views["still"]
        total = af[af.period == "total"].set_index("alliance").counter_balls
        human = inp.launches[(inp.launches.unassigned_reason == "human_player") & (inp.launches.target == "own_hub")].best_slot
        rep["robot_launches"] = FV.robot_launches(views, inp.periods, inp.teams, scored={
            al: (int(total[al]), int((human == f"HP_{al}").sum())) for al in ALLIANCES},
            fuel={(r.slot, r.period): int(r.fuel_low) for r in rf.itertuples()} | {
                (s, "teleop"): teleop_range(inp, rf, s, _limits_split(inp, results["est"]))[1] for s in SLOTS}, more=limits(inp, results["est"]),
            bar={(r.alliance, r.period): int(r.counter_balls) for r in af.itertuples()}, unseen=FR.beyond(inp, results["est"], rb),
            lost=LOST.attempts(inp), absent=LOST.absent(inp), moved=late_auto(inp, results["est"]))
        rep["launch_frames"] = dict(window=[int(inp.f0), int(inp.f1)], periods=[[n, int(a), int(b)] for n, a, b in inp.periods])
    (od / SS.FILE).unlink(missing_ok=True)      # never the bar of an earlier run
    if bar := inp.extra.get("bar"):
        fm, ov = inp.extra["fm"], bar["ov"].copy()
        k = (ov.index >= inp.f0) & (ov.index <= inp.f1)
        for al in ALLIANCES:                      # the balls where the split has them
            now = pd.Series(inp.counter[al], inp.frames).reindex(ov.index[k])
            if f"{al}_score" in ov:
                ov.loc[k, f"{al}_score"] += now - ov.loc[k, f"{al}_fuel"].ffill().fillna(0).cummax()
            ov.loc[k, f"{al}_fuel"] = now
        to_video = (lambda f: f) if fm.empty else fm.to_v
        SS.write(od, ov, bar["changes"], bar["stretches"], bar["moved"], to_video)
        rep["bar_standstill"] = dict(balls_moved=bar["moved"], stretches=[
            dict(seconds=round((s["to"] - s["from"]) / cfg.FPS, 1), clock=s["clock"], frames=[int(to_video(s["from"])), int(to_video(s["to"]))])
            for s in bar["stretches"]])
    if "gaps" in inp.extra:                       # seconds missing from the recording, and the fuel that came in over them
        to_v = (lambda f: f) if inp.extra["fm"].empty else inp.extra["fm"].to_v
        w = 1 + int(CG.WITH_S * cfg.FPS)
        rep["clock_gaps"] = [{**g, "frame": int(to_v(g["frame"])), "fuel": {al: int(inp.inc[al][max(g["frame"] - inp.f0, 0):][:w].sum()) for al in ALLIANCES}}
                             for g in inp.extra["gaps"]]
    if "bar_fell" in inp.extra:
        to_v = (lambda f: f) if inp.extra["fm"].empty else inp.extra["fm"].to_v
        rep["bar_fell_back"] = {al: {**x, "frame": int(to_v(x["frame"]))} for al, x in inp.extra["bar_fell"].items()}
    if "people" in inp.extra:                     # human players' throws from the alliance view or of both counters: {alliance: [launches.csv's, those used]}
        rep["human_throws_from_view"] = {al: list(v) for al, v in inp.extra["people"].items()}
    if inp.extra.get("views") and (dark := FV.throws_not_shown(match_id)):
        # where the counter saw some of them and fuel went to people for it (_thrown), the sentence is another one
        part = [al for al in dark if al in inp.extra.get("throws_seen", {}) and af[(af.alliance == al) & (af.period == "total")].human_player.iloc[0] > 0]
        if dark := [al for al in dark if al not in part]:
            rep["human_throws_not_shown"] = dark
        if part:
            rep["human_throws_partly_shown"] = part
    if "screen" in inp.extra:
        rep["results_screen"] = inp.extra["screen"]
    rep["bursts"] = bursts(inp, results["est"])
    # unattributed balls: how many and when
    ua = {}
    for al in ALLIANCES:
        B = results["est"].balls[al]
        u = B[B.src == "unattributed"].c.to_numpy()
        cl = []
        if len(u):
            cut = np.flatnonzero(np.diff(u) > 30) + 1
            cl = [dict(counter_frames=[int(g.min()), int(g.max())], balls=int(len(g))) for g in np.split(u, cut)]
        ua[al] = dict(total=int(len(u)), episodes=cl)
    rep["unattributed"] = ua
    rep["human_player"] = {al: dict(
        balls_est=int(af[(af.alliance == al) & (af.period == "total")].human_player.iloc[0]),
        auto=int(af[(af.alliance == al) & (af.period == "auto")].human_player.iloc[0]),
        detected_hp_hub_launches=int(((inp.launches.unassigned_reason == "human_player") &
                                      (inp.launches.best_slot == f"HP_{al}")).sum()),
        how="Human credit uses outpost throws with one missed throw allowed per observation. Repeated releases "
            "inside the field go to a single matching robot or remain unattributed.") for al in ALLIANCES}
    # bar vs official
    off = official_fuel(match_id)
    if off:
        g = {}
        for al in ALLIANCES:
            a = af[(af.alliance == al)].set_index("period")
            k = int(np.searchsorted(inp.frames, inp.events["teleop_start"]))
            bar_auto = int(inp.counter[al][k - 1]) if k else 0      # (0: the recording begins in teleop)
            bar_total = int(inp.counter[al][-1])
            aft = W[(FV.side_of(W) == al) & W.after_buzzer]
            g[al] = dict(bar_total=bar_total, official_total=off[al]["auto"] + off[al]["teleop"],
                         gap=off[al]["auto"] + off[al]["teleop"] - bar_total,
                         bar_auto_at_teleop_start=bar_auto, official_auto=off[al]["auto"],
                         detected_hub_launches_counted_after_buzzer=int(len(aft)),
                         of_which_by_slot=aft.slot.replace("", "unassigned").value_counts().to_dict())
        auto_d = {al: g[al]["official_auto"] - g[al]["bar_auto_at_teleop_start"] for al in ALLIANCES}
        auto_txt = ("Auto matches exactly." if not any(auto_d.values()) else
                    "Auto differs: official minus bar at teleop start " +
                    ", ".join(f"{v:+d} ({al})" for al, v in auto_d.items()) + ".")
        g["note"] = ("The score bar stops counting at the buzzer; the official totals (results screen, read by "
                     f"eye) are higher by {g['red']['gap']} (red) and {g['blue']['gap']} (blue). {auto_txt} "
                     "Hub launches whose balls would be counted after the buzzer (launch + median lag > "
                     f"match end) number {g['red']['detected_hub_launches_counted_after_buzzer']} (red) and "
                     f"{g['blue']['detected_hub_launches_counted_after_buzzer']} (blue): a plausible but unverified "
                     "explanation of the gap. These balls are NOT added to any estimate here.")
        rep["bar_vs_official"] = g
    if validate:
        from .fuel_validate import validate_all

        with TM.part("split: checks"):
            rep["validation"] = validate_all(inp, results, kparams)
        for s, txt in rep["validation"].get("notes", {}).items():
            NOTES[s] = txt
    rf_out = rf.drop(columns=[c for c in rf.columns if c.startswith(("sc_", "_"))])
    ss = scouting_summary(inp, rf, _limits_split(inp, results["est"]))
    TM.mark("picture of the fuel")
    from .fuel_plot import plot_fuel

    plot_fuel(inp, tl, atl, rf, od / "fuel.png")   # in match time (a stall's cut frames are left out)
    fm = inp.extra.get("fm")
    if fm is not None and not fm.empty:   # broadcast stalls: every file written in video frames
        rf_out, tl, atl, rep = to_video_frames(fm, rf_out, tl, atl, rep)
    TM.mark("writing the files")
    rf_out.to_csv(od / "robot_fuel.csv", index=False)
    af.drop(columns=["check_sum_ok"]).to_csv(od / "alliance_fuel.csv", index=False)
    tl.to_csv(od / "fuel_timeline.csv", index=False)
    atl.to_csv(od / "fuel_alliance_timeline.csv", index=False)
    ss.to_csv(od / "scouting_summary.csv", index=False)
    (od / "scouting_summary.md").write_text(summary_md(ss, af, rep))
    rep["runtime_s"] = round(time.time() - t0, 1)
    rep["peak_rss_mb"] = _peak_rss_mb()
    rep["version"] = RESULTS
    (od / "fuel_report.json").write_text(json.dumps(rep, indent=1, default=_jd))
    print(f"fuel: {rep['runtime_s']}s, peak RSS {rep['peak_rss_mb']} MB; est = {est.label()}", flush=True)
    for _, r in ss.iterrows():
        print(f"  {r.slot} {str(r.team):>5}: total {r.total_fuel_est:3d} ({r.total_fuel_low}-{r.total_fuel_high})  "
              f"auto {r.auto_fuel_est} ({r.auto_fuel_low}-{r.auto_fuel_high})  share {r.share_of_alliance_fuel:.0%}  "
              f"conf {r.confidence}", flush=True)
    return rep


def to_video_frames(fm, rf: pd.DataFrame, tl: pd.DataFrame, atl: pd.DataFrame, rep: dict):
    """The model ran on match frames (broadcast stalls, load_inputs): robot_fuel start/end frames, the timelines
    (cut frames added back, each holding the row of the last frame before its cut) and the report's frames back in
    video frames. Totals do not change."""
    from ... import stalls as ST

    rf = rf.copy()
    for c in ("start_frame", "end_frame"):
        rf[c] = fm.to_v(rf[c].to_numpy(np.int64))

    def timeline(df, key):
        df = df.copy()
        df["frame"] = fm.to_v(df.frame.to_numpy(np.int64))
        add = []
        lo, hi = int(df.frame.min()), int(df.frame.max())
        for s, e in fm.cuts:
            if s - 1 < lo or s > hi:
                continue
            src = df[df.frame == s - 1]
            fr = np.arange(s, e)
            r = src.loc[src.index.repeat(len(fr))].reset_index(drop=True)
            r["frame"] = np.tile(fr, len(src))
            add.append(r)
        out = pd.concat([df] + add, ignore_index=True) if add else df
        out["t"] = np.round(out.frame.to_numpy() / cfg.FPS, 4)
        order = np.lexsort((out[key].map(key_order(key)).to_numpy(), out.frame.to_numpy()))
        return out.iloc[order].reset_index(drop=True)

    def key_order(key):
        return {s: i for i, s in enumerate(SLOTS)} if key == "slot" else {"red": 0, "blue": 1}

    tl, atl = timeline(tl, "slot"), timeline(atl, "alliance")
    rep = dict(rep)
    if "start_fuel_until" in rep:
        rep["start_fuel_until"] = {s: int(fm.to_v(f)) for s, f in rep["start_fuel_until"].items()}
    rep["frames_match_time"] = rep.get("frames")
    rep["frames"] = [int(fm.to_v(f)) for f in rep["frames"]]
    for al, u in (rep.get("unattributed") or {}).items():
        for ep in u.get("episodes", []):
            ep["counter_frames"] = [int(fm.to_v(f)) for f in ep["counter_frames"]]
    rep["broadcast_stalls"] = {"rule": ST.RULE, **fm.as_dict(),
                               "how": "the model ran on match frames (cut frames left out, the score bar held at its "
                                      "reading before each cut); frames in the files written are video frames; "
                                      "bursts and kernel figures are in match frames"}
    return rf, tl, atl, rep


OUTPUTS = ["fuel_timeline.csv", "fuel_alliance_timeline.csv", "robot_fuel.csv", "alliance_fuel.csv",
           "scouting_summary.csv", "scouting_summary.md", "fuel_report.json", "fuel.png"]


def load_robot_fuel(match_id: str = DEFAULT_MATCH_ID) -> pd.DataFrame:
    df = pd.read_csv(out_dir(match_id) / "robot_fuel.csv")
    df["team"] = df["team"].astype("Int64")
    return df


def load_fuel_timeline(match_id: str = DEFAULT_MATCH_ID) -> pd.DataFrame:
    df = pd.read_csv(out_dir(match_id) / "fuel_timeline.csv")
    df["team"] = df["team"].astype("Int64")
    return df


def load_alliance_timeline(match_id: str = DEFAULT_MATCH_ID) -> pd.DataFrame:
    return pd.read_csv(out_dir(match_id) / "fuel_alliance_timeline.csv")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--match", default=DEFAULT_MATCH_ID)
    ap.add_argument("--no-validate", action="store_true")
    a = ap.parse_args()
    run(a.match, validate=not a.no_validate)


if __name__ == "__main__":
    main()
