# Videos on R2 (running list)

**The NAS copies in `FRC Match Tracker Data/overlay_*` were deleted on 22 December 2026; the public address is the only copy.** Never remove those files from the bucket.

Every finished simulated video, and since 15 December every finished overlay video, is uploaded to the public share
bucket `frc-share-clips` and listed here, newest first.

Base address: `https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/` + the file name. The bucket is public: anyone
with a link can watch that file. It does not list its contents, so this file is the list.

**Adding a video:** upload it, check the link answers with the file's size, add a row at the top of its table.

```bash
wrangler r2 object put frc-share-clips/<name>.mp4 --file <path> --content-type video/mp4 --remote
```

Names: `sim_<match>_<render or test>_<what>_<size>.mp4` for simulated video, `overlay_<match>_<what>_<size>.mp4` for
recorded data drawn on a real match video. Never reuse a name (a link someone already has must keep showing the same
video).

**All downloads** (exact data of 2024 to 2026, training packages, bumper pictures, people, one match ready to draw) are listed in [DATA.md](DATA.md), with what made them. The 2024 and 2025 data comes from `past_seasons/public_data.py`.

**The exact data of a simulated match** goes up beside its video as `sim_<match>_data.zip`, made by `dashboard/sim_matches.py`. The website's Data page (`/data`) lists every
match in that script (41 on 28 December). A new simulated match gets a row in its `MATCHES`; then run it and upload the ZIP. The website is released separately.

Until 15 December only purely simulated video went here, and anything showing the real broadcast picture stayed on
the NAS. That day the owner asked for the overlay videos to go up as well, so videos with the real broadcast picture are now on the
bucket too. The same list, with links, is on the explainer page, and the overlay videos have a page of their own.

Overlay videos are 1080p only from 15 December (the owner's choice). The 720p copies had been made to fit the 30 MB limit on files sent to a phone; they were taken off the bucket
and the lists that day, and their names stay retired.

## Twenty-two new matches (28 December)

Fourteen Ontario matches and eight from Houston (one for each division except Daly, which has an earlier one, and Einstein's final 3). Each is a whole match in the screen layout,
cameras, light and hall of its own broadcast, with six robots modelled on the teams that played. Robots follow the real match; what they score is made up. The exact data
(`sim_<match>_data.zip`) and the training packages are listed in [DATA.md](DATA.md). Checked by Claude, not by a person: every frame scanned for black flashes and repeats, the
score bar read back, robots and fuel compared with the exact record, stills beside the real broadcast.

| Date | What | Size | File | MB |
|---|---|---|---|---|
| 28 Dec | McMaster, qualification 2 | 1920 x 1080 | [sim_2026onham_qm2_dec28_broadcast_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onham_qm2_dec28_broadcast_1080p.mp4) | 53.9 |
| 28 Dec | North Bay, qualification 36 | 1920 x 1080 | [sim_2026onnob_qm36_dec28b_broadcast_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onnob_qm36_dec28b_broadcast_1080p.mp4) | 42.6 |
| 28 Dec | Humber, qualification 10 | 1920 x 1080 | [sim_2026ontor_qm10_dec28_broadcast_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026ontor_qm10_dec28_broadcast_1080p.mp4) | 40.3 |
| 28 Dec | Humber, final 1 | 1920 x 1080 | [sim_2026ontor_f1m1_dec28_broadcast_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026ontor_f1m1_dec28_broadcast_1080p.mp4) | 46.3 |
| 28 Dec | Durham, qualification 6 | 1920 x 1080 | [sim_2026onosh_qm6_dec28_broadcast_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onosh_qm6_dec28_broadcast_1080p.mp4) | 42.1 |
| 28 Dec | Waterloo, qualification 9 | 1920 x 1080 | [sim_2026onwat_qm9_dec28_broadcast_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onwat_qm9_dec28_broadcast_1080p.mp4) | 48.9 |
| 28 Dec | Waterloo, qualification 17 | 1920 x 1080 | [sim_2026onwat_qm17_dec28_broadcast_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onwat_qm17_dec28_broadcast_1080p.mp4) | 50.5 |
| 28 Dec | Windsor Essex, qualification 11 | 1920 x 1080 | [sim_2026onwin_qm11_dec28_broadcast_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onwin_qm11_dec28_broadcast_1080p.mp4) | 41.4 |
| 28 Dec | Georgian, qualification 30 | 1920 x 1080 | [sim_2026onbar_qm30_dec28_broadcast_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onbar_qm30_dec28_broadcast_1080p.mp4) | 33.0 |
| 28 Dec | Georgian, qualification 60 | 1920 x 1080 | [sim_2026onbar_qm60_dec28b_broadcast_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onbar_qm60_dec28b_broadcast_1080p.mp4) | 40.0 |
| 28 Dec | Niagara, qualification 52 | 1920 x 1080 | [sim_2026onwel_qm52_dec28_broadcast_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onwel_qm52_dec28_broadcast_1080p.mp4) | 36.7 |
| 28 Dec | Ontario provincials, Science, semifinal 4 | 1920 x 1080 | [sim_2026oncmp1_sf4m1_dec28_broadcast_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026oncmp1_sf4m1_dec28_broadcast_1080p.mp4) | 68.9 |
| 28 Dec | Ontario provincials, Technology, qualification 14 | 1920 x 1080 | [sim_2026oncmp2_qm14_dec28_broadcast_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026oncmp2_qm14_dec28_broadcast_1080p.mp4) | 63.2 |
| 28 Dec | Ontario provincials, final 2 | 1920 x 1080 | [sim_2026oncmp_f1m2_dec28_broadcast_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026oncmp_f1m2_dec28_broadcast_1080p.mp4) | 71.3 |
| 28 Dec | Championship, Archimedes, qualification 47 | 1920 x 1080 | [sim_2026arc_qm47_dec28_broadcast_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026arc_qm47_dec28_broadcast_1080p.mp4) | 92.0 |
| 28 Dec | Championship, Curie, qualification 43 | 1920 x 1080 | [sim_2026cur_qm43_dec28_broadcast_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026cur_qm43_dec28_broadcast_1080p.mp4) | 89.8 |
| 28 Dec | Championship, Galileo, qualification 2 | 1920 x 1080 | [sim_2026gal_qm2_dec28_broadcast_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026gal_qm2_dec28_broadcast_1080p.mp4) | 87.5 |
| 28 Dec | Championship, Hopper, qualification 21 | 1920 x 1080 | [sim_2026hop_qm21_dec28_broadcast_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026hop_qm21_dec28_broadcast_1080p.mp4) | 92.3 |
| 28 Dec | Championship, Johnson, qualification 29 | 1920 x 1080 | [sim_2026joh_qm29_dec28_broadcast_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026joh_qm29_dec28_broadcast_1080p.mp4) | 85.1 |
| 28 Dec | Championship, Milstein, qualification 40 | 1920 x 1080 | [sim_2026mil_qm40_dec28_broadcast_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026mil_qm40_dec28_broadcast_1080p.mp4) | 91.7 |
| 28 Dec | Championship, Newton, qualification 59 | 1920 x 1080 | [sim_2026new_qm59_dec28_broadcast_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026new_qm59_dec28_broadcast_1080p.mp4) | 92.4 |
| 28 Dec | Championship, Einstein, final 3 | 1920 x 1080 | [sim_2026cmptx_f1m3_dec28_broadcast_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026cmptx_f1m3_dec28_broadcast_1080p.mp4) | 113.0 |

Known limits: Windsor Essex qualification 11 ends about 12 seconds before the end of the match, as the real recording does. Humber's broadcast has one camera, so its two matches have no alliance
views. In Einstein's final 3 red scores far less than in the real match. Robots cannot tip over. The Hopper field picture is brighter than the real one.

Two were drawn again the same day with proper flags in the hall: `sim_2026onbar_qm60_dec28_broadcast_1080p.mp4` and `sim_2026onnob_qm36_dec28_broadcast_1080p.mp4` (and their
training packages) stay up, replaced by the `dec28b` files above. Robots and fuel are the same in both.

## Whole matches of 2024 and 2025 (26 December)

Six finals of the last two seasons, each in the screen layout, cameras, light and hall of its own broadcast. Whole match, exact truth for the simulated picture.
Robots follow the places read from the real video; facings, scores and pieces were read by Claude, not checked by a person. Now and then a robot is off its real place for a few seconds.
The 2024 provincials' final 1 is the first with moving
people, robot lights and the broadcast's own clock. It was drawn again on 1 January 2027: robots speed up and brake no harder than their wheels can grip, notes go in
through the intake and out through the shooter or the amp arm, and loose notes move by physics. AI models compared it with the real video.
The 2025 provincials' final 1 was drawn again the same day in the same way. Still not right there: some algae are not gripped naturally, loose coral can lie up to about 2 ft
from its real place, algae in the net overlap a little, and the cages hang still.

| Date | What | Size | File | MB |
|---|---|---|---|---|
| 1 Jan | 2025 Ontario provincials, final 1 | 1920 x 1080 | [sim_2025oncmp_f1m1_jan1b_broadcast_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2025oncmp_f1m1_jan1b_broadcast_1080p.mp4) | 80.4 |
| 26 Dec | 2025 Ontario provincials, final 2 | 1920 x 1080 | [sim_2025oncmp_f1m2_dec27_broadcast_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2025oncmp_f1m2_dec27_broadcast_1080p.mp4) | 75.7 |
| 26 Dec | 2025 Championship, Einstein, final 1 | 1920 x 1080 | [sim_2025cmptx_f1m1_dec27_broadcast_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2025cmptx_f1m1_dec27_broadcast_1080p.mp4) | 64.8 |
| 1 Jan | 2024 Ontario provincials, final 1 | 1920 x 1080 | [sim_2024oncmp_f1m1_jan1_broadcast_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2024oncmp_f1m1_jan1_broadcast_1080p.mp4) | 106.5 |
| 26 Dec | 2024 Ontario provincials, final 2 | 1920 x 1080 | [sim_2024oncmp_f1m2_dec27_broadcast_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2024oncmp_f1m2_dec27_broadcast_1080p.mp4) | 115.6 |
| 25 Dec | 2024 Championship, Einstein, final 1 | 1920 x 1080 | [sim_2024cmptx_f1m1_dec25_broadcast_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2024cmptx_f1m1_dec25_broadcast_1080p.mp4) | 96.1 |

Earlier versions of three of them stay up, replaced by the ones above: `sim_2024oncmp_f1m1_dec25_broadcast_1080p.mp4` and `sim_2025oncmp_f1m2_dec26_broadcast_1080p.mp4` (some robots
faced the wrong way) and `sim_2025oncmp_f1m1_dec25_broadcast_1080p.mp4` (older hall and light). Also replaced: `sim_2024oncmp_f1m1_dec26_broadcast_1080p.mp4` and
`sim_2024oncmp_f1m2_dec26_broadcast_1080p.mp4` (black flashes on the speaker);
`sim_2025oncmp_f1m1_dec26_broadcast_1080p.mp4` and `sim_2025cmptx_f1m1_dec26_broadcast_1080p.mp4` (robots let go of the coral less truly);
`sim_2025oncmp_f1m2_dec26b_broadcast_1080p.mp4` (the same, and 3683 and 4476 stood in the wrong place from 0:36 to 0:22);
`sim_2024oncmp_f1m1_dec27_broadcast_1080p.mp4` (robots sped up too hard, notes appeared in robots, and amp scoring looked wrong);
`sim_2025oncmp_f1m1_dec27_broadcast_1080p.mp4` (robots sped up too hard and moved in the pause after auto, coral and algae appeared in robots).

## The fifteen matches in the new look (22 December)

Twelve matches drawn again (one for every Ontario district event, two of the Ontario provincials and two of the FIRST Championship) and three new ones (the first
three rows), with modelled people, the third realism pass and robots steadied in all three cameras. Whole broadcast frame, whole match, exact truth. Qualification 75 in the same look is render 8 below.

The exact data of these fifteen matches and of four older ones (qualification 75, provincials Technology qualification 3, McMaster qualification 22, North Bay
qualification 18) is public too, one small ZIP a match: every robot's place in every frame, every piece of fuel sent, and the totals. It sits at
the same address as the videos, named sim_2026onham_qm59_data.zip and so on.

| Date | What | Size | File | MB |
|---|---|---|---|---|
| 22 Dec | Niagara, semifinal 11 | 1920 x 1080 | [sim_2026onwel_sf11m1_dec22_broadcast_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onwel_sf11m1_dec22_broadcast_1080p.mp4) | 43.0 |
| 22 Dec | McMaster, qualification 59 | 1920 x 1080 | [sim_2026onham_qm59_dec22_broadcast_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onham_qm59_dec22_broadcast_1080p.mp4) | 58.4 |
| 22 Dec | Ontario provincials, Science division, semifinal 1 | 1920 x 1080 | [sim_2026oncmp1_sf1m1_dec22_broadcast_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026oncmp1_sf1m1_dec22_broadcast_1080p.mp4) | 70.0 |
| 22 Dec | McMaster, qualification 47 | 1920 x 1080 | [sim_2026onham_qm47_dec22_broadcast_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onham_qm47_dec22_broadcast_1080p.mp4) | 53.5 |
| 22 Dec | North Bay, qualification 2 | 1920 x 1080 | [sim_2026onnob_qm2_dec22_broadcast_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onnob_qm2_dec22_broadcast_1080p.mp4) | 42.1 |
| 22 Dec | Humber, qualification 48 | 1920 x 1080 | [sim_2026ontor_qm48_dec22_broadcast_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026ontor_qm48_dec22_broadcast_1080p.mp4) | 51.6 |
| 22 Dec | Durham, qualification 55 | 1920 x 1080 | [sim_2026onosh_qm55_dec22_broadcast_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onosh_qm55_dec22_broadcast_1080p.mp4) | 40.6 |
| 22 Dec | Waterloo, qualification 10 | 1920 x 1080 | [sim_2026onwat_qm10_dec22_broadcast_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onwat_qm10_dec22_broadcast_1080p.mp4) | 48.5 |
| 22 Dec | Windsor Essex, qualification 61 | 1920 x 1080 | [sim_2026onwin_qm61_dec22_broadcast_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onwin_qm61_dec22_broadcast_1080p.mp4) | 44.4 |
| 22 Dec | Georgian, qualification 46 | 1920 x 1080 | [sim_2026onbar_qm46_dec22_broadcast_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onbar_qm46_dec22_broadcast_1080p.mp4) | 40.4 |
| 22 Dec | Niagara, qualification 7 | 1920 x 1080 | [sim_2026onwel_qm7_dec22_broadcast_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onwel_qm7_dec22_broadcast_1080p.mp4) | 42.0 |
| 22 Dec | Ontario provincials, Science division, qualification 60 | 1920 x 1080 | [sim_2026oncmp1_qm60_dec22_broadcast_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026oncmp1_qm60_dec22_broadcast_1080p.mp4) | 74.2 |
| 22 Dec | Ontario provincials, final 1 | 1920 x 1080 | [sim_2026oncmp_f1m1_dec22_broadcast_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026oncmp_f1m1_dec22_broadcast_1080p.mp4) | 74.1 |
| 22 Dec | Championship, Daly division, qualification 45 | 1920 x 1080 | [sim_2026dal_qm45_dec22_broadcast_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026dal_qm45_dec22_broadcast_1080p.mp4) | 90.5 |
| 22 Dec | Championship, Einstein, semifinal 5 | 1920 x 1080 | [sim_2026cmptx_sf5m1_dec22_broadcast_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026cmptx_sf5m1_dec22_broadcast_1080p.mp4) | 120.8 |

## Simulated matches: bumper reader against visual matcher (truth known)

Twelve simulated matches (experiment 64): ten of the 18 December batch and two drawn in the 2026 Championship's
screen layout (19 December), each named twice by the pipeline from the same
detections and camera fit, drawn on the match's own simulated broadcast by `data_overlay.py --compare --truth-a
--truth-b --simulated`. "B" is the bumper-number reader, "V" the visual matcher (main variant: reference pictures cut
from the same match, on robots the reader had read with confidence, from the other half of the match; two runs
spliced at half time). The robots are simulated: a robot wearing number N is not the real team N, and each video says
so in its top-left corner. Because the truth is known, every name carries a mark: green ✓ right, red ✗ wrong ("truth
N" added when neither side is right), grey ? where the track is on no robot (more than 3.3 ft from every true
position), one mark when both name it alike, "B ✓ V ✗" when they differ. Magenta rings, "B only" and the light "V"
boxes mean what they mean in the real-match comparisons below. The panel keeps each side's robot-seconds wrong by
truth so far and for the whole match, and lists each stretch of half a second or more named differently with its
outcome by truth. Over the twelve matches the reader was wrong for 25.2 robot-seconds and the matcher for 45.6, of
about 11,610 tracked robot-seconds. Daly qualification 45 and Einstein semifinal 5 match 1 use the Championship layout
(score bar on top, blue on the left, a taller field picture); the panel sits under the field picture there too and no
label goes over the bar. Daly: neither side wrong. Einstein: the reader never wrong, the matcher 2.7 s wrong in one
stretch (frames 2,327 to 2,408, red 9470 named 5940). North Bay is the corrected render (render 2): reader 8.1 s,
matcher 20.9 s wrong. On the first North Bay render (start fault) the matcher had the two blue robots 7480 and 10015
swapped for half the match (193.3 s wrong); that did not repeat on the re-render although only its first 60 frames
differ visibly, so that result is sensitive to small picture differences. Frame count and rate of every video were
checked against its broadcast, four frames of each looked at (one early, the two frames either side of the half-time splice, one at a
difference or late) and the final tally compared with the scoring tables, all by a Claude agent, not a person.
Speeds in ft/s; box sizes, speeds and fuel marks are the reader side's. 30 fps, with the broadcast's sound.

| Date | Simulated match | What | B wrong | V wrong | Named differently | Listed stretches | Size | File | MB |
|---|---|---|---|---|---|---|---|---|---|
| 18 Dec | Georgian camera, qualification 46 | Georgian qualification 46 (simulated): bumper reader against visual matcher, marked by truth | 0.0 s | 0.1 s | 0.0 s | 0 | 1920 x 1080 | [sim_2026onbar_qm46_r1_compare_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onbar_qm46_r1_compare_1080p.mp4) | 73.7 |
| 18 Dec | Humber camera, qualification 48 | Humber qualification 48 (simulated): bumper reader against visual matcher, marked by truth | 0.0 s | 0.0 s | 0.0 s | 0 | 1920 x 1080 | [sim_2026ontor_qm48_r1_compare_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026ontor_qm48_r1_compare_1080p.mp4) | 76.4 |
| 18 Dec | McMaster camera, qualification 47 (render 2) | McMaster qualification 47 (simulated, render 2): bumper reader against visual matcher, marked by truth | 0.0 s | 0.0 s | 0.0 s | 0 | 1920 x 1080 | [sim_2026onham_qm47_r2_compare_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onham_qm47_r2_compare_1080p.mp4) | 69.6 |
| 18 Dec | Niagara camera, qualification 7 | Niagara qualification 7 (simulated): bumper reader against visual matcher, marked by truth | 7.3 s | 4.4 s | 14.7 s | 5 | 1920 x 1080 | [sim_2026onwel_qm7_r1_compare_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onwel_qm7_r1_compare_1080p.mp4) | 74.9 |
| 18 Dec | Provincials Technology division camera, qualification 3 | Ontario provincials, Technology division, qualification 3 (simulated): bumper reader against visual matcher, marked by truth | 2.2 s | 3.6 s | 4.2 s | 3 | 1920 x 1080 | [sim_2026oncmp2_qm3_r1_compare_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026oncmp2_qm3_r1_compare_1080p.mp4) | 64.5 |
| 18 Dec | Windsor Essex camera, qualification 61 | Windsor Essex qualification 61 (simulated): bumper reader against visual matcher, marked by truth | 2.3 s | 0.0 s | 2.2 s | 2 | 1920 x 1080 | [sim_2026onwin_qm61_r1_compare_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onwin_qm61_r1_compare_1080p.mp4) | 70.9 |
| 18 Dec | Provincials Science division camera, qualification 60 | Ontario provincials, Science division, qualification 60 (simulated): bumper reader against visual matcher, marked by truth | 2.0 s | 11.8 s | 17.3 s | 6 | 1920 x 1080 | [sim_2026oncmp1_qm60_r1_compare_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026oncmp1_qm60_r1_compare_1080p.mp4) | 75.5 |
| 18 Dec | Provincials final camera, final 1 | Ontario provincials final 1 (simulated): bumper reader against visual matcher, marked by truth | 3.2 s | 2.0 s | 1.0 s | 1 | 1920 x 1080 | [sim_2026oncmp_f1m1_r1_compare_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026oncmp_f1m1_r1_compare_1080p.mp4) | 80.4 |
| 18 Dec | Waterloo camera, qualification 10 (render 2) | Waterloo qualification 10 (simulated, render 2): bumper reader against visual matcher, marked by truth | 0.0 s | 0.0 s | 0.0 s | 0 | 1920 x 1080 | [sim_2026onwat_qm10_r2_compare_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onwat_qm10_r2_compare_1080p.mp4) | 64.2 |
| 18 Dec | North Bay camera, qualification 2 (render 2) | North Bay qualification 2 (simulated, render 2): bumper reader against visual matcher, marked by truth | 8.1 s | 20.9 s | 27.4 s | 9 | 1920 x 1080 | [sim_2026onnob_qm2_r2_compare_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onnob_qm2_r2_compare_1080p.mp4) | 63.1 |
| 19 Dec | Daly division camera, qualification 45 (Championship layout) | Daly qualification 45 (simulated, Championship layout): bumper reader against visual matcher, marked by truth | 0.0 s | 0.0 s | 0.0 s | 0 | 1920 x 1080 | [sim_2026dal_qm45_r1_compare_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026dal_qm45_r1_compare_1080p.mp4) | 75.5 |
| 19 Dec | Einstein camera, semifinal 5 match 1 (Championship layout) | Einstein semifinal 5 match 1 (simulated, Championship layout): bumper reader against visual matcher, marked by truth | 0.0 s | 2.7 s | 2.8 s | 1 | 1920 x 1080 | [sim_2026cmptx_sf5m1_r1_compare_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026cmptx_sf5m1_r1_compare_1080p.mp4) | 75.8 |

Waterloo, McMaster and North Bay are drawn on their corrected render 2. Earlier render, kept for reference (also 0.0 s
wrong on both sides): Waterloo render 1
[sim_2026onwat_qm10_r1_compare_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onwat_qm10_r1_compare_1080p.mp4)
(63.3 MB) and McMaster render 1b
[sim_2026onham_qm47_r1b_compare_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onham_qm47_r1b_compare_1080p.mp4)
(71.2 MB).

## Bumper reader against visual matcher, drawn on real match video (26 matches)

One match's robots named two ways from the same detections, camera fit and video, drawn on the broadcast by
`data_overlay.py --compare` (experiment 56, 18 December): "B" is the bumper-number reader, "V" the appearance
("visual") matcher. A robot both name alike gets the usual box and label. One they name differently gets a magenta
ring and a label `B 4414 | V 8393 #3` (#3 is the listed stretch). A robot with no partner on the other side within
0.75 m (about 2.5 ft) gets a grey "B only" tag, and the visual side's robot is drawn light. A panel under the field
view keeps the running robot-seconds named differently and each active stretch with its "Claude check": a Claude
agent's judgement from three stills, not a person's (of the 218 stretches: visual right 23, bumper right 6, could not
tell 189). Box sizes, speeds, scoring and pass marks and fuel lines are the bumper side's. 14 are team 610's matches at
Ontario provincials, Technology division (30 fps); 12 are Daly-division matches of the world Championship that were flagged for an
identity check, so harder than average (60 fps videos, drawn at the 30 per second the pipeline read). Each is the
whole match video (3 min 10 s to 3 min 38 s), with sound. "Named differently" is robot-seconds of all paired
robot-seconds in the match.

| Date | Event | Match | What | Stretches | Named differently | Visual right | Bumper right | Could not tell | Size | File | MB |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 18 Dec | Ontario provincials, Technology division | Qualification 8 | Bumper reader against visual matcher | 4 | 11.6 of 1,084 s | 0 | 0 | 4 | 1920 x 1080 | [overlay_2026oncmp2_qm8_compare_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm8_compare_1080p.mp4) | 114.7 |
| 18 Dec | Ontario provincials, Technology division | Qualification 13 | Bumper reader against visual matcher | 9 | 126.0 of 1,032 s | 1 | 1 | 7 | 1920 x 1080 | [overlay_2026oncmp2_qm13_compare_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm13_compare_1080p.mp4) | 106.6 |
| 18 Dec | Ontario provincials, Technology division | Qualification 29 | Bumper reader against visual matcher | 18 | 83.7 of 1,144 s | 0 | 0 | 18 | 1920 x 1080 | [overlay_2026oncmp2_qm29_compare_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm29_compare_1080p.mp4) | 119.5 |
| 18 Dec | Ontario provincials, Technology division | Qualification 41 | Bumper reader against visual matcher | 8 | 109.9 of 1,140 s | 2 | 0 | 6 | 1920 x 1080 | [overlay_2026oncmp2_qm41_compare_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm41_compare_1080p.mp4) | 114.5 |
| 18 Dec | Ontario provincials, Technology division | Qualification 46 | Bumper reader against visual matcher | 2 | 4.2 of 1,183 s | 0 | 0 | 2 | 1920 x 1080 | [overlay_2026oncmp2_qm46_compare_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm46_compare_1080p.mp4) | 115.0 |
| 18 Dec | Ontario provincials, Technology division | Qualification 53 | Bumper reader against visual matcher | 15 | 382.2 of 1,018 s | 3 | 0 | 12 | 1920 x 1080 | [overlay_2026oncmp2_qm53_compare_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm53_compare_1080p.mp4) | 112.5 |
| 18 Dec | Ontario provincials, Technology division | Qualification 59 | Bumper reader against visual matcher | 9 | 38.9 of 1,014 s | 0 | 0 | 9 | 1920 x 1080 | [overlay_2026oncmp2_qm59_compare_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm59_compare_1080p.mp4) | 117.8 |
| 18 Dec | Ontario provincials, Technology division | Qualification 67 | Bumper reader against visual matcher | 7 | 18.8 of 1,072 s | 0 | 0 | 7 | 1920 x 1080 | [overlay_2026oncmp2_qm67_compare_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm67_compare_1080p.mp4) | 106.5 |
| 18 Dec | Ontario provincials, Technology division | Qualification 75 | Bumper reader against visual matcher | 15 | 255.7 of 1,060 s | 0 | 0 | 15 | 1920 x 1080 | [overlay_2026oncmp2_qm75_compare_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm75_compare_1080p.mp4) | 124.3 |
| 18 Dec | Ontario provincials, Technology division | Qualification 85 | Bumper reader against visual matcher | 25 | 255.4 of 1,169 s | 9 | 0 | 16 | 1920 x 1080 | [overlay_2026oncmp2_qm85_compare_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm85_compare_1080p.mp4) | 125.1 |
| 18 Dec | Ontario provincials, Technology division | Qualification 96 | Bumper reader against visual matcher | 37 | 201.2 of 1,083 s | 0 | 0 | 37 | 1920 x 1080 | [overlay_2026oncmp2_qm96_compare_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm96_compare_1080p.mp4) | 132.8 |
| 18 Dec | Ontario provincials, Technology division | Playoff match 4 | Bumper reader against visual matcher | 6 | 9.6 of 1,040 s | 0 | 0 | 6 | 1920 x 1080 | [overlay_2026oncmp2_sf4m1_compare_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_sf4m1_compare_1080p.mp4) | 124.5 |
| 18 Dec | Ontario provincials, Technology division | Playoff match 6 | Bumper reader against visual matcher | 11 | 23.4 of 1,050 s | 0 | 0 | 11 | 1920 x 1080 | [overlay_2026oncmp2_sf6m1_compare_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_sf6m1_compare_1080p.mp4) | 131.9 |
| 18 Dec | Ontario provincials, Technology division | Playoff match 9 | Bumper reader against visual matcher | 5 | 43.9 of 1,072 s | 0 | 0 | 5 | 1920 x 1080 | [overlay_2026oncmp2_sf9m1_compare_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_sf9m1_compare_1080p.mp4) | 123.6 |
| 18 Dec | Championship, Daly division | Qualification 20 | Bumper reader against visual matcher | 3 | 5.1 of 1,050 s | 0 | 0 | 3 | 1920 x 1080 | [overlay_2026dal_qm20_compare_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026dal_qm20_compare_1080p.mp4) | 165.2 |
| 18 Dec | Championship, Daly division | Qualification 25 | Bumper reader against visual matcher | 3 | 346.9 of 1,052 s | 0 | 0 | 3 | 1920 x 1080 | [overlay_2026dal_qm25_compare_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026dal_qm25_compare_1080p.mp4) | 154.4 |
| 18 Dec | Championship, Daly division | Qualification 32 | Bumper reader against visual matcher | 2 | 12.9 of 1,032 s | 0 | 0 | 2 | 1920 x 1080 | [overlay_2026dal_qm32_compare_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026dal_qm32_compare_1080p.mp4) | 157.0 |
| 18 Dec | Championship, Daly division | Qualification 38 | Bumper reader against visual matcher | 12 | 149.5 of 948 s | 1 | 0 | 11 | 1920 x 1080 | [overlay_2026dal_qm38_compare_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026dal_qm38_compare_1080p.mp4) | 151.3 |
| 18 Dec | Championship, Daly division | Qualification 47 | Bumper reader against visual matcher | 4 | 44.6 of 1,042 s | 1 | 0 | 3 | 1920 x 1080 | [overlay_2026dal_qm47_compare_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026dal_qm47_compare_1080p.mp4) | 158.2 |
| 18 Dec | Championship, Daly division | Qualification 55 | Bumper reader against visual matcher | 6 | 34.2 of 1,033 s | 0 | 0 | 6 | 1920 x 1080 | [overlay_2026dal_qm55_compare_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026dal_qm55_compare_1080p.mp4) | 159.2 |
| 18 Dec | Championship, Daly division | Qualification 62 | Bumper reader against visual matcher | 0 | 0.0 of 1,038 s | 0 | 0 | 0 | 1920 x 1080 | [overlay_2026dal_qm62_compare_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026dal_qm62_compare_1080p.mp4) | 159.4 |
| 18 Dec | Championship, Daly division | Qualification 74 | Bumper reader against visual matcher | 1 | 1.3 of 1,041 s | 0 | 1 | 0 | 1920 x 1080 | [overlay_2026dal_qm74_compare_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026dal_qm74_compare_1080p.mp4) | 157.5 |
| 18 Dec | Championship, Daly division | Qualification 81 | Bumper reader against visual matcher | 6 | 37.4 of 1,041 s | 1 | 2 | 3 | 1920 x 1080 | [overlay_2026dal_qm81_compare_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026dal_qm81_compare_1080p.mp4) | 164.2 |
| 18 Dec | Championship, Daly division | Qualification 97 | Bumper reader against visual matcher | 0 | 0.0 of 1,040 s | 0 | 0 | 0 | 1920 x 1080 | [overlay_2026dal_qm97_compare_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026dal_qm97_compare_1080p.mp4) | 153.9 |
| 18 Dec | Championship, Daly division | Qualification 111 | Bumper reader against visual matcher | 6 | 110.1 of 1,007 s | 3 | 0 | 3 | 1920 x 1080 | [overlay_2026dal_qm111_compare_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026dal_qm111_compare_1080p.mp4) | 167.9 |
| 18 Dec | Championship, Daly division | Qualification 125 | Bumper reader against visual matcher | 4 | 6.2 of 1,021 s | 2 | 2 | 0 | 1920 x 1080 | [overlay_2026dal_qm125_compare_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026dal_qm125_compare_1080p.mp4) | 155.3 |

## Field view only against the alliance-camera tracker, drawn on real match video (14 matches)

Team 610's 14 matches at Ontario provincials (Technology division), each tracked twice and drawn in one video by
`data_overlay.py --compare --side-a "A,with alliance cameras" --side-b "F,field view only"` (20 December). "F" is the tracker that uses
the field picture only. "A" also uses the two alliance camera pictures under the field; it is a trial build from
experiment 81 that also checks how each robot looks, and it is not installed on the site. Robots are paired per frame
on field position as in the comparison above. A magenta ring and `A 610 | F 854` mark a robot the two name
differently. A grey "A only" tag marks a robot only A has a position for (no F robot within 0.75 m, about 2.5 ft),
often one F has lost or placed elsewhere; a thin dashed box with a small grey "F 854" is a robot only F has. A violet
"alliance cam" chip marks a robot A found in a camera picture, its box drawn there. Nobody has judged which side is
right. Numbers are robot-seconds over the whole match: "A only in a camera" is the part of "A only" from camera
sightings; "A named F unknown" is a pair whose name A gives and F does not know (and the other way round); a pair
unknown on both sides is not counted. Each is the whole match video (3 min 10 s to 3 min 38 s), HEVC, with sound.
The redraw of 20 December evening (`_v2`, the files listed here) has a two-line strip at the bottom of the field
picture in place of the legend: the first line names the match and the two sides, the second keeps the running
counts; the key is on the overlay page. The first set, with the full legend under the field, is in the last section.

Five of the fourteen (qualification 29, 41, 46, 85 and 96) have broadcast stalls and were redrawn late on
21 December (`_v4`) with the stalls cut on both sides: side A from experiment 85's stall-cut exports
(`staged_stalls_oncmp2`; `staged_stalls_fix3` for qualification 46), which the main session reports as the data
installed on the site that day; side F from its field-view-only build with the same cuts
(`staged_stalls_fieldonly_oncmp2_5`). Their numbers leave the stalled frames out and equal the counts each video's
run log prints. Checked by Claude: each video's frame count against its export, each bucket file's size against the
NAS copy, the exports' checksums PC against Mac, one frame of qualification 96 looked at. On the NAS under
`FRC Match Tracker Data/overlay_views_compare_provincials_stallcut_20261221/`.

| Date | Event | Match | What | Named differently | A only | A only in a camera | F only | A named F unknown | F named A unknown | Size | File | MB |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 20 Dec | Ontario provincials, Technology division | Qualification 8 | Field view only against alliance cameras | 0.0 | 5.6 | 1.8 | 0.0 | 0.0 | 0.0 | 1920 x 1080 | [overlay_2026oncmp2_qm8_viewscompare_v2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm8_viewscompare_v2_1080p.mp4) | 78.5 |
| 20 Dec | Ontario provincials, Technology division | Qualification 13 | Field view only against alliance cameras | 0.0 | 20.7 | 12.7 | 6.0 | 11.1 | 0.7 | 1920 x 1080 | [overlay_2026oncmp2_qm13_viewscompare_v2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm13_viewscompare_v2_1080p.mp4) | 73.5 |
| 21 Dec | Ontario provincials, Technology division | Qualification 29 | Field view only against alliance cameras, broadcast stalls cut | 0.0 | 2.6 | 1.0 | 0.6 | 0.0 | 0.6 | 1920 x 1080 | [overlay_2026oncmp2_qm29_viewscompare_v4_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm29_viewscompare_v4_1080p.mp4) | 76.7 |
| 21 Dec | Ontario provincials, Technology division | Qualification 41 | Field view only against alliance cameras, broadcast stalls cut | 0.0 | 11.7 | 9.4 | 0.0 | 2.4 | 0.1 | 1920 x 1080 | [overlay_2026oncmp2_qm41_viewscompare_v4_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm41_viewscompare_v4_1080p.mp4) | 74.7 |
| 21 Dec | Ontario provincials, Technology division | Qualification 46 | Field view only against alliance cameras, broadcast stalls cut | 0.0 | 13.5 | 7.1 | 0.8 | 0.8 | 0.1 | 1920 x 1080 | [overlay_2026oncmp2_qm46_viewscompare_v4_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm46_viewscompare_v4_1080p.mp4) | 81.6 |
| 20 Dec | Ontario provincials, Technology division | Qualification 53 | Field view only against alliance cameras | 0.0 | 12.8 | 4.4 | 2.6 | 0.1 | 0.2 | 1920 x 1080 | [overlay_2026oncmp2_qm53_viewscompare_v2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm53_viewscompare_v2_1080p.mp4) | 72.3 |
| 20 Dec | Ontario provincials, Technology division | Qualification 59 | Field view only against alliance cameras | 0.0 | 5.9 | 1.7 | 0.1 | 0.4 | 1.1 | 1920 x 1080 | [overlay_2026oncmp2_qm59_viewscompare_v2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm59_viewscompare_v2_1080p.mp4) | 78.8 |
| 20 Dec | Ontario provincials, Technology division | Qualification 67 | Field view only against alliance cameras | 0.0 | 12.5 | 3.9 | 0.2 | 0.1 | 3.5 | 1920 x 1080 | [overlay_2026oncmp2_qm67_viewscompare_v2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm67_viewscompare_v2_1080p.mp4) | 72.6 |
| 20 Dec | Ontario provincials, Technology division | Qualification 75 | Field view only against alliance cameras | 0.0 | 16.9 | 4.9 | 4.3 | 4.3 | 2.1 | 1920 x 1080 | [overlay_2026oncmp2_qm75_viewscompare_v2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm75_viewscompare_v2_1080p.mp4) | 85.4 |
| 21 Dec | Ontario provincials, Technology division | Qualification 85 | Field view only against alliance cameras, broadcast stalls cut | 0.0 | 14.0 | 9.6 | 6.6 | 1.7 | 0.2 | 1920 x 1080 | [overlay_2026oncmp2_qm85_viewscompare_v4_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm85_viewscompare_v4_1080p.mp4) | 81.0 |
| 21 Dec | Ontario provincials, Technology division | Qualification 96 | Field view only against alliance cameras, broadcast stalls cut | 1.6 | 67.6 | 51.0 | 11.6 | 23.8 | 1.8 | 1920 x 1080 | [overlay_2026oncmp2_qm96_viewscompare_v4_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm96_viewscompare_v4_1080p.mp4) | 78.7 |
| 20 Dec | Ontario provincials, Technology division | Playoff match 4 | Field view only against alliance cameras | 0.0 | 39.6 | 24.7 | 6.4 | 4.2 | 0.6 | 1920 x 1080 | [overlay_2026oncmp2_sf4m1_viewscompare_v2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_sf4m1_viewscompare_v2_1080p.mp4) | 88.1 |
| 20 Dec | Ontario provincials, Technology division | Playoff match 6 | Field view only against alliance cameras | 0.0 | 18.1 | 7.9 | 3.4 | 0.1 | 0.0 | 1920 x 1080 | [overlay_2026oncmp2_sf6m1_viewscompare_v2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_sf6m1_viewscompare_v2_1080p.mp4) | 91.5 |
| 20 Dec | Ontario provincials, Technology division | Playoff match 9 | Field view only against alliance cameras | 0.0 | 10.1 | 4.3 | 3.5 | 1.9 | 0.0 | 1920 x 1080 | [overlay_2026oncmp2_sf9m1_viewscompare_v2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_sf9m1_viewscompare_v2_1080p.mp4) | 88.2 |

## Field view only against the alliance-camera tracker: team 610's district matches (35 matches)

Team 610's 35 matches at North Bay and Waterloo, each tracked twice and drawn in one video as the provincials set
above (`--compare --side-a "A,with alliance cameras" --side-b "F,field view only" --launches`, two-line strip, 21
December). Here "A" is experiment 80's build with the alliance cameras (`staged/`, the build the site is given) and
"F" the same pipeline with the field picture only (`staged_field_only/`). In all 35 pairs the frame counts, match
windows and six teams are equal. No robot is named differently by the two sides in 34 of the 35 matches (Waterloo Final 3, after its redraw
below: 0.5 robot-seconds). "A only"
is large at North Bay (20 to 103 robot-seconds a match, most of it camera sightings); North Bay's blue camera fit
is about 3 ft off (above), so part of it is one robot the two sides place more than 2.5 ft apart. Nobody has judged
which side is right. Numbers are robot-seconds over the whole match, computed from the two exports with the
overlay script's own pairing (they equal the counts each video's run log prints). On the NAS under
`FRC Match Tracker Data/overlay_views_compare_district_20261221/`.

The ten Waterloo matches with broadcast stalls (qualification 33, 40 and 43, playoff matches 3, 8, 11 and 13,
finals 1, 2 and 3) were redrawn on the afternoon of 21 December with the stalls cut on both sides: side A from
experiment 85's `staged_stalls26` (`staged_stalls26_fix2` for qualification 40 and Final 3), side F from its
field-view-only build with the same cuts (`staged_stalls_fieldonly10`). Their numbers below leave the stalled frames
out. They equal the counts each video's run log prints. One robot pair is named differently for 0.5 robot-seconds
in Final 3; in the other nine nothing is. In qualification 40 robots 10514 and 9098 swap names for about half the
match on both sides alike (the main session's finding: neither has a bumper read), so the comparison does not show
it. On the NAS under `FRC Match Tracker Data/overlay_views_compare_district_stallcut2_20261221/`.

| Date | Event | Match | What | Named differently | A only | A only in a camera | F only | A named F unknown | F named A unknown | Size | File | MB |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 21 Dec | Ontario district, North Bay | Qualification 3 | Field view only against alliance cameras | 0.0 | 43.0 | 29.2 | 5.6 | 2.3 | 0.0 | 1920 x 1080 | [overlay_2026onnob_qm3_viewscompare_v2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onnob_qm3_viewscompare_v2_1080p.mp4) | 72.3 |
| 21 Dec | Ontario district, North Bay | Qualification 7 | Field view only against alliance cameras | 0.0 | 65.0 | 46.6 | 8.8 | 50.8 | 0.0 | 1920 x 1080 | [overlay_2026onnob_qm7_viewscompare_v2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onnob_qm7_viewscompare_v2_1080p.mp4) | 73.7 |
| 21 Dec | Ontario district, North Bay | Qualification 10 | Field view only against alliance cameras | 0.0 | 20.0 | 11.0 | 10.2 | 3.2 | 1.9 | 1920 x 1080 | [overlay_2026onnob_qm10_viewscompare_v2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onnob_qm10_viewscompare_v2_1080p.mp4) | 65.5 |
| 21 Dec | Ontario district, North Bay | Qualification 16 | Field view only against alliance cameras | 0.0 | 80.9 | 47.3 | 9.3 | 12.7 | 4.8 | 1920 x 1080 | [overlay_2026onnob_qm16_viewscompare_v2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onnob_qm16_viewscompare_v2_1080p.mp4) | 79.6 |
| 21 Dec | Ontario district, North Bay | Qualification 19 | Field view only against alliance cameras | 0.0 | 48.8 | 35.1 | 0.2 | 0.6 | 1.0 | 1920 x 1080 | [overlay_2026onnob_qm19_viewscompare_v2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onnob_qm19_viewscompare_v2_1080p.mp4) | 79.3 |
| 21 Dec | Ontario district, North Bay | Qualification 22 | Field view only against alliance cameras | 0.0 | 89.6 | 66.5 | 3.1 | 8.1 | 0.3 | 1920 x 1080 | [overlay_2026onnob_qm22_viewscompare_v2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onnob_qm22_viewscompare_v2_1080p.mp4) | 73.3 |
| 21 Dec | Ontario district, North Bay | Qualification 26 | Field view only against alliance cameras | 0.0 | 45.1 | 32.2 | 0.0 | 0.4 | 0.6 | 1920 x 1080 | [overlay_2026onnob_qm26_viewscompare_v2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onnob_qm26_viewscompare_v2_1080p.mp4) | 73.9 |
| 21 Dec | Ontario district, North Bay | Qualification 31 | Field view only against alliance cameras | 0.0 | 57.7 | 35.7 | 10.9 | 11.9 | 2.6 | 1920 x 1080 | [overlay_2026onnob_qm31_viewscompare_v2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onnob_qm31_viewscompare_v2_1080p.mp4) | 76.4 |
| 21 Dec | Ontario district, North Bay | Qualification 34 | Field view only against alliance cameras | 0.0 | 54.6 | 37.3 | 0.6 | 5.1 | 4.7 | 1920 x 1080 | [overlay_2026onnob_qm34_viewscompare_v2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onnob_qm34_viewscompare_v2_1080p.mp4) | 77.3 |
| 21 Dec | Ontario district, North Bay | Qualification 38 | Field view only against alliance cameras | 0.0 | 59.0 | 37.9 | 5.4 | 6.7 | 2.5 | 1920 x 1080 | [overlay_2026onnob_qm38_viewscompare_v2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onnob_qm38_viewscompare_v2_1080p.mp4) | 70.7 |
| 21 Dec | Ontario district, North Bay | Qualification 43 | Field view only against alliance cameras | 0.0 | 23.5 | 16.3 | 4.1 | 5.1 | 5.1 | 1920 x 1080 | [overlay_2026onnob_qm43_viewscompare_v2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onnob_qm43_viewscompare_v2_1080p.mp4) | 68.0 |
| 21 Dec | Ontario district, North Bay | Qualification 48 | Field view only against alliance cameras | 0.0 | 46.6 | 29.8 | 5.0 | 8.5 | 1.7 | 1920 x 1080 | [overlay_2026onnob_qm48_viewscompare_v2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onnob_qm48_viewscompare_v2_1080p.mp4) | 77.2 |
| 21 Dec | Ontario district, North Bay | Playoff match 1 | Field view only against alliance cameras | 0.0 | 82.8 | 56.7 | 13.4 | 14.4 | 0.4 | 1920 x 1080 | [overlay_2026onnob_sf1m1_viewscompare_v2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onnob_sf1m1_viewscompare_v2_1080p.mp4) | 70.1 |
| 21 Dec | Ontario district, North Bay | Playoff match 7 | Field view only against alliance cameras | 0.0 | 55.1 | 37.6 | 3.5 | 8.9 | 0.0 | 1920 x 1080 | [overlay_2026onnob_sf7m1_viewscompare_v2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onnob_sf7m1_viewscompare_v2_1080p.mp4) | 78.1 |
| 21 Dec | Ontario district, North Bay | Playoff match 11 | Field view only against alliance cameras | 0.0 | 52.5 | 42.0 | 0.5 | 0.8 | 0.3 | 1920 x 1080 | [overlay_2026onnob_sf11m1_viewscompare_v2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onnob_sf11m1_viewscompare_v2_1080p.mp4) | 71.8 |
| 21 Dec | Ontario district, North Bay | Final 1 | Field view only against alliance cameras | 0.0 | 103.0 | 69.6 | 18.0 | 0.6 | 3.1 | 1920 x 1080 | [overlay_2026onnob_f1m1_viewscompare_v2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onnob_f1m1_viewscompare_v2_1080p.mp4) | 75.4 |
| 21 Dec | Ontario district, University of Waterloo | Qualification 2 | Field view only against alliance cameras | 0.0 | 5.4 | 2.7 | 2.3 | 4.4 | 0.0 | 1920 x 1080 | [overlay_2026onwat_qm2_viewscompare_v2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onwat_qm2_viewscompare_v2_1080p.mp4) | 77.7 |
| 21 Dec | Ontario district, University of Waterloo | Qualification 7 | Field view only against alliance cameras | 0.0 | 11.4 | 9.5 | 0.0 | 13.7 | 0.0 | 1920 x 1080 | [overlay_2026onwat_qm7_viewscompare_v2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onwat_qm7_viewscompare_v2_1080p.mp4) | 85.9 |
| 21 Dec | Ontario district, University of Waterloo | Qualification 12 | Field view only against alliance cameras | 0.0 | 2.8 | 1.5 | 1.1 | 0.0 | 0.5 | 1920 x 1080 | [overlay_2026onwat_qm12_viewscompare_v2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onwat_qm12_viewscompare_v2_1080p.mp4) | 81.7 |
| 21 Dec | Ontario district, University of Waterloo | Qualification 20 | Field view only against alliance cameras | 0.0 | 18.9 | 11.2 | 1.9 | 1.1 | 0.0 | 1920 x 1080 | [overlay_2026onwat_qm20_viewscompare_v2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onwat_qm20_viewscompare_v2_1080p.mp4) | 88.3 |
| 21 Dec | Ontario district, University of Waterloo | Qualification 26 | Field view only against alliance cameras | 0.0 | 1.2 | 0.2 | 0.0 | 13.6 | 0.0 | 1920 x 1080 | [overlay_2026onwat_qm26_viewscompare_v2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onwat_qm26_viewscompare_v2_1080p.mp4) | 96.0 |
| 21 Dec | Ontario district, University of Waterloo | Qualification 30 | Field view only against alliance cameras | 0.0 | 3.0 | 0.7 | 0.1 | 64.4 | 0.0 | 1920 x 1080 | [overlay_2026onwat_qm30_viewscompare_v2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onwat_qm30_viewscompare_v2_1080p.mp4) | 102.1 |
| 21 Dec | Ontario district, University of Waterloo | Qualification 33 | Field view only against alliance cameras | 0.0 | 5.7 | 2.0 | 0.0 | 0.0 | 0.7 | 1920 x 1080 | [overlay_2026onwat_qm33_viewscompare_v4_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onwat_qm33_viewscompare_v4_1080p.mp4) | 102.1 |
| 21 Dec | Ontario district, University of Waterloo | Qualification 40 | Field view only against alliance cameras | 0.0 | 4.2 | 1.7 | 1.0 | 0.0 | 1.0 | 1920 x 1080 | [overlay_2026onwat_qm40_viewscompare_v4_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onwat_qm40_viewscompare_v4_1080p.mp4) | 91.9 |
| 21 Dec | Ontario district, University of Waterloo | Qualification 43 | Field view only against alliance cameras | 0.0 | 9.1 | 8.7 | 0.0 | 0.0 | 0.0 | 1920 x 1080 | [overlay_2026onwat_qm43_viewscompare_v4_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onwat_qm43_viewscompare_v4_1080p.mp4) | 79.5 |
| 21 Dec | Ontario district, University of Waterloo | Qualification 47 | Field view only against alliance cameras | 0.0 | 1.7 | 0.8 | 0.0 | 0.0 | 0.0 | 1920 x 1080 | [overlay_2026onwat_qm47_viewscompare_v2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onwat_qm47_viewscompare_v2_1080p.mp4) | 85.8 |
| 21 Dec | Ontario district, University of Waterloo | Qualification 52 | Field view only against alliance cameras | 0.0 | 16.9 | 13.8 | 0.0 | 0.0 | 0.0 | 1920 x 1080 | [overlay_2026onwat_qm52_viewscompare_v2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onwat_qm52_viewscompare_v2_1080p.mp4) | 92.1 |
| 21 Dec | Ontario district, University of Waterloo | Qualification 60 | Field view only against alliance cameras | 0.0 | 1.2 | 1.1 | 0.0 | 0.0 | 0.0 | 1920 x 1080 | [overlay_2026onwat_qm60_viewscompare_v2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onwat_qm60_viewscompare_v2_1080p.mp4) | 91.9 |
| 21 Dec | Ontario district, University of Waterloo | Playoff match 3 | Field view only against alliance cameras | 0.0 | 5.4 | 0.4 | 0.0 | 0.3 | 6.0 | 1920 x 1080 | [overlay_2026onwat_sf3m1_viewscompare_v4_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onwat_sf3m1_viewscompare_v4_1080p.mp4) | 85.8 |
| 21 Dec | Ontario district, University of Waterloo | Playoff match 8 | Field view only against alliance cameras | 0.0 | 5.7 | 0.7 | 0.0 | 20.6 | 0.0 | 1920 x 1080 | [overlay_2026onwat_sf8m1_viewscompare_v4_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onwat_sf8m1_viewscompare_v4_1080p.mp4) | 91.7 |
| 21 Dec | Ontario district, University of Waterloo | Playoff match 11 | Field view only against alliance cameras | 0.0 | 5.1 | 1.1 | 1.1 | 0.0 | 0.0 | 1920 x 1080 | [overlay_2026onwat_sf11m1_viewscompare_v4_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onwat_sf11m1_viewscompare_v4_1080p.mp4) | 93.9 |
| 21 Dec | Ontario district, University of Waterloo | Playoff match 13 | Field view only against alliance cameras | 0.0 | 10.0 | 6.3 | 0.1 | 0.0 | 0.4 | 1920 x 1080 | [overlay_2026onwat_sf13m1_viewscompare_v4_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onwat_sf13m1_viewscompare_v4_1080p.mp4) | 90.2 |
| 21 Dec | Ontario district, University of Waterloo | Final 1 | Field view only against alliance cameras | 0.0 | 0.7 | 0.6 | 0.0 | 0.0 | 0.0 | 1920 x 1080 | [overlay_2026onwat_f1m1_viewscompare_v4_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onwat_f1m1_viewscompare_v4_1080p.mp4) | 86.1 |
| 21 Dec | Ontario district, University of Waterloo | Final 2 | Field view only against alliance cameras | 0.0 | 1.9 | 0.5 | 0.0 | 0.0 | 0.0 | 1920 x 1080 | [overlay_2026onwat_f1m2_viewscompare_v4_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onwat_f1m2_viewscompare_v4_1080p.mp4) | 89.6 |
| 21 Dec | Ontario district, University of Waterloo | Final 3 | Field view only against alliance cameras | 0.5 | 6.6 | 4.1 | 0.0 | 0.0 | 0.0 | 1920 x 1080 | [overlay_2026onwat_f1m3_viewscompare_v4_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onwat_f1m3_viewscompare_v4_1080p.mp4) | 87.7 |

## Recorded data drawn on real match video: team 610 at Ontario provincials, Technology division (2026oncmp2)

The pipeline's recorded data for a match, drawn on that match's own broadcast video by `data_overlay.py`. These show
the real broadcast picture. Every video has each robot's box, team number, speed in ft/s and the last 1.5 seconds of
its track, and a robot scoring at its hub (yellow) or passing (green), with each piece of fuel the tracker saw leave a robot drawn as a line.
Each is the whole match video (3 min 10 s to 3 min 38 s, 5,719 to 6,535 frames).
Since 19 December each label also shows how sure the robot's name is at that frame: filled with the team number when
confirmed, outlined when probable, and the slot (R1 ... B3) in grey with no number while the name is unknown. The
names are the combined bumper-reader and visual-matcher ones installed in the dashboard's exports on 19 December. Since
the second redraw of 19 December (`_v4`), a robot in a gap longer than one second without a detection is not drawn
for the whole gap, and the top-left box lists it as "not seen"; gaps of a second or less stay dashed boxes. Since
the redraw of 20 December (`_v5`), from the exports installed that day, a robot the field picture misses but one of
the two alliance cameras sees is drawn as seen: its box round the robot in that camera picture, with a violet
"alliance cam" mark, and such a sighting ends a gap. The earlier versions (`_v4`, `_v3` and `_v2`) are listed at the
end of this file.

Redrawn later on 20 December (`_v6`) with the faster overlay code: the same exports and the same marks as `_v5`
(same frame counts and lengths; one frame of three matches compared by a Claude agent), written as HEVC at about the
broadcast video's own bit rate: 71.8 to 91.7 MB a match (2.7 to 3.8 Mbit/s; the broadcast videos are 2.7 to 4.5
Mbit/s), about two thirds of the `_v5` files' size. The `_v5` files are the earlier H.264 files of the same
pictures; they were listed beside these for a short time and are now in the last section, off the pages. HEVC files made this way played in Safari and Chrome on the Mac
(experiment 77), and qualification 46 played from the bucket in the Claude app's browser (Chromium 156); phones,
Firefox and Windows were not checked.

In five of the fourteen (qualification 29, 41, 46, 85 and 96) the broadcast picture itself stalls, as at Waterloo
(below). Those five were redrawn on 21 December (`_stallcut`) from experiment 85's exports, which cut the stalled
frames out of match time: during a stall the boxes hold, the line under the title says "broadcast stall, not match
time" and the match clock stands still. Qualification 46 was drawn a second time that afternoon (`_stallcut2`): its
first stall had been missed (the replay showed the higher clock reading for only six frames; the main session's
note), and the corrected export has two cuts, frames 1930 to 2095 and 3896 to 4203. Checked by Claude: each video's
frame count against its export, each bucket file's size against the NAS copy, frames of qualification 46 inside a
stall looked at. On the NAS under `FRC Match Tracker Data/overlay_610_provincials_stallcut_20261221/`. The
comparison videos of these five (next sections) were redrawn the same way.

| Date | Event | Match | What | Size | File | MB |
|---|---|---|---|---|---|---|
| 20 Dec | Ontario provincials, Technology division | Playoff match 9 | HEVC, scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn, a robot seen only in an alliance camera drawn there | 1920 x 1080 | [overlay_2026oncmp2_sf9m1_v6_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_sf9m1_v6_1080p.mp4) | 87.5 |
| 20 Dec | Ontario provincials, Technology division | Playoff match 6 | HEVC, scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn, a robot seen only in an alliance camera drawn there | 1920 x 1080 | [overlay_2026oncmp2_sf6m1_v6_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_sf6m1_v6_1080p.mp4) | 91.7 |
| 20 Dec | Ontario provincials, Technology division | Playoff match 4 | HEVC, scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn, a robot seen only in an alliance camera drawn there | 1920 x 1080 | [overlay_2026oncmp2_sf4m1_v6_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_sf4m1_v6_1080p.mp4) | 87.2 |
| 21 Dec | Ontario provincials, Technology division | Qualification 96 | HEVC, scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn, a robot seen only in an alliance camera drawn there, broadcast stalls labelled and left out of match time | 1920 x 1080 | [overlay_2026oncmp2_qm96_stallcut_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm96_stallcut_1080p.mp4) | 77.4 |
| 21 Dec | Ontario provincials, Technology division | Qualification 85 | HEVC, scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn, a robot seen only in an alliance camera drawn there, broadcast stalls labelled and left out of match time | 1920 x 1080 | [overlay_2026oncmp2_qm85_stallcut_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm85_stallcut_1080p.mp4) | 80.2 |
| 20 Dec | Ontario provincials, Technology division | Qualification 75 | HEVC, scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn, a robot seen only in an alliance camera drawn there | 1920 x 1080 | [overlay_2026oncmp2_qm75_v6_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm75_v6_1080p.mp4) | 84.6 |
| 20 Dec | Ontario provincials, Technology division | Qualification 67 | HEVC, scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn, a robot seen only in an alliance camera drawn there | 1920 x 1080 | [overlay_2026oncmp2_qm67_v6_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm67_v6_1080p.mp4) | 72.3 |
| 20 Dec | Ontario provincials, Technology division | Qualification 59 | HEVC, scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn, a robot seen only in an alliance camera drawn there | 1920 x 1080 | [overlay_2026oncmp2_qm59_v6_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm59_v6_1080p.mp4) | 78.0 |
| 20 Dec | Ontario provincials, Technology division | Qualification 53 | HEVC, scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn, a robot seen only in an alliance camera drawn there | 1920 x 1080 | [overlay_2026oncmp2_qm53_v6_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm53_v6_1080p.mp4) | 71.8 |
| 21 Dec | Ontario provincials, Technology division | Qualification 46 | HEVC, scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn, a robot seen only in an alliance camera drawn there, broadcast stalls labelled and left out of match time | 1920 x 1080 | [overlay_2026oncmp2_qm46_stallcut2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm46_stallcut2_1080p.mp4) | 81.0 |
| 21 Dec | Ontario provincials, Technology division | Qualification 41 | HEVC, scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn, a robot seen only in an alliance camera drawn there, broadcast stalls labelled and left out of match time | 1920 x 1080 | [overlay_2026oncmp2_qm41_stallcut_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm41_stallcut_1080p.mp4) | 74.0 |
| 21 Dec | Ontario provincials, Technology division | Qualification 29 | HEVC, scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn, a robot seen only in an alliance camera drawn there, broadcast stalls labelled and left out of match time | 1920 x 1080 | [overlay_2026oncmp2_qm29_stallcut_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm29_stallcut_1080p.mp4) | 76.3 |
| 20 Dec | Ontario provincials, Technology division | Qualification 13 | HEVC, scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn, a robot seen only in an alliance camera drawn there | 1920 x 1080 | [overlay_2026oncmp2_qm13_v6_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm13_v6_1080p.mp4) | 73.0 |
| 20 Dec | Ontario provincials, Technology division | Qualification 8 | HEVC, scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn, a robot seen only in an alliance camera drawn there | 1920 x 1080 | [overlay_2026oncmp2_qm8_v6_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm8_v6_1080p.mp4) | 78.0 |

## Recorded data drawn on real match video: team 610 at the North Bay and Waterloo district events (35 matches)

Team 610's 16 matches at North Bay (2026onnob) and 19 at the University of Waterloo (2026onwat), drawn on 21 December
by `data_overlay.py --launches` from the exports of experiment 80 (`staged/`: both events rebuilt on the night of
20 December with the latest pipeline, alliance cameras in use; the build the site is given). The marks are those of
the provincials set above. Each is the whole match video at 1920 x 1080, HEVC at about the broadcast's own bit
rate, with sound; marks are drawn for match time only. Many robots carry a grey slot label (R2, B3) in place of a
team number: the export does not know the name at those frames. At North Bay the blue alliance camera is fitted
about 3 ft (0.92 m) off in one direction (the main session's finding), so a robot placed by that camera at the blue
end can sit about that far from where the field picture shows it. In ten of the Waterloo matches (qualification
33, 40 and 43, playoff matches 3, 8, 11 and 13, finals 1, 2 and 3) the broadcast picture itself stalls (twice for
about 9 to 10 seconds; once, for 5 seconds, in Final 2) and then repeats a few seconds. Those ten were redrawn on
21 December from experiment 85's exports, which cut the stalled frames out of match time (the main session's
fix): during a stall the boxes hold where they were, the line under the title says "broadcast stall, not match
time" and the match clock stands still, so it reads the real match time afterwards. Qualification 40 and
Final 3 were redrawn once more that afternoon: their picture stutters for a few seconds before it freezes, and the
first cut started late (the main session's correction, `staged_stalls26_fix2`). Checked by Claude, not by a person: two stills
of Waterloo qualification 2 before the batch, every file's size on the bucket against the NAS copy, frame count
of each video in its run log against the export. On the NAS under `FRC Match Tracker Data/overlay_610_district_20261221/`.

| Date | Event | Match | What | Size | File | MB |
|---|---|---|---|---|---|---|
| 21 Dec | Ontario district, North Bay | Qualification 3 | HEVC, scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn, a robot seen only in an alliance camera drawn there | 1920 x 1080 | [overlay_2026onnob_qm3_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onnob_qm3_1080p.mp4) | 73.2 |
| 21 Dec | Ontario district, North Bay | Qualification 7 | HEVC, scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn, a robot seen only in an alliance camera drawn there | 1920 x 1080 | [overlay_2026onnob_qm7_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onnob_qm7_1080p.mp4) | 73.9 |
| 21 Dec | Ontario district, North Bay | Qualification 10 | HEVC, scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn, a robot seen only in an alliance camera drawn there | 1920 x 1080 | [overlay_2026onnob_qm10_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onnob_qm10_1080p.mp4) | 66.4 |
| 21 Dec | Ontario district, North Bay | Qualification 16 | HEVC, scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn, a robot seen only in an alliance camera drawn there | 1920 x 1080 | [overlay_2026onnob_qm16_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onnob_qm16_1080p.mp4) | 80.6 |
| 21 Dec | Ontario district, North Bay | Qualification 19 | HEVC, scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn, a robot seen only in an alliance camera drawn there | 1920 x 1080 | [overlay_2026onnob_qm19_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onnob_qm19_1080p.mp4) | 81.2 |
| 21 Dec | Ontario district, North Bay | Qualification 22 | HEVC, scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn, a robot seen only in an alliance camera drawn there | 1920 x 1080 | [overlay_2026onnob_qm22_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onnob_qm22_1080p.mp4) | 74.7 |
| 21 Dec | Ontario district, North Bay | Qualification 26 | HEVC, scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn, a robot seen only in an alliance camera drawn there | 1920 x 1080 | [overlay_2026onnob_qm26_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onnob_qm26_1080p.mp4) | 75.4 |
| 21 Dec | Ontario district, North Bay | Qualification 31 | HEVC, scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn, a robot seen only in an alliance camera drawn there | 1920 x 1080 | [overlay_2026onnob_qm31_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onnob_qm31_1080p.mp4) | 77.7 |
| 21 Dec | Ontario district, North Bay | Qualification 34 | HEVC, scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn, a robot seen only in an alliance camera drawn there | 1920 x 1080 | [overlay_2026onnob_qm34_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onnob_qm34_1080p.mp4) | 78.5 |
| 21 Dec | Ontario district, North Bay | Qualification 38 | HEVC, scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn, a robot seen only in an alliance camera drawn there | 1920 x 1080 | [overlay_2026onnob_qm38_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onnob_qm38_1080p.mp4) | 71.7 |
| 21 Dec | Ontario district, North Bay | Qualification 43 | HEVC, scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn, a robot seen only in an alliance camera drawn there | 1920 x 1080 | [overlay_2026onnob_qm43_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onnob_qm43_1080p.mp4) | 68.8 |
| 21 Dec | Ontario district, North Bay | Qualification 48 | HEVC, scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn, a robot seen only in an alliance camera drawn there | 1920 x 1080 | [overlay_2026onnob_qm48_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onnob_qm48_1080p.mp4) | 78.5 |
| 21 Dec | Ontario district, North Bay | Playoff match 1 | HEVC, scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn, a robot seen only in an alliance camera drawn there | 1920 x 1080 | [overlay_2026onnob_sf1m1_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onnob_sf1m1_1080p.mp4) | 71.1 |
| 21 Dec | Ontario district, North Bay | Playoff match 7 | HEVC, scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn, a robot seen only in an alliance camera drawn there | 1920 x 1080 | [overlay_2026onnob_sf7m1_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onnob_sf7m1_1080p.mp4) | 79.2 |
| 21 Dec | Ontario district, North Bay | Playoff match 11 | HEVC, scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn, a robot seen only in an alliance camera drawn there | 1920 x 1080 | [overlay_2026onnob_sf11m1_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onnob_sf11m1_1080p.mp4) | 73.4 |
| 21 Dec | Ontario district, North Bay | Final 1 | HEVC, scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn, a robot seen only in an alliance camera drawn there | 1920 x 1080 | [overlay_2026onnob_f1m1_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onnob_f1m1_1080p.mp4) | 76.6 |
| 21 Dec | Ontario district, University of Waterloo | Qualification 2 | HEVC, scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn, a robot seen only in an alliance camera drawn there | 1920 x 1080 | [overlay_2026onwat_qm2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onwat_qm2_1080p.mp4) | 76.9 |
| 21 Dec | Ontario district, University of Waterloo | Qualification 7 | HEVC, scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn, a robot seen only in an alliance camera drawn there | 1920 x 1080 | [overlay_2026onwat_qm7_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onwat_qm7_1080p.mp4) | 85.8 |
| 21 Dec | Ontario district, University of Waterloo | Qualification 12 | HEVC, scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn, a robot seen only in an alliance camera drawn there | 1920 x 1080 | [overlay_2026onwat_qm12_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onwat_qm12_1080p.mp4) | 82.4 |
| 21 Dec | Ontario district, University of Waterloo | Qualification 20 | HEVC, scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn, a robot seen only in an alliance camera drawn there | 1920 x 1080 | [overlay_2026onwat_qm20_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onwat_qm20_1080p.mp4) | 89.7 |
| 21 Dec | Ontario district, University of Waterloo | Qualification 26 | HEVC, scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn, a robot seen only in an alliance camera drawn there | 1920 x 1080 | [overlay_2026onwat_qm26_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onwat_qm26_1080p.mp4) | 96.2 |
| 21 Dec | Ontario district, University of Waterloo | Qualification 30 | HEVC, scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn, a robot seen only in an alliance camera drawn there | 1920 x 1080 | [overlay_2026onwat_qm30_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onwat_qm30_1080p.mp4) | 102.9 |
| 21 Dec | Ontario district, University of Waterloo | Qualification 33 | HEVC, scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn, a robot seen only in an alliance camera drawn there, broadcast stalls labelled and left out of match time | 1920 x 1080 | [overlay_2026onwat_qm33_stallcut_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onwat_qm33_stallcut_1080p.mp4) | 102.5 |
| 21 Dec | Ontario district, University of Waterloo | Qualification 40 | HEVC, scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn, a robot seen only in an alliance camera drawn there, broadcast stalls labelled and left out of match time | 1920 x 1080 | [overlay_2026onwat_qm40_stallcut2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onwat_qm40_stallcut2_1080p.mp4) | 92.0 |
| 21 Dec | Ontario district, University of Waterloo | Qualification 43 | HEVC, scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn, a robot seen only in an alliance camera drawn there, broadcast stalls labelled and left out of match time | 1920 x 1080 | [overlay_2026onwat_qm43_stallcut_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onwat_qm43_stallcut_1080p.mp4) | 80.7 |
| 21 Dec | Ontario district, University of Waterloo | Qualification 47 | HEVC, scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn, a robot seen only in an alliance camera drawn there | 1920 x 1080 | [overlay_2026onwat_qm47_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onwat_qm47_1080p.mp4) | 86.4 |
| 21 Dec | Ontario district, University of Waterloo | Qualification 52 | HEVC, scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn, a robot seen only in an alliance camera drawn there | 1920 x 1080 | [overlay_2026onwat_qm52_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onwat_qm52_1080p.mp4) | 92.4 |
| 21 Dec | Ontario district, University of Waterloo | Qualification 60 | HEVC, scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn, a robot seen only in an alliance camera drawn there | 1920 x 1080 | [overlay_2026onwat_qm60_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onwat_qm60_1080p.mp4) | 92.0 |
| 21 Dec | Ontario district, University of Waterloo | Playoff match 3 | HEVC, scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn, a robot seen only in an alliance camera drawn there, broadcast stalls labelled and left out of match time | 1920 x 1080 | [overlay_2026onwat_sf3m1_stallcut_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onwat_sf3m1_stallcut_1080p.mp4) | 86.1 |
| 21 Dec | Ontario district, University of Waterloo | Playoff match 8 | HEVC, scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn, a robot seen only in an alliance camera drawn there, broadcast stalls labelled and left out of match time | 1920 x 1080 | [overlay_2026onwat_sf8m1_stallcut_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onwat_sf8m1_stallcut_1080p.mp4) | 91.7 |
| 21 Dec | Ontario district, University of Waterloo | Playoff match 11 | HEVC, scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn, a robot seen only in an alliance camera drawn there, broadcast stalls labelled and left out of match time | 1920 x 1080 | [overlay_2026onwat_sf11m1_stallcut_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onwat_sf11m1_stallcut_1080p.mp4) | 95.2 |
| 21 Dec | Ontario district, University of Waterloo | Playoff match 13 | HEVC, scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn, a robot seen only in an alliance camera drawn there, broadcast stalls labelled and left out of match time | 1920 x 1080 | [overlay_2026onwat_sf13m1_stallcut_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onwat_sf13m1_stallcut_1080p.mp4) | 91.4 |
| 21 Dec | Ontario district, University of Waterloo | Final 1 | HEVC, scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn, a robot seen only in an alliance camera drawn there, broadcast stalls labelled and left out of match time | 1920 x 1080 | [overlay_2026onwat_f1m1_stallcut_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onwat_f1m1_stallcut_1080p.mp4) | 88.0 |
| 21 Dec | Ontario district, University of Waterloo | Final 2 | HEVC, scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn, a robot seen only in an alliance camera drawn there, broadcast stalls labelled and left out of match time | 1920 x 1080 | [overlay_2026onwat_f1m2_stallcut_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onwat_f1m2_stallcut_1080p.mp4) | 91.3 |
| 21 Dec | Ontario district, University of Waterloo | Final 3 | HEVC, scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn, a robot seen only in an alliance camera drawn there, broadcast stalls labelled and left out of match time | 1920 x 1080 | [overlay_2026onwat_f1m3_stallcut2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onwat_f1m3_stallcut2_1080p.mp4) | 88.9 |

## Whole match: 2026onham_qm47, McMaster camera (2 min 47 s, 5,000 frames, 30 frames a second)

From the batch of 18 December. The real match's tracks driven through McMaster's stored camera (fitted on
qualification 22), side-on and high, with scripted scoring and the gym surroundings, as McMaster's earlier match.
Render 3 (job `ham_qm47_v5`, 19 December) is the first whole render with the new fuel physics (commit a70d31a): fuel rolls over the bumps instead of being drawn sunk into them, and stops against the trench bases, depots, towers and
outpost instead of passing into them. By the exact check against FIRST's field model render 2 had 71,787 fuel-frames
cut into a bump (median 3.0 in deep), plus 11,123 into the trench bases, 29,474 into the depots' tubes and 43,120 into
the towers (mostly the 0.2 in base plate); render 3's build has none. The robots drive exactly as in render 2; the
fuel differs, and with it which robot collects which piece and every later scoring attempt, by about as much as another chance
draw moves them. Render 2 (hubs dark and lit in turn, no black fuel, but the old fuel physics) stays listed below as
the earlier version, with render 1b, and render 1 on the line under the table. The real
match's export has four stretches without a clock reading (14.2 s between the autonomous period and the rest of the
match, 12.8 s from 1:02, 12.3 s from 0:48, and the last 3 s); there the bar's clock is filled by rule, counting down
at the normal pace to meet the readings on both sides, and not read from the real match; the truth files list the
filled stretches. Known limits: the two hub views use the Ontario provincials' hub-camera fit, because McMaster has
none of its own; the bar has no shift counter, because the real match's export had none. In the frames looked at,
neither fuel counter ran past its target. Fuel does not stack: the piles at a bump's foot, against a trench base or the
tower wall are one layer deep, and fuel that rolls off a bump lines up in neat rows along its foot. Checked by Claude,
not by a person, on render 3: frame count, size, length and frame rate of all four videos; the score bar on every 10th
frame (`bar_check.py`: 500 of 500 frames with every score, clock and fuel value right, team numbers 3,000 of 3,000,
the clock never more than 1 s off the match's events, its longest hold 1.3 s); the black-fuel scan (1 hit in 5,000
frames, a piece of fuel inside a robot's hopper seen through its dark side, not black fuel); five moments with zoomed crops of
the near bumps, trench bases, depots and towers (frames 86, 330, 1160, 2833 and 4950: whole pieces of fuel on the bump faces at
the start where render 2 shows flat yellow caps, the bumps clear later with fuel at their feet); and the two hubs in
the field video at frames 1500 and 3000 (red lit, blue dark), 3664 (red dark, blue lit) and 4990 (both lit).

| Date | What | Size | File | MB |
|---|---|---|---|---|
| 19 Dec | Render 3, new fuel physics (fuel rides the bumps and stops against the trench bases, depots, towers and outpost), whole broadcast frame through McMaster's own camera (side-on, high), gym surroundings, clock filled in: 670 robot scoring attempts, 451 scored, 219 missed, 184 passes, 30 human-player throws | 1920 x 1080 | [sim_2026onham_qm47_r3_broadcast_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onham_qm47_r3_broadcast_1080p.mp4) | 53.1 |
| 19 Dec | Render 3, whole broadcast frame, smaller copy | 1280 x 720 | [sim_2026onham_qm47_r3_broadcast_720p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onham_qm47_r3_broadcast_720p.mp4) | 28.5 |
| 19 Dec | Render 3, field view alone (what the position truth describes) | 1920 x 540 | [sim_2026onham_qm47_r3_field.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onham_qm47_r3_field.mp4) | 22.0 |
| 19 Dec | Render 3, field view alone, smaller copy | 1280 x 360 | [sim_2026onham_qm47_r3_field_1280w.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onham_qm47_r3_field_1280w.mp4) | 17.0 |
| 18 Dec | Render 2 (earlier version: fuel cut into the bumps (old fuel physics); hubs dark and lit in turn, no black fuel), whole broadcast frame through McMaster's own camera (side-on, high), gym surroundings, clock filled in: 648 robot scoring attempts, 426 scored, 222 missed, 170 passes, 30 human-player throws | 1920 x 1080 | [sim_2026onham_qm47_r2_broadcast_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onham_qm47_r2_broadcast_1080p.mp4) | 52.4 |
| 18 Dec | Render 2 (earlier version: fuel cut into the bumps (old fuel physics)), whole broadcast frame, smaller copy | 1280 x 720 | [sim_2026onham_qm47_r2_broadcast_720p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onham_qm47_r2_broadcast_720p.mp4) | 28.2 |
| 18 Dec | Render 2 (earlier version: fuel cut into the bumps (old fuel physics)), field view alone (what the position truth describes) | 1920 x 540 | [sim_2026onham_qm47_r2_field.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onham_qm47_r2_field.mp4) | 21.6 |
| 18 Dec | Render 2 (earlier version: fuel cut into the bumps (old fuel physics)), field view alone, smaller copy | 1280 x 360 | [sim_2026onham_qm47_r2_field_1280w.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onham_qm47_r2_field_1280w.mp4) | 16.7 |
| 18 Dec | Render 1b (earlier version: hubs never dark, black fuel), whole broadcast frame through McMaster's own camera (side-on, high), gym surroundings, clock filled in: 692 robot scoring attempts, 406 scored, 286 missed, 163 passes, 30 human-player throws | 1920 x 1080 | [sim_2026onham_qm47_r1b_broadcast_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onham_qm47_r1b_broadcast_1080p.mp4) | 53.6 |
| 18 Dec | Render 1b (earlier version), whole broadcast frame, smaller copy | 1280 x 720 | [sim_2026onham_qm47_r1b_broadcast_720p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onham_qm47_r1b_broadcast_720p.mp4) | 28.8 |
| 18 Dec | Render 1b (earlier version), field view alone (what the position truth describes) | 1920 x 540 | [sim_2026onham_qm47_r1b_field.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onham_qm47_r1b_field.mp4) | 22.1 |
| 18 Dec | Render 1b (earlier version), field view alone, smaller copy | 1280 x 360 | [sim_2026onham_qm47_r1b_field_1280w.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onham_qm47_r1b_field_1280w.mp4) | 17.2 |

Earlier version (render 1, 18 Dec), with the clock gaps (0:02 held for 14 s, then 2:12; 1:02 held 13 s, then 0:50; 0:48 held 12 s, then 0:36; 0:03 for the last 3 s), hubs never dark and black fuel, kept so its links keep working: [broadcast 1080p](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onham_qm47_r1_broadcast_1080p.mp4) 53.6 MB, [broadcast 720p](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onham_qm47_r1_broadcast_720p.mp4) 28.8 MB, [field](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onham_qm47_r1_field.mp4) 22.1 MB, [field 1280 wide](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onham_qm47_r1_field_1280w.mp4) 17.2 MB.

## Whole matches: 2026 Championship, Daly qualification 45 and Einstein semifinal 5, in the championship's screen layout

Two matches of the 2026 Championship, the first simulated matches drawn with the screen layout of their own event's
real broadcast (the owner's rule: a simulated match copies the layout of the real broadcast of its event). Daly
division qualification 45 (`dal_qm45_v4`, 2 min 46 s, 4,984 frames) and Einstein semifinal 5 match 1 (`ein_sf5m1_v2`,
2 min 46 s, 4,989 frames), 30 frames a second. Daly render 2 (job `dal_qm45_v6`, 19 December) has the new fuel physics (commit a70d31a): fuel rolls over the bumps and stops against the trench bases, depots, towers and outpost,
where render 1 drew 68,090 fuel-frames cut into a bump (median 3.9 in deep) and more into the trench bases (5,545),
depots (21,373) and towers (115,099, mostly the 0.2 in base plate); render 2's build has none. Robots, layout,
cameras and surroundings are the same as render 1; the fuel, and so the scoring attempts, differ by chance (785 robot scoring attempts
against 775). Fuel does not stack: piles at a bump's foot, against a depot tube or the far wall are one layer deep.
Checked by Claude, not by a person, on Daly render 2: frame count, size, length and frame rate of all four videos; the
bar every 10th frame (499 of 499 frames with every value right, shift counter 424 of 424, team numbers 2,994 of 2,994,
the clock never more than 1 s off); the black-fuel scan (no hit in 4,984 frames); five moments with zoomed crops of the
near bumps, trench bases, depots and towers (frames 151, 1030, 2147, 3493 and 4950), the hubs lit and dark as the
bar's arrows say in each. Render 1 stays listed as the earlier version. Einstein has not been rendered again: it still
has the old fuel physics. About render 1 and Einstein: The layout was measured on 8 real frames of each match: a taller field
picture (rows 0 to 702 of the frame), the two bottom views swapped and smaller (blue on the left, 935 x 334; red on
the right, 930 x 334), a stone strip and a pillar between the views, a banner with the division's name, and the small
score bar at the top with blue on the left. Einstein has the playoff bar: alliance names, the three team numbers in a
row underneath, the bracket label and fuel counts without a target. Stood in with flat colour or plain words: the
stone strip, pillar, arches and banner, and no logos, team icons, division icons or sponsor marks. The field view
shows the venue hall's wall and a thin crowd where the real broadcast shows a dark, full arena. Only Daly was measured
among the divisions; the others are assumed to match it. The position truth, the field pictures and the tags stay in
the usual 540-row window (rows 160 to 699 of the frame). The robots are simulated: the simulated scores run well below
the real ones (blue first: Einstein's endgame 244 to 214 against the real 573 to 658; Daly 331 to 258 at 0:04 against
the real 290 to 383), which is the scoring simulation, not the layout. Rendered with `vis_tick`, so without the
black-fuel fault. Checked by the render agent: the bar every 10th frame, every value right (Daly team numbers 2,994 of
2,994; Einstein's team numbers not read on the playoff bar), the clock never off by more than 1 s; the black-fuel
scan's hits (6 frames in Daly, 128 in Einstein) looked at, all 6 and 8 of the 128, none really black fuel. Checked by
Claude, not by a person: frame count, size, length and frame rate of all eight videos; the clock once a second over
both matches (counts down evenly, no hold and no jump; the two readings seen twice at one a second last 1.0 s when
read ten times a second); broadcast frames 0, 300, 1500, 2500, 3600 and 4900 of each (the championship layout in every
one, six robots, nothing black or torn).

| Date | What | Size | File | MB |
|---|---|---|---|---|
| 19 Dec | Daly qualification 45, render 2, new fuel physics (fuel rides the bumps and stops against the trench bases, depots, towers and outpost), whole broadcast frame in the championship division layout, arena with the hall: 785 robot scoring attempts, 552 scored, 233 missed, 74 passes, 59 human-player throws | 1920 x 1080 | [sim_2026dal_qm45_r2_broadcast_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026dal_qm45_r2_broadcast_1080p.mp4) | 58.4 |
| 19 Dec | Daly, render 2, whole broadcast frame, smaller copy | 1280 x 720 | [sim_2026dal_qm45_r2_broadcast_720p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026dal_qm45_r2_broadcast_720p.mp4) | 30.9 |
| 19 Dec | Daly, render 2, field view alone (the 540-row window the position truth describes) | 1920 x 540 | [sim_2026dal_qm45_r2_field.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026dal_qm45_r2_field.mp4) | 27.3 |
| 19 Dec | Daly, render 2, field view alone, smaller copy | 1280 x 360 | [sim_2026dal_qm45_r2_field_1280w.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026dal_qm45_r2_field_1280w.mp4) | 21.0 |
| 19 Dec | Daly qualification 45, render 1 (earlier version: fuel cut into the bumps (old fuel physics)), whole broadcast frame in the championship division layout, arena with the hall: 775 robot scoring attempts, 544 scored, 231 missed, 73 passes, 59 human-player throws | 1920 x 1080 | [sim_2026dal_qm45_r1_broadcast_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026dal_qm45_r1_broadcast_1080p.mp4) | 58.5 |
| 19 Dec | Daly, render 1 (earlier version: fuel cut into the bumps (old fuel physics)), whole broadcast frame, smaller copy | 1280 x 720 | [sim_2026dal_qm45_r1_broadcast_720p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026dal_qm45_r1_broadcast_720p.mp4) | 30.9 |
| 19 Dec | Daly, render 1 (earlier version: fuel cut into the bumps (old fuel physics)), field view alone (the 540-row window the position truth describes) | 1920 x 540 | [sim_2026dal_qm45_r1_field.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026dal_qm45_r1_field.mp4) | 27.1 |
| 19 Dec | Daly, render 1 (earlier version: fuel cut into the bumps (old fuel physics)), field view alone, smaller copy | 1280 x 360 | [sim_2026dal_qm45_r1_field_1280w.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026dal_qm45_r1_field_1280w.mp4) | 20.9 |
| 19 Dec | Einstein semifinal 5 match 1, render 1, whole broadcast frame in the Einstein layout (playoff bar), arena with the hall: 638 robot scoring attempts, 464 scored, 174 missed, 190 passes, 1 human-player throw | 1920 x 1080 | [sim_2026cmptx_sf5m1_r1_broadcast_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026cmptx_sf5m1_r1_broadcast_1080p.mp4) | 60.5 |
| 19 Dec | Einstein, render 1, whole broadcast frame, smaller copy | 1280 x 720 | [sim_2026cmptx_sf5m1_r1_broadcast_720p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026cmptx_sf5m1_r1_broadcast_720p.mp4) | 32.3 |
| 19 Dec | Einstein, render 1, field view alone (the 540-row window the position truth describes) | 1920 x 540 | [sim_2026cmptx_sf5m1_r1_field.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026cmptx_sf5m1_r1_field.mp4) | 30.4 |
| 19 Dec | Einstein, render 1, field view alone, smaller copy | 1280 x 360 | [sim_2026cmptx_sf5m1_r1_field_1280w.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026cmptx_sf5m1_r1_field_1280w.mp4) | 23.1 |

## Whole match: 2026onwat_qm10, Waterloo camera (2 min 44 s, 4,933 frames, 30 frames a second)

From the batch of 18 December. The real match's tracks driven through Waterloo's stored camera (fitted on
qualification 22), high and side-on, with scripted scoring and the gym surroundings. Render 2 (job `wat_qm10_v2`) is
the corrected one: the hubs now change at every shift to the end of the match (in render 1 the red hub stayed dark
from the last shift change to the end, so the red robots stopped scoring; red robot scoring attempts are now 347, were 286), it
has the bump-start fix, and the black-fuel fault is gone (render 1 shows black fuel in 896 of its 4,933 frames,
render 2 in none by the same scan). Render 1 stays listed below as the earlier version. The real match's export has no
clock reading for its last 53 s (0:53 to the end, video frames 3,372 to 4,932), so there the bar's clock, shift
counter and arrows are filled by rule, counting on at the normal pace from the last reading, and not read from the
real match; the truth files list the filled stretch. Known limits: the two hub views use the Ontario provincials'
hub-camera fit, because Waterloo has none of its own; the plan gave no passes; the red fuel counter runs past its
target from the middle of the match (144 / 100 at 1:05, 199 / 100 at the end), because the real match's red target
turns to 360 only after the video ends. Checked by Claude, not by a person, on render 2: frame count, size, length and
frame rate of all four videos; the clock once a second over the whole match (0:20 to 0:01, the usual 2:20 pause, 2:19
to 0:01, with no repeat, skip or jump); broadcast frames 0, 30, 1500, 3000, 4500 and 4920; and the two hubs in the
field video at frames 1500 and 3000 (red lit, blue dark) and 4500 and 4920, after the last shift change (both lit).

| Date | What | Size | File | MB |
|---|---|---|---|---|
| 18 Dec | Render 2, corrected (hubs change to the end, no black fuel), whole broadcast frame through Waterloo's own camera (high, side-on), gym surroundings, clock filled for the last 53 s: 746 robot scoring attempts, 496 scored, 250 missed, 0 passes, 80 human-player throws | 1920 x 1080 | [sim_2026onwat_qm10_r2_broadcast_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onwat_qm10_r2_broadcast_1080p.mp4) | 50.0 |
| 18 Dec | Render 2, whole broadcast frame, smaller copy | 1280 x 720 | [sim_2026onwat_qm10_r2_broadcast_720p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onwat_qm10_r2_broadcast_720p.mp4) | 26.9 |
| 18 Dec | Render 2, field view alone (what the position truth describes) | 1920 x 540 | [sim_2026onwat_qm10_r2_field.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onwat_qm10_r2_field.mp4) | 20.4 |
| 18 Dec | Render 2, field view alone, smaller copy | 1280 x 360 | [sim_2026onwat_qm10_r2_field_1280w.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onwat_qm10_r2_field_1280w.mp4) | 15.9 |
| 18 Dec | Render 1 (earlier version: red hub dark from the last shift to the end, black fuel), whole broadcast frame through Waterloo's own camera (high, side-on), gym surroundings, clock filled for the last 53 s: 685 robot scoring attempts, 471 scored, 214 missed, 0 passes, 80 human-player throws | 1920 x 1080 | [sim_2026onwat_qm10_r1_broadcast_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onwat_qm10_r1_broadcast_1080p.mp4) | 49.6 |
| 18 Dec | Render 1 (earlier version), whole broadcast frame, smaller copy | 1280 x 720 | [sim_2026onwat_qm10_r1_broadcast_720p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onwat_qm10_r1_broadcast_720p.mp4) | 26.6 |
| 18 Dec | Render 1 (earlier version), field view alone (what the position truth describes) | 1920 x 540 | [sim_2026onwat_qm10_r1_field.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onwat_qm10_r1_field.mp4) | 20.3 |
| 18 Dec | Render 1 (earlier version), field view alone, smaller copy | 1280 x 360 | [sim_2026onwat_qm10_r1_field_1280w.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onwat_qm10_r1_field_1280w.mp4) | 15.8 |

## Whole match: 2026oncmp1_qm60, provincials Science division camera (2 min 44 s, 4,922 frames, 30 frames a second)

From the batch of 18 December. The real match's tracks driven through the Ontario provincials' division 1 camera
(its own fit, from qualification 26; the same hall as division 2), high and side-on from behind the field-side
seating, with scripted scoring and the arena surroundings built for this hall. The hub views use the provincials'
hub-camera fit. Known limits: the blue fuel counter runs a little past its target (241 / 240 at 1:20, 371 / 360 at
0:02); robots that start on a bump can jolt in the first second (in the pose data at most 7.5 in up and 20 degrees,
staying on their wheels), and nothing of it was visible in frames 0, 10, 20 and 30. Checked by Claude, not by a
person: frame count, size, length and frame rate of all four videos, eight frames of the broadcast video and its clock
once a second (counts down evenly).

| Date | What | Size | File | MB |
|---|---|---|---|---|
| 18 Dec | Render 1, whole broadcast frame through the provincials Science division camera (high, side-on), arena surroundings: 828 robot scoring attempts, 567 scored, 261 missed, 51 passes, 52 human-player throws | 1920 x 1080 | [sim_2026oncmp1_qm60_r1_broadcast_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026oncmp1_qm60_r1_broadcast_1080p.mp4) | 60.8 |
| 18 Dec | Render 1, whole broadcast frame, smaller copy | 1280 x 720 | [sim_2026oncmp1_qm60_r1_broadcast_720p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026oncmp1_qm60_r1_broadcast_720p.mp4) | 32.6 |
| 18 Dec | Render 1, field view alone (what the position truth describes) | 1920 x 540 | [sim_2026oncmp1_qm60_r1_field.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026oncmp1_qm60_r1_field.mp4) | 26.7 |
| 18 Dec | Render 1, field view alone, smaller copy | 1280 x 360 | [sim_2026oncmp1_qm60_r1_field_1280w.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026oncmp1_qm60_r1_field_1280w.mp4) | 21.0 |

## Whole match: 2026onnob_qm2, North Bay camera (2 min 44 s, 4,928 frames, 30 frames a second)

From the batch of 18 December. The real match's tracks driven through North Bay's stored camera (fitted on
qualification 18), from the red end, with scripted scoring and the gym surroundings, as North Bay's earlier match.
Render 2 (job `nob_qm2_v3`, rendered again the same day) has the start fault fixed: red robot 8884 (R1) starts on its
wheels on the red bump beside the red hub (3.3 in up and 12 degrees of tilt in the pose data), drives down off it
toward the middle of the field and is on the flat floor from frame 20; over the whole match no robot rises more than
8.4 in or tilts more than 21 degrees. Render 1, kept below as the earlier version, has the fault: there 8884 starts
the video upside down in the air above the red bump, tumbles for about 0.9 s while moving about 12 ft toward the
middle of the field, passing beside the red hub and not through it (its centre stays at least 3.7 ft from the hub's
side), lands on its wheels on open floor and is settled from frame 39 (1.3 s); its truth records that motion as
rendered. Other limits, in both renders: the hub views use the Ontario provincials' hub-camera fit; the plan has
only 11 passes; like every published simulated match, about one picture in seven shows black fuel (rendered without
the fix for that, `vis_tick`). The person in a yellow jacket filming with a phone, and the camera operator with a
tripod camera beside her, are two of the scene's people standing outside the field rail at the field edge, not on the
carpet. In the frames looked at, neither fuel counter ran past its target. Checked by Claude, not by a person: frame
count, size, length and frame rate of all four videos of each render; for render 2, frames 0, 10, 20 and 40 (the red
robot on the bump, driving off it, behind the hub, on the floor), eight frames over the match and the clock once a
second (counts down evenly, no hold, no jump); for render 1, frames 0 to 40 every fifth frame, eight frames and the
clock.

| Date | What | Size | File | MB |
|---|---|---|---|---|
| 18 Dec | Render 2, start fault fixed, whole broadcast frame through North Bay's own camera (from the red end), gym surroundings: 597 robot scoring attempts, 416 scored, 181 missed, 11 passes, 30 human-player throws | 1920 x 1080 | [sim_2026onnob_qm2_r2_broadcast_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onnob_qm2_r2_broadcast_1080p.mp4) | 49.8 |
| 18 Dec | Render 2, whole broadcast frame, smaller copy | 1280 x 720 | [sim_2026onnob_qm2_r2_broadcast_720p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onnob_qm2_r2_broadcast_720p.mp4) | 26.6 |
| 18 Dec | Render 2, field view alone (what the position truth describes) | 1920 x 540 | [sim_2026onnob_qm2_r2_field.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onnob_qm2_r2_field.mp4) | 21.2 |
| 18 Dec | Render 2, field view alone, smaller copy | 1280 x 360 | [sim_2026onnob_qm2_r2_field_1280w.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onnob_qm2_r2_field_1280w.mp4) | 16.6 |
| 18 Dec | Render 1 (earlier version, with the start fault), whole broadcast frame through North Bay's own camera (from the red end), gym surroundings, one robot tumbling in the first second: 597 robot scoring attempts, 416 scored, 181 missed, 11 passes, 30 human-player throws | 1920 x 1080 | [sim_2026onnob_qm2_r1_broadcast_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onnob_qm2_r1_broadcast_1080p.mp4) | 49.8 |
| 18 Dec | Render 1 (earlier version), whole broadcast frame, smaller copy | 1280 x 720 | [sim_2026onnob_qm2_r1_broadcast_720p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onnob_qm2_r1_broadcast_720p.mp4) | 26.6 |
| 18 Dec | Render 1 (earlier version), field view alone (what the position truth describes) | 1920 x 540 | [sim_2026onnob_qm2_r1_field.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onnob_qm2_r1_field.mp4) | 21.2 |
| 18 Dec | Render 1 (earlier version), field view alone, smaller copy | 1280 x 360 | [sim_2026onnob_qm2_r1_field_1280w.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onnob_qm2_r1_field_1280w.mp4) | 16.6 |

## Whole match: 2026oncmp_f1m1, provincials final camera (2 min 44 s, 4,923 frames, 30 frames a second)

From the batch of 18 December: the Ontario provincials' final 1, match 1. The real match's tracks driven through the
finals' own camera fit (about 0.7 ft from the division 1 camera, same hall), high and side-on, with scripted scoring
and the hall's arena surroundings. The hub views use the provincials' hub-camera fit. A final has no fuel targets,
so the bar's fuel counters show plain counts. Checked by Claude, not by a person: frame count, size, length and frame
rate of all four videos, eight frames of the broadcast video and its clock once a second (counts down evenly).

| Date | What | Size | File | MB |
|---|---|---|---|---|
| 18 Dec | Render 1, whole broadcast frame through the provincials final camera (high, side-on), arena surroundings: 662 robot scoring attempts, 413 scored, 249 missed, 138 passes, 14 human-player throws | 1920 x 1080 | [sim_2026oncmp_f1m1_r1_broadcast_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026oncmp_f1m1_r1_broadcast_1080p.mp4) | 64.5 |
| 18 Dec | Render 1, whole broadcast frame, smaller copy | 1280 x 720 | [sim_2026oncmp_f1m1_r1_broadcast_720p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026oncmp_f1m1_r1_broadcast_720p.mp4) | 34.8 |
| 18 Dec | Render 1, field view alone (what the position truth describes) | 1920 x 540 | [sim_2026oncmp_f1m1_r1_field.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026oncmp_f1m1_r1_field.mp4) | 27.1 |
| 18 Dec | Render 1, field view alone, smaller copy | 1280 x 360 | [sim_2026oncmp_f1m1_r1_field_1280w.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026oncmp_f1m1_r1_field_1280w.mp4) | 21.3 |

## Whole match: 2026oncmp2_qm3, provincials Technology division camera (2 min 45 s, 4,935 frames, 30 frames a second)

From the batch of 18 December. The real match's tracks driven through the Ontario provincials' division 2 camera
(fitted on qualification 27; the same field as qualification 75 below), high and side-on from behind the field-side
seating, with scripted scoring and the arena surroundings built for this hall. The hub views use this event's own
hub-camera fit. In the frames looked at, neither fuel counter ran past its target. Checked by Claude, not by a person:
frame count, size, length and frame rate of all four videos, eight frames of the broadcast video and its clock once a
second (counts down evenly).

| Date | What | Size | File | MB |
|---|---|---|---|---|
| 18 Dec | Render 1, whole broadcast frame through the provincials Technology division camera (high, side-on), arena surroundings: 726 robot scoring attempts, 401 scored, 325 missed, 95 passes, 20 human-player throws | 1920 x 1080 | [sim_2026oncmp2_qm3_r1_broadcast_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026oncmp2_qm3_r1_broadcast_1080p.mp4) | 53.0 |
| 18 Dec | Render 1, whole broadcast frame, smaller copy | 1280 x 720 | [sim_2026oncmp2_qm3_r1_broadcast_720p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026oncmp2_qm3_r1_broadcast_720p.mp4) | 28.4 |
| 18 Dec | Render 1, field view alone (what the position truth describes) | 1920 x 540 | [sim_2026oncmp2_qm3_r1_field.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026oncmp2_qm3_r1_field.mp4) | 22.3 |
| 18 Dec | Render 1, field view alone, smaller copy | 1280 x 360 | [sim_2026oncmp2_qm3_r1_field_1280w.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026oncmp2_qm3_r1_field_1280w.mp4) | 17.6 |

## Whole match: 2026onwin_qm61, Windsor Essex camera (2 min 36 s, 4,688 frames, 30 frames a second)

From the batch of 18 December. The real match's tracks driven through Windsor Essex's stored camera (fitted on qualification
24), high and side-on, with scripted scoring. A short recording: the real match's video stops with 0:09 on the
clock, so this simulated match ends there too and the last 9 seconds of the match are missing; the bar shows 0:09 for
its last 14 frames. That is where the recording ends, not a fault in the clock, which counts down evenly before it.
Known limits: the surroundings are the arena backdrop (whether Windsor Essex's real venue looks like it was not checked);
the two hub views use the Ontario provincials' hub-camera fit, because Windsor Essex has none of its own. In the frames
looked at, neither fuel counter ran past its target. Checked by Claude, not by a person: frame count, size, length and
frame rate of all four videos, eight frames of the broadcast video and its clock once a second.

| Date | What | Size | File | MB |
|---|---|---|---|---|
| 18 Dec | Render 1, whole broadcast frame through Windsor Essex's own camera (high, side-on), arena surroundings, ends at 0:09: 645 robot scoring attempts, 394 scored, 251 missed, 107 passes, 45 human-player throws | 1920 x 1080 | [sim_2026onwin_qm61_r1_broadcast_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onwin_qm61_r1_broadcast_1080p.mp4) | 57.0 |
| 18 Dec | Render 1, whole broadcast frame, smaller copy | 1280 x 720 | [sim_2026onwin_qm61_r1_broadcast_720p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onwin_qm61_r1_broadcast_720p.mp4) | 30.8 |
| 18 Dec | Render 1, field view alone (what the position truth describes) | 1920 x 540 | [sim_2026onwin_qm61_r1_field.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onwin_qm61_r1_field.mp4) | 25.4 |
| 18 Dec | Render 1, field view alone, smaller copy | 1280 x 360 | [sim_2026onwin_qm61_r1_field_1280w.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onwin_qm61_r1_field_1280w.mp4) | 20.0 |

## Whole match: 2026onwel_qm7, Niagara camera (2 min 45 s, 4,944 frames, 30 frames a second)

From the batch of 18 December. The real match's tracks driven through Niagara's stored camera (fitted on qualification
22), side-on from further back, with people at the field edge in front, and scripted scoring. Known limits: the
surroundings are the arena backdrop, though Niagara's real venue looks different; the two hub views use the Ontario
provincials' hub-camera fit, because Niagara has none of its own. In the frames looked at, neither fuel counter ran
past its target. Checked by Claude, not by a person: frame count, size, length and frame rate of all four videos, eight
frames of the broadcast video and its clock once a second (counts down evenly).

| Date | What | Size | File | MB |
|---|---|---|---|---|
| 18 Dec | Render 1, whole broadcast frame through Niagara's own camera (side-on, from further back), arena surroundings: 681 robot scoring attempts, 375 scored, 306 missed, 72 passes, 78 human-player throws | 1920 x 1080 | [sim_2026onwel_qm7_r1_broadcast_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onwel_qm7_r1_broadcast_1080p.mp4) | 58.7 |
| 18 Dec | Render 1, whole broadcast frame, smaller copy | 1280 x 720 | [sim_2026onwel_qm7_r1_broadcast_720p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onwel_qm7_r1_broadcast_720p.mp4) | 31.5 |
| 18 Dec | Render 1, field view alone (what the position truth describes) | 1920 x 540 | [sim_2026onwel_qm7_r1_field.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onwel_qm7_r1_field.mp4) | 26.3 |
| 18 Dec | Render 1, field view alone, smaller copy | 1280 x 360 | [sim_2026onwel_qm7_r1_field_1280w.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onwel_qm7_r1_field_1280w.mp4) | 20.7 |

## Whole match: 2026onbar_qm46, Georgian camera (2 min 45 s, 4,937 frames, 30 frames a second)

From the batch of 18 December (one simulated match per event camera). The real match's tracks driven through Georgian's
stored camera (fitted on qualification 23), side-on, with scripted scoring. Known limits: the surroundings are the
arena backdrop, though Georgian's real venue looks different; the two hub views use the Ontario provincials' hub-camera
fit, because Georgian has none of its own; the plan gave no passes (the planner passes only from more than 21 ft from
its hub with at least six pieces of fuel on board). The blue fuel counter runs past its target: it reads 103 / 100 at 1:45 and
194 / 100 at 0:25, and turns to 360 only at about 0:10, when the real match's target did. Checked by Claude, not by a
person: frame count, size, length and frame rate of all four videos, eight frames of the broadcast video and its clock
once a second (counts down evenly).

| Date | What | Size | File | MB |
|---|---|---|---|---|
| 18 Dec | Render 1, whole broadcast frame through Georgian's own camera (side-on), arena surroundings: 788 robot scoring attempts, 478 scored, 310 missed, 0 passes, 112 human-player throws | 1920 x 1080 | [sim_2026onbar_qm46_r1_broadcast_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onbar_qm46_r1_broadcast_1080p.mp4) | 58.9 |
| 18 Dec | Render 1, whole broadcast frame, smaller copy | 1280 x 720 | [sim_2026onbar_qm46_r1_broadcast_720p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onbar_qm46_r1_broadcast_720p.mp4) | 31.5 |
| 18 Dec | Render 1, field view alone (what the position truth describes) | 1920 x 540 | [sim_2026onbar_qm46_r1_field.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onbar_qm46_r1_field.mp4) | 26.5 |
| 18 Dec | Render 1, field view alone, smaller copy | 1280 x 360 | [sim_2026onbar_qm46_r1_field_1280w.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onbar_qm46_r1_field_1280w.mp4) | 20.6 |

## Whole match: 2026ontor_qm48, Humber camera (2 min 45 s, 4,938 frames, 30 frames a second)

From the batch of 18 December. The real match's tracks driven through Humber's stored camera (fitted on qualification
23), closer and side-on, with scripted scoring. Known limits: the surroundings are the arena backdrop, though
Humber's real venue looks different; the two hub views use the Ontario provincials' hub-camera fit, because Humber
has none of its own. In the frames looked at, neither fuel counter ran past its target. Checked by Claude, not by a
person: frame count, size, length and frame rate of all four videos, eight frames of the broadcast video and its clock
once a second (counts down evenly).

| Date | What | Size | File | MB |
|---|---|---|---|---|
| 18 Dec | Render 1, whole broadcast frame through Humber's own camera (closer, side-on), arena surroundings: 733 robot scoring attempts, 419 scored, 314 missed, 58 passes, 48 human-player throws | 1920 x 1080 | [sim_2026ontor_qm48_r1_broadcast_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026ontor_qm48_r1_broadcast_1080p.mp4) | 59.7 |
| 18 Dec | Render 1, whole broadcast frame, smaller copy | 1280 x 720 | [sim_2026ontor_qm48_r1_broadcast_720p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026ontor_qm48_r1_broadcast_720p.mp4) | 32.2 |
| 18 Dec | Render 1, field view alone (what the position truth describes) | 1920 x 540 | [sim_2026ontor_qm48_r1_field.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026ontor_qm48_r1_field.mp4) | 27.6 |
| 18 Dec | Render 1, field view alone, smaller copy | 1280 x 360 | [sim_2026ontor_qm48_r1_field_1280w.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026ontor_qm48_r1_field_1280w.mp4) | 21.4 |

## Whole match: 2026oncmp2_qm75 (2 min 45 s, 4,943 frames, 30 frames a second)

| Date | What | Size | File | MB |
|---|---|---|---|---|
| 22 Dec | Render 8, whole broadcast frame: modelled people, third realism pass, robots steadied in all three cameras (the same pictures as render 7, finished again) | 1920 x 1080 | [sim_2026oncmp2_qm75_r8_broadcast_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026oncmp2_qm75_r8_broadcast_1080p.mp4) | 63.5 |
| 22 Dec | Render 7, the same match finished without the shimmer filter by mistake; use render 8 | 1920 x 1080 | [sim_2026oncmp2_qm75_r7_broadcast_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026oncmp2_qm75_r7_broadcast_1080p.mp4) | 67.8 |
| 14 Dec | Render 6, whole broadcast frame, after the blind test's fixes: bar numbers the pipeline reads, field tags it decodes, robots held to 14.8 ft/s, human-player throws with starting points (751 robot scoring attempts, 517 scored, 234 missed) | 1920 x 1080 | [sim_2026oncmp2_qm75_r6_broadcast_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026oncmp2_qm75_r6_broadcast_1080p.mp4) | 55.0 |
| 14 Dec | Render 6, whole broadcast frame, smaller copy | 1280 x 720 | [sim_2026oncmp2_qm75_r6_broadcast_720p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026oncmp2_qm75_r6_broadcast_720p.mp4) | 29.6 |
| 14 Dec | Render 6, field view alone (what the position truth describes) | 1920 x 540 | [sim_2026oncmp2_qm75_r6_field.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026oncmp2_qm75_r6_field.mp4) | 22.5 |
| 14 Dec | Render 6, field view alone, smaller copy | 1280 x 360 | [sim_2026oncmp2_qm75_r6_field_1280w.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026oncmp2_qm75_r6_field_1280w.mp4) | 17.8 |
| 14 Dec | Render 5, whole broadcast frame, scripted scoring: every piece of fuel sent has a known robot and outcome (771 scoring attempts, 555 scored, 216 missed), and the bar counts the simulated fuel | 1920 x 1080 | [sim_2026oncmp2_qm75_r5_broadcast_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026oncmp2_qm75_r5_broadcast_1080p.mp4) | 55.4 |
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
| 14 Dec | Render 1, whole broadcast frame through North Bay's own camera (end-on, from the red end), gym surroundings: 422 robot scoring attempts, 267 scored, 155 missed, 99 passes, 30 human-player throws | 1920 x 1080 | [sim_2026onnob_qm18_r1_broadcast_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onnob_qm18_r1_broadcast_1080p.mp4) | 48.9 |
| 14 Dec | Render 1, whole broadcast frame, smaller copy | 1280 x 720 | [sim_2026onnob_qm18_r1_broadcast_720p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onnob_qm18_r1_broadcast_720p.mp4) | 26.2 |
| 14 Dec | Render 1, field view alone (what the position truth describes) | 1920 x 540 | [sim_2026onnob_qm18_r1_field.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onnob_qm18_r1_field.mp4) | 20.8 |
| 14 Dec | Render 1, field view alone, smaller copy | 1280 x 360 | [sim_2026onnob_qm18_r1_field_1280w.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onnob_qm18_r1_field_1280w.mp4) | 16.3 |

## Whole match: 2026onham_qm22, McMaster camera (2 min 46 s, 4,978 frames, 30 frames a second)

| Date | What | Size | File | MB |
|---|---|---|---|---|
| 14 Dec | Render 1, whole broadcast frame through McMaster's own camera (side-on, high), gym surroundings: 595 robot scoring attempts, 326 scored, 269 missed, 72 passes, 47 human-player throws | 1920 x 1080 | [sim_2026onham_qm22_r1_broadcast_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onham_qm22_r1_broadcast_1080p.mp4) | 47.0 |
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

- The first set of overlay videos with scoring and passing marks (`shots_<match>_*.mp4` for 610's 14 provincials
  matches, on the NAS under `synthetic_20261212/overlay_610_cmp2/` and `overlay_qm75/`): drawn before the own-zone
  pass rule, so 288 pieces of their fuel carry the old "pass" label. The redrawn set above replaces them. The files in `overlay_610_cmp2/` were deleted on 23 December.
- Two earlier drafts of the tracks-only overlay of qualification 75 (`overlay_2026oncmp2_qm75_*.mp4` and
  `tracks_2026oncmp2_qm75_*.mp4` in `overlay_qm75/` on the NAS), replaced by the tracks-only video above.
- Test snippets of 3 and 12 frames (`bview1/render_t4`, `bview2/render_s1`): under half a second each.

## On the bucket, not shown on the pages

One older video of qualification 75 was hidden on 15 December. It stays on the bucket so a link someone already has
keeps working, and is left off the explainer page and the overlay page (`videos_html.py` reads nothing below
"Not uploaded").

| Date | Match | What | Size | File | MB |
|---|---|---|---|---|---|
| 14 Dec | Qualification 75 | Tracks only, no fuel marks, boxes not smoothed | 1920 x 1080 | [overlay_2026oncmp2_qm75_tracks_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm75_tracks_1080p.mp4) | 121.8 |

Taken off both pages on 20 December, when the owner asked for the overlay page to show only the latest overlays.
These are the `_v5` H.264 files of the same pictures as the
`_v6` HEVC files above; they stay on the bucket so links already shared keep working.

| Date | Match | What | Size | File | MB |
|---|---|---|---|---|---|
| 20 Dec | Playoff match 9 | H.264, the same picture as the `_v6` file: scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn, a robot seen only in an alliance camera drawn there | 1920 x 1080 | [overlay_2026oncmp2_sf9m1_v5_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_sf9m1_v5_1080p.mp4) | 130.7 |
| 20 Dec | Playoff match 6 | H.264, the same picture as the `_v6` file: scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn, a robot seen only in an alliance camera drawn there | 1920 x 1080 | [overlay_2026oncmp2_sf6m1_v5_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_sf6m1_v5_1080p.mp4) | 137.8 |
| 20 Dec | Playoff match 4 | H.264, the same picture as the `_v6` file: scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn, a robot seen only in an alliance camera drawn there | 1920 x 1080 | [overlay_2026oncmp2_sf4m1_v5_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_sf4m1_v5_1080p.mp4) | 131.4 |
| 20 Dec | Qualification 96 | H.264, the same picture as the `_v6` file: scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn, a robot seen only in an alliance camera drawn there | 1920 x 1080 | [overlay_2026oncmp2_qm96_v5_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm96_v5_1080p.mp4) | 125.8 |
| 20 Dec | Qualification 85 | H.264, the same picture as the `_v6` file: scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn, a robot seen only in an alliance camera drawn there | 1920 x 1080 | [overlay_2026oncmp2_qm85_v5_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm85_v5_1080p.mp4) | 118.6 |
| 20 Dec | Qualification 75 | H.264, the same picture as the `_v6` file: scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn, a robot seen only in an alliance camera drawn there | 1920 x 1080 | [overlay_2026oncmp2_qm75_v5_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm75_v5_1080p.mp4) | 125.3 |
| 20 Dec | Qualification 67 | H.264, the same picture as the `_v6` file: scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn, a robot seen only in an alliance camera drawn there | 1920 x 1080 | [overlay_2026oncmp2_qm67_v5_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm67_v5_1080p.mp4) | 103.8 |
| 20 Dec | Qualification 59 | H.264, the same picture as the `_v6` file: scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn, a robot seen only in an alliance camera drawn there | 1920 x 1080 | [overlay_2026oncmp2_qm59_v5_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm59_v5_1080p.mp4) | 113.0 |
| 20 Dec | Qualification 53 | H.264, the same picture as the `_v6` file: scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn, a robot seen only in an alliance camera drawn there | 1920 x 1080 | [overlay_2026oncmp2_qm53_v5_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm53_v5_1080p.mp4) | 106.4 |
| 20 Dec | Qualification 46 | H.264, the same picture as the `_v6` file: scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn, a robot seen only in an alliance camera drawn there | 1920 x 1080 | [overlay_2026oncmp2_qm46_v5_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm46_v5_1080p.mp4) | 123.1 |
| 20 Dec | Qualification 41 | H.264, the same picture as the `_v6` file: scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn, a robot seen only in an alliance camera drawn there | 1920 x 1080 | [overlay_2026oncmp2_qm41_v5_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm41_v5_1080p.mp4) | 121.3 |
| 20 Dec | Qualification 29 | H.264, the same picture as the `_v6` file: scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn, a robot seen only in an alliance camera drawn there | 1920 x 1080 | [overlay_2026oncmp2_qm29_v5_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm29_v5_1080p.mp4) | 113.9 |
| 20 Dec | Qualification 13 | H.264, the same picture as the `_v6` file: scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn, a robot seen only in an alliance camera drawn there | 1920 x 1080 | [overlay_2026oncmp2_qm13_v5_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm13_v5_1080p.mp4) | 102.1 |
| 20 Dec | Qualification 8 | H.264, the same picture as the `_v6` file: scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn, a robot seen only in an alliance camera drawn there | 1920 x 1080 | [overlay_2026oncmp2_qm8_v5_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm8_v5_1080p.mp4) | 119.0 |

Replaced on 20 December by the `_v5` videos above (a robot seen only in an alliance camera is drawn there and
ends a gap), and taken off both pages then; they stay on the bucket so links already shared keep working. Drawn on 19
December with the not-seen rule over the field picture alone.

| Date | Match | What | Size | File | MB |
|---|---|---|---|---|---|
| 19 Dec | Playoff match 9 | Scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn | 1920 x 1080 | [overlay_2026oncmp2_sf9m1_v4_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_sf9m1_v4_1080p.mp4) | 131.4 |
| 19 Dec | Playoff match 6 | Scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn | 1920 x 1080 | [overlay_2026oncmp2_sf6m1_v4_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_sf6m1_v4_1080p.mp4) | 138.2 |
| 19 Dec | Playoff match 4 | Scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn | 1920 x 1080 | [overlay_2026oncmp2_sf4m1_v4_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_sf4m1_v4_1080p.mp4) | 132.1 |
| 19 Dec | Qualification 96 | Scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn | 1920 x 1080 | [overlay_2026oncmp2_qm96_v4_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm96_v4_1080p.mp4) | 125.1 |
| 19 Dec | Qualification 85 | Scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn | 1920 x 1080 | [overlay_2026oncmp2_qm85_v4_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm85_v4_1080p.mp4) | 118.4 |
| 19 Dec | Qualification 75 | Scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn | 1920 x 1080 | [overlay_2026oncmp2_qm75_v4_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm75_v4_1080p.mp4) | 124.8 |
| 19 Dec | Qualification 67 | Scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn | 1920 x 1080 | [overlay_2026oncmp2_qm67_v4_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm67_v4_1080p.mp4) | 103.7 |
| 19 Dec | Qualification 59 | Scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn | 1920 x 1080 | [overlay_2026oncmp2_qm59_v4_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm59_v4_1080p.mp4) | 113.0 |
| 19 Dec | Qualification 53 | Scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn | 1920 x 1080 | [overlay_2026oncmp2_qm53_v4_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm53_v4_1080p.mp4) | 106.8 |
| 19 Dec | Qualification 46 | Scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn | 1920 x 1080 | [overlay_2026oncmp2_qm46_v4_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm46_v4_1080p.mp4) | 122.6 |
| 19 Dec | Qualification 41 | Scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn | 1920 x 1080 | [overlay_2026oncmp2_qm41_v4_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm41_v4_1080p.mp4) | 121.5 |
| 19 Dec | Qualification 29 | Scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn | 1920 x 1080 | [overlay_2026oncmp2_qm29_v4_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm29_v4_1080p.mp4) | 113.9 |
| 19 Dec | Qualification 13 | Scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn | 1920 x 1080 | [overlay_2026oncmp2_qm13_v4_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm13_v4_1080p.mp4) | 101.9 |
| 19 Dec | Qualification 8 | Scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn | 1920 x 1080 | [overlay_2026oncmp2_qm8_v4_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm8_v4_1080p.mp4) | 119.4 |

Replaced later on 19 December by the `_v4` videos above, which leave out a robot during a gap longer than one
second instead of drawing it at the tracker's guess, and taken off both pages then; they stay on the bucket so links
already shared keep working. Drawn earlier that day with labels that follow name certainty.

| Date | Match | What | Size | File | MB |
|---|---|---|---|---|---|
| 19 Dec | Playoff match 9 | Scoring and passing marks, labels follow name certainty (combined bumper-reader and visual-matcher names installed 19 Dec) | 1920 x 1080 | [overlay_2026oncmp2_sf9m1_v3_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_sf9m1_v3_1080p.mp4) | 124.9 |
| 19 Dec | Playoff match 6 | Scoring and passing marks, labels follow name certainty (combined bumper-reader and visual-matcher names installed 19 Dec) | 1920 x 1080 | [overlay_2026oncmp2_sf6m1_v3_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_sf6m1_v3_1080p.mp4) | 131.1 |
| 19 Dec | Playoff match 4 | Scoring and passing marks, labels follow name certainty (combined bumper-reader and visual-matcher names installed 19 Dec) | 1920 x 1080 | [overlay_2026oncmp2_sf4m1_v3_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_sf4m1_v3_1080p.mp4) | 124.2 |
| 19 Dec | Qualification 96 | Scoring and passing marks, labels follow name certainty (combined bumper-reader and visual-matcher names installed 19 Dec) | 1920 x 1080 | [overlay_2026oncmp2_qm96_v3_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm96_v3_1080p.mp4) | 128.8 |
| 19 Dec | Qualification 85 | Scoring and passing marks, labels follow name certainty (combined bumper-reader and visual-matcher names installed 19 Dec) | 1920 x 1080 | [overlay_2026oncmp2_qm85_v3_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm85_v3_1080p.mp4) | 121.1 |
| 19 Dec | Qualification 75 | Scoring and passing marks, labels follow name certainty (combined bumper-reader and visual-matcher names installed 19 Dec) | 1920 x 1080 | [overlay_2026oncmp2_qm75_v3_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm75_v3_1080p.mp4) | 122.8 |
| 19 Dec | Qualification 67 | Scoring and passing marks, labels follow name certainty (combined bumper-reader and visual-matcher names installed 19 Dec) | 1920 x 1080 | [overlay_2026oncmp2_qm67_v3_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm67_v3_1080p.mp4) | 105.9 |
| 19 Dec | Qualification 59 | Scoring and passing marks, labels follow name certainty (combined bumper-reader and visual-matcher names installed 19 Dec) | 1920 x 1080 | [overlay_2026oncmp2_qm59_v3_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm59_v3_1080p.mp4) | 115.6 |
| 19 Dec | Qualification 53 | Scoring and passing marks, labels follow name certainty (combined bumper-reader and visual-matcher names installed 19 Dec) | 1920 x 1080 | [overlay_2026oncmp2_qm53_v3_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm53_v3_1080p.mp4) | 109.7 |
| 19 Dec | Qualification 46 | Scoring and passing marks, labels follow name certainty (combined bumper-reader and visual-matcher names installed 19 Dec) | 1920 x 1080 | [overlay_2026oncmp2_qm46_v3_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm46_v3_1080p.mp4) | 114.1 |
| 19 Dec | Qualification 41 | Scoring and passing marks, labels follow name certainty (combined bumper-reader and visual-matcher names installed 19 Dec) | 1920 x 1080 | [overlay_2026oncmp2_qm41_v3_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm41_v3_1080p.mp4) | 112.6 |
| 19 Dec | Qualification 29 | Scoring and passing marks, labels follow name certainty (combined bumper-reader and visual-matcher names installed 19 Dec) | 1920 x 1080 | [overlay_2026oncmp2_qm29_v3_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm29_v3_1080p.mp4) | 116.4 |
| 19 Dec | Qualification 13 | Scoring and passing marks, labels follow name certainty (combined bumper-reader and visual-matcher names installed 19 Dec) | 1920 x 1080 | [overlay_2026oncmp2_qm13_v3_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm13_v3_1080p.mp4) | 104.7 |
| 19 Dec | Qualification 8 | Scoring and passing marks, labels follow name certainty (combined bumper-reader and visual-matcher names installed 19 Dec) | 1920 x 1080 | [overlay_2026oncmp2_qm8_v3_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm8_v3_1080p.mp4) | 114.0 |

Replaced on 19 December by the `_v3` videos above (labels follow name certainty, names from the exports installed
that day), and taken off both pages then; they stay on the bucket so links already shared keep working. Drawn on 15
December from the exports with the own-zone pass rule, every label a team number.

| Date | Match | What | Size | File | MB |
|---|---|---|---|---|---|
| 15 Dec | Playoff match 9 | Scoring and passing marks, own-zone pass rule | 1920 x 1080 | [overlay_2026oncmp2_sf9m1_v2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_sf9m1_v2_1080p.mp4) | 124.8 |
| 15 Dec | Playoff match 6 | Scoring and passing marks, own-zone pass rule | 1920 x 1080 | [overlay_2026oncmp2_sf6m1_v2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_sf6m1_v2_1080p.mp4) | 131.9 |
| 15 Dec | Playoff match 4 | Scoring and passing marks, own-zone pass rule | 1920 x 1080 | [overlay_2026oncmp2_sf4m1_v2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_sf4m1_v2_1080p.mp4) | 124.7 |
| 15 Dec | Qualification 96 | Scoring and passing marks, own-zone pass rule | 1920 x 1080 | [overlay_2026oncmp2_qm96_v2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm96_v2_1080p.mp4) | 130.1 |
| 15 Dec | Qualification 85 | Scoring and passing marks, own-zone pass rule | 1920 x 1080 | [overlay_2026oncmp2_qm85_v2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm85_v2_1080p.mp4) | 121.6 |
| 15 Dec | Qualification 75 | Scoring and passing marks, own-zone pass rule | 1920 x 1080 | [overlay_2026oncmp2_qm75_v2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm75_v2_1080p.mp4) | 123.9 |
| 15 Dec | Qualification 67 | Scoring and passing marks, own-zone pass rule | 1920 x 1080 | [overlay_2026oncmp2_qm67_v2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm67_v2_1080p.mp4) | 106.9 |
| 15 Dec | Qualification 59 | Scoring and passing marks, own-zone pass rule | 1920 x 1080 | [overlay_2026oncmp2_qm59_v2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm59_v2_1080p.mp4) | 116.9 |
| 15 Dec | Qualification 53 | Scoring and passing marks, own-zone pass rule | 1920 x 1080 | [overlay_2026oncmp2_qm53_v2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm53_v2_1080p.mp4) | 110.0 |
| 15 Dec | Qualification 46 | Scoring and passing marks, own-zone pass rule | 1920 x 1080 | [overlay_2026oncmp2_qm46_v2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm46_v2_1080p.mp4) | 114.5 |
| 15 Dec | Qualification 41 | Scoring and passing marks, own-zone pass rule | 1920 x 1080 | [overlay_2026oncmp2_qm41_v2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm41_v2_1080p.mp4) | 113.0 |
| 15 Dec | Qualification 29 | Scoring and passing marks, own-zone pass rule | 1920 x 1080 | [overlay_2026oncmp2_qm29_v2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm29_v2_1080p.mp4) | 116.9 |
| 15 Dec | Qualification 13 | Scoring and passing marks, own-zone pass rule | 1920 x 1080 | [overlay_2026oncmp2_qm13_v2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm13_v2_1080p.mp4) | 105.1 |
| 15 Dec | Qualification 8 | Scoring and passing marks, own-zone pass rule | 1920 x 1080 | [overlay_2026oncmp2_qm8_v2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm8_v2_1080p.mp4) | 114.3 |

Review clips from the second realism session on qualification 75 (20 December), uploaded at the owner's request so
they can be shared. Work in progress, so not on the pages. Each is the finished broadcast frame of the simulated
match; the score bar carries small marks and six team icons cut from one real broadcast frame.

| Date | Match | What | Size | File | MB |
|---|---|---|---|---|---|
| 20 Dec | Qualification 75 | Simulated, 20 s: fuel mechanisms per robot (610's two turret heads, 2852's single stream, 8089 in groups) | 1920 x 1080 | [sim_2026oncmp2_qm75_realism2_01_shooters_20s.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026oncmp2_qm75_realism2_01_shooters_20s.mp4) | 7.6 |
| 20 Dec | Qualification 75 | Simulated, 20 s: carpet matched to each camera's light, seams, scuffs, fuel shadows | 1920 x 1080 | [sim_2026oncmp2_qm75_realism2_02_carpet_20s.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026oncmp2_qm75_realism2_02_carpet_20s.mp4) | 8.7 |
| 20 Dec | Qualification 75 | Simulated, 20 s: human players at the outposts lift and throw two pieces of fuel together; 610's heads start a tenth of a second apart | 1920 x 1080 | [sim_2026oncmp2_qm75_realism2_03_outposts_20s.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026oncmp2_qm75_realism2_03_outposts_20s.mp4) | 7.9 |
| 20 Dec | Qualification 75 | Simulated, 20 s: field details (glass reflections, light streaks on the metal wall, scuffed tower plate, hub braces and light), 2935 sending pairs | 1920 x 1080 | [sim_2026oncmp2_qm75_realism2_04_field_20s.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026oncmp2_qm75_realism2_04_field_20s.mp4) | 8.4 |
| 20 Dec | Qualification 75 | Simulated, 24 s: sideline and stands (camera people at the rail, fans in groups, aisles, lights); 2852 turns its fuel outlet and sends fuel in bursts | 1920 x 1080 | [sim_2026oncmp2_qm75_realism2_05_sideline_24s.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026oncmp2_qm75_realism2_05_sideline_24s.mp4) | 10.1 |
| 20 Dec | Qualification 75 | Simulated, 30 s near the end of the match: fuel mechanisms, carpet, glass, lamps and people together | 1920 x 1080 | [sim_2026oncmp2_qm75_realism2_06_final_30s.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026oncmp2_qm75_realism2_06_final_30s.mp4) | 13.1 |
| 20 Dec | Qualification 75 | Simulated, whole match (2 min 45 s) with the 20 December look: per-robot fuel mechanisms, carpet, field details and people | 1920 x 1080 | [sim_2026oncmp2_qm75_realism2_whole_165s.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026oncmp2_qm75_realism2_whole_165s.mp4) | 69.2 |

Taken off the pages on the evening of 20 December, when the owner asked for less text on the comparison videos.
These are the first drawing of the field-view-only against alliance-camera
comparison at Ontario provincials, with the full legend under the field picture; the `_v2` files above replace them.
They stay on the bucket so links already shared keep working.

| Date | Event | Match | What | Named differently | A only | A only in a camera | F only | A named F unknown | F named A unknown | Size | File | MB |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 20 Dec | Ontario provincials, Technology division | Qualification 8 | Field view only against alliance cameras | 0.0 | 5.6 | 1.8 | 0.0 | 0.0 | 0.0 | 1920 x 1080 | [overlay_2026oncmp2_qm8_viewscompare_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm8_viewscompare_1080p.mp4) | 76.8 |
| 20 Dec | Ontario provincials, Technology division | Qualification 13 | Field view only against alliance cameras | 0.0 | 20.7 | 12.7 | 6.0 | 11.1 | 0.7 | 1920 x 1080 | [overlay_2026oncmp2_qm13_viewscompare_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm13_viewscompare_1080p.mp4) | 71.8 |
| 20 Dec | Ontario provincials, Technology division | Qualification 29 | Field view only against alliance cameras | 0.0 | 6.3 | 1.4 | 2.1 | 0.1 | 1.5 | 1920 x 1080 | [overlay_2026oncmp2_qm29_viewscompare_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm29_viewscompare_1080p.mp4) | 76.2 |
| 20 Dec | Ontario provincials, Technology division | Qualification 41 | Field view only against alliance cameras | 0.0 | 18.8 | 14.9 | 0.3 | 2.4 | 0.1 | 1920 x 1080 | [overlay_2026oncmp2_qm41_viewscompare_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm41_viewscompare_1080p.mp4) | 73.1 |
| 20 Dec | Ontario provincials, Technology division | Qualification 46 | Field view only against alliance cameras | 0.0 | 12.7 | 7.8 | 1.1 | 0.8 | 0.4 | 1920 x 1080 | [overlay_2026oncmp2_qm46_viewscompare_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm46_viewscompare_1080p.mp4) | 80.0 |
| 20 Dec | Ontario provincials, Technology division | Qualification 53 | Field view only against alliance cameras | 0.0 | 12.8 | 4.4 | 2.6 | 0.1 | 0.2 | 1920 x 1080 | [overlay_2026oncmp2_qm53_viewscompare_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm53_viewscompare_1080p.mp4) | 70.8 |
| 20 Dec | Ontario provincials, Technology division | Qualification 59 | Field view only against alliance cameras | 0.0 | 5.9 | 1.7 | 0.1 | 0.4 | 1.1 | 1920 x 1080 | [overlay_2026oncmp2_qm59_viewscompare_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm59_viewscompare_1080p.mp4) | 77.0 |
| 20 Dec | Ontario provincials, Technology division | Qualification 67 | Field view only against alliance cameras | 0.0 | 12.5 | 3.9 | 0.2 | 0.1 | 3.5 | 1920 x 1080 | [overlay_2026oncmp2_qm67_viewscompare_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm67_viewscompare_1080p.mp4) | 71.1 |
| 20 Dec | Ontario provincials, Technology division | Qualification 75 | Field view only against alliance cameras | 0.0 | 16.9 | 4.9 | 4.3 | 4.3 | 2.1 | 1920 x 1080 | [overlay_2026oncmp2_qm75_viewscompare_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm75_viewscompare_1080p.mp4) | 83.0 |
| 20 Dec | Ontario provincials, Technology division | Qualification 85 | Field view only against alliance cameras | 0.0 | 16.2 | 9.8 | 6.6 | 1.7 | 0.2 | 1920 x 1080 | [overlay_2026oncmp2_qm85_viewscompare_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm85_viewscompare_1080p.mp4) | 79.7 |
| 20 Dec | Ontario provincials, Technology division | Qualification 96 | Field view only against alliance cameras | 1.6 | 85.3 | 67.1 | 14.1 | 28.0 | 4.9 | 1920 x 1080 | [overlay_2026oncmp2_qm96_viewscompare_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm96_viewscompare_1080p.mp4) | 78.1 |
| 20 Dec | Ontario provincials, Technology division | Playoff match 4 | Field view only against alliance cameras | 0.0 | 39.6 | 24.7 | 6.4 | 4.2 | 0.6 | 1920 x 1080 | [overlay_2026oncmp2_sf4m1_viewscompare_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_sf4m1_viewscompare_1080p.mp4) | 85.5 |
| 20 Dec | Ontario provincials, Technology division | Playoff match 6 | Field view only against alliance cameras | 0.0 | 18.1 | 7.9 | 3.4 | 0.1 | 0.0 | 1920 x 1080 | [overlay_2026oncmp2_sf6m1_viewscompare_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_sf6m1_viewscompare_1080p.mp4) | 90.1 |
| 20 Dec | Ontario provincials, Technology division | Playoff match 9 | Field view only against alliance cameras | 0.0 | 10.1 | 4.3 | 3.5 | 1.9 | 0.0 | 1920 x 1080 | [overlay_2026oncmp2_sf9m1_viewscompare_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_sf9m1_viewscompare_1080p.mp4) | 85.8 |


Whole simulated matches of the night of 20 to 21 December (run "events13"): one match for each of eight Ontario
district events, the Science division and the finals of Ontario provincials, and Daly and Einstein of the FRC
Championship. Made by three Codex agents on rented RTX 4090 machines (every whole render recorded as run on the
graphics card), with the realism look of 20 December, robots built separately for each event from the real
match's video, each event's own screen layout and score bar, and scoring rates counted from the real video
(fast streams of 15 to 24 pieces of fuel a second where the real robot does that). Each file is the `broadcast.mp4` of
that match's truth package, byte for byte (H.264, 30 frames a second, no sound); the packages with per-frame
robot positions, masks, every piece of fuel sent and robot crops are listed in
`data/work/synth_20261212/events13_20261220/PACKAGES.md`. Kept off both pages because the screens copy each
event's real layout and score graphic. Scores are red then blue as each agent reported them (fuel counts for
Einstein), simulated against the real match. Checked by Claude,
not by a person: frame count of each video against its truth file, checksums against each package's own list,
one stills sheet and one frame of a 20 s clip per match looked at. Known weak points: sparse or repeating crowds,
plain backgrounds in some alliance camera pictures, several robot pairs that look alike, the provincials final's
winner reversed, no climbs at Einstein. A render fault found after upload: every piece of fuel on the floor
was drawn black in the field picture of Georgian qualification 46 for frames 3564 to 3575, of McMaster
qualification 47 for frames 3990 to 3994 and 4882 to 4894, and of Windsor Essex qualification 61 for frames 4458 and 4459
(32 frames in three matches; none in the other nine by a scan of every frame). Those three were corrected on
21 December (`_r2` in the name; Georgian and McMaster rendered again in full, Windsor Essex's last 782 frames): the rows
below link the corrected videos. The truth, labels and masks in their packages are byte-identical to the first
versions. Checked by Claude on the corrected videos: every frame of the three field pictures scanned for a sudden
loss of yellow (largest drop 6.5%; the old fault is a 93% drop), nine frames looked at, the packages' full truth
check clean. The first versions stay on the bucket under their old names (table after this one).

The ten Ontario matches were rendered again on the afternoon of 21 December to cut the shimmer on the robots
(`_s16` in the name): the field colour picture with 16 samples a pixel in place of 8 (`field_aa`), finished with
`finish.py --steady-robots` (a five-frame filter on the inside of robots that are nearly still). The field IDs, the
alliance-camera pictures and all truth files were kept: in each new `broadcast.mp4` the alliance-camera windows are
taken from the earlier video (encoded a second time; the agent measured 43.4 to 46.6 dB against the earlier
windows), the rest is composed fresh. Made by a Codex agent on two rented RTX 4090 machines, every worker recorded
as `CYCLES:OPTIX`. The black-fuel fault came back in five of the ten renders (Waterloo 37 frames, Windsor Essex 38,
Humber 59, provincials Science 18 and Final 1 five); the guard caught each and the agent rendered those stretches
again before finishing. Checked by Claude on all ten new packages: zip test, same member names and order as the
package each replaces with only `broadcast.mp4`, `frames.mp4`, the matcher crops, `README.txt` and `SHA256SUMS`
changed, both videos' frame counts against truth, the full truth check clean (294,870 robot-frames, 0 mismatches,
0 bad checksums), every frame of each new field video scanned for a sudden loss of yellow (largest drop 17%, two
robots driving onto the block of fuel at the start of Final 1; 4% to 8% in the others), one old/new frame with a robot
enlarged looked at for each match, and the frame-to-frame change inside robots moving under 0.1 ft/s (five 3 s
windows a match, mean luma step out of 255): 0.96 to 1.69 before, 0.50 to 1.17 after, 26% to 51% lower in every
match. Einstein followed that evening, rendered in two parts on the two machines (frames 0 to 1299 and 1300 to 4988) with
no black fuel found by the guard; the same checks by Claude are clean (29,934 robot-frames, 0 mismatches, 0 bad
checksums; largest yellow drop 16% at the start of the match; still-robot change 1.70 before, 1.06 after), and the
four frames across the join show no jump. Daly was the last (delivered 18:47): 29,904 robot-frames, 0
mismatches, 0 bad checksums, no black fuel, largest yellow drop 7%. Its still-robot change fell least, 3.91 to 3.32,
because its camera grain moves every pixel, bare carpet included. The earlier videos stay on the bucket (second table
after this one).

| Date | Event | Match | Frames | Simulated score | Real score | Size | File | MB | Real match |
|---|---|---|---|---|---|---|---|---|---|
| 21 Dec | McMaster | Qualification 47 | 5,000 | 378–391 | 423–458 | 1920 x 1080 | [sim_2026onham_qm47_events13_broadcast_s16_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onham_qm47_events13_broadcast_s16_1080p.mp4) | 54.8 | [YouTube](https://www.youtube.com/watch?v=jStlDYyqgvQ) |
| 21 Dec | North Bay | Qualification 2 | 4,928 | 213–231 | 221–278 | 1920 x 1080 | [sim_2026onnob_qm2_events13_broadcast_s16_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onnob_qm2_events13_broadcast_s16_1080p.mp4) | 43.6 | [YouTube](https://www.youtube.com/watch?v=GEyNJ6DRXhA) |
| 21 Dec | Humber | Qualification 48 | 4,938 | 302–246 | 281–220 | 1920 x 1080 | [sim_2026ontor_qm48_events13_broadcast_s16_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026ontor_qm48_events13_broadcast_s16_1080p.mp4) | 52.3 | [YouTube](https://www.youtube.com/watch?v=IxGBsgKpUCM) |
| 21 Dec | Durham | Qualification 55 | 4,932 | 231–253 | 205–242 | 1920 x 1080 | [sim_2026onosh_qm55_events13_broadcast_s16_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onosh_qm55_events13_broadcast_s16_1080p.mp4) | 42.3 | [YouTube](https://www.youtube.com/watch?v=9i1aTucX8yw) |
| 21 Dec | Waterloo | Qualification 10 | 4,933 | 103–406 | 117–439 | 1920 x 1080 | [sim_2026onwat_qm10_events13_broadcast_s16_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onwat_qm10_events13_broadcast_s16_1080p.mp4) | 51.3 | [YouTube](https://www.youtube.com/watch?v=QKNhqpfIC3s) |
| 21 Dec | Windsor Essex | Qualification 61 | 4,688 | 156–427 | 158–496 at the broadcast cut | 1920 x 1080 | [sim_2026onwin_qm61_events13_broadcast_s16_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onwin_qm61_events13_broadcast_s16_1080p.mp4) | 46.9 | [YouTube](https://www.youtube.com/watch?v=FXnNemWEjvg) |
| 21 Dec | Georgian | Qualification 46 | 4,937 | 405–144 | 381–133 | 1920 x 1080 | [sim_2026onbar_qm46_events13_broadcast_s16_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onbar_qm46_events13_broadcast_s16_1080p.mp4) | 41.6 | [YouTube](https://www.youtube.com/watch?v=92Bcjy9bIdg) |
| 21 Dec | Niagara | Qualification 7 | 4,944 | 215–280 | 218–276 | 1920 x 1080 | [sim_2026onwel_qm7_events13_broadcast_s16_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onwel_qm7_events13_broadcast_s16_1080p.mp4) | 45.4 | [YouTube](https://www.youtube.com/watch?v=SZdBvGmeDbU) |
| 21 Dec | Ontario provincials, Science division | Qualification 60 | 4,922 | 305–599 | 286–671 | 1920 x 1080 | [sim_2026oncmp1_qm60_events13_broadcast_s16_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026oncmp1_qm60_events13_broadcast_s16_1080p.mp4) | 76.1 | [YouTube](https://www.youtube.com/watch?v=LZoTg5gRqk0) |
| 21 Dec | Ontario provincials, finals | Final 1 | 4,923 | 553–572 | 645–609 | 1920 x 1080 | [sim_2026oncmp_f1m1_events13_broadcast_s16_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026oncmp_f1m1_events13_broadcast_s16_1080p.mp4) | 76.6 | [YouTube](https://www.youtube.com/watch?v=K2fXTipwTaA) |
| 21 Dec | FRC Championship, Daly division | Qualification 45 | 4,984 | 382–290 | 387–280 | 1920 x 1080 | [sim_2026dal_qm45_events13_broadcast_s16_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026dal_qm45_events13_broadcast_s16_1080p.mp4) | 228.4 | [YouTube](https://www.youtube.com/watch?v=ql98G-RPj8U) |
| 21 Dec | FRC Championship, Einstein | Semifinal 5 | 4,989 | 643–607 | 672–589 (last live display) | 1920 x 1080 | [sim_2026cmptx_sf5m1_events13_broadcast_s16_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026cmptx_sf5m1_events13_broadcast_s16_1080p.mp4) | 286.5 | [YouTube](https://www.youtube.com/watch?v=69eTAwJfLGY) |

First versions of three events13 matches, replaced on 21 December by the corrected `_r2` videos (floor fuel black for
32 frames in all; kept so links already shared keep working):

| Date | Event | Match | Frames | Simulated score | Real score | Size | File | MB | Real match |
|---|---|---|---|---|---|---|---|---|---|
| 21 Dec | McMaster | Qualification 47 | 5,000 | 378–391 | 423–458 | 1920 x 1080 | [sim_2026onham_qm47_events13_broadcast_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onham_qm47_events13_broadcast_1080p.mp4) | 57.3 | [YouTube](https://www.youtube.com/watch?v=jStlDYyqgvQ) |
| 21 Dec | Windsor Essex | Qualification 61 | 4,688 | 156–427 | 158–496 at the broadcast cut | 1920 x 1080 | [sim_2026onwin_qm61_events13_broadcast_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onwin_qm61_events13_broadcast_1080p.mp4) | 49.1 | [YouTube](https://www.youtube.com/watch?v=FXnNemWEjvg) |
| 21 Dec | Georgian | Qualification 46 | 4,937 | 405–144 | 381–133 | 1920 x 1080 | [sim_2026onbar_qm46_events13_broadcast_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onbar_qm46_events13_broadcast_1080p.mp4) | 43.5 | [YouTube](https://www.youtube.com/watch?v=92Bcjy9bIdg) |

Replaced on 21 December by the stall-cut redraws above (the `_v6` plain overlays of five provincials matches, drawn
before the broadcast stalls were cut from match time):

| Date | Event | Match | What | Size | File | MB |
|---|---|---|---|---|---|---|
| 20 Dec | Ontario provincials, Technology division | Qualification 29 | HEVC, scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn, a robot seen only in an alliance camera drawn there | 1920 x 1080 | [overlay_2026oncmp2_qm29_v6_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm29_v6_1080p.mp4) | 76.9 |
| 20 Dec | Ontario provincials, Technology division | Qualification 41 | HEVC, scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn, a robot seen only in an alliance camera drawn there | 1920 x 1080 | [overlay_2026oncmp2_qm41_v6_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm41_v6_1080p.mp4) | 74.3 |
| 20 Dec | Ontario provincials, Technology division | Qualification 46 | HEVC, scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn, a robot seen only in an alliance camera drawn there | 1920 x 1080 | [overlay_2026oncmp2_qm46_v6_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm46_v6_1080p.mp4) | 81.4 |
| 20 Dec | Ontario provincials, Technology division | Qualification 85 | HEVC, scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn, a robot seen only in an alliance camera drawn there | 1920 x 1080 | [overlay_2026oncmp2_qm85_v6_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm85_v6_1080p.mp4) | 80.7 |
| 20 Dec | Ontario provincials, Technology division | Qualification 96 | HEVC, scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn, a robot seen only in an alliance camera drawn there | 1920 x 1080 | [overlay_2026oncmp2_qm96_v6_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm96_v6_1080p.mp4) | 77.9 |

Replaced on the afternoon of 21 December by the second stall-cut redraws above: the first stall-cut plain overlays
of qualification 40 and Final 3 (cut started late), and the ten Waterloo comparison videos drawn before the stalls
were cut (both sides count the stalled picture as match time):

| Date | Event | Match | What | Size | File | MB |
|---|---|---|---|---|---|---|
| 21 Dec | Ontario district, University of Waterloo | Qualification 40 | HEVC, scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn, a robot seen only in an alliance camera drawn there, broadcast stalls labelled and left out of match time | 1920 x 1080 | [overlay_2026onwat_qm40_stallcut_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onwat_qm40_stallcut_1080p.mp4) | 91.7 |
| 21 Dec | Ontario district, University of Waterloo | Final 3 | HEVC, scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn, a robot seen only in an alliance camera drawn there, broadcast stalls labelled and left out of match time | 1920 x 1080 | [overlay_2026onwat_f1m3_stallcut_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onwat_f1m3_stallcut_1080p.mp4) | 88.6 |

| Date | Event | Match | What | Named differently | A only | A only in a camera | F only | A named F unknown | F named A unknown | Size | File | MB |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 21 Dec | Ontario district, University of Waterloo | Qualification 33 | Field view only against alliance cameras | 0.0 | 5.7 | 2.0 | 0.0 | 0.0 | 0.7 | 1920 x 1080 | [overlay_2026onwat_qm33_viewscompare_v2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onwat_qm33_viewscompare_v2_1080p.mp4) | 102.5 |
| 21 Dec | Ontario district, University of Waterloo | Qualification 40 | Field view only against alliance cameras | 0.0 | 5.4 | 1.7 | 1.0 | 0.0 | 1.0 | 1920 x 1080 | [overlay_2026onwat_qm40_viewscompare_v2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onwat_qm40_viewscompare_v2_1080p.mp4) | 92.3 |
| 21 Dec | Ontario district, University of Waterloo | Qualification 43 | Field view only against alliance cameras | 0.0 | 9.1 | 8.7 | 0.0 | 0.0 | 0.0 | 1920 x 1080 | [overlay_2026onwat_qm43_viewscompare_v2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onwat_qm43_viewscompare_v2_1080p.mp4) | 80.0 |
| 21 Dec | Ontario district, University of Waterloo | Playoff match 3 | Field view only against alliance cameras | 0.0 | 5.4 | 0.4 | 0.0 | 0.3 | 0.2 | 1920 x 1080 | [overlay_2026onwat_sf3m1_viewscompare_v2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onwat_sf3m1_viewscompare_v2_1080p.mp4) | 86.5 |
| 21 Dec | Ontario district, University of Waterloo | Playoff match 8 | Field view only against alliance cameras | 0.0 | 6.9 | 0.7 | 0.0 | 20.6 | 0.0 | 1920 x 1080 | [overlay_2026onwat_sf8m1_viewscompare_v2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onwat_sf8m1_viewscompare_v2_1080p.mp4) | 91.9 |
| 21 Dec | Ontario district, University of Waterloo | Playoff match 11 | Field view only against alliance cameras | 0.0 | 5.1 | 1.1 | 1.1 | 0.0 | 0.0 | 1920 x 1080 | [overlay_2026onwat_sf11m1_viewscompare_v2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onwat_sf11m1_viewscompare_v2_1080p.mp4) | 94.6 |
| 21 Dec | Ontario district, University of Waterloo | Playoff match 13 | Field view only against alliance cameras | 0.0 | 10.4 | 6.4 | 0.1 | 0.0 | 0.4 | 1920 x 1080 | [overlay_2026onwat_sf13m1_viewscompare_v2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onwat_sf13m1_viewscompare_v2_1080p.mp4) | 91.0 |
| 21 Dec | Ontario district, University of Waterloo | Final 1 | Field view only against alliance cameras | 0.0 | 4.1 | 3.7 | 0.0 | 0.0 | 0.0 | 1920 x 1080 | [overlay_2026onwat_f1m1_viewscompare_v2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onwat_f1m1_viewscompare_v2_1080p.mp4) | 86.2 |
| 21 Dec | Ontario district, University of Waterloo | Final 2 | Field view only against alliance cameras | 0.0 | 1.9 | 0.5 | 0.0 | 0.0 | 0.0 | 1920 x 1080 | [overlay_2026onwat_f1m2_viewscompare_v2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onwat_f1m2_viewscompare_v2_1080p.mp4) | 89.8 |
| 21 Dec | Ontario district, University of Waterloo | Final 3 | Field view only against alliance cameras | 0.0 | 5.7 | 3.7 | 0.0 | 0.0 | 0.0 | 1920 x 1080 | [overlay_2026onwat_f1m3_viewscompare_v2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onwat_f1m3_viewscompare_v2_1080p.mp4) | 88.0 |

Ten of the twelve overlays of the `_s16` videos, drawn again on 22 December and linked from the match cards on the
simulated video page. Data: experiment 92's exports (`s16_exports_tags/`, code `03631f1`, on main since `b175878`): the
alliance cameras are now also placed from a darkened copy of the picture, so all 20 Ontario alliance views have a camera
(2 before) and their bumper reads count. Nothing else differs from the set below. Names from the bumper reader alone, no
photo library, no visual matcher. Drawn on the home PC by `pc/overlay_s16_sim.sh` (`data_overlay.py --launches`, HEVC).
The naming figures are shares of the robot-seconds the tracker showed, scored against the exact truth by the main session
(`tables/tags_exports.csv`), not recounted here. Over the ten: right 80.5% to 92.2%, wrong 0.21% to 0.01%,
unknown 19.0% to 7.7%. The fit was developed on these same renders, so this is not an independent test. Wrong names
left: Windsor Essex 0.6 s, North Bay 0.1 s. Daly and Einstein did not change; their files are in the set below. Checked by
Claude: frame count of each video against its source, bucket sizes against the NAS copies, one frame of each looked at.
On the NAS under `FRC Match Tracker Data/overlay_sim_s16_tags_20261222/`.

| Date | Event | Match | Robot-s shown | Right name before | Right name | Wrong name | Unknown | Size | File | MB |
|---|---|---|---|---|---|---|---|---|---|---|
| 22 Dec | McMaster | Qualification 47 | 979 | 88.6% | 88.7% | 0.0% | 11.3% | 1920 x 1080 | [overlay_2026simham_qm47_s16_tags_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026simham_qm47_s16_tags_1080p.mp4) | 52.1 |
| 22 Dec | North Bay | Qualification 2 | 927 | 84.1% | 89.5% | 0.0% | 10.5% | 1920 x 1080 | [overlay_2026simnob_qm2_s16_tags_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026simnob_qm2_s16_tags_1080p.mp4) | 36.5 |
| 22 Dec | Humber | Qualification 48 | 958 | 97.7% | 97.9% | 0.0% | 2.1% | 1920 x 1080 | [overlay_2026simtor_qm48_s16_tags_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026simtor_qm48_s16_tags_1080p.mp4) | 48.3 |
| 22 Dec | Durham | Qualification 55 | 963 | 24.1% | 97.7% | 0.0% | 2.3% | 1920 x 1080 | [overlay_2026simosh_qm55_s16_tags_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026simosh_qm55_s16_tags_1080p.mp4) | 36.1 |
| 22 Dec | Waterloo | Qualification 10 | 946 | 93.7% | 97.3% | 0.0% | 2.7% | 1920 x 1080 | [overlay_2026simwat_qm10_s16_tags_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026simwat_qm10_s16_tags_1080p.mp4) | 50.1 |
| 22 Dec | Windsor Essex | Qualification 61 | 890 | 84.4% | 90.2% | 0.1% | 9.3% | 1920 x 1080 | [overlay_2026simwin_qm61_s16_tags_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026simwin_qm61_s16_tags_1080p.mp4) | 46.6 |
| 22 Dec | Georgian | Qualification 46 | 957 | 93.9% | 94.0% | 0.0% | 6.0% | 1920 x 1080 | [overlay_2026simbar_qm46_s16_tags_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026simbar_qm46_s16_tags_1080p.mp4) | 43.0 |
| 22 Dec | Niagara | Qualification 7 | 955 | 87.1% | 93.5% | 0.0% | 6.4% | 1920 x 1080 | [overlay_2026simwel_qm7_s16_tags_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026simwel_qm7_s16_tags_1080p.mp4) | 49.3 |
| 22 Dec | Ontario provincials, Science division | Qualification 60 | 937 | 75.6% | 84.2% | 0.0% | 15.8% | 1920 x 1080 | [overlay_2026simcmp1_qm60_s16_tags_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026simcmp1_qm60_s16_tags_1080p.mp4) | 64.2 |
| 22 Dec | Ontario provincials, finals | Final 1 | 839 | 76.4% | 87.9% | 0.0% | 11.9% | 1920 x 1080 | [overlay_2026simcmp_f1m1_s16_tags_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026simcmp_f1m1_s16_tags_1080p.mp4) | 58.1 |

The set before it, with name certainty rules 2. Only its Daly and Einstein videos are still linked from the match cards;
the other ten were replaced by the set above and stay on the bucket.

The tracker's data drawn on all twelve `_s16` videos (21 December evening, the owner's request), linked from the match
cards on the simulated video page. Data: experiment 87's exports with name certainty rules 2 (`s16_exports_rules2/`,
export code main `c49fa10`; names from the bumper reader alone, no photo library, no visual matcher). Drawn on the
home PC by `pc/overlay_s16_sim.sh` (`data_overlay.py --launches`, HEVC). The naming figures are shares of the
robot-seconds the tracker showed, scored against the exact truth by the main session (`tables/rules2_exports.csv`), not
recounted here; over the ten Ontario matches 80.5% right, 0.2% wrong, 19.0% unknown. Durham is mostly unnamed because
its alliance cameras could not be placed: the rendered field tags glow, so too few could be read. Wrong names left: Niagara 14 s, provincials Science 4 s, under 1 s in three
others. On Einstein 7407 and 5940 trade tracks from frame 4,832 on; their names show as unknown there. Durham's key sits
on the red alliance view, clear of its score bar. Checked by Claude: frame count of each video against its source,
bucket sizes against the NAS copies, one frame of each looked at. On the NAS under
`FRC Match Tracker Data/overlay_sim_s16_rules2_20261221/`.

| Date | Event | Match | Robot-s shown | Right name | Wrong name | Unknown | Size | File | MB |
|---|---|---|---|---|---|---|---|---|---|
| 21 Dec | McMaster | Qualification 47 | 976 | 88.6% | 0.0% | 11.4% | 1920 x 1080 | [overlay_2026simham_qm47_s16_rules2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026simham_qm47_s16_rules2_1080p.mp4) | 52.0 |
| 21 Dec | North Bay | Qualification 2 | 921 | 84.1% | 0.0% | 15.9% | 1920 x 1080 | [overlay_2026simnob_qm2_s16_rules2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026simnob_qm2_s16_rules2_1080p.mp4) | 36.3 |
| 21 Dec | Humber | Qualification 48 | 954 | 97.7% | 0.0% | 2.3% | 1920 x 1080 | [overlay_2026simtor_qm48_s16_rules2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026simtor_qm48_s16_rules2_1080p.mp4) | 48.3 |
| 21 Dec | Durham | Qualification 55 | 964 | 24.1% | 0.0% | 74.5% | 1920 x 1080 | [overlay_2026simosh_qm55_s16_rules2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026simosh_qm55_s16_rules2_1080p.mp4) | 35.1 |
| 21 Dec | Waterloo | Qualification 10 | 931 | 93.7% | 0.0% | 6.0% | 1920 x 1080 | [overlay_2026simwat_qm10_s16_rules2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026simwat_qm10_s16_rules2_1080p.mp4) | 49.9 |
| 21 Dec | Windsor Essex | Qualification 61 | 891 | 84.4% | 0.1% | 15.0% | 1920 x 1080 | [overlay_2026simwin_qm61_s16_rules2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026simwin_qm61_s16_rules2_1080p.mp4) | 46.6 |
| 21 Dec | Georgian | Qualification 46 | 957 | 93.9% | 0.0% | 6.1% | 1920 x 1080 | [overlay_2026simbar_qm46_s16_rules2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026simbar_qm46_s16_rules2_1080p.mp4) | 43.0 |
| 21 Dec | Niagara | Qualification 7 | 954 | 87.1% | 1.5% | 11.4% | 1920 x 1080 | [overlay_2026simwel_qm7_s16_rules2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026simwel_qm7_s16_rules2_1080p.mp4) | 49.2 |
| 21 Dec | Ontario provincials, Science division | Qualification 60 | 933 | 75.6% | 0.5% | 23.8% | 1920 x 1080 | [overlay_2026simcmp1_qm60_s16_rules2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026simcmp1_qm60_s16_rules2_1080p.mp4) | 63.9 |
| 21 Dec | Ontario provincials, finals | Final 1 | 840 | 76.4% | 0.1% | 23.2% | 1920 x 1080 | [overlay_2026simcmp_f1m1_s16_rules2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026simcmp_f1m1_s16_rules2_1080p.mp4) | 58.0 |
| 21 Dec | FRC Championship, Daly division | Qualification 45 | 963 | 91.5% | 0.0% | 8.5% | 1920 x 1080 | [overlay_2026simdal_qm45_s16_rules2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026simdal_qm45_s16_rules2_1080p.mp4) | 48.2 |
| 21 Dec | FRC Championship, Einstein | Semifinal 5 | 897 | 95.9% | 0.0% | 4.0% | 1920 x 1080 | [overlay_2026simcmptx_sf5m1_s16_rules2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026simcmptx_sf5m1_s16_rules2_1080p.mp4) | 79.5 |

Replaced the same evening: the first pass, from the exports before those rules (`s16_exports/`, main `50a8845`; ten
Ontario matches 81.8% right, 2.3% wrong; Durham had blue 9589 and 5596 swapped for 156 s). Still on the bucket, NAS
copies under `FRC Match Tracker Data/overlay_sim_s16_20261221/`:

| Date | Event | Match | Robot-s shown | Right name | Wrong name | Unknown | Size | File | MB |
|---|---|---|---|---|---|---|---|---|---|
| 21 Dec | McMaster | Qualification 47 | 976 | 81.6% | 0.0% | 18.4% | 1920 x 1080 | [overlay_2026simham_qm47_s16_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026simham_qm47_s16_1080p.mp4) | 51.9 |
| 21 Dec | North Bay | Qualification 2 | 921 | 68.3% | 0.0% | 31.6% | 1920 x 1080 | [overlay_2026simnob_qm2_s16_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026simnob_qm2_s16_1080p.mp4) | 36.2 |
| 21 Dec | Humber | Qualification 48 | 954 | 96.2% | 0.0% | 3.8% | 1920 x 1080 | [overlay_2026simtor_qm48_s16_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026simtor_qm48_s16_1080p.mp4) | 48.3 |
| 21 Dec | Durham | Qualification 55 | 964 | 65.0% | 16.2% | 17.4% | 1920 x 1080 | [overlay_2026simosh_qm55_s16_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026simosh_qm55_s16_1080p.mp4) | 35.8 |
| 21 Dec | Waterloo | Qualification 10 | 931 | 94.3% | 0.0% | 5.4% | 1920 x 1080 | [overlay_2026simwat_qm10_s16_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026simwat_qm10_s16_1080p.mp4) | 49.9 |
| 21 Dec | Windsor Essex | Qualification 61 | 891 | 78.2% | 0.1% | 21.3% | 1920 x 1080 | [overlay_2026simwin_qm61_s16_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026simwin_qm61_s16_1080p.mp4) | 46.6 |
| 21 Dec | Georgian | Qualification 46 | 957 | 95.0% | 0.0% | 4.9% | 1920 x 1080 | [overlay_2026simbar_qm46_s16_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026simbar_qm46_s16_1080p.mp4) | 43.1 |
| 21 Dec | Niagara | Qualification 7 | 954 | 86.8% | 1.5% | 11.7% | 1920 x 1080 | [overlay_2026simwel_qm7_s16_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026simwel_qm7_s16_1080p.mp4) | 49.2 |
| 21 Dec | Ontario provincials, Science division | Qualification 60 | 933 | 74.4% | 0.8% | 24.8% | 1920 x 1080 | [overlay_2026simcmp1_qm60_s16_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026simcmp1_qm60_s16_1080p.mp4) | 64.0 |
| 21 Dec | Ontario provincials, finals | Final 1 | 840 | 77.6% | 4.6% | 17.4% | 1920 x 1080 | [overlay_2026simcmp_f1m1_s16_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026simcmp_f1m1_s16_1080p.mp4) | 58.1 |
| 21 Dec | FRC Championship, Einstein | Semifinal 5 | 897 | 95.9% | 0.0% | 4.0% | 1920 x 1080 | [overlay_2026simcmptx_sf5m1_s16_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026simcmptx_sf5m1_s16_1080p.mp4) | 79.5 |

Replaced on the afternoon of 21 December by the shimmer re-renders above (`_s16`; same truth, earlier field
picture with 8 samples and no steadying filter):

| Date | Event | Match | Frames | Simulated score | Real score | Size | File | MB | Real match |
|---|---|---|---|---|---|---|---|---|---|
| 21 Dec | McMaster | Qualification 47 | 5,000 | 378–391 | 423–458 | 1920 x 1080 | [sim_2026onham_qm47_events13_broadcast_r2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onham_qm47_events13_broadcast_r2_1080p.mp4) | 57.2 | [YouTube](https://www.youtube.com/watch?v=jStlDYyqgvQ) |
| 21 Dec | North Bay | Qualification 2 | 4,928 | 213–231 | 221–278 | 1920 x 1080 | [sim_2026onnob_qm2_events13_broadcast_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onnob_qm2_events13_broadcast_1080p.mp4) | 45.8 | [YouTube](https://www.youtube.com/watch?v=GEyNJ6DRXhA) |
| 21 Dec | Humber | Qualification 48 | 4,938 | 302–246 | 281–220 | 1920 x 1080 | [sim_2026ontor_qm48_events13_broadcast_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026ontor_qm48_events13_broadcast_1080p.mp4) | 54.5 | [YouTube](https://www.youtube.com/watch?v=IxGBsgKpUCM) |
| 21 Dec | Durham | Qualification 55 | 4,932 | 231–253 | 205–242 | 1920 x 1080 | [sim_2026onosh_qm55_events13_broadcast_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onosh_qm55_events13_broadcast_1080p.mp4) | 44.3 | [YouTube](https://www.youtube.com/watch?v=9i1aTucX8yw) |
| 21 Dec | Waterloo | Qualification 10 | 4,933 | 103–406 | 117–439 | 1920 x 1080 | [sim_2026onwat_qm10_events13_broadcast_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onwat_qm10_events13_broadcast_1080p.mp4) | 53.7 | [YouTube](https://www.youtube.com/watch?v=QKNhqpfIC3s) |
| 21 Dec | Windsor Essex | Qualification 61 | 4,688 | 156–427 | 158–496 at the broadcast cut | 1920 x 1080 | [sim_2026onwin_qm61_events13_broadcast_r2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onwin_qm61_events13_broadcast_r2_1080p.mp4) | 49.1 | [YouTube](https://www.youtube.com/watch?v=FXnNemWEjvg) |
| 21 Dec | Georgian | Qualification 46 | 4,937 | 405–144 | 381–133 | 1920 x 1080 | [sim_2026onbar_qm46_events13_broadcast_r2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onbar_qm46_events13_broadcast_r2_1080p.mp4) | 43.4 | [YouTube](https://www.youtube.com/watch?v=92Bcjy9bIdg) |
| 21 Dec | Niagara | Qualification 7 | 4,944 | 215–280 | 218–276 | 1920 x 1080 | [sim_2026onwel_qm7_events13_broadcast_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onwel_qm7_events13_broadcast_1080p.mp4) | 47.2 | [YouTube](https://www.youtube.com/watch?v=SZdBvGmeDbU) |
| 21 Dec | Ontario provincials, Science division | Qualification 60 | 4,922 | 305–599 | 286–671 | 1920 x 1080 | [sim_2026oncmp1_qm60_events13_broadcast_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026oncmp1_qm60_events13_broadcast_1080p.mp4) | 79.1 | [YouTube](https://www.youtube.com/watch?v=LZoTg5gRqk0) |
| 21 Dec | Ontario provincials, finals | Final 1 | 4,923 | 553–572 | 645–609 | 1920 x 1080 | [sim_2026oncmp_f1m1_events13_broadcast_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026oncmp_f1m1_events13_broadcast_1080p.mp4) | 79.4 | [YouTube](https://www.youtube.com/watch?v=K2fXTipwTaA) |
| 21 Dec | FRC Championship, Einstein | Semifinal 5 | 4,989 | 643–607 | 672–589 (last live display) | 1920 x 1080 | [sim_2026cmptx_sf5m1_events13_broadcast_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026cmptx_sf5m1_events13_broadcast_1080p.mp4) | 300.5 | [YouTube](https://www.youtube.com/watch?v=69eTAwJfLGY) |
| 21 Dec | FRC Championship, Daly division | Qualification 45 | 4,984 | 382–290 | 387–280 | 1920 x 1080 | [sim_2026dal_qm45_events13_broadcast_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026dal_qm45_events13_broadcast_1080p.mp4) | 242.5 | [YouTube](https://www.youtube.com/watch?v=ql98G-RPj8U) |

Replaced late on 21 December by the redraws above: the first stall-cut plain overlay of provincials qualification
46 (its first stall was not cut), and the comparison videos of the five provincials matches with stalls, drawn
before the stalls were cut:

| Date | Event | Match | What | Size | File | MB |
|---|---|---|---|---|---|---|
| 21 Dec | Ontario provincials, Technology division | Qualification 46 | HEVC, scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn, a robot seen only in an alliance camera drawn there, broadcast stalls labelled and left out of match time | 1920 x 1080 | [overlay_2026oncmp2_qm46_stallcut_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm46_stallcut_1080p.mp4) | 81.1 |

| Date | Event | Match | What | Named differently | A only | A only in a camera | F only | A named F unknown | F named A unknown | Size | File | MB |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 20 Dec | Ontario provincials, Technology division | Qualification 29 | Field view only against alliance cameras | 0.0 | 6.3 | 1.4 | 2.1 | 0.1 | 1.5 | 1920 x 1080 | [overlay_2026oncmp2_qm29_viewscompare_v2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm29_viewscompare_v2_1080p.mp4) | 77.4 |
| 20 Dec | Ontario provincials, Technology division | Qualification 41 | Field view only against alliance cameras | 0.0 | 18.8 | 14.9 | 0.3 | 2.4 | 0.1 | 1920 x 1080 | [overlay_2026oncmp2_qm41_viewscompare_v2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm41_viewscompare_v2_1080p.mp4) | 75.1 |
| 20 Dec | Ontario provincials, Technology division | Qualification 46 | Field view only against alliance cameras | 0.0 | 12.7 | 7.8 | 1.1 | 0.8 | 0.4 | 1920 x 1080 | [overlay_2026oncmp2_qm46_viewscompare_v2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm46_viewscompare_v2_1080p.mp4) | 82.1 |
| 20 Dec | Ontario provincials, Technology division | Qualification 85 | Field view only against alliance cameras | 0.0 | 16.2 | 9.8 | 6.6 | 1.7 | 0.2 | 1920 x 1080 | [overlay_2026oncmp2_qm85_viewscompare_v2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm85_viewscompare_v2_1080p.mp4) | 81.6 |
| 20 Dec | Ontario provincials, Technology division | Qualification 96 | Field view only against alliance cameras | 1.6 | 85.3 | 67.1 | 14.1 | 28.0 | 4.9 | 1920 x 1080 | [overlay_2026oncmp2_qm96_viewscompare_v2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026oncmp2_qm96_viewscompare_v2_1080p.mp4) | 79.4 |

Replaced on 21 December by the stall-cut redraws above (the plain overlays of the ten Waterloo matches drawn before
the broadcast stalls were cut from match time; they stay on the bucket so links already shared keep working):

| Date | Event | Match | What | Size | File | MB |
|---|---|---|---|---|---|---|
| 21 Dec | Ontario district, University of Waterloo | Qualification 33 | HEVC, scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn, a robot seen only in an alliance camera drawn there | 1920 x 1080 | [overlay_2026onwat_qm33_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onwat_qm33_1080p.mp4) | 102.9 |
| 21 Dec | Ontario district, University of Waterloo | Qualification 40 | HEVC, scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn, a robot seen only in an alliance camera drawn there | 1920 x 1080 | [overlay_2026onwat_qm40_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onwat_qm40_1080p.mp4) | 92.2 |
| 21 Dec | Ontario district, University of Waterloo | Qualification 43 | HEVC, scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn, a robot seen only in an alliance camera drawn there | 1920 x 1080 | [overlay_2026onwat_qm43_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onwat_qm43_1080p.mp4) | 81.2 |
| 21 Dec | Ontario district, University of Waterloo | Playoff match 3 | HEVC, scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn, a robot seen only in an alliance camera drawn there | 1920 x 1080 | [overlay_2026onwat_sf3m1_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onwat_sf3m1_1080p.mp4) | 86.7 |
| 21 Dec | Ontario district, University of Waterloo | Playoff match 8 | HEVC, scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn, a robot seen only in an alliance camera drawn there | 1920 x 1080 | [overlay_2026onwat_sf8m1_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onwat_sf8m1_1080p.mp4) | 91.8 |
| 21 Dec | Ontario district, University of Waterloo | Playoff match 11 | HEVC, scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn, a robot seen only in an alliance camera drawn there | 1920 x 1080 | [overlay_2026onwat_sf11m1_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onwat_sf11m1_1080p.mp4) | 95.8 |
| 21 Dec | Ontario district, University of Waterloo | Playoff match 13 | HEVC, scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn, a robot seen only in an alliance camera drawn there | 1920 x 1080 | [overlay_2026onwat_sf13m1_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onwat_sf13m1_1080p.mp4) | 92.2 |
| 21 Dec | Ontario district, University of Waterloo | Final 1 | HEVC, scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn, a robot seen only in an alliance camera drawn there | 1920 x 1080 | [overlay_2026onwat_f1m1_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onwat_f1m1_1080p.mp4) | 88.1 |
| 21 Dec | Ontario district, University of Waterloo | Final 2 | HEVC, scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn, a robot seen only in an alliance camera drawn there | 1920 x 1080 | [overlay_2026onwat_f1m2_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onwat_f1m2_1080p.mp4) | 91.5 |
| 21 Dec | Ontario district, University of Waterloo | Final 3 | HEVC, scoring and passing marks, labels follow name certainty, a robot unseen for over a second is not drawn, a robot seen only in an alliance camera drawn there | 1920 x 1080 | [overlay_2026onwat_f1m3_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onwat_f1m3_1080p.mp4) | 89.2 |

Drawn on 21 December and kept off the pages: comparison videos of the same ten matches with side A from the
stall-cut build (experiment 85) and side F still from the earlier field-view-only build (experiment 80, stalls not
cut). The two sides come from different builds, so the totals show the rebuild more than the cameras (qualification
40: 9.3 robot-seconds named differently and 89.5 named on A only, against 0.0 and 0.0 for the like-for-like pair).
On the NAS under `FRC Match Tracker Data/overlay_views_compare_district_stallcut_20261221/`.

| Date | Match | What | Size | File | MB |
|---|---|---|---|---|---|
| 21 Dec | Waterloo, Qualification 33 | Field view only (earlier build) against alliance cameras (stall-cut build) | 1920 x 1080 | [overlay_2026onwat_qm33_viewscompare_v3_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onwat_qm33_viewscompare_v3_1080p.mp4) | 102.2 |
| 21 Dec | Waterloo, Qualification 40 | Field view only (earlier build) against alliance cameras (stall-cut build) | 1920 x 1080 | [overlay_2026onwat_qm40_viewscompare_v3_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onwat_qm40_viewscompare_v3_1080p.mp4) | 92.5 |
| 21 Dec | Waterloo, Qualification 43 | Field view only (earlier build) against alliance cameras (stall-cut build) | 1920 x 1080 | [overlay_2026onwat_qm43_viewscompare_v3_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onwat_qm43_viewscompare_v3_1080p.mp4) | 79.6 |
| 21 Dec | Waterloo, Playoff match 3 | Field view only (earlier build) against alliance cameras (stall-cut build) | 1920 x 1080 | [overlay_2026onwat_sf3m1_viewscompare_v3_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onwat_sf3m1_viewscompare_v3_1080p.mp4) | 85.9 |
| 21 Dec | Waterloo, Playoff match 8 | Field view only (earlier build) against alliance cameras (stall-cut build) | 1920 x 1080 | [overlay_2026onwat_sf8m1_viewscompare_v3_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onwat_sf8m1_viewscompare_v3_1080p.mp4) | 92.1 |
| 21 Dec | Waterloo, Playoff match 11 | Field view only (earlier build) against alliance cameras (stall-cut build) | 1920 x 1080 | [overlay_2026onwat_sf11m1_viewscompare_v3_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onwat_sf11m1_viewscompare_v3_1080p.mp4) | 94.1 |
| 21 Dec | Waterloo, Playoff match 13 | Field view only (earlier build) against alliance cameras (stall-cut build) | 1920 x 1080 | [overlay_2026onwat_sf13m1_viewscompare_v3_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onwat_sf13m1_viewscompare_v3_1080p.mp4) | 90.6 |
| 21 Dec | Waterloo, Final 1 | Field view only (earlier build) against alliance cameras (stall-cut build) | 1920 x 1080 | [overlay_2026onwat_f1m1_viewscompare_v3_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onwat_f1m1_viewscompare_v3_1080p.mp4) | 86.4 |
| 21 Dec | Waterloo, Final 2 | Field view only (earlier build) against alliance cameras (stall-cut build) | 1920 x 1080 | [overlay_2026onwat_f1m2_viewscompare_v3_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onwat_f1m2_viewscompare_v3_1080p.mp4) | 89.7 |
| 21 Dec | Waterloo, Final 3 | Field view only (earlier build) against alliance cameras (stall-cut build) | 1920 x 1080 | [overlay_2026onwat_f1m3_viewscompare_v3_1080p.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/overlay_2026onwat_f1m3_viewscompare_v3_1080p.mp4) | 87.8 |

Review clips of render tests (simulated pictures only; not on the pages):

| Date | Match | What | Size | File | MB |
|---|---|---|---|---|---|
| 21 Dec | Waterloo qualification 10, frames 1740 to 2039 | Shimmer test: the delivered field picture (8 samples) above the same 10 seconds at 16 samples with the steady-robot filter, and both enlarged three times on robots 5409 and 2609 | 1920 x 1824 | [sim_2026onwat_qm10_shimmer_before_after_20261221.mp4](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onwat_qm10_shimmer_before_after_20261221.mp4) | 12.7 |
