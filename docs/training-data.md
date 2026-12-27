# Training pictures to download

The pictures and labels that our models learned from are public since 27 Dec 2026, for anyone who wants to train their own. Each set has a folder of its own under
`https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/training/` (Cloudflare R2; folders cannot be listed, so start with the README).

| Set | What it is for | Pictures | Size |
|---|---|---|---:|
| `bumper-numbers-2026` ([README](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/training/bumper-numbers-2026/README.md)) | reading a robot's number ([identity.md](identity.md#the-look-and-read-network-27-dec-2026)) | 454,744 real strips of bumpers from 704 matches at 26 events, with team, alliance, match and grade; 29,945 rendered strips and the 16,732 Blender pictures they were cut from, with random numbers and exact labels | 2.9 GB |
| `robot-finder-2026` ([README](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/training/robot-finder-2026/README.md)) | finding robots ([pipeline.md](pipeline.md#detector)) | 19,227 tiles of 640 x 320 pixels in YOLO pose format, 8,023 of them rendered: the sets of version 4 and of the Houston model, training and check parts | 1.7 GB |
| `robot-matcher-2026` ([README](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/training/robot-matcher-2026/README.md)) | telling robots apart by their looks ([identity.md](identity.md#the-same-robot-matcher-experiment-four-rounds-11-to-12-dec-2026-finished)) | 83,031 cut-outs of 497 teams' robots from 801 matches, each also with its number painted over: the training list of `v2_a` | 2.0 GB |
| `robot-angle-2026` ([README](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/training/robot-angle-2026/README.md)) | telling which way a robot faces ([headings.md](headings.md)) | 186,569 cut-outs of 102 teams' robots from 66 matches, each with an angle: all the real pictures behind `headings_r102.pt` | 1.1 GB |

To download a set (a Mac or Linux terminal). For another set, change the name in the first line to `robot-finder-2026`, `robot-matcher-2026` or `robot-angle-2026`:

```bash
SET=bumper-numbers-2026
BASE=https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/training/$SET
mkdir -p $SET && cd $SET
curl -O $BASE/SHA256SUMS
awk '{print $2}' SHA256SUMS | while read f; do curl -C - -O "$BASE/$f"; done
shasum -a 256 -c SHA256SUMS
```

## More simulated pictures

From the simulated matches ([list with links and sizes](../experiments/synthetic/DATA.md)), everything drawn in Blender, with exact labels and no real match video in it (the printed signs on the field are FIRST's artwork):

- **All 25,811 bumper pictures**, of which 9,079 are not in `bumper-numbers-2026`. The other 16,732 are the same pictures as `rendered_pictures` here, so count them once.
- **Training packages of 15 matches of 2026:** the field camera's video without graphics, every robot's outline in every frame for three cameras, close-ups, and who sent each piece of fuel.
- **Exact data of 25 matches:** 19 of 2026, and six finals of 2024 and 2025.
- **The 29 people** in the crowds and on the field, from Microsoft's Rocketbox avatars (MIT licence).

## Before you train with these pictures

- **Software made the labels of the real strips, not people.** Some are wrong. `none` means that our earlier readers could not read a number there, not that there is none.
- The grades are those of the reader's last training. `left_out` strips were not used in it.
- No picture from the matches the reader is tested on is in it. In 1,299 of the 16,732 Blender pictures the robots stand where they stood in three of the test matches (`match_poses` names the match); the numbers on them are random.
- The robot finder's real pictures were labelled and checked by Claude agents. Grey patches cover places where they could not tell.
- The robot finder's and the matcher's sets have pictures from some of the matches the reader is tested on (four and eight matches). Their READMEs say which, or how many.
- The real pictures are cut-outs of public broadcasts. The rights to that footage stay with its owners; we cannot grant them.
- People at the events can be seen in some pictures. The READMEs ask not to use them to identify anybody, and to open an issue in the GitHub repo if a picture should be taken out.

Not in here: the 46,413 cut-outs of eight Blender matches that the angle model also learned from. The cut-outs were not kept; the matches themselves are public (see above).

**To do at the next training of the robot finder or the matcher:** leave out the matches that the number reader is tested on. Version 4 and `v2_a` learned from some of them.

Add files, do not replace them: somebody may be halfway through a download. A new version gets a folder of its own, and `TRAINING` and `MORE_TRAINING` in `dashboard/js/datapage.js` (the Data page) point to it.
