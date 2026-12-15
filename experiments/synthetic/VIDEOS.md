# Videos on R2 (running list)

Every finished simulated video, and since 15 December every finished overlay video, is uploaded to the public share
bucket `frc-share-clips` and listed here, newest first. The owner asked for this on 14 December 2026: "upload all videos to R2 and keep a running list of them".

Base address: `https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/` + the file name. The bucket is public: anyone
with a link can watch that file. It does not list its contents, so this file is the list.

**Adding a video:** upload it, check the link answers with the file's size, add a row at the top of its table.

```bash
wrangler r2 object put frc-share-clips/<name>.mp4 --file <path> --content-type video/mp4 --remote
```

Names: `sim_<match>_<render or test>_<what>_<size>.mp4` for simulated video, `overlay_<match>_<what>_<size>.mp4` for
recorded data drawn on a real match video. Never reuse a name (a link someone already has must keep showing the same
video).

Until 15 December only purely simulated video went here, and anything showing the real broadcast picture stayed on
the NAS. That day the owner asked for the overlay videos to go up as well ("upload the overlay videos to R2 and add
all to the artifact", then "uploading all the videos"), so videos with the real broadcast picture are now on the
bucket too. The same list, with links, is on the explainer page.

## Recorded data drawn on real match video: team 610 at the provincial championship (2026oncmp2)

The pipeline's recorded data for a match, drawn on that match's own broadcast video by `data_overlay.py`. These show
the real broadcast picture. Every video has each robot's box, team number, speed in ft/s and the last 1.5 seconds of
its track; the ones with marks also show a robot shooting at its hub (yellow) or passing (green) and draw each
detected launch as a line. Each is the whole match video (3 min 10 s to 3 min 38 s, 5,719 to 6,535 frames).

| Date | Match | What | Size | File | MB |
|---|---|---|---|---|---|
| 15 Dec | Playoff match sf9m1 | Shooting and passing marks, own-zone pass rule | 1920 x 1080 | [overlay_2026oncmp2_sf9m1_v2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_sf9m1_v2_1080p.mp4) | 124.8 |
| 15 Dec | Playoff match sf9m1 | Shooting and passing marks, own-zone pass rule | 1280 x 720 | [overlay_2026oncmp2_sf9m1_v2_720p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_sf9m1_v2_720p.mp4) | 23.4 |
| 15 Dec | Playoff match sf6m1 | Shooting and passing marks, own-zone pass rule | 1920 x 1080 | [overlay_2026oncmp2_sf6m1_v2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_sf6m1_v2_1080p.mp4) | 131.9 |
| 15 Dec | Playoff match sf6m1 | Shooting and passing marks, own-zone pass rule | 1280 x 720 | [overlay_2026oncmp2_sf6m1_v2_720p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_sf6m1_v2_720p.mp4) | 23.3 |
| 15 Dec | Playoff match sf4m1 | Shooting and passing marks, own-zone pass rule | 1920 x 1080 | [overlay_2026oncmp2_sf4m1_v2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_sf4m1_v2_1080p.mp4) | 124.7 |
| 15 Dec | Playoff match sf4m1 | Shooting and passing marks, own-zone pass rule | 1280 x 720 | [overlay_2026oncmp2_sf4m1_v2_720p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_sf4m1_v2_720p.mp4) | 23.5 |
| 15 Dec | Qualification 96 | Shooting and passing marks, own-zone pass rule | 1920 x 1080 | [overlay_2026oncmp2_qm96_v2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm96_v2_1080p.mp4) | 130.1 |
| 15 Dec | Qualification 96 | Shooting and passing marks, own-zone pass rule | 1280 x 720 | [overlay_2026oncmp2_qm96_v2_720p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm96_v2_720p.mp4) | 25.4 |
| 15 Dec | Qualification 85 | Shooting and passing marks, own-zone pass rule | 1920 x 1080 | [overlay_2026oncmp2_qm85_v2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm85_v2_1080p.mp4) | 121.6 |
| 15 Dec | Qualification 85 | Shooting and passing marks, own-zone pass rule | 1280 x 720 | [overlay_2026oncmp2_qm85_v2_720p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm85_v2_720p.mp4) | 25.6 |
| 15 Dec | Qualification 75 | Shooting and passing marks, own-zone pass rule | 1920 x 1080 | [overlay_2026oncmp2_qm75_v2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm75_v2_1080p.mp4) | 123.9 |
| 15 Dec | Qualification 75 | Shooting and passing marks, own-zone pass rule | 1280 x 720 | [overlay_2026oncmp2_qm75_v2_720p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm75_v2_720p.mp4) | 23.4 |
| 15 Dec | Qualification 67 | Shooting and passing marks, own-zone pass rule | 1920 x 1080 | [overlay_2026oncmp2_qm67_v2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm67_v2_1080p.mp4) | 106.9 |
| 15 Dec | Qualification 67 | Shooting and passing marks, own-zone pass rule | 1280 x 720 | [overlay_2026oncmp2_qm67_v2_720p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm67_v2_720p.mp4) | 23.4 |
| 15 Dec | Qualification 59 | Shooting and passing marks, own-zone pass rule | 1920 x 1080 | [overlay_2026oncmp2_qm59_v2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm59_v2_1080p.mp4) | 116.9 |
| 15 Dec | Qualification 59 | Shooting and passing marks, own-zone pass rule | 1280 x 720 | [overlay_2026oncmp2_qm59_v2_720p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm59_v2_720p.mp4) | 23.2 |
| 15 Dec | Qualification 53 | Shooting and passing marks, own-zone pass rule | 1920 x 1080 | [overlay_2026oncmp2_qm53_v2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm53_v2_1080p.mp4) | 110.0 |
| 15 Dec | Qualification 53 | Shooting and passing marks, own-zone pass rule | 1280 x 720 | [overlay_2026oncmp2_qm53_v2_720p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm53_v2_720p.mp4) | 23.6 |
| 15 Dec | Qualification 46 | Shooting and passing marks, own-zone pass rule | 1920 x 1080 | [overlay_2026oncmp2_qm46_v2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm46_v2_1080p.mp4) | 114.5 |
| 15 Dec | Qualification 46 | Shooting and passing marks, own-zone pass rule | 1280 x 720 | [overlay_2026oncmp2_qm46_v2_720p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm46_v2_720p.mp4) | 25.4 |
| 15 Dec | Qualification 41 | Shooting and passing marks, own-zone pass rule | 1920 x 1080 | [overlay_2026oncmp2_qm41_v2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm41_v2_1080p.mp4) | 113.0 |
| 15 Dec | Qualification 41 | Shooting and passing marks, own-zone pass rule | 1280 x 720 | [overlay_2026oncmp2_qm41_v2_720p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm41_v2_720p.mp4) | 25.7 |
| 15 Dec | Qualification 29 | Shooting and passing marks, own-zone pass rule | 1920 x 1080 | [overlay_2026oncmp2_qm29_v2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm29_v2_1080p.mp4) | 116.9 |
| 15 Dec | Qualification 29 | Shooting and passing marks, own-zone pass rule | 1280 x 720 | [overlay_2026oncmp2_qm29_v2_720p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm29_v2_720p.mp4) | 25.8 |
| 15 Dec | Qualification 13 | Shooting and passing marks, own-zone pass rule | 1920 x 1080 | [overlay_2026oncmp2_qm13_v2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm13_v2_1080p.mp4) | 105.1 |
| 15 Dec | Qualification 13 | Shooting and passing marks, own-zone pass rule | 1280 x 720 | [overlay_2026oncmp2_qm13_v2_720p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm13_v2_720p.mp4) | 23.7 |
| 15 Dec | Qualification 8 | Shooting and passing marks, own-zone pass rule | 1920 x 1080 | [overlay_2026oncmp2_qm8_v2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm8_v2_1080p.mp4) | 114.3 |
| 15 Dec | Qualification 8 | Shooting and passing marks, own-zone pass rule | 1280 x 720 | [overlay_2026oncmp2_qm8_v2_720p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm8_v2_720p.mp4) | 23.4 |
| 14 Dec | Qualification 75 | Tracks only, no launch marks, boxes not smoothed | 1920 x 1080 | [overlay_2026oncmp2_qm75_tracks_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm75_tracks_1080p.mp4) | 121.8 |
| 14 Dec | Qualification 75 | Tracks only, no launch marks, boxes not smoothed | 1280 x 720 | [overlay_2026oncmp2_qm75_tracks_720p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm75_tracks_720p.mp4) | 23.4 |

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
| 12 Dec | Test 3 (Cycles, contact) over the real broadcast picture, for comparing the two (uploaded 15 Dec) | 1920 x 1080 | [sim_2026onwat_qm22_auto_t3_over_real.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onwat_qm22_auto_t3_over_real.mp4) | 6.8 |
| 12 Dec | Test 2 (first Cycles render) over the real broadcast picture (uploaded 15 Dec) | 1920 x 1080 | [sim_2026onwat_qm22_auto_t2_over_real.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onwat_qm22_auto_t2_over_real.mp4) | 7.1 |
| 12 Dec | Test 1 (flat stand-in) over the real broadcast picture (uploaded 15 Dec) | 1920 x 1080 | [sim_2026onwat_qm22_auto_t1_over_real.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onwat_qm22_auto_t1_over_real.mp4) | 7.6 |

## People-motion previews (flat-shaded, drawn on the Mac, not renders)

| Date | What | Size | File | MB |
|---|---|---|---|---|
| 13 Dec | The arena through the field camera, 20 s at 10 frames a second | 960 x 270 | [sim_people_arena_motion_flat.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_people_arena_motion_flat.mp4) | 1.5 |
| 13 Dec | Line-up of each kind of motion, front and back, 24 s at 10 frames a second | 1280 x 720 | [sim_people_lineup_motion_flat.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_people_lineup_motion_flat.mp4) | 1.1 |

## Not uploaded

- The first set of overlay videos with shooting and passing marks (`shots_<match>_*.mp4` for 610's 14 championship
  matches, on the NAS under `synthetic_20261212/overlay_610_cmp2/` and `overlay_qm75/`): drawn before the own-zone
  pass rule, so 288 of their launches carry the old "pass" label. The redrawn set above replaces them.
- Two earlier drafts of the tracks-only overlay of qualification 75 (`overlay_2026oncmp2_qm75_*.mp4` and
  `tracks_2026oncmp2_qm75_*.mp4` in `overlay_qm75/` on the NAS), replaced by the tracks-only video above.
- Test snippets of 3 and 12 frames (`bview1/render_t4`, `bview2/render_s1`): under half a second each.
