"""fuel.png: per alliance the counter with the robots' cumulative estimates stacked under it, each robot's
cumulative estimate with its low-high band, and per-robot bars of fuel per period with range bars."""
from __future__ import annotations

import numpy as np
import pandas as pd

from ... import config as cfg

SHADE_HEX = {"R1": "#e12828", "R2": "#ff9100", "R3": "#ff46af", "B1": "#1969e1", "B2": "#00b5be", "B3": "#7d3cbe"}
HP_HEX, UN_HEX = "#8a8a8a", "#d0d0d0"


def plot_fuel(inp, tl: pd.DataFrame, atl: pd.DataFrame, rf: pd.DataFrame, path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    from .fuel import AL_SLOTS, ALLIANCES

    fig = plt.figure(figsize=(20, 15), dpi=100)
    gs = fig.add_gridspec(3, 2, width_ratios=[1.35, 1], height_ratios=[1, 1, 0.95], hspace=0.42, wspace=0.22)
    tf = inp.frames / cfg.FPS   # every frame fuel read (to FLIGHT_TAIL_S past the buzzer): the counting background
    t = atl[atl.alliance == ALLIANCES[0]].frame.to_numpy() / cfg.FPS   # the timelines' frames (those of tracks.csv)
    shifts = [(n, a, b) for n, a, b in inp.periods if n != "post"]
    for k, al in enumerate(ALLIANCES):
        a = atl[atl.alliance == al]
        ax = fig.add_subplot(gs[k, 0])
        ax2 = fig.add_subplot(gs[k, 1], sharex=ax)
        # hub counting background
        on = inp.counting[al]
        edges = np.flatnonzero(np.diff(np.r_[0, on.astype(int), 0]))
        for i0, i1 in zip(edges[::2], edges[1::2]):
            for x in (ax, ax2):
                x.axvspan(tf[i0], tf[min(i1, len(tf) - 1)], color="#fff3c4", lw=0, zorder=0)
        for x in (ax, ax2):
            for n, f0, f1 in shifts:
                x.axvline(f0 / cfg.FPS, color="#999999", lw=0.8, ls=":", zorder=1)
            x.axvline(inp.events["match_end"] / cfg.FPS, color="#555555", lw=1.0, ls="--", zorder=1)
            x.grid(axis="y", color="#e6e6e6", lw=0.6)
            x.set_axisbelow(True)
            for s in ("top", "right"):
                x.spines[s].set_visible(False)
        layers, cols, labs = [], [], []
        for s in AL_SLOTS[al]:
            layers.append(tl[tl.slot == s].fuel_est.to_numpy())
            cols.append(SHADE_HEX[s])
            labs.append(f"{s} {inp.teams[s]}")
        layers += [a.human_player.to_numpy(), a.unattributed.to_numpy()]
        cols += [HP_HEX, UN_HEX]
        labs += ["human player", "unattributed"]
        polys = ax.stackplot(t, *layers, colors=cols, labels=labs, edgecolor="white", linewidth=0.6, zorder=2)
        polys[3].set_hatch("//")
        polys[3].set_edgecolor("white")
        ax.plot(t, a.counter, color="#222222", lw=2, label=f"{al} fuel counter (score bar)", zorder=3)
        # direct labels at the right end (centre of each layer)
        cum = np.cumsum([l[-1] for l in layers])
        prev = 0
        for lab, top in zip(labs, cum):
            if top - prev >= 12:
                ax.text(t[-1] - 1.5, (prev + top) / 2, f"{lab}: {int(top - prev)}", va="center", ha="right",
                        fontsize=9.5, color="#222222", bbox=dict(boxstyle="round,pad=0.2", fc="white", ec="none",
                                                                  alpha=0.85), zorder=5)
            prev = top
        ax.set_xlim(t[0], t[-1] + 1)
        ax.set_ylabel("fuel (balls counted)")
        ax.set_title(f"{al.upper()}: counter {int(a.counter.iloc[-1])} = robots (stacked) + human player + "
                     "unattributed; yellow = hub counting", fontsize=12, loc="left", pad=18)
        ax.legend(loc="upper left", fontsize=9, frameon=False)
        for n, f0, f1 in shifts:
            ax.text((f0 + f1) / 2 / cfg.FPS, 1.005, "Auto" if n == "auto" else n.replace("shift", "S"),
                    ha="center", va="bottom", fontsize=9, color="#666666", transform=ax.get_xaxis_transform())
        for s in AL_SLOTS[al]:
            d = tl[tl.slot == s]
            ax2.fill_between(t, d.fuel_low, d.fuel_high, color=SHADE_HEX[s], alpha=0.22, lw=0, zorder=2)
            ax2.plot(t, d.fuel_est, color=SHADE_HEX[s], lw=2, zorder=3, label=f"{s} {inp.teams[s]}")
            ax2.text(t[-1] + 1.0, d.fuel_est.iloc[-1], f"{s} {int(d.fuel_est.iloc[-1])} "
                     f"({int(d.fuel_low.iloc[-1])}-{int(d.fuel_high.iloc[-1])})", va="center", fontsize=9.5)
        ax2.set_title("each robot: estimate (line) and low-high range over the named assumptions (band)",
                      fontsize=11, loc="left", pad=18)
        ax2.legend(loc="upper left", fontsize=9, frameon=False)
        ax2.set_xlabel("video time (s)")
        ax.set_xlabel("video time (s)")
    # bars per period
    pers = ["auto"] + [p[0] for p in inp.periods if p[0].startswith("shift")]
    for k, al in enumerate(ALLIANCES):
        ax = fig.add_subplot(gs[2, k])
        slots = AL_SLOTS[al]
        w = 0.26
        x = np.arange(len(pers))
        for j, s in enumerate(slots):
            d = rf[(rf.slot == s)].set_index("period").reindex(pers)
            e = d.fuel_est.to_numpy(float)
            lo, hi = d.fuel_low.to_numpy(float), d.fuel_high.to_numpy(float)
            ax.bar(x + (j - 1) * w, e, w * 0.92, color=SHADE_HEX[s], label=f"{s} {inp.teams[s]}", zorder=2)
            ax.errorbar(x + (j - 1) * w, e, yerr=[e - lo, hi - e], fmt="none", ecolor="#333333", elinewidth=1,
                        capsize=2.5, zorder=3)
        hub = []
        for n in pers:
            f0, f1 = [(a, b) for nn, a, b in inp.periods if nn == n][0]
            m = (inp.frames >= f0) & (inp.frames < f1)
            hub.append("counting" if inp.arrow[al][m].mean() > 0.5 else "not counting")
        ax.set_xticks(x, [f"{'Auto' if n == 'auto' else n.replace('shift', 'S')}\n{h}" for n, h in zip(pers, hub)],
                      fontsize=9)
        ax.set_ylabel("balls (estimate, range bar)")
        ax.set_title(f"{al.upper()}: fuel per robot per period (by estimated launch time)", fontsize=12, loc="left")
        ax.legend(fontsize=9, frameon=False)
        ax.grid(axis="y", color="#e6e6e6", lw=0.6)
        ax.set_axisbelow(True)
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
    fig.suptitle(f"{inp.match_id}: per-robot fuel estimates (alliance totals exact from the score bar; per-robot "
                 "numbers are estimates)", fontsize=15, y=0.935)
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
