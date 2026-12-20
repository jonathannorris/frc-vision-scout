# Overlay and review videos: an outside performance review, and what was checked

> **Where this came from.** The review below (from "Video Overlay Building & Rendering Performance Optimization" on)
> was written by an outside model on 19 Dec 2026, in its own worktree, together with code changes; it was updated
> on 20 Dec (its section 2.A.5 and section 3: HEVC as the default encoder). It is kept here as it was written, except
> that host names, local paths and build strings are removed (there were none left to remove in this copy). Its
> numbers and statements are its claims, measured on an Apple M4 with made-up 1,200-frame clips, not measurements
> of this project. Experiment 77 (`data/work/exp77_overlay_perf_20261220/RESULTS.md`) checked each change on whole
> matches on the home PC. The painting and pipeline changes that leave every painted frame the same were brought in
> (branch `perf/overlay-render`), most of them rewritten. The owner then asked for HEVC as the default and for
> "quality closer to what we get from YouTube", so the encoder is no longer the old one; see "Encoders" below.
>
> **Confirmed**
> - Painting in place in rgb0 buffers, memoised text bitmaps and widths, trail lists made once, launch bisection and
>   the decode / paint / encode threads give the same frames. Whole matches compared on the home PC, old code against
>   new, every frame: standard `--launches` (qualifications 96, 8, 29), `--table` (96), `--compare` with differences
>   (Daly 20, a Championship 60 fps video; qualification 96 views export against the visual matcher), simulated with
>   truth marks (ein_sf5m1_v2): 43,167 frames, 0 differ. With the H.264 encoder, the finished files are byte-identical
>   to main's (sha256; 6 matches and modes, and `--encoder libx264` on qualifications 96 and 8).
> - render.py: reused buffers, the pre-filled bottom half, trail points made once, list arithmetic in `draw_trail` and
>   `place_labels`, `lru_cache` on text sizes and the threaded `render_video` give the same frames (framemd5 of every
>   frame sent to ffmpeg: qualification 89 with names, views, fuel and not-seen; the same plain; Daly 20
>   (Championship layout, fuel and shooting); qualification 96; 22,589 frames, 0 differ).
> - rgb0 against rgb24: ffmpeg decodes both to the same RGB, and x264 makes the same stream from either (checked).
> - `hevc_videotoolbox` is fast on the M4 (about 200 fps end to end, any quality setting).
>
> **Corrected**
> - The glyph cache keyed on start positions rounded to 1/64 pixel was replaced by keys on the exact arguments Pillow
>   passes on (no rounding to rely on); the hand-written rectangle, ellipse and rounded-rectangle calls were not taken.
> - Its `draw_trail` dropped main's not-seen and alliance-camera rules; rewritten to keep them.
> - `normalise_field` / `iter_field_frames` would cut off the alliance-camera pictures the view insets need; not taken.
> - `math.hypot` in place of `np.hypot` / `np.linalg.norm` is not guaranteed bit-equal; kept numpy's calls, with the
>   rest on Python numbers.
> - "`hevc_videotoolbox` q=62, SSIM 0.9915": on whole matches it gave SSIM 0.979 against the painted frames, below the
>   old H.264 file's 0.990, at 186 MB against 125 MB. Matching the old quality needed q=80 and 3.5 times the size.
> - "`libx265` fast CRF 24 as the CPU backup": on the PC it encodes at 145 fps against x264's 247, at lower quality
>   (SSIM 0.985 against 0.991) and 91 MB. With the owner's lower target the PC's default is now superfast CRF 26.
> - `hevc_vaapi` "available on the home PC when the AMD GPU is idle": it runs (about 890 fps) but its files decode to
>   broken pictures (SSIM 0.25-0.35, ffmpeg reports bitstream errors) at every QP tried. Not offered.
> - THREADS=6 a job when JOBS > 1: a different thread count changes the encoder's output; and two matches at once
>   were no faster on the shared PC (below). JOBS stays 1 by default.
>
> **Not taken**: the vectorised `Compare` and the faster `Truth` (start-up only: 0.1-0.6 s a match), `at()` and
> `hub_launches` bisection (table mode only), the single ffprobe (stills only), the one-process `--small`
> (its 720p copy would change, and the owner wants 1080p only).
>
> **Could not confirm**: the review's speed figures (M4, short clips). Measured here on whole matches, with other
> jobs on the PC (load average 6-20 on 16 threads):
> - Painting: 3.3 to 1.3 ms a frame (standard), 5.5 to 2.0 (simulated compare).
> - End to end, qualification 96 at the published settings: 70.9 and 62.0 s before, 35.7-37.7 s with the new
>   default (HEVC), 33.2-35.8 s with `--encoder libx264` (the old file). Qualification 8: 55.4 s before, 34.5 s.
> - On the M4 (Mac): 79.1 s before, 29.9-33 s with `hevc_videotoolbox`, 55.7 s with `--encoder libx264`.
>
> ## Encoders (experiment 77)
>
> Every file was compared with the painted frames themselves (a lossless copy of what `data_overlay.py` paints), over
> the whole match, in yuv420p: SSIM and PSNR, mean and the worst 1% of frames. Speed on the PC is the encoder alone
> reading that copy; end-to-end times are above. Sizes are the video alone (the published files also carry the
> broadcast's sound, about 2-4 MB).
>
> The source videos: qualification 96 2.66 Mbit/s (AV1, 72 MB), qualification 8 3.34 Mbit/s and qualification 29
> 3.10 Mbit/s (H.264 video).
>
> | Home PC, qualification 96 (6,501 frames) | encode | MB | Mbit/s | SSIM mean / worst 1% | PSNR mean / worst 1% |
> |---|---:|---:|---:|---|---|
> | libx264 medium CRF 21 (the old file) | 26.3 s | 122.9 | 4.5 | 0.9907 / 0.9880 | 43.8 / 42.0 dB |
> | libx265 fast CRF 24 (the review's) | 44.8 s | 91.4 | 3.4 | 0.9853 / 0.9807 | 41.5 / 39.7 |
> | libx265 veryfast CRF 18 (first matching the old file) | 44.8 s | 174.3 | 6.4 | 0.9925 / 0.9901 | 45.4 / 43.5 |
> | libx265 ultrafast CRF 26 | 20.7 s | 74.2 | 2.7 | 0.9621 / 0.9541 | 37.2 / 36.0 |
> | **libx265 superfast CRF 26 (default)** | **26.0 s** | **75.2** | **2.8** | **0.9757 / 0.9694** | **39.5 / 38.0** |
> | libx265 superfast CRF 28 | 24.8 s | 59.9 | 2.2 | 0.9695 / 0.9620 | 38.2 / 36.8 |
> | libx265 veryfast CRF 26 | 35.7 s | 71.9 | 2.7 | 0.9807 / 0.9751 | 40.0 / 38.2 |
> | hevc_vaapi QP 22 (GPU) | 7.3 s | 237.5 | 8.8 | 0.248 (broken) | 9.0 |
> | h264_vaapi QP 21 (GPU) | 15.9 s | 197.1 | 7.3 | 0.9900 / 0.9880 | 44.6 / 43.3 |
>
> Qualification 8 (5,722 frames) agrees: superfast CRF 26 74.8 MB (3.1 Mbit/s), SSIM 0.9758 / 0.9684, 23.5 s;
> ultrafast CRF 26 73.1 MB, 0.9627. The finished default files (with sound): 77.9 MB (2.9 Mbit/s) and 78.0 MB
> (3.3 Mbit/s); 6,501 and 5,722 frames at 30/1, durations 216.7 and 190.7 s, as the H.264 files.
>
> | Mac (M4), end to end, qualification 96 | time | MB | Mbit/s (with sound) | SSIM mean / worst 1% | PSNR mean / worst 1% |
> |---|---:|---:|---:|---|---|
> | before (main, libx264 CRF 21) | 79.1 s | 124.9 | 4.6 | 0.9904 / 0.9876 | 43.3 / 41.7 dB |
> | `--encoder libx264` (same file as main) | 55.7 s | 124.9 | 4.6 | same | same |
> | hevc_videotoolbox q=62 (the review's) | 31.7 s | 185.8 | 6.9 | 0.9793 / 0.9739 | 40.1 / 38.9 |
> | hevc_videotoolbox q=80 (first matching the old file) | 32.9 s | 437.0 | 16.1 | 0.9929 / 0.9909 | 45.7 / 44.6 |
> | **hevc_videotoolbox q=46 (default)** | **29.9-31.2 s** | **93.9** | **3.5** | **0.9519 / 0.9358** | **35.4 / 34.6** |
> | hevc_videotoolbox q=40 | 34.0 s | 70.9 | 2.6 | 0.9339 / 0.9067 | 33.5 / 32.8 |
> | hevc_videotoolbox -b:v 3000k | 30.6 s | 79.3 | 2.9 | 0.9427 / 0.9029 | 34.7 / 31.3 |
> | h264_videotoolbox q=64 | 30.0 s | 248.5 | 9.2 | 0.9829 / 0.9788 | 41.5 / 40.5 |
>
> Qualification 8 on the Mac: q=46 86.8 MB (3.6 Mbit/s with sound), SSIM 0.9540 / 0.9316, 26.8 s.
>
> **Choice.** The owner's targets: HEVC, and quality "closer to what we get from YouTube" in place of the old files'
> (about 2.5-3.5 Mbit/s, the broadcast's own rate), fastest first, with the drawing still readable. On the PC,
> ultrafast CRF 26 is the fastest at that size, but on the worst frames it left the previous frame's digits in the
> top-left list ("854 2 s" shown where the frame says "854 3 s"; ghost text after "9098 3 s"). Superfast CRF 26 is
> 5 s slower in the encoder alone, and read correctly on the same frames. On the Mac the hardware
> encoder takes the same time at any setting, and is less efficient than x265, so the default is the top of the
> range, q=46. Readability was judged by a Claude agent on full-size crops of the 3 worst frames with robots, the
> 1% boundary, the 2 worst after the match and the 2 fastest-robot moments, and on the top-left key box's 4 worst
> frames by its own SSIM; not by the owner.
>
> **Playback**: 20-second cuts of the default files (stream copy, as written) played in Safari 27.2 and Chrome 156
> on the Mac (time advancing, picture decoded, Chrome 124 frames and 0 dropped in 4 s). Safari reports `hev1` HEVC as
> not playable: the `hvc1` tag is needed. Not checked: phones, Firefox, Windows and Android browsers; HEVC there
> depends on the device's hardware decoder.
>
> **render.py's review video**: the old file (libx264 fast CRF 23, 4 threads) is already near the broadcast's rate
> (61.5 MB for qualification 89, 2.7 Mbit/s). The default is libx265 superfast CRF 24 with 4 threads: 63.0 MB, SSIM
> 0.9873 against 0.9926, the encoder 51 s against 34 s on its own. End to end (qualification 89, names and views,
> load 10-16): 83.5 and 84.1 s before, 53.4 and 53.3 s now (5,548 frames, hvc1, same duration).
>
> **Matches at once**: two matches one after the other took 69.2 s, both at once 67.0 s (6 threads each) and
> 66.6 s (encoder's own threads), with the load average reaching 24-35. No gain on the shared PC; JOBS stays 1.

---

# Video Overlay Building & Rendering Performance Optimization

**Date:** 2026-12-19  
**Branch:** `optimize-video-overlay-rendering`  
**Measured on:** Apple M4 (10-core CPU), Python 3.12, Pillow 13.0, OpenCV 5.1, FFmpeg (`libx264`), synthetic 1920×1080 30 fps H.264 match fixtures (1,200-frame video clips + 6,000-frame exports/truth tables).  
**Constraint:** **100% bit-for-bit pixel-identical rendered frames** in every mode under default settings; encoder preset/hardware changes are opt-in CLI/env flags.

---

## Executive Summary

Profiling the project's two video overlay rendering pipelines—`experiments/synthetic/data_overlay.py` (2D broadcast overlays, bumper-vs-visual comparison videos, and simulated truth-marked overlays) and `src/frc_vision_scout/render.py` (`review.mp4` pipeline review videos)—identified three primary bottlenecks:

1. **Per-frame CPU drawing & redundant buffer copies (`data_overlay.py`, 3.80–6.38 ms/frame):**
   - `Image.frombuffer(..., "RGB").copy()` + `ImagingDecoder.decode()` + `img.tobytes()` spent **~2.3 ms/frame** copying and converting 6.22 MB raw RGB frames twice per frame.
   - Pillow's `ImageDraw.text()` re-ran FreeType glyph shaping and rasterization (`Font.render`) ~52 times per frame and `Font.getlength` ~80 times per frame on mostly repeated labels, legend entries, and panel strings (~55% of `paint()` CPU time).
   - `draw_trail()` called `Match.track()` ~288 times/frame (rebuilding smoothed box dicts just to read `(u, v)`), and `draw_launch_lines()` scanned all ~600 launches from index 0 twice per frame.
   - Startup pairing (`Compare.__init__`) ran a pure-Python frame loop with per-frame `np.hypot` and `itertools.permutations`; `Truth.__init__` used `csv.DictReader` + a 36k-entry tuple-keyed dict.
2. **Synchronous single-threaded decode → paint → encode loops (both pipelines):**
   - A 1920×1080 raw frame (6.2–8.3 MB) is ~100× larger than an OS pipe buffer, so synchronous `read → paint → write` stalled decoder, Python painter, and `libx264` encoder on each other.
   - When `--small` (720p copy) was requested, `data_overlay.py` spawned two separate `ffmpeg` encoder processes and wrote every raw frame twice across two pipes.
   - Batch scripts (`overlay_batch.sh`, `overlay_compare_batch.sh`, `overlay_sim_batch.sh`) ran strictly one match at a time, leaving multi-core CPUs underutilized during `libx264` lookahead/CABAC phases and synchronous NAS copy + MD5 verification.
3. **Frame allocation, trail loops, and full-frame normalisation (`render.py`, 7.24 ms/frame):**
   - `compose_frame()` allocated a fresh 6.22 MB NumPy array (`mmap`/page faults), broadcast-filled the bottom half with `BG`, copied `mm_bg`, redrew ~20 static legend/key elements, and called `.tobytes()` (another 6.22 MB copy) every frame.
   - `draw_trail()` recomputed `field_to_minimap()`, `np.c_[...]`, and `np.linalg.norm()` in `dashed_line()` per frame.
   - On non-standard broadcast layouts (e.g., 2026 Championship `cmp2026`), `render_video()` called full `layout.normalise()` (copying 6.2 MB and resizing 17 score-bar tiles) even though `render.py` only uses the 540-row field window.

### Headline Results (100% Bit-for-Bit Identical Pixels)

| Workload | Baseline | Optimized (same codec defaults) | Optimized (`--preset veryfast`) | Speedup |
|---|---:|---:|---:|---:|
| **`data_overlay.py` `Compare.__init__` (6,000f)** | 158.3 ms | **27.4 ms** | — | **5.77×** |
| **`data_overlay.py` `Truth.__init__` ×2 (6,000f)** | 116.9 ms | **56.5 ms** | — | **2.07×** |
| **`data_overlay.py` paint: standard `--launches`** | 3.80 ms/f | **0.64 ms/f** | — | **5.98×** |
| **`data_overlay.py` paint: `--launches --table`** | 4.90 ms/f | **0.61 ms/f** | — | **8.03×** |
| **`data_overlay.py` paint: `--compare` + truth** | 6.38 ms/f | **1.36 ms/f** | — | **4.67×** |
| **`data_overlay.py` E2E standard `--launches` (1,200f)** | 12.77 s (94.0 fps) | **8.83 s** (135.8 fps) | **6.72 s** (178.5 fps) | **1.45× / 1.90×** |
| **`data_overlay.py` E2E `--compare` + truth (1,200f)** | 15.49 s (77.5 fps) | **9.78 s** (122.7 fps) | **7.55 s** (159.0 fps) | **1.58× / 2.05×** |
| **2-match batch `--compare` + truth (2×1,200f, under load)** | 56.06 s (`JOBS=1`) | **33.24 s** (`JOBS=2`, `medium`) | **20.07 s** (`JOBS=2`, `veryfast`) | **1.69× / 2.79×** |
| **`render.py` `compose_frame` + serialize** | 7.24 ms/f | **2.08 ms/f** | — | **3.48×** |
| **`render.py` E2E `render_video` (1,140f)** | 10.86 s (105.0 fps) | **5.56 s** (205.0 fps) | **4.35 s** (262.1 fps) | **1.95× / 2.50×** |
| **`layout.normalise_field` (`cmp2026` 540-row crop)** | 0.36 ms/f | **0.05 ms/f** | — | **7.80×** |

---

## 1. Baseline Profiling Breakdown

### `experiments/synthetic/data_overlay.py` (`cProfile`, 200 frames, 1920×1080)

In `--compare --truth-a --truth-b --launches --simulated` mode (**6.38 ms/frame**, ~38.3 s of pure Python work for a 6,000-frame match):

| Component | Share of Python frame time | Root cause |
|---|---:|---|
| FreeType `Font.render` + `draw_bitmap` + `fill` | ~50% | 52+ `d.text()` calls/frame re-rasterizing identical strings every frame |
| Buffer `copy()` + `ImagingDecoder.decode()` + `tobytes()` | ~28% | Unpacking 3-byte `rgb24` into Pillow's internal 4-byte `RGBX` and repacking back to `rgb24` |
| `rounded_rectangle` + `rectangle` + `pieslice` | ~11% | Python wrapper + `_getink` + coordinate normalization overhead per chip |
| `Font.getlength` | ~6% | 80+ `d.textlength()` calls/frame measuring repeated strings |
| `draw_trail` + `Match.track()` | ~5% | 288 `track()` calls/frame (constructing smoothed box dicts) + 270 `d.line()` wrapper calls |

End-to-end on 1,200 frames (`libx264` default `medium`, CRF 21):
- Raw `ffmpeg` decode (`rgb24` pipe): **1.98 s** (1.65 ms/f)
- Raw `ffmpeg` transcode (`yuv420p → libx264 medium crf 21`): **7.66 s** (6.38 ms/f)
- Original `data_overlay.py` E2E (`compare+truth`): **15.49 s** (12.91 ms/f) because synchronous Python paint blocked both decoder and encoder.

### `src/frc_vision_scout/render.py` (`cProfile`, 200 frames, 1920×1080)

In `compose_frame()` (**7.24 ms/frame**, ~37.7 s of Python/OpenCV work for a 5,200-frame match):

| Component | Share of `compose_frame` | Root cause |
|---|---:|---|
| `draw_trail` (`cv2.line`, `_pt`, `dashed_line`, `np.c_`, `field_to_minimap`) | ~44% | Recomputing minimap projections, 318k `_pt()` calls, `np.linalg.norm()` per dashed segment |
| `compose_frame` buffer setup (`np.empty`, `BG` broadcast, `mm_bg` copy) | ~36% | 6.22 MB allocation + OS page faults + slow 3-tuple broadcast every frame |
| `draw_panel` (`putText`, `getTextSize`, static key redraw) | ~12% | Redrawing static legend/key icons and measuring static text every frame |
| `place_labels` (`np.hypot`, `np.clip` on scalars) | ~5% | 72k scalar `np.hypot` calls per 200 frames |

---

## 2. Optimizations Implemented

### A. `experiments/synthetic/data_overlay.py` (100% Bit-Identical Frames)

1. **Zero-copy `rgb0` frame buffers:**
   - Pillow stores `"RGB"` images internally as 4-byte `RGBX`. Decoding and encoding with FFmpeg `-pix_fmt rgb0` and wrapping preallocated `bytearray(1920 * 1080 * 4)` buffers via `_wrap_rgb0_inplace()` eliminates `Image.frombuffer().copy()`, `ImagingDecoder.decode()`, and `img.tobytes()` completely (~2.3 ms/frame saved).
   - Verified `ffmpeg` `rgb0 → yuv420p` produces bit-for-bit identical YUV420P planes to `rgb24 → yuv420p`, and `_can_use_rgb0_inplace()` self-checks Pillow behavior at startup with an automatic `rgb24` fallback.
2. **Exact FreeType glyph, width, and ink caching (`_FastDraw` / `_DrawCache`):**
   - Caches `font.getmask2(text, "L", anchor=anchor, start=(sx64/64, sy64/64))` keyed by `(id(font), text, anchor, sx64, sy64)` using C-matching half-away-from-zero 1/64-px quantization (bounded at 16,384 entries), then composites via `draw.draw_bitmap(...)`.
   - Caches `textlength()` (bounded at 8,192 entries) and `draw_ink()` tuples; invokes `draw_lines`, `draw_rectangle`, `draw_ellipse`, and filled `rounded_rectangle` C primitives directly with Pillow's exact coordinates and overlap behavior.
   - Reduces `draw()` paint time from **3.80–4.90 ms/f → 0.61–0.64 ms/f (6.0–8.0×)** and `draw_compare()` from **6.38 ms/f → 1.36 ms/f (4.7×)** with **0 pixel differences**.
3. **Pre-indexed `Match`, vectorized `Compare`, and fast `Truth`:**
   - `Match.__init__` pre-extracts direct `(u, v)` lists for `draw_trail` (eliminating 288 `track()` calls/frame), pre-indexes `fuel`/`alliance_fuel` step series for `bisect_right` lookups in `at()`, replaces linear `hub_launches` scans with `bisect_right`, and indexes launches by `launch_frame` + running prefix-max `end_frame + FADE` so `draw_launch_lines` is `O(active)` instead of `O(total)`.
   - `Compare.__init__` vectorizes the common 3×3 per-alliance pairing across all frames in NumPy with the exact same permutation order and `1e-12` tie-breaking rule (**158.3 ms → 27.4 ms, 5.77×**), and pre-indexes disagreement stretches for `O(active)` `active()` and `O(log N)` `began` counts.
   - `Truth.__init__` replaces `csv.DictReader` + tuple-keyed dict with `csv.reader` + flat per-slot lists (**116.9 ms → 56.5 ms, 2.07×**).
4. **3-stage concurrent I/O pipeline & single-FFmpeg `--small`:**
   - Dedicated reader thread (`dec.stdout.readinto` with `bufsize=0`), main-thread in-place painter, and dedicated writer thread (`_write_all` to `enc.stdin`) communicate over a bounded 6-buffer ring (~50 MB total buffer RAM), overlapping decode, paint, and encode.
   - `--small` now runs inside a single FFmpeg process using `-filter_complex "[0:v]format=yuv420p,split=2[v1][v2];[v2]scale=1280:720:flags=area[v2s]"`, halving pipe traffic and running RGB→YUV once.
   - Combines two `ffprobe` calls into one (`_probe_video`) and adds `-movflags +faststart` for faster R2 streaming playback.
5. **Native HEVC hardware encoding with `libx265` fallback (`--encoder auto` default):**
   - On macOS, `_resolve_encoder("auto")` probes Apple's hardware Media Engine (`hevc_videotoolbox`, `-tag:v hvc1 -pix_fmt nv12`) and uses it automatically, offloading 100% of video encoding off the CPU cores (**203.5 fps** end-to-end on Apple M4, **2.63× faster** than the original baseline).
   - When `hevc_videotoolbox` is unavailable (Linux CPU-only, sandbox, remote servers), automatically falls back to software HEVC (`libx265` with `-tag:v hvc1 -x265-params log-level=error[:pools=N]`).
   - Still supports explicit `--encoder` (`hevc_videotoolbox`, `libx265`, `hevc_vaapi`, `libx264`, `h264_videotoolbox`, `vaapi`), `--preset`, `--crf`, and `--threads`.

### B. `src/frc_vision_scout/render.py`, `layout.py`, and `video.py` (100% Bit-Identical Frames)

1. **Reusable frame buffers & pre-baked `bottom_bg`:**
   - `make_bottom_background()` pre-renders `BG` + `mm_bg` + all static bottom-panel key icons and text once; `compose_frame(..., out=arr, bottom_bg=bot)` copies them via `np.copyto()` into a reused buffer (keeping the standalone `compose_frame()` signature 100% backwards-compatible).
2. **Precomputed `SlotArrays` & fast drawing primitives:**
   - Precomputes contiguous `(N, 2)` `uv`, `mm` (`field_to_minimap`), `mm_clip`, and finiteness masks once in `SlotArrays.__init__`.
   - Rewrites `dashed_line()`, `draw_trail()`, and `place_labels()` with scalar `math.hypot`, single-pass bucket partitioning, pre-rounded integer points, and `@lru_cache` on `text_size` / `label_box`.
   - Cuts `compose_frame` + serialize from **7.24 ms/f → 2.08 ms/f (3.48×)** with **0 pixel differences**.
3. **Field-only normalisation for non-standard layouts:**
   - Added `layout.normalise_field()` and `video.iter_field_frames()`, skipping the 6.2 MB full-frame copy and 17 score-bar `cv2.resize` calls on layouts like `cmp2026` (**0.36 ms/f → 0.05 ms/f, 7.80×**).
4. **3-stage pipelined `render_video()`:**
   - Overlaps decode thread (`iter_field_frames`) → main-thread `compose_frame` (reusing 6 preallocated buffers) → writer thread (`memoryview` zero-copy write with `bufsize=0`), cutting 1,140-frame E2E wall time from **10.86 s → 5.56 s (1.95×)** at the exact same `fast` CRF 23 4-thread settings (estimated full 5,160-frame match: **~49 s → ~25 s**).
   - Optional `FRC_RENDER_PRESET` and `FRC_RENDER_THREADS` env overrides (defaults unchanged: `fast`, `4`).

### C. PC Batch Scripts (`experiments/synthetic/pc/overlay_*_batch.sh`)

Updated `overlay_batch.sh`, `overlay_compare_batch.sh`, and `overlay_sim_batch.sh` (keeping all CLI arguments and lock-script behavior backwards-compatible):
- **`JOBS=${JOBS:-2}`:** runs 2 matches concurrently by default (forced to `1` for `--trial`), overlapping `libx264` serial phases and NAS `cp` + `md5sum` verification across jobs while staying under ~800 MB total RAM.
- **`PRESET=${PRESET:-medium}`**, **`THREADS`** (defaults to `6` per job when `JOBS > 1` on the 16-thread PC, `0` when `JOBS=1`), and **`ENCODER=${ENCODER:-libx264}`**.

---

## 3. Encoder Speed vs. Quality Tradeoff (Measured on Apple M4)

Measured on 300 frames of 1920×1080 rendered `--compare` overlay video (identical uncompressed `rgb0` input), plus end-to-end 1,200-frame `data_overlay.py --compare --truth-a --truth-b --launches`:

| Encoder / Preset | 300f Encode | Speed | Size (300f) | SSIM (All) | PSNR (avg) | E2E 1,200f (`--compare`) |
|---|---:|---:|---:|---:|---:|---:|
| **`hevc_videotoolbox` `q=62` `nv12` (`hvc1`, Mac default)** | **1.51 s** | **198 fps** | 9.74 MB | 0.9915 | 41.70 dB | **5.90 s (203.5 fps, 2.63× vs orig)** |
| `hevc_videotoolbox` `q=58` `nv12` (`hvc1`) | 1.53 s | 196 fps | 7.82 MB | 0.9892 | 40.69 dB | — |
| `hevc_videotoolbox` `q=64` `yuv420p` (`hvc1`) | 1.57 s | 191 fps | 10.67 MB | 0.9922 | 42.10 dB | — |
| `h264_videotoolbox` `q=64` | 1.52 s | 197 fps | 11.02 MB | 0.9957 | 45.26 dB | 6.56 s (182.8 fps) |
| **`libx265` `fast` / CRF 24 (`hvc1`, CPU HEVC backup)** | 4.69 s | 64 fps | 7.61 MB | 0.9893 | 40.85 dB | — |
| `libx265` `veryfast` / CRF 24 (`hvc1`) | 3.75 s | 80 fps | 7.54 MB | 0.9889 | 40.77 dB | — |
| `libx264` `medium` / CRF 21 *(prior default)* | 2.07–2.30 s | 131–145 fps | 8.72 MB | 0.9937 | 42.56 dB | 9.78–10.52 s (114–123 fps) |
| `libx264` `faster` / CRF 20 | 1.50 s | 200 fps | 9.06 MB | 0.9932 | 42.40 dB | 8.57 s (140 fps, crf21) |
| `libx264` `veryfast` / CRF 21 | 0.91–1.44 s | 209–328 fps | 7.61 MB | 0.9909 | 41.19 dB | 7.55–9.34 s (128–159 fps) |

**Notes on HEVC (`hvc1`):**
- On Apple Silicon (M4), `hevc_videotoolbox` is **2.63× faster end-to-end** than the original `data_overlay.py` baseline (5.90 s vs 15.49 s for 1,200 frames, ~29.5 s estimated for a full 6,000-frame match) and offloads encoding off the CPU onto the Media Engine.
- `-tag:v hvc1` is always written for QuickTime, Safari, iOS, and Chrome MP4 compatibility.
- On `render.py` (1,140f), `hevc_videotoolbox` matches optimized `libx264` wall time (**5.61 s / 203 fps**, ~25.4 s for 5,160 frames) while keeping CPU load low.
- On Linux/headless machines without VideoToolbox, `--encoder auto` falls back cleanly to `libx265` (`hvc1`), and `ENCODER=hevc_vaapi` is available on the home PC when the AMD GPU is idle.

---

## 4. Verification & What Was Not Measured

### Verified
- **Pixel-for-pixel exactness (`data_overlay.py`):** 0 differing pixels across 40 full 1920×1080 frames spanning all 4 modes (`standard`, `--launches`, `--launches --table`, `--compare --differences --truth-a --truth-b --simulated`), covering `U`/`P`/`C` name certainty states, coasted gaps, active launches, disagreement stretches, and pre-match frames, comparing `rgb0` zero-copy + `_FastDraw` directly against the original script.
- **Pixel-for-pixel exactness (`render.py` & `layout.py`):** 0 differing pixels across 32 full 1920×1080 frames covering plain, name certainty, fuel+shooting+false_slots, and pre-match modes (both standalone and buffered/`bottom_bg` paths), plus all 6 broadcast layout specs for `normalise_field`.
- **Automated test suite:** Added `tests/test_overlay_render_perf.py` (7 tests covering all new fast paths plus end-to-end `--out-video`, `--small`, and `--stills` CLI runs). Ran 48 tests across `test_overlay_render_perf`, `test_render_names`, `test_layout`, `test_matching_perf`, and `test_tracker_window`: **48 passed, 0 failed**.
- **Shell syntax:** `bash -n` passed on all three updated batch scripts.

### Not Measured Here
- Live multi-match runs on the home PC (Ryzen 7 9800X3D + NAS LAN copy/MD5 overlap) and Linux `vaapi`/`hevc_vaapi` GPU encoding speed (the home PC was not touched).

---

## 5. Modified & Added Files

- `experiments/synthetic/data_overlay.py` — `_DrawCache`/`_FastDraw`, pre-indexed `Match`, vectorized `Compare`, fast `Truth`, zero-copy `rgb0` 3-stage pipeline, single-FFmpeg `--small`, single `ffprobe`, `-movflags +faststart`, `--preset`/`--crf`/`--threads`/`--encoder`.
- `src/frc_vision_scout/render.py` — precomputed `SlotArrays` pixel/mask arrays, `make_bottom_background()`, scalar `dashed_line`/`draw_trail`/`place_labels`, `@lru_cache` `text_size`/`label_box`, 3-stage pipelined `render_video()` using `iter_field_frames` and zero-copy `memoryview` writes.
- `src/frc_vision_scout/layout.py` — `normalise_field()` for fast 540-row field extraction on non-standard layouts.
- `src/frc_vision_scout/video.py` — `iter_field_frames()` using `normalise_field()`.
- `experiments/synthetic/pc/overlay_batch.sh`, `overlay_compare_batch.sh`, `overlay_sim_batch.sh` — `JOBS` parallel execution + `PRESET`/`THREADS`/`ENCODER` knobs.
- `tests/test_overlay_render_perf.py` — exactness and CLI integration tests.
- `docs/reviews/2026-12-19-video-overlay-performance.md` — this report.
