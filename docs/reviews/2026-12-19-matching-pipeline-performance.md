# Matching and tracking pipeline performance: an outside review, and what was checked

Two rounds: round 1 (19 Dec 2026, experiment 74) first; round 2 (20 Dec 2026, experiment 79) at the end, from
"Round 2: what was checked" on.

> **Where this came from.** The analysis below (from "Matching & Tracking Pipeline Performance Analysis" on) was
> written by an outside model ("Google neon") on 19 Dec 2026, in its own worktree, together with code changes. It is
> kept here as it was written, except that the PC's host name, file paths on it and its software build strings
> are removed. Its numbers and statements are its claims, not measurements of this project. Experiment 74
> (`data/work/exp74_perf_review_20261219/RESULTS.md`) checked each change: only the ones that leave every output
> byte for byte the same were brought into the code (branch `perf/matching-pipeline`), some of them rewritten.
>
> **Confirmed**
> - `iter_frames_selected` (decode only the wanted frames' pixels) gives the same pixels and frame numbers as the old
>   loops: 0 mismatches on 8 matches, every pattern (matcher, reader, end views, identity sheet, appearance),
>   including cmp2026 layouts and a non-zero start. Kept.
> - `build_tracklets`, `prepare_detections` and the array-built `tracks.csv` give the same output; `tracks.csv` and
>   every other tracker output are byte-identical on 48 matches in all three modes. Kept.
> - Batched end-view projection in `identity_endview.assign` and the wanted-frame filtering in
>   `identity_match.pseudo_reads` and the matcher's `plan` give the same results. Kept.
> - The appearance features computed with `step=APP_STEP` equal main's cached features (5 matches).
> - The unit suite passed as stated (227 tests in its worktree).
>
> **Corrected**
> - "Vectorized candidate_links ... identical links and costs": the links are the same, but about 6% of the costs
>   differ in the last bit (up to 7e-15), so HiGHS gets a different model. Replaced by a vectorised version that
>   repeats the same floating-point and BLAS operations, whose costs are bit-identical (48 matches), so the model is
>   the same.
> - The symmetry collapse and the continuous link variables are mathematically sound (largest distance of a
>   continuous link variable from 0 or 1: 4.4e-16), but they change the model, and HiGHS stops within its 1e-4
>   relative gap. `tracks.csv` then differs wherever either solver stopped short of a proven optimum: 5 of 48
>   matches with reads and 2 of 15 matched, every one of them a match where main's own gap was above 0 (or, on one
>   heavily loaded run, where main hit its 300 s time limit). "tracks.csv byte-for-byte identical" held on the
>   matches it was measured on, but is not true in general. Not taken.
> - `smooth_slot`'s closed-form inverse and batched solve are not "exact": positions differ by up to 6e-13 m (887
>   calls, 48 matches). Every gating decision is the same and `tracks.csv` keeps 1 mm, so its output is the same on
>   every match checked; kept with that noted.
> - Matcher: the shared DINOv2 prefix and the GPU-side normalisation are not bit-for-bit. Embeddings differ by up to
>   1.2e-4 and `p_gate` by up to 1.6e-7 (not 0.000000). No decision changed on 15 matches, but the closest crop was
>   2.3e-6 from the gate threshold. Not taken. An exact pipelined version (decode and cut in a thread while the GPU
>   embeds, the same batches and calls) replaces it.
> - The unit tests compare with tolerances, so they could not show whether the changes are exact. The new tests here
>   compare with the old code exactly (or say where they cannot).
>
> **Not taken, small gain**: uncompressed `emb.npz` (about 23 ms a match, +8-9% file size), and the library
> caches (library loading is 0.02-0.3 s a match; the match-store cache had no size bound and was keyed on file
> stat only).
>
> **Could not confirm**: the review's speed figures, which came from a quiet PC. Experiment 74 measured the kept,
> exact versions with other jobs on the PC (load 12-20 on 16 threads), so its figures are lower:
> - Tracker passes are 12-17% faster (noreads 54.8 -> 45.5 s, reads 60.4 -> 52.9 s, matched 73.3 -> 63.1 s a match).
>   The work outside HiGHS drops from about 12 s to 3-4 s a pass. HiGHS itself is unchanged, because the model is
>   unchanged; the review's 3.6-5.3x came mostly from its model changes.
> - The matcher GPU stage takes 16.9 -> 8.7 s a match (review: 17.4 -> 6.2 s).
> - Sparse decode is 1.36x faster (review: 1.63-1.83x).
> - In all, about 30 s is saved per matcher-first match.

---

# Matching & Tracking Pipeline Performance Analysis

**Date:** 2026-12-19  
**Target hardware:** the project's GPU PC: AMD Ryzen 7 9800X3D (16 threads), AMD Radeon RX 9070 XT (16 GB), 15 GiB RAM.  
**Constraint:** Zero quality loss — mathematically exact or bit-for-bit identical outputs.

---

## Executive Summary

Profiling recent GPU PC runs (`exp71` across 129–222 matches and `side_matcher_first.log` across 26 matches) and live sub-stage timings revealed two dominant bottlenecks in the matcher-first and tracking pipeline:

1. **Tracker CPU / MILP (`track_noreads`, `track_matched`, `track`) accounted for ~49% of total stage CPU time** in matcher-first batches, driven primarily by a pure-Python double loop in `track_milp.candidate_links()`, 36× commodity permutation symmetry in `track_milp.solve()` when teams have no reads, ~300k redundant binary link variables, ~30k `np.polyfit()` calls in `build_tracklets()`, and ~60k `np.linalg.inv()` calls (plus dead covariance math) in `smooth_slot()`.
2. **Matcher GPU pass (`identity_match_model.one_match`, 15.0–18.6 s/match)** spent ~41% of its wall time idling the GPU during full-frame `step=1` decoding + cropping (`cap.retrieve()` on 4,921 frames when only 329 are used), ran CPU `to_tensor()` normalization 4× per crop, and executed identical frozen DINOv2-base prefix layers (`embeddings` + first 3–6 encoder blocks) twice per crop across the fine-tuned matcher and frozen gate backbone.

Implementing exact optimizations across 9 source modules delivered:

- **`match` GPU stage (`2026oncmp1_qm5`, 1,702 crops):** **17.38 s → 6.12–6.36 s (2.73–2.84× faster)** — `mean_cos = 1.000000`, `max_abs_diff = 0.000061` (1 fp16 ULP), `p_gate max_abs_diff = 0.000000`, identical `gate_pass` / `stretches` / metadata.
- **`track_noreads` (`2026oncmp1_f1m1`, 2,791 tracklets):** **21.98 s → 4.18 s (5.26× faster)** — MILP dropped **16.0 s → 1.5 s (10.7×)**, `tracks.csv` **byte-for-byte identical**.
- **`track_noreads` (`2026oncmp1_qm5`, 1,615 tracklets):** **11.72 s → 3.23 s (3.63× faster)** — MILP dropped **6.5 s → 0.8 s (8.1×)**, `tracks.csv` **byte-for-byte identical**.
- **`track` with reads (`2026oncmp1_f1m1`, all 6 teams read):** **23.20 s → ~9.4 s (~2.47× faster)** — MILP dropped **17.3 s → 6.6 s**, `tracks.csv` **byte-for-byte identical**.
- **Selective sequential video decode (`step=15` / `step=20` / 60-frame sheet):** **1.63–1.83× faster** with **100% bit-for-bit identical pixels** (even larger on non-standard layouts like `cmp2026` where `layout.normalise()` ran on discarded frames).

---

## 1. Baseline Performance Profile (GPU PC)

### Whole-pipeline stage distribution (`side_matcher_first.log`, 26 matches)

| Stage | Calls | Median | Mean | Total Stage-Seconds | Share of Stage-Seconds |
|---|---:|---:|---:|---:|---:|
| `track_noreads` | 26 | 29.10 s | 29.33 s | 762.5 s | 22.3% |
| `track_matched` | 24 | 28.35 s | 29.25 s | 701.9 s | 20.6% |
| `shots` | 26 | 17.90 s | 20.38 s | 529.9 s | 15.5% |
| `match` (GPU) | 26 | 18.15 s | 19.32 s | 502.3 s | 14.7% |
| `identify` (GPU fallback) | 10 | 35.40 s | 46.78 s | 467.8 s | 13.7% |
| `track` (after reader) | 10 | 16.45 s | 20.03 s | 200.3 s | 5.9% |
| `export` + `fuel` + `precheck` + `figures` + `library` + `rule` + `trim` | 26 | — | ~9.1 s | 205.2 s | 6.0% |

Tracking passes (`track_noreads` + `track_matched` + `track`) consumed **1,664.7 s** out of **3,370 s** total (~49.4%). Across 222 `exp71` `track_noreads` runs, `runtime_s` had median **30.25 s** (mean **31.40 s**, max **81.20 s**, wall max **194.56 s**), with `milp_s` median **21.20 s** (mean **22.90 s**, max **67.90 s**).

### Sub-stage breakdown of `track_noreads` (`2026oncmp1_f1m1`, 2,791 tracklets, 70,357 links)

| Sub-step | Baseline Time | Notes |
|---|---:|---|
| `prepare_detections` | 0.45 s | `d.apply(..., axis=1)` over ~29k rows + scalar `np.hypot` unpacking |
| `build_tracklets` | 1.23 s | ~30k `np.polyfit()` calls on 3–6 points + `O(N^2)` `np.average()` |
| `split_at_events` + `summarise_tracklets` | 0.13 s | Already fast |
| `load_or_compute_features` (cached) | 0.04 s | (On fresh matches, decoded `step=1` instead of `APP_STEP=2`) |
| **`track_milp.candidate_links`** | **9.01 s** | Nested Python loop over ~1.2M `(a, b)` pairs + per-pair `_sig_along` |
| `track_milp.coincident_pairs` | 0.28 s | Already reasonably fast |
| MILP matrix build | 0.51 s | Per-variable `tl_i.loc[i]` pandas lookups + Python append loops |
| **HiGHS `milp()` solve** | **5.60 s** | 224,541 binary vars with 3! × 3! = 36× symmetry |
| `smooth_slot` (pass 1) | 1.03 s | 6 × 5,000-frame Python loops calling `np.linalg.inv` (2×2 and 4×4) |
| `smooth_slot` (constraint passes) | 1.55 s | Re-smoothing coasted constraint violations + dead `Ps` RTS matmuls |
| DataFrame construction + CSV + `verify` | ~3.5 s | 30k `dict(...)` allocations + pandas `DataFrame(rows)` |

### Sub-stage breakdown of `match` GPU stage (`exp71`, 129 matches, median 1,600 crops)

| Sub-step | Median | Mean | Max | Bottleneck |
|---|---:|---:|---:|---|
| `load` | 0.015 s | 0.017 s | 0.057 s | — |
| `plan` | 0.530 s | 0.571 s | 1.493 s | Grouped all 4,900 frames of `tracks.csv` & `detections.csv` instead of 329 wanted frames |
| `decode` | 4.609 s | 5.039 s | 14.132 s | `iter_frames(step=1)` ran `cap.retrieve()` on all ~4,921 frames (14/15 discarded), blocking GPU |
| `cut` | 1.217 s | 1.301 s | 2.656 s | 1,600+ pandas DataFrame slices in `others_of()` + serial JPEG/crop blocking GPU |
| `embed` (DINOv2 fine-tuned) | 4.159 s | 4.266 s | 7.736 s | CPU `to_tensor` (2× per crop) + float32 PCIe upload + full 12-layer backbone |
| `gate_features` (DINOv2 frozen) | 4.170 s | 4.265 s | 7.837 s | Repeated CPU `to_tensor` (another 2× per crop) + repeated frozen prefix layers |
| `gate` + `stretches` | 0.042 s | 0.048 s | 0.121 s | — |
| **Sum timed (+ file writes)** | **15.03 s** | **15.51 s** | **~27.8 s** | `savez_compressed` spent CPU trying to zlib-compress random float16 mantissas |

---

## 2. Zero-Quality-Loss Optimizations Implemented

### A. Selective Sequential Video Frame Retrieval

- **Files:** `src/frc_vision_scout/video.py`, `src/frc_vision_scout/identity_match_model.py`, `src/frc_vision_scout/identity.py`, `src/frc_vision_scout/identity_endview.py`, `src/frc_vision_scout/track_appearance.py`
- **Change:** Added `video.iter_frames_selected(match_id, frames, start=..., stop=...)` backed by a `want` filter in `_iter_raw()`. It still calls `cap.grab()` sequentially on every file frame (avoiding codec keyframe-seek drift, so decoded pixels are **100% bit-for-bit identical** to `iter_frames()`), and only invokes `cap.retrieve()` (YUV→BGR conversion + 6 MB frame copy) and `layout.normalise()` (canvas copy + 17 resizes on non-standard layouts like `cmp2026`) on frames in `want`.
- **Callers updated:**
  - `identity_match_model.one_match()` — skips 14/15 (93.3%) of retrieves/normalises (`rate=2.0`).
  - `identity.cut_crops()` — skips 19/20 (95.0%) of retrieves/normalises (`step=20`).
  - `identity_endview.detect_and_pose()` — skips ~89.5% of retrieves/normalises (`step=10` + 24 pose frames).
  - `track_appearance.grab_frames()` — skips ~98.8% of retrieves/normalises (~60 frames for `identity_sheet.png`).
  - `track_appearance.load_or_compute_features()` — passes `step=APP_STEP` (= 2), skipping 50% of retrieves/normalises.

### B. Tracker MILP Vectorization & Exact Reformulation (`src/frc_vision_scout/track_milp.py`)

1. **Vectorized `candidate_links()`:** Replaced the nested Python loop (`~1.2M` iterations calling `_sig_along`) with slice-vectorized NumPy arithmetic per source tracklet and vectorized top-`K_LINKS` outgoing/incoming selection (`_keep_top_k_per_key`). Reduces `candidate_links` from **9.01 s → <0.1 s** (~100×) with identical links and costs.
2. **Exact Symmetry Collapse for Interchangeable Commodities (`_commodity_groups()`):**
   - Two commodities in the same alliance are mathematically interchangeable if neither has any bumper read (`team not in read_team.values()`) and both have identical `app_cost` on every eligible tracklet (true for all 3 teams per alliance in `track_noreads`, and for any pair of unread teams in `track`).
   - Collapsing `m` interchangeable commodities into one `m`-unit binary flow (`sum_i s[i,g] = m`, `sum_i e[i,g] = m`, `u[i,g], l[a,b,g] ∈ {0, 1}`) cuts variables by up to 3× and eliminates `3! × 3! = 36×` branch-and-bound symmetry.
   - Because every link satisfies `f0[b] >= f1[a] + 1 > f0[a]`, the graph is strictly a DAG and `u[i,g] <= 1` ensures every active node has in-degree = out-degree = 1, yielding a **unique exact decomposition** into `m` vertex-disjoint chains.
3. **Exact Continuous Link Relaxation for Single-Unit (`cap == 1`) DAG Flows:**
   - **Theorem:** For any `cap == 1` commodity on a strictly forward DAG (`f0[a] < f0[b]`), if node variables `u[i,g], s[i,g], e[i,g] ∈ {0, 1}` satisfy flow conservation `u = s + sum_in(l) = e + sum_out(l)` with `sum(s) = sum(e) = 1`, then every continuous link variable `l[a,b,g] ∈ [0, 1]` is uniquely forced to `{0, 1}` (by induction on topological order of `f0`, at most one active chain tip exists at any time, and each subsequent active node requires total incoming flow `1.0`).
   - Marking `l` continuous for `cap == 1` reduces integer variables in `track` (all 6 teams read) from **304,402 → 11,659 (~26× fewer integer variables)** with **`0.00e+00` maximum integrality deviation** and identical optimal paths.
4. **Fast Sparse Matrix Construction:** Pre-extracted `f0, f1, sumc, nseed` NumPy arrays (replacing 15k pandas `tl_i.loc[i]` lookups) and used bulk `list.extend` for COO triples.

### C. Tracker CPU Hot Paths (`src/frc_vision_scout/track.py`)

- **`prepare_detections()`:** Replaced `d.apply(lambda r: (r.cu, r.cv) in hot_n, axis=1)` with a fast `np.fromiter` set lookup; replaced tuple-unpacked `np.hypot(*(P[i]-P[k]))` in duplicate merge with scalar `math.hypot`.
- **`build_tracklets()`:** Replaced ~30,000 `np.polyfit(fr, p, 1)[0]` calls on 3–6 points with exact closed-form OLS slope; maintained `O(1)` running weighted `p_red` sums `(tr_wsum, tr_wpr)` instead of `O(N^2)` `np.average()` per frame; vectorized per-frame distance/gate checks.
- **`smooth_slot()`:**
  - Exploited `H = [I_2, 0]` directly (`x[:2]`, `P[:2, :2]`, `P[:, :2]`, `P - Kg @ P[:2, :]`).
  - Replaced 2×2 `np.linalg.inv` with exact closed-form 2×2 inverse.
  - Preallocated `(n, 4)` and `(n, 4, 4)` arrays and precomputed `Q_gap`, `Q_stop`, `FmT`, `FsT`.
  - Removed dead RTS covariance matrix update `Ps` (computed 5,000× per slot and never used).
  - Replaced 5,000 Python `np.linalg.inv(Pp)` calls in the RTS backward pass with a single batched LAPACK `np.linalg.solve` over `(n-1, 4, 4)`.
- **Output assembly:** Pre-extracted `d.cxx/cxy/cyy/x0/y0/x1/y1/conf` NumPy arrays and built `tracks.csv` per slot from NumPy arrays via `pd.concat` instead of 30k Python `dict` allocations.

### D. Matcher GPU Pipeline, Library Store, and End-View Assignment

- **Shared DINOv2 Frozen Prefix (`src/frc_vision_scout/identity_match_model.py`):**
  - At model load (`_shared_dinov2_prefix`), dynamically checks parameter and buffer equality (`torch.equal`) between the fine-tuned matcher `M.m` and frozen gate backbone `M.fz`. On `v2_a` (`freeze_blocks=3`), `embeddings` + layers `0..2` are bit-for-bit identical (and layers `0..5` on `freeze_blocks=6` models).
  - `_embed_and_gate_batch()` runs the shared prefix **once** per batch, then branches into `M.m`'s remaining layers + head and `M.fz`'s remaining layers — bit-for-bit identical activations with zero redundant prefix compute.
- **Single GPU Preprocessing + Streaming Producer/Consumer Pipeline (`identity_match_model.py`):**
  - Moves BGR→RGB flip, `float32 / 255`, `(x - MEAN) / STD`, and HWC→CHW onto the GPU once per batch (4× less PCIe transfer, shared by both models). Keeps exact `cv2.resize` on both original and flipped crops (since OpenCV bicubic fixed-point rounding differs by up to 1 uint8 LSB between `resize(flip(x))` and `flip(resize(x))`).
  - Runs selective decode + `cut()` + `jpeg()` + `_resize_pair_uint8()` in a background producer thread feeding a bounded queue (`maxsize=2`) directly into `_embed_and_gate_batch()`, overlapping CPU/decode work with GPU execution.
  - Filters `tracks.csv` and `detections.csv` to the ~329 wanted frames *before* `groupby("frame")` (cutting `plan` from 0.71 s → 0.08 s) and pre-extracts NumPy boxes for `others_of()`.
  - Uses uncompressed `np.savez` for float16 `emb.npz` (float16 mantissas are incompressible, avoiding wasted zlib CPU; `np.load` reads identically).
- **Library Caching & Indexing (`src/frc_vision_scout/identity_library.py`):**
  - Added in-process caches for the base library and per-match store files keyed by `(resolved_path, st_ino, st_mtime_ns, st_size)` with explicit invalidation in `Store.write()`, turning `O(N^2)` event-wide disk reads into `O(N)`.
  - Pre-indexed allowed base embeddings by `(team, alliance)` and `team` for `O(1)` `base()` lookups.
- **Matcher `pseudo_reads` (`src/frc_vision_scout/identity_match.py`):** Filtered `det` to needed frames and stored NumPy arrays instead of grouping all 4,900 frames and slicing DataFrames per crop.
- **End-View Projection Batching (`src/frc_vision_scout/identity_endview.py`):** Batched `cv2.projectPoints()` once per valid end-camera view (2 calls total) instead of once per crop (~1,700 calls).

---

## 3. Measured GPU PC A/B Results & Equivalence Verification

All benchmarks ran on the GPU PC against unmodified `main`:

| Benchmark | Baseline | Optimized | Speedup | Equivalence Verification |
|---|---:|---:|---:|---|
| **`match` GPU stage** (`2026oncmp1_qm5`, RX 9070 XT, 1,702 crops, `v2_a` `shared_layers=3`) | **17.38 s** (`plan` 0.71s, `dec` 5.01s, `cut` 1.39s, `emb` 5.46s, `gate_f` 4.66s) | **6.12–6.36 s** (`plan` 0.08s, `pipe_wall` 5.91s, `emb+gate_f` 5.09s) | **2.73–2.84×** | `mean_cos = 1.000000`, `min_cos = 0.999853`, `emb max_abs_diff = 0.000061` (1 fp16 ULP), `p_gate max_abs_diff = 0.000000`, `gate_pass` / `stretches` / `stretch_frames` / all metadata **100% identical** |
| **`track_noreads`** (`2026oncmp1_f1m1`, 2,791 tracklets) | **21.98 s** (MILP 16.0 s, 224,541 vars) | **4.18 s** (MILP 1.5 s, 74,847 vars) | **5.26×** | `tracks.csv` **byte-for-byte identical**, `max_xy = 0.000000 m`, objective `-18705.77` == `-18705.77` |
| **`track_noreads`** (`2026oncmp1_qm5`, 1,615 tracklets) | **11.72 s** (MILP 6.5 s, 128,736 vars) | **3.23 s** (MILP 0.8 s, 42,912 vars) | **3.63×** | `tracks.csv` **byte-for-byte identical**, `max_xy = 0.000000 m`, objective `-22433.60` == `-22433.60` |
| **`track` w/ reads** (`2026oncmp1_f1m1`, all 6 teams read) | **23.20 s** (MILP 17.3 s, 304,402 int vars) | **~9.4 s** (MILP 6.6 s, 11,659 int vars) | **~2.47×** | `tracks.csv` **byte-for-byte identical**, `0.00e+00` integrality deviation, objective `-42173.92` == `-42173.92` |
| **`track` w/ reads** (`2026oncmp1_qm5`, 2 unread teams on 1 alliance) | **11.97 s** (MILP 6.6 s, 149,774 int vars) | **~5.9 s** (MILP 2.5 s, 6,249 int vars) | **~2.0×** | `tracks.csv` **byte-for-byte identical**, `0.00e+00` integrality deviation, objective `-32098.96` == `-32098.96` |
| **Video decode: matcher** (`step=15`, 329 frames) | **3.63 s** | **2.02 s** | **1.79×** | 100% bit-for-bit identical pixels |
| **Video decode: reader** (`step=20`, 247 frames) | **3.28 s** | **2.02 s** | **1.63×** | 100% bit-for-bit identical pixels |
| **Video decode: `identity_sheet`** (61 frames) | **4.39 s** | **2.39 s** | **1.83×** | 100% bit-for-bit identical pixels |

### Expected impact on matcher-first event throughput

On a typical non-fallback matcher-first match (`track_noreads` + `match` + `track_matched`):
- **CPU tracker time per match:** ~57.5 s (`29.1 s + 28.4 s`) → **~14–16 s** (~42 s saved per match).
- **GPU `match` time per match:** ~18.2 s → **~6.2 s** (~12 s saved per match, nearly 3× higher GPU matcher throughput).

### Unit Test Verification

- Added `tests/test_matching_perf.py` covering `iter_frames_selected`, vectorized `candidate_links`, symmetry-collapsed MILP, batched `smooth_slot`, batched `identity_endview.assign`, and `identity_match_model` shared-prefix + GPU uint8 preprocessing.
- Full repository unit test suite: **227 passed, 0 failed**.

---

## 4. Modified Files

- `src/frc_vision_scout/video.py` — `iter_frames_selected()` and `want` support in `_iter_raw()`.
- `src/frc_vision_scout/track_milp.py` — vectorized `candidate_links()`, `_commodity_groups()` symmetry collapse, continuous `l` for `cap == 1`, fast COO assembly.
- `src/frc_vision_scout/track.py` — fast `prepare_detections()`, closed-form OLS + running `p_red` in `build_tracklets()`, closed-form 2×2 + batched RTS in `smooth_slot()`, vectorized `tracks.csv` assembly.
- `src/frc_vision_scout/track_appearance.py` — `step=APP_STEP` in `load_or_compute_features()`, `iter_frames_selected()` in `grab_frames()`.
- `src/frc_vision_scout/identity_match_model.py` — `_shared_dinov2_prefix()`, GPU uint8 normalization, streaming producer/consumer decode+crop+GPU pipeline, wanted-frame filtering in `plan`, uncompressed `emb.npz`.
- `src/frc_vision_scout/identity_match.py` — wanted-frame filtering & NumPy arrays in `pseudo_reads()`.
- `src/frc_vision_scout/identity_library.py` — inode/mtime-keyed caching for base & per-match store files, pre-indexed base prototype lookups.
- `src/frc_vision_scout/identity.py` — `iter_frames_selected()` in `cut_crops()`.
- `src/frc_vision_scout/identity_endview.py` — `iter_frames_selected()` in `detect_and_pose()`, batched `project()` in `assign()`.
- `tests/test_matching_perf.py` — unit equivalence tests for all new fast paths.

---

## 5. Operational Notes & Potential Next Steps

1. **Enable `FRC_BATCH_PRETRACK_CPU=1` on the GPU PC:** Recent batch runs (`side_matcher_first.log`) had this unset. Experiment 37 already confirmed it cuts batch wall time by ~17% with no extra RAM usage whenever the bumper-number reader runs with end views.
2. **Tracklet/link reuse across matcher-first passes (`track_noreads` → `track_matched` → `track`):** Now that `track_noreads` is ~4 s and `candidate_links` is <0.1 s, caching prepared detections, tracklets, and `coincident_pairs` between passes would shave another ~1–2 s off each subsequent tracker pass if desired.
3. **Reader (`identify`) optimization headroom:** When the fallback bumper-number reader runs, TrOCR-large inference (~27 s main + ~24 s end views) remains the single largest GPU cost. Because `FRC_IDENTITY_FAST=1`, `FRC_IDENTITY_MERGE_ADAPTER=1`, `FRC_IDENTITY_STEP=20`, and `FRC_IDENTITY_END_TIED=1` are already enabled by default, further exact speedups there would mainly come from GPU-side crop resizing/normalization (replacing PIL in `Reader.pixels()` if CPU preprocessing ever bottlenecks) or tuning `FRC_IDENTITY_BATCH` above 48 on the RX 9070 XT.

---

# Round 2: what was checked

> **Where this came from.** The section after this block ("Round 2 Follow-Up") was written by the same outside model
> on 20 Dec 2026, in its own worktree on top of `b74af62`, together with code changes. It is kept as it was written;
> it named no host, path or build string. Its numbers and statements are its claims. Experiment 79
> (`data/work/exp79_matching_round2_20261220/RESULTS.md`) checked each of its five changes on whole matches against
> main on the GPU PC, with other jobs running there (a second experiment from about 12:38). All checks, proof
> reading and judgements were made by a Claude agent; none was checked by a person.
>
> **Confirmed**
> - Matcher stage `one_match` (shared frozen DINOv2 prefix, 3-stage pipeline): `crops.csv.gz`, `emb.npz` (every
>   array equal) and `stretch_frames.csv.gz` identical on 17 of 17 matches (11 events, cmp2026 layout, 60 fps AV1 and
>   H.264, 59.94 fps, every match starting after frame 0), in 3 rounds. Kept. Peak RSS +250-300 MB, as stated.
> - `cut_match` decoding only its frames: 26,963 crops identical by bytes, shape and dtype on 17 of 17. Kept.
> - `matcher_reads` frame filtering: the same 70,013 reads on 64 of 64 combined-naming matches. Kept.
> - Identify (one decode for main-view crops and end views, 2-thread tags, cached decoder inputs,
>   `inference_mode`): `auto_reads.json`, `auto_read_scores.csv`, `window_scores.npz`, `end_pose.json`,
>   `end_scores.npz` and the pretrack's tracks identical on every run: 24 identify runs a side, end views on and off,
>   `split` both ways, pretrack always and auto. Kept (but see Corrected).
> - The solver's mathematics holds for this model (checked by reading the code): the network part (s, e, l) is
>   totally unimodular once u is fixed, the collapse of interchangeable unread robots is exact (chains split in one
>   way under u <= 1), and reduced-cost fixing is exact against a valid lower bound. The LP was 0/1 and proven
>   optimal on 363 of 401 solves, and every one of those gave main's tracks.
>
> **Corrected**
> - End views: "bit-identical" is not quite so. `end_crops.csv` and `end_scored.csv.gz` differ on most rows: the
>   box corners by one float32 step (up to 2.4e-4 px) and `conf` by up to 3.7e-6 (the text said ~7e-7, boxes
>   identical). Main's own `conf` varies that much from run to run (two main runs: up to 3.3e-6 on 75% of rows,
>   boxes identical); the one-step box shift is from running the end-view detector before the reader. Reads, ties
>   and scores are the same. Downstream nothing changes: the final tracker outputs (`tracks.csv`, identities,
>   reports) are identical on 34 of 34 final passes, 10 of them with the views tracker, which reads these scores.
> - "Exact zero-gap global optimum ... `tracks.csv` byte-identical 9 / 10": the reduced-cost core does prove
>   optima, but where HiGHS had stopped within its 1e-4 gap the tracks then differ from main's: 8 of 97 matches in
>   the final pass with reads, 1 of 64 with combined naming, 2 of 32 with the views tracker (none with no reads),
>   every one with a better objective (by 0.03-5.2 out of about 32,000-41,000). Those differences are not better
>   tracking: on the one differing combined match unseen time grew (240.43 -> 240.77 s), and one agent-judged moment
>   (experiment 76) went from right to wrong, none the other way. So only the LP certificate is the default; the core
>   is opt-in (`FRC_MILP_FAST=core`). The solver code was rewritten so that `FRC_MILP_FAST=0` is main's code path
>   exactly and anything not proven falls back to main's model with main's settings and full time limit.
>
> **Not taken**: the reduced-cost core as default (above); the outside fallback through a collapsed model with
> continuous s, e, l (replaced by main's own model).
>
> **Could not confirm**: the speed figures, which came from a quieter PC. Measured here with other jobs running
> (load 5-13 on 16 threads):
> - Matcher stage 7.74 -> 5.79 s a match (review: 7.91 -> 6.27 s); `cut_match` 7.8 -> 4.5 s.
> - Identify with end views 69.9 -> 65.0 s a match (10 matches; review: 3.1-8.7 s saved on 3).
> - Tracker passes with the LP certificate as default: no reads 9.28 -> 3.97 s, reads 10.14 -> 9.19 s, combined
>   naming 16.98 -> 10.22 s, views 86.75 -> 52.27 s a pass. Where the LP is fractional (16 of 108 reads solves,
>   6 of 68 combined) the default costs main's solve plus the LP (mean 4.1 s, at most 16.9 s).
> - In the default combined-naming batch, about 21 s is saved per match (14.1 s of it in the three tracker passes).
> - The review's solver-only figures with the core (reads 2.16x) were not the default's; the core variant measured
>   7.22 -> 3.60 s solver time a reads pass.

---

# Round 2 Follow-Up (20 Dec 2026)

Follow-up performance pass built on top of `main` (`b74af62`), which already includes all verified Round 1 changes from `perf/matching-pipeline` (`e2eb2e3`), combined naming by default (`4787de5`), and alliance views in the tracker (`7f3d943`).

Every timing below was measured on the GPU PC (Ryzen 7 9800X3D, Radeon RX 9070 XT) with no game running and one unrelated single-worker CPU batch active (load average 5.3–9.3 on 16 threads).

## Round 2 Summary

With `perf/matching-pipeline` merged, ~93% of tracker time sat inside HiGHS MILP (`track_milp.py`), while under the default `combined` identity mode every match runs **3 tracker passes** (`track_noreads`, `identify.pretrack`, and final `track`), **1 matcher GPU pass** (`match`), and **1 full reader + end-view GPU pass** (`identify`).

Round 2 implements and verifies **five improvements** separated into two clear tiers:

| Tier | Component | Change | Measured Speedup (GPU PC) | Equivalence Verification |
|---|---|---|---|---|
| **Tier 1 (bit-identical)** | `identity_match_model.py` (`one_match`) | Self-verifying shared DINOv2 frozen prefix (`torch.equal` at load, keeping exact CPU `u8_tensor` + `cudnn=False`) + 3-stage pipeline (`reader` → `prep` → `GPU`) | **`7.91 s → 6.27 s/match` (-20.8%)** (6 matches; A/B+B/A earlier: `8.66 s → 6.94 s`, -19.9%); RSS `+310 MB` (`2.84 → 3.15 GB`) | **6/6 exact bit-for-bit** (`emb.npz` `np.array_equal`, `p_gate` `max_abs_diff == 0.0`, `crops.csv.gz` & `stretch_frames.csv.gz` identical) |
| **Tier 1 (bit-identical)** | `identity_match_model.py` (`cut_match`) | `iter_frames_selected` + wanted-frame `trf`/`dtf` (matching `one_match`) | **`-40.0%` to `-49.6%`** (`12.14 → 7.29 s` AV1 60fps; `3.80 → 1.92 s` H.264 30fps) | **2/2 exact bit-for-bit** (`sha256` of crops & `C` identical) |
| **Tier 1 (bit-identical)** | `identity.py` + `identity_endview.py` | Single shared sequential decode when `endview=1` (works for both `split=False` and `split=True`) + 2-thread `detect_tags` + cached decoder index tensors + `torch.inference_mode()` | **Saved `3.1 s` to `8.7 s/match`** (-5.0% to -12.5% of total `identify` wall time across 3 matches) | **3/3 bit-identical** `auto_reads.json`, `auto_read_scores.csv`, `window_scores.npz`, `end_pose.json`, `end_scores.npz` (note: `end_crops.csv` YOLO `conf` shifts `~7e-7` from running YOLO before vs after TrOCR initializes MIOpen; every box, keypoint, and `tied` flag is identical) |
| **Tier 1 (bit-identical)** | `identity_combine.py` (`matcher_reads`) | Filter `det` to cropped frames + numpy arrays per frame (same pattern as `identity_match.pseudo_reads`) | `0.34 s → ~0.04 s` | **Exact `==`** (unit-tested against reference) |
| **Tier 2 (exact zero-gap global optimum)** | `track_milp.py` (`FRC_MILP_FAST`, default on) | Symmetry collapse + **LP-first (`highs-ds`) with integrality/feasibility certificate** + **exact reduced-cost core sub-MILP** + Totally Unimodular `(s, e, l)` continuous fallback | **Solver only (14 matches):** `NOREADS` **`65.8 s → 3.57 s` (`18.4×`)**; `READS` **`90.7 s → 42.1 s` (`2.16×`)**. **Full `track.run()` (10 matches):** `NOREADS` **`74.6 s → 32.6 s` (`2.29×`)**; `READS` **`107.8 s → 74.2 s` (`1.45×`)** | **20/20 proven `mip_gap = 0.0` global optima** (17 `lp_exact`, 3 `rc_core_exact`). `tracks.csv` **byte-identical 10/10 (`NOREADS`) and 9/10 (`READS`)**; on the 1 differing `READS` match (`2026onnob_qm50`), `identities.json` is byte-identical and the new solver found a **strictly better** global optimum (`-0.27`) where `main` had stopped early (`gap = 7.6e-6`). `0` worse objectives. |

---

## Round 2 Detailed Findings & Measurements

### 1. MILP Solver (`track_milp.py`) — LP-First + Exact Reduced-Cost Core + TU Flow

#### Mathematical Basis (Zero Quality Loss, Provable `gap = 0`)
1. **LP-first with integrality certificate:** Solving the LP relaxation with HiGHS dual simplex (`scipy.optimize.linprog(..., method="highs-ds")`) returns a basic optimal vertex. Whenever every variable is binary within `1e-6` and the rounded vector satisfies `A_eq x = b_eq` and `A_ub x <= b_ub` within `1e-6`, $x^*$ is **provably a zero-gap global optimum** of the MILP — skipping all MIP presolve, clique probing, cut generation, and branch-and-bound overhead.
2. **Symmetry collapse:** Interchangeable unread teams of the same alliance (no read constraints and identical `app_cost` on every eligible tracklet) are collapsed into a single capacity-`cap` commodity (`cap ∈ {1, 2, 3}`). Because every node has capacity `u[i] <= 1`, any binary flow of `cap` units decomposes uniquely in $O(N)$ into `cap` node-disjoint chains.
3. **Exact reduced-cost core sub-MILP (when the LP is fractional):** On the ~25–30% of `READS` matches with a fractional LP relaxation (typically 6–12 fractional `u` variables out of 2,000–10,000, and tiny LP–ILP gap `0.003–0.11` out of `32,000–41,000`), we use the LP dual reduced costs (`lower.marginals`, `upper.marginals`) to fix variables whose reduced cost exceeds a threshold $\tau \in \{0.5, 2.0\}$ (~78–88% of all variables), then solve the tiny core sub-MILP to `mip_rel_gap = 0.0` with only `u` binary. For fixed binary `u`, the constraint matrix on `(s, e, l)` is a split-node network incidence matrix (every column has one `+1` and one `-1`), which is **Totally Unimodular** for any integer `cap`. If the core optimal integer value $Z_{\text{UB}}$ satisfies $Z_{\text{UB}} - Z_{\text{LP}} < \tau$, then by Nemhauser–Wolsey reduced-cost fixing no fixed variable can change value without pushing the lower bound above $Z_{\text{UB}}$, **proving zero-gap global optimality over all 300k–400k variables**.
4. **Safety net & switch:** If the core certificate does not trigger, `_solve_fast` falls back to the full collapsed TU-reduced-binary MILP (`u` binary, `s/e/l` continuous), and then all-integer MILP if any variable were ever fractional. `FRC_MILP_FAST=0` restores the original uncollapsed all-integer MILP verbatim for A/B checks.

#### Isolated Solver Benchmark (14 Diverse Matches, `NOREADS` + `READS`)
- **`NOREADS` (14 matches):** `main` `65.81 s` → `new` `3.57 s` (**`18.42×` faster**). **14/14 `lp_exact`**, **14/14 identical canonical paths**, `|d_obj| ≤ 8.4e-11`.
- **`READS` (14 matches):**
  - 10/14 solved directly by `lp_exact` (**10/10 identical paths**, `2.3×` faster than `main`).
  - All 4 fractional-LP matches (`2026onbar_qm24`, `2026onnob_qm50`, `2026oncmp2_qm22`, `2026oncmp2_sf3m1`) were the exact 4 where `main` stopped early with `mip_gap > 0` (`7.6e-6` to `6.1e-5`). Reduced-cost core (`thresh=1.0`, keeping 18–23% of vars) proved **exact `gap = 0.0` global optimality** in **0.07–1.22 s** after the LP, finding strictly better objectives on **4/4** (`-1.46`, `-0.27`, `-2.46`, `-0.28`):

| Match (`READS`) | `main` (`gap=1e-4`) | LP (`highs-ds`) | RC-core (`gap=0.0`) | Total New | `d_obj` vs `main` | `gap_cert` (`UB - LP`) |
|---|---:|---:|---:|---:|---:|---:|
| `2026onbar_qm24` | 1.28 s | 0.13 s | 0.067 s (18.8% vars) | **0.20 s (6.4×)** | **-1.46** (better) | 0.0027 < 1.0 |
| `2026onnob_qm50` | 5.78 s | 1.19 s | 0.910 s (18.5% vars) | **2.10 s (2.75×)** | **-0.27** (better) | 0.0213 < 1.0 |
| `2026oncmp2_qm22` | 9.21 s | 4.39 s | 1.220 s (22.0% vars) | **5.61 s (1.64×)** | **-2.46** (better) | 0.0047 < 1.0 |
| `2026oncmp2_sf3m1` | 10.87 s | 6.18 s | 1.211 s (22.7% vars) | **7.39 s (1.47×)** | **-0.28** (better) | 0.1145 < 1.0 |

#### Full End-to-End `track.run()` A/B Verification (10 Diverse Matches, `FRC_MILP_FAST=0` vs `1`)

| Mode | `main` Total (`track.run`) | Round 2 Total (`track.run`) | End-to-End Speedup | `milp_s` Sum | `tracks.csv` Byte-Identical | `identities.json` Byte-Identical |
|---|---:|---:|---:|---:|---:|---:|
| **`NOREADS` (10 matches)** | 74.56 s | **32.57 s** | **2.29×** (-4.20 s/match) | 47.6 → 7.6 s (**6.3×**) | **10 / 10** | **10 / 10** |
| **`READS` (10 matches)** | 107.84 s | **74.19 s** | **1.45×** (-3.37 s/match) | 66.9 → 34.8 s (**1.92×**) | **9 / 10** | **10 / 10** |

*Note:* Under heavier batch concurrency (where Experiment 74 observed `main` HiGHS taking 42–59 s/pass and timing out at 300 s on `2026cur_qm109`), eliminating branch-and-bound on 100% of `NOREADS` and ~70%+ of `READS` (and cutting variables ~5× on the remaining fractional `READS` solves) yields substantially larger absolute savings than these lightly loaded single-process timings.

---

### 2. Matcher GPU Stage (`identity_match_model.py`) — Bit-for-Bit Identical

- **Shared frozen prefix ALONE** (separated from Round 1's GPU-side normalization; keeping the exact CPU `u8_tensor` input and `cudnn=False`) has **`0.000e+00` max diff** on both `emb.npz` (FP16) and `fz` (FP32 → `p_gate`), cutting pure GPU forward time by **-14.5%** (`4.20 s → 3.59 s` on `r4d_base_onbar` with `freeze_blocks=3`; larger for models with `freeze_blocks=6`). `Models._detect_shared_blocks()` verifies `torch.equal` on `embeddings` and leading encoder blocks at load time.
- **3-stage pipeline (`reader` → `prep` → `GPU`):** Offloads `jpeg` (`0.40 s`), `batch_u8` (`0.34 s`), and `u8_tensor` (`1.69 s`) out of both the decode thread and the GPU main thread.
- **6-match A/B Verification (AV1 `.webm` 60/30fps + H.264 `.mp4` 60/30fps):**
  - Swapped 4-round A/B+B/A (initial `pin_memory` build): `main` `8.66 s` → `new` `6.94 s/match` (-19.9%), 6/6 exact `0.0` diff, but ROCm `hipHostMalloc` increased peak RSS by `+1.06 GB`.
  - Final build without `pin_memory()` (re-verified on the same 6 matches): `main` `7.91 s` → **`new` `6.27 s/match` (-20.8%)**, peak RSS `3,151 MB` (+310 MB over `main`'s `2,841 MB`), **6/6 exact bit-for-bit equality** (`emb_eq=True`, `p_gate_diff=0.0`, `crops_eq=True`).
- **`cut_match()`:** switched `iter_frames` → `iter_frames_selected` + wanted-frame `trf`/`dtf`; **`-40.0%` to `-49.6%`**, 2/2 exact `sha256` match.

---

### 3. Bumper-Number Reader & End Views (`identity.py`, `identity_endview.py`)

When `endview=1`, `identity.run()` previously decoded the entire match video sequentially in `cut_crops()` (`step=20`) and then decoded the exact same video a **second** time in `identity_endview.detect_and_pose()` (`step=10` + 24 pose frames), even though `detect_and_pose()` does not depend on `tracks` and every `step=20` frame is already in `step=10`.

- Combining both into one `iter_frames_selected` pass (supporting both `split=False` and `split=True` via `SPLIT_STATE`), plus 2-thread `detect_tags`, cached decoder index tensors `(di, tg, dm, am)` in `Reader.score()`, and `torch.inference_mode()`:
  - `2026onwat_qm22` (H.264 30fps): `60.8 s → 57.8 s` (**-3.1 s**, -5.0%)
  - `2026onbar_qm24` (H.264 60fps): `54.6 s → 50.8 s` (**-3.8 s**, -6.9%)
  - `2026oncmp1_f1m1` (AV1 60fps): `69.4 s → 60.7 s` (**-8.7 s**, -12.5%)
- All final outputs (`auto_reads.json`, `auto_read_scores.csv`, `window_scores.npz`, `end_pose.json`, `end_scores.npz`) were **bit-for-bit identical** on 3/3 matches.

---

### 4. Round 2 Files Modified & Tests

- `src/frc_vision_scout/track_milp.py` — LP-first (`highs-ds`) + symmetry collapse + exact reduced-cost core sub-MILP + TU continuous `(s, e, l)` fallback (`FRC_MILP_FAST`).
- `src/frc_vision_scout/identity_match_model.py` — self-verifying shared DINOv2 frozen prefix, 3-stage `one_match` pipeline, `iter_frames_selected` in `cut_match`.
- `src/frc_vision_scout/identity.py` & `src/frc_vision_scout/identity_endview.py` — shared single decode pass when `endview=1`, 2-thread `detect_tags`, cached decoder tensors, `torch.inference_mode()`.
- `src/frc_vision_scout/identity_combine.py` — wanted-frame filtering in `matcher_reads()`.
- `tests/test_matching_perf.py` — 4 new exactness unit tests (`test_matcher_reads_matches_reference`, `test_shared_prefix_matches_separate_bit_for_bit`, `test_milp_fast_matches_legacy_and_handles_fractional_lp`, `test_endview_shared_decode_matches_separate`); targeted suites pass (`test_matching_perf` 14/14, `test_batch_speed` 11/11, `test_identity_combine` 8/8, `test_identity_match` 33/33).

---

### 5. Ruled-Out Ideas (Measured & Rejected in Round 2)

1. **TrOCR ViT-large encoder (`identity.py`, 86% of `Reader.score()` = ~22.5 s/match):** Already runs FlashAttention SDPA in FP16 (`239.8 ms/batch48` vs `827.8 ms` for `MATH`). `torch.compile` fails on the GPU PC (no C compiler); fused QKV gave negligible gain (`239.8 → 238.4 ms`) with `0.277` FP16 drift; `CUDAGraph` gave 0% gain (`240.4 ms`); larger batch sizes (`64–128`) saved only 4–5% while introducing `0.04–0.05` FP16 score drift and changing reads.
2. **DINOv2 MIOpen (`cudnn=True`) in `identity_match_model.py`:** `6.96 s` warmup, only `0.07 s` steady-state gain, and `3.29e-3` embedding drift.
3. **Hardware VA-API video decode (`ffmpeg -hwaccel vaapi`) & `cv2.setNumThreads`:** On 1080p60 AV1 `.webm`, VA-API took `26.3 s` vs `8.6 s` CPU `dav1d` and `3.7–7.0 s` OpenCV `iter_frames_selected`. NAS sequential read is `115 MB/s`, so I/O is not the bottleneck. `cv2.setNumThreads(0/1/4)` gave identical decode times across 6 AV1/H.264 matches.
4. **ROCm `pin_memory()` on large float32 tensors:** Added `+1.06 GB` host RSS via `hipHostMalloc` with zero wall-clock gain once `u8_tensor` runs in the `prep` thread.
5. **Minor CPU stages already fast:** `overlay.clean()` (`0.75 s`), `detect.py` CSV assembly (`0.07 s`), and `Reader` CPU preprocessing (`3.8 s`, completely hidden behind GPU scoring).
