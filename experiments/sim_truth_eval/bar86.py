"""Screen and clock against truth (experiment 86): layout found, match start / auto end / teleop start / match end,
and the bar's timer, scores and fuel counters frame by frame.

Truth: scoring_truth.json "events" (source frames) and "bar" (change lists [source frame, value] of what the drawn
bar shows); the clock from "bar_clock" (in "bar" or at the top of positions_truth.json). Pipeline: overlay.csv
(cleaned columns), overlay_summary.json, match.json "broadcast". Frames compared: video frames 0 .. truth match end
(match time only). A value the pipeline leaves empty where truth has a number counts as unread.

    python bar86.py [sim key ...]  -> tables/bar_events.csv, tables/bar_fields.csv
"""
import numpy as np
import pandas as pd

import lib86 as L


def main():
    ev_rows, f_rows = [], []
    for m in L.matches():
        sc = L.scoring(m)
        pt = L.positions(m)
        n = int(pt["frames"])
        s0 = int(sc["first_source_frame"])
        tev = L.truth_events(sc)
        osum = L.jload(L.OUT / m / "overlay_summary.json")
        mj = L.jload(L.OUT / m / "match.json")
        pev = osum.get("events") or {}
        r = {"match": m, "event": L.MATCHES[m][1], "frames": n, "layout_found": (mj.get("broadcast") or {}).get("bar", "standard split, small bar"),
             "field_y0": (mj.get("broadcast") or {}).get("field_y0", 0)}
        for k in ("match_start", "auto_end", "teleop_start", "match_end"):
            r[f"{k}_truth"] = tev.get(k)
            r[f"{k}_read"] = pev.get(k)
            r[f"{k}_diff_frames"] = None if pev.get(k) is None or tev.get(k) is None else int(pev[k]) - int(tev[k])
        r["match_end_note"] = osum.get("match_end_note")
        r["teams_read_from_bar"] = osum.get("teams_read_from_bar")
        lineup = {al: sorted(int(pt["robots"][s]["team"]) for s in L.SLOTS if pt["robots"][s]["alliance"] == al) for al in ("red", "blue")}
        rb = osum.get("teams_read_from_bar") or {}
        r["bar_teams_same_set_as_truth"] = all(sorted(int(x) for x in (rb.get(al) or []) if x) == lineup[al] for al in ("red", "blue"))
        ov = pd.read_csv(L.OUT / m / "overlay.csv")
        ov = ov.set_index("frame").reindex(range(n))
        end = min(n, tev["match_end"])
        bar = sc["bar"]
        clock = bar.get("bar_clock") or pt.get("bar_clock") or {}
        truth_series = {"red_fuel": bar.get("red_fuel"), "blue_fuel": bar.get("blue_fuel"), "red_score": bar.get("red_score"),
                        "blue_score": bar.get("blue_score"), "timer_s": clock.get("timer_s"),
                        "shift_num": clock.get("shift_num"), "red_arrow": clock.get("red_arrow"), "blue_arrow": clock.get("blue_arrow")}
        for name, steps in truth_series.items():
            if not steps:
                f_rows.append({"match": m, "field": name, "truth": "not in the package"})
                continue
            t = L.steps_to_series(steps, n, s0)[:end]
            p = pd.to_numeric(ov[name].replace({"True": 1, "False": 0, True: 1, False: 0}), errors="coerce").to_numpy(float)[:end]
            has = np.isfinite(t)
            read = np.isfinite(p)
            same = has & read & (p == t)
            wrong = has & read & (p != t)
            d = (p - t)[wrong]
            # how late / early a change is seen: frames where they differ, split into runs
            runs = np.flatnonzero(np.diff(np.r_[0, wrong.astype(int), 0]))
            run_len = (runs[1::2] - runs[::2]) if len(runs) else np.array([])
            f_rows.append({"match": m, "event": L.MATCHES[m][1], "field": name, "frames_with_truth": int(has.sum()),
                           "equal": int(same.sum()), "different": int(wrong.sum()), "unread": int((has & ~read).sum()),
                           "equal_share": round(float(same.sum()) / max(1, int(has.sum())), 5),
                           "largest_abs_difference": float(np.abs(d).max()) if len(d) else 0.0,
                           "runs_of_difference": int(len(run_len)), "longest_run_frames": int(run_len.max()) if len(run_len) else 0,
                           "final_truth": float(t[has][-1]) if has.any() else None,
                           "final_read_same_frame": float(p[np.flatnonzero(has)[-1]]) if has.any() and np.isfinite(p[np.flatnonzero(has)[-1]]) else None,
                           "pipeline_final_summary": (osum.get("final") or {}).get(name)})
        ev_rows.append(r)
    L.TABLES.mkdir(parents=True, exist_ok=True)
    e = pd.DataFrame(ev_rows); f = pd.DataFrame(f_rows)
    e.to_csv(L.TABLES / "bar_events.csv", index=False); f.to_csv(L.TABLES / "bar_fields.csv", index=False)
    pd.set_option("display.width", 250); pd.set_option("display.max_columns", 40)
    print(e.drop(columns=["match_end_note", "teams_read_from_bar", "event"]).to_string())
    print(f.drop(columns=["event"]).to_string())


if __name__ == "__main__":
    main()
