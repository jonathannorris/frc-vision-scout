# Training pictures to download

The pictures and labels that the bumper-number reader ([identity.md](identity.md#the-look-and-read-network-27-dec-2026)) learned from are public since 27 Dec 2026, for anyone who
wants to train their own model.

| | |
|---|---|
| Where | `https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/training/bumper-numbers-2026/` (Cloudflare R2; the folder cannot be listed, so start with [README.md](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/training/bumper-numbers-2026/README.md)) |
| Real pictures | 454,744 strips, each the lower part of a robot with its bumper, cut from broadcasts of 704 matches at 26 events of 2026; `real_strips.csv.gz` has team, alliance, match and grade |
| Rendered pictures | 29,945 strips and the 16,732 Blender pictures they were cut from, with random numbers and exact labels |
| Size | 2.9 GB, 14 tar files of JPG and PNG |

To download everything (a Mac or Linux terminal):

```bash
BASE=https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/training/bumper-numbers-2026
curl -O $BASE/SHA256SUMS
awk '{print $2}' SHA256SUMS | while read f; do curl -C - -O "$BASE/$f"; done
shasum -a 256 -c SHA256SUMS
```

Before you train with it:

- **Software made the labels of the real strips, not people.** Some are wrong. `none` means that our earlier readers could not read a number there, not that there is none.
- The grades are those of the reader's last training. `left_out` strips were not used in it.
- No picture from the matches the reader is tested on is in it. In 1,299 of the 16,732 Blender pictures the robots stand where they stood in three of the test matches (`match_poses` names the match); the numbers on them are random.
- The real strips are small cut-outs of public broadcasts. The rights to that footage stay with its owners; we cannot grant them.

The training pictures of the robot detector and of the photo matcher are not public: they hold whole broadcast frames and photos taken by others.

Add files, do not replace them: somebody may be halfway through a download. A new version gets a folder of its own, and `TRAINING` in `dashboard/js/datapage.js` (the Data page) points to it.
