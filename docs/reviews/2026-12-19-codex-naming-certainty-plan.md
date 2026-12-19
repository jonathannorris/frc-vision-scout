> Follow-up from the same outside reviewer (OpenAI Codex CLI, GPT-6.3-Astra, read-only), 19 Dec 2026, asked for its own plan after the owner said the pipeline is too accepting of low-certainty names. It was not shown the main session's plan.
> Checked afterwards by the main Claude session against the code, and found as stated: one team per slot for the whole match in `track.run()`, the 200-point read bonus and 60 s gap limit in `track_milp.py`, and the matcher path's 0.10 acceptance margin emitted as a read of margin 99. The other code claims and all proposed thresholds were not re-checked.

# FRC Vision Scout — trustworthy robot tracking

**I agree with the owner's diagnosis. The most important problem is that the pipeline treats identity as a property of an entire match-long track, even when only a small part of that track has convincing identity evidence.**

I would make it possible to track a robot accurately while temporarily admitting that we don't know which team it belongs to. That would be my first priority, ahead of further model training.

Below, `S/` means `src/frc_vision_scout/`, `E71/` means `data.nosync/work/exp71_combined_identity_20261219/`, and `R` references lines in `docs/architecture/index.html`.

## 1. Where weak identities are accepted today

### Verified in the code

| Stage | Current behaviour | Problem |
|---|---|---|
| Bumper recognition | `summarise()` chooses the best of three alliance numbers. `reads_from_scores()` accepts a score margin ≥10. Minimum detection confidence 0.3, no effective minimum width or overlap exclusion. Pipeline samples every 20th frame. | Relative confidence among three candidates provides no calibrated probability that the number is actually readable. |
| Attaching reads | `reads_to_tracklets()` attaches a read to the nearest detection within 25 pixels, provided alliance probability ≥0.3. One uncontradicted read suffices. | No second-best proximity requirement. A read can attach to the wrong robot in a crowd. |
| Stitching | `solve()` excludes a read-labelled tracklet from other teams and gives its assigned team a 200-point bonus. `candidate_links()` permits gaps up to 60 seconds, subject to physical feasibility. | A mistaken read has enormous influence. A feasible connection can carry identity across considerable uncertainty. |
| Final identity | `assign_identities()` accepts a team if **any** tracklet in its chain carries a read. | One labelled piece can name an entire match. |
| Elimination | An unread robot receives the remaining team when its two partners are named. | Assumes the partners stayed correctly identified throughout. |
| Vote fill | Crops with margin ≥4 and box IoU ≥0.6 vote. The highest-scoring remaining assignment wins. | **Even a tie or zero votes produces names.** |
| Review flags | Flags include two robots with fewer than five reads, elimination/fill, fill margin below five votes, or at least two conflicting automatic reads. | Flags request review but generally leave the names visible. |

Sources: `S/identity.py:100–111,554–588,844–870`; `S/track.py:469–494,705–731`; `S/track_milp.py:31–36,47–77,131–147`; `S/track_identity.py:74–79,122–158,184–269`.

The end-camera attachment is more conservative. `assign()` requires distance ≤max(25 pixels, 0.6 box widths) and the runner-up distance ≥twice the nearest distance plus 15 pixels. `end_reads()` also requires a detected track. Its default reading margin inherits 10. [S/identity_endview.py:181–222; S/identity.py:173–174]

### Matcher-first path

This remains optional. The default identity mode is `reader`.

- `stretches()` breaks at 15 coasted frames or same-alliance box IoU ≥0.05.
- `stretch_scores()` averages accepted crops, **but uses rejected crops if none pass**.
- `joint()` chooses the best complete three-team permutation. Missing references contribute zero similarity.
- `pseudo_reads()` accepts consistent stretch assignments at slot margin ≥0.10 and emits them as reads with nominal margin **99**.
- `decide_match()` bridges missing stretches between matching names without an explicit maximum duration.
- `rule()` invokes the reader for the first ten qualifiers, unnamed robots, insufficient coverage (<50%), disagreement (≥5 seconds **and** ≥10% of answered seconds), suspected absences or failures.

Consequently, a locally wrong stretch can survive an otherwise convincing match.

Sources: `S/identity_match_model.py:207–258`; `S/identity_match.py:58–76,96–130,254–365,478–546`; `S/track_noshow.py:56–57`.

### The decisive issue for overlays

`track.run()` assigns every row its slot’s single team number at `S/track.py:1020`. `render.slot_teams()` and the dashboard export take the most common name per slot. The comparison overlay also reads slot-level team metadata. [S/render.py:131–136,613; S/dashboard_export.py:838–872; experiments/synthetic/data_overlay.py:671–672]

**My judgement:** wrong joins followed by unconditional name propagation are the largest problem. Vote fill is the clearest outright defect, but affects fewer robots.

E71’s latest notes support this. Of 218 disagreement stretches, 206 lacked a confident bumper read inside the stretch, 125 followed a coast of at least half a second, and 142 involved same-alliance swaps. These are disagreements, not independently established errors. [E71/PROGRESS.md:44–50]

## 2. My proposed fix, in priority order

### Priority 1 — Separate position confidence from identity confidence

Keep the existing physical trajectory internally. Add a time-varying identity state.

| State | Proposed evidence | Overlay |
|---|---|---|
| Confirmed | Two independent agreeing strong reads, or strong reader and matcher agreement | Solid team number |
| Probable | One strong read or consistent high-margin appearance evidence | `610?` |
| Unknown | Ambiguous crossing, contradictory evidence, weak fill or missing evidence | `R2` or `?` |
| Lost | Position itself unreliable | Fade or remove marker |

Export `team_at_frame`, `identity_state`, `identity_source`, `seconds_since_evidence`, `position_state` and `gap_duration`. Preserve the existing slot identifier for continuity.

Update both renderers and dashboard export together. Simply blanking some `tracks.csv` names would be defeated by the current majority-name logic.

### Priority 2 — Require reacquisition after risky joins

Start with the project's own validated risk trigger: a partner within 2 m at a join, or a gap ≥0.5 seconds. This caught 35/37 known losses. [docs/identity.md:340–345]

When triggered:

1. Suspend confirmed identity for the involved robots.
2. Keep both possible continuations available.
3. Examine the next 1–3 seconds of separated, clear crops.
4. Require fresh bumper evidence or consistent high-margin matcher evidence before restoring the name.
5. Leave the ambiguous interval unnamed if its path cannot be resolved retrospectively.

For ordinary uninterrupted motion, retain confirmed identity. Initially test downgrading after 10–15 seconds without supporting evidence. Avoid unnecessary blinking on clearly continuous tracks.

### Priority 3 — Finish E71, with stricter acceptance

E71's new validation is encouraging. On 62 owner-judged disagreements, the current reader got 21 right and combined identity got **53 right**. The selection strongly favours cases where a change might help. [E71/PROGRESS.md:53–62]

I would retain its 0.25 matcher margin as a starting point, additionally requiring:

- At least three gate-passing crops spanning one second.
- A genuine reference for the proposed team.
- No fallback to rejected crops for confirmation.
- No automatic confirmation by elimination or vote fill.
- Conflicting strong evidence immediately downgrades identity.

These are proposed thresholds requiring validation. I would avoid globally increasing the bumper margin first, since removing useful reads can make stitching worse.

### Priority 4 — Improve the stitching itself

After measuring the above, replace the blanket 200-point treatment of automatic evidence with graded costs. Preserve genuinely verified manual constraints. Score competing crossing continuations using appearance, motion and subsequent reads.

Use cached crops and concentrate additional matcher inference around risky joins to preserve the 160-second budget.

## 3. How to know it worked

Report these metrics together:

- **Confirmed precision:** fraction of confidently named robot-seconds actually correct.
- **Confirmed coverage:** fraction of robot-seconds carrying a confirmed name.
- Wrong-name seconds per match and longest uninterrupted wrong name.
- Identity switches per crossing and time to reacquire.
- Position error and detection coverage regardless of naming.

My initial target would be **99% confirmed precision with at least 90% coverage**, treated as an aspiration until sufficient independent truth exists.

Tune on half the reviewed matches and freeze thresholds before scoring the remainder. Add randomly sampled ordinary stretches, including where both methods agree. Plot precision against coverage. Use simulation for controlled crossing regressions.

The main failure modes are excessive unnamed time, flickering labels, correlated false confirmations and artificially excellent precision obtained by refusing difficult cases.

## 4. Position tracking deserves separate attention

**I would prioritise long detection gaps over another general detector retrain.**

- **Coasting:** Simulated estimated positions had roughly 2 ft median error and 7–9 ft 90th-percentile error. Stop drawing a precise-looking position through prolonged uncertainty. [R655; S/track.py:128–141,535–600]
- **Track association:** In 19/53 apparently visible misses, a suitable detection already existed. Investigate why the tracker discarded it. [W/exp32_detector_20261214/PLAN.md:59–64]
- **Camera fit:** A consistent displacement affecting several robots suggests calibration. The existing checks rarely catch errors below 2 ft. [R685]
- **Position offset:** Keep the existing 0.15 m correction provisionally. It improved pooled simulated median error from 0.89 to 0.54 ft. Validate it with real manually marked bumper centres before further adjustment. [R682,700; docs/pipeline.md:239–253]

My preferred outcome is an overlay that clearly distinguishes **“we see a robot,” “we know which robot it is,” and “we are estimating where it went.”** Those are three different claims, and the current presentation makes them too easy to confuse.