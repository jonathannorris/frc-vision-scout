# Simulated videos on R2 (running list)

Every finished simulated video is uploaded to the public share bucket `frc-share-clips` and listed here, newest
first. The owner asked for this on 14 December 2026: "upload all videos to R2 and keep a running list of them".

Base address: `https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/` + the file name. The bucket is public: anyone
with a link can watch that file. It does not list its contents, so this file is the list.

**Adding a video:** upload it, check the link answers with the file's size, add a row at the top of its table.

```bash
wrangler r2 object put frc-share-clips/<name>.mp4 --file <path> --content-type video/mp4 --remote
```

Names: `sim_<match>_<render or test>_<what>_<size>.mp4`. Never reuse a name (a link someone already has must keep
showing the same video). Only purely simulated video goes here: nothing with the real broadcast picture in it.

## Whole match: 2026oncmp2_qm75 (2 min 45 s, 4,943 frames, 30 frames a second)

| Date | What | Size | File | MB |
|---|---|---|---|---|
| 14 Dec | Render 6, whole broadcast frame, after the blind test's fixes: bar numbers the pipeline reads, field tags it decodes, robots held to 14.8 ft/s, human-player throws with launch points (751 robot shots, 517 scored, 234 missed) | 1920 x 1080 | [sim_2026oncmp2_qm75_r6_broadcast_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026oncmp2_qm75_r6_broadcast_1080p.mp4) | 55.0 |
| 14 Dec | Render 6, whole broadcast frame, smaller copy | 1280 x 720 | [sim_2026oncmp2_qm75_r6_broadcast_720p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026oncmp2_qm75_r6_broadcast_720p.mp4) | 29.6 |
| 14 Dec | Render 6, field view alone (what the position truth describes) | 1920 x 540 | [sim_2026oncmp2_qm75_r6_field.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026oncmp2_qm75_r6_field.mp4) | 22.5 |
| 14 Dec | Render 6, field view alone, smaller copy | 1280 x 360 | [sim_2026oncmp2_qm75_r6_field_1280w.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026oncmp2_qm75_r6_field_1280w.mp4) | 17.8 |
| 14 Dec | Render 5, whole broadcast frame, scripted shooting: every launch has a known shooter and outcome (771 shots, 555 scored, 216 missed), and the bar counts the simulated balls | 1920 x 1080 | [sim_2026oncmp2_qm75_r5_broadcast_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026oncmp2_qm75_r5_broadcast_1080p.mp4) | 55.4 |
| 14 Dec | Render 5, whole broadcast frame, smaller copy | 1280 x 720 | [sim_2026oncmp2_qm75_r5_broadcast_720p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026oncmp2_qm75_r5_broadcast_720p.mp4) | 29.9 |
| 14 Dec | Render 5, field view alone (what the position truth describes) | 1920 x 540 | [sim_2026oncmp2_qm75_r5_field.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026oncmp2_qm75_r5_field.mp4) | 22.7 |
| 14 Dec | Render 5, field view alone, smaller copy | 1280 x 360 | [sim_2026oncmp2_qm75_r5_field_1280w.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026oncmp2_qm75_r5_field_1280w.mp4) | 18.0 |
| 14 Dec | Render 4, whole broadcast frame: field view, both hub views, score bar, hall, moving people | 1920 x 1080 | [sim_2026oncmp2_qm75_r4_broadcast_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026oncmp2_qm75_r4_broadcast_1080p.mp4) | 50.0 |
| 14 Dec | Render 4, whole broadcast frame, smaller copy | 1280 x 720 | [sim_2026oncmp2_qm75_r4_broadcast_720p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026oncmp2_qm75_r4_broadcast_720p.mp4) | 26.7 |
| 14 Dec | Render 4, field view alone (what the truth file describes) | 1920 x 540 | [sim_2026oncmp2_qm75_r4_field.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026oncmp2_qm75_r4_field.mp4) | 20.6 |
| 14 Dec | Render 4, field view alone, smaller copy | 1280 x 360 | [sim_2026oncmp2_qm75_r4_field_1280w.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026oncmp2_qm75_r4_field_1280w.mp4) | 16.3 |
| 13 Dec | Render 3, field view: rebuilt robots, arena surroundings, still people | 1920 x 540 | [sim_2026oncmp2_qm75_r3_field.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026oncmp2_qm75_r3_field.mp4) | 12.9 |
| 13 Dec | Render 3, smaller copy | 1280 x 360 | [sim_2026oncmp2_qm75_r3_field_1280w.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026oncmp2_qm75_r3_field_1280w.mp4) | 10.0 |
| 13 Dec | Render 2, field view: hub glow matched to the real hub, bare surroundings | 1920 x 540 | [sim_2026oncmp2_qm75_r2_field.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026oncmp2_qm75_r2_field.mp4) | 11.7 |
| 13 Dec | Render 2, smaller copy | 1280 x 360 | [sim_2026oncmp2_qm75_r2_field_1280w.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026oncmp2_qm75_r2_field_1280w.mp4) | 9.3 |
| 12 Dec | Render 1, field view: the first whole match (shared on 12 Dec under this older name) | 1920 x 540 | [sim_2026oncmp2_qm75.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026oncmp2_qm75.mp4) | 11.7 |
| 12 Dec | Render 1, smaller copy | 1280 x 360 | [sim_2026oncmp2_qm75_r1_field_1280w.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026oncmp2_qm75_r1_field_1280w.mp4) | 9.3 |

## Whole match: 2026onnob_qm18, North Bay camera (2 min 44 s, 4,924 frames, 30 frames a second)

| Date | What | Size | File | MB |
|---|---|---|---|---|
| 14 Dec | Render 1, whole broadcast frame through North Bay's own camera (end-on, from the red end), gym surroundings: 422 robot shots, 267 scored, 155 missed, 99 passes, 30 human-player throws | 1920 x 1080 | [sim_2026onnob_qm18_r1_broadcast_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onnob_qm18_r1_broadcast_1080p.mp4) | 48.9 |
| 14 Dec | Render 1, whole broadcast frame, smaller copy | 1280 x 720 | [sim_2026onnob_qm18_r1_broadcast_720p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onnob_qm18_r1_broadcast_720p.mp4) | 26.2 |
| 14 Dec | Render 1, field view alone (what the position truth describes) | 1920 x 540 | [sim_2026onnob_qm18_r1_field.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onnob_qm18_r1_field.mp4) | 20.8 |
| 14 Dec | Render 1, field view alone, smaller copy | 1280 x 360 | [sim_2026onnob_qm18_r1_field_1280w.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onnob_qm18_r1_field_1280w.mp4) | 16.3 |

## Whole match: 2026onham_qm22, McMaster camera (2 min 46 s, 4,978 frames, 30 frames a second)

| Date | What | Size | File | MB |
|---|---|---|---|---|
| 14 Dec | Render 1, whole broadcast frame through McMaster's own camera (side-on, high), gym surroundings: 595 robot shots, 326 scored, 269 missed, 72 passes, 47 human-player throws | 1920 x 1080 | [sim_2026onham_qm22_r1_broadcast_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onham_qm22_r1_broadcast_1080p.mp4) | 47.0 |
| 14 Dec | Render 1, whole broadcast frame, smaller copy | 1280 x 720 | [sim_2026onham_qm22_r1_broadcast_720p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onham_qm22_r1_broadcast_720p.mp4) | 25.3 |
| 14 Dec | Render 1, field view alone (what the position truth describes) | 1920 x 540 | [sim_2026onham_qm22_r1_field.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onham_qm22_r1_field.mp4) | 20.5 |
| 14 Dec | Render 1, field view alone, smaller copy | 1280 x 360 | [sim_2026onham_qm22_r1_field_1280w.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onham_qm22_r1_field_1280w.mp4) | 15.9 |

## Autonomous test clips: 2026onwat_qm22 (20 s, 602 frames, field view)

| Date | What | Size | File | MB |
|---|---|---|---|---|
| 12 Dec | Test 4: FIRST's CAD field, the look the whole-match renders use | 1920 x 540 | [sim_2026onwat_qm22_auto_t4_cad_field.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onwat_qm22_auto_t4_cad_field.mp4) | 1.1 |
| 12 Dec | Test 4, smaller copy | 1280 x 360 | [sim_2026onwat_qm22_auto_t4_cad_field_1280w.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onwat_qm22_auto_t4_cad_field_1280w.mp4) | 0.9 |
| 12 Dec | Test 3: Cycles, robots kept from overlapping each other and the structures | 1920 x 540 | [sim_2026onwat_qm22_auto_t3_contact.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onwat_qm22_auto_t3_contact.mp4) | 0.7 |
| 12 Dec | Test 2: first Cycles render, hand-built field | 1920 x 540 | [sim_2026onwat_qm22_auto_t2_cycles.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onwat_qm22_auto_t2_cycles.mp4) | 0.8 |
| 12 Dec | Test 1: flat-shaded stand-in drawn without Blender | 1920 x 540 | [sim_2026onwat_qm22_auto_t1_flat.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onwat_qm22_auto_t1_flat.mp4) | 1.4 |
| 12 Dec | The very first clip: flat stand-in with broadcast-style blur and noise added (10 s, source frames 3600 to 3899) | 1920 x 540 | [sim_clip1_flat_degraded.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_clip1_flat_degraded.mp4) | 1.0 |

## People-motion previews (flat-shaded, drawn on the Mac, not renders)

| Date | What | Size | File | MB |
|---|---|---|---|---|
| 13 Dec | The arena through the field camera, 20 s at 10 frames a second | 960 x 270 | [sim_people_arena_motion_flat.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_people_arena_motion_flat.mp4) | 1.5 |
| 13 Dec | Line-up of each kind of motion, front and back, 24 s at 10 frames a second | 1280 x 720 | [sim_people_lineup_motion_flat.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_people_lineup_motion_flat.mp4) | 1.1 |

## Not uploaded

- Three comparison clips with the simulated picture next to the real broadcast (`auto_qm22_*_over_real.mp4` under
  `data/work/synth_20261212/auto1` and `auto2`): they contain the real broadcast picture, which does not go on a
  public bucket.
- The recorded data drawn on the real 2026oncmp2_qm75 video (`tracks2_2026oncmp2_qm75_*.mp4` and, with shooting and passing
  marks, `shots_2026oncmp2_qm75_*.mp4` and the same for 610's other 13 championship matches under
  `synthetic_20261212/overlay_610_cmp2/`, on the NAS under
  `synthetic_20261212/overlay_qm75/`; and all 14 redrawn with the own-zone pass rule as `passfix_<match>_*.mp4` under
  `synthetic_20261212/overlay_610_cmp2_passfix/`): real broadcast picture.
- Test snippets of 3 and 12 frames (`bview1/render_t4`, `bview2/render_s1`): under half a second each.
