# The trained models

The models the pipeline uses are on Hugging Face since 27 Dec 2026: [jonathannorris/frc-vision-scout](https://huggingface.co/jonathannorris/frc-vision-scout). They are not in this
repository. The page's folders are laid out like `data/work/models/`, so one download puts every file where the code looks for it:

```sh
uv sync --extra identity
uv run hf download jonathannorris/frc-vision-scout --local-dir data/work/models
uv run hf download facebook/dinov2-base      # Meta's base model, which the matcher needs beside its own file
export FRC_IDENTITY_ENDVIEW=1                # also read bumpers in the two alliance views, as the season queue does
(cd data/work/models && shasum -a 256 -c SHA256SUMS)
```

| File | What it does | Licence | sha256 |
|---|---|---|---|
| `robot_pose.pt` | Robot finder, version 4 ([pipeline.md](pipeline.md#detector)) | AGPL-3.0 | `5d9e0aeb` |
| `robot_pose_cmp2026.pt` | Robot finder for the Houston layout | AGPL-3.0 | `0de496f9` |
| `small_bumper_reader.pt` | Number reader, the look-and-read network ([identity.md](identity.md#the-look-and-read-network-27-dec-2026)) | MIT | `90999ea5` |
| `matcher/v2_a/ckpt_step001000_raw.pt` | Photo matcher | Apache-2.0 | `eeed43b1` |
| `matcher/v2_a/config.json`, `gate_model.npz`, `matcher/base_library/` | Its settings, a filter for unclear pictures, and an empty photo library | MIT | in `SHA256SUMS` |
| `headings/headings_r102.pt`, `team_fronts.json` | Which way a robot points ([headings.md](headings.md)) | MIT | `f7f14520`, `978c1da9` |

## Why not everything is MIT

- **The number reader and the angle model** are our own networks, trained from random starting values. They are MIT, like the code.
- **The robot finders** were trained with Ultralytics' software from its YOLO11 weights. [Ultralytics](https://www.ultralytics.com/license) puts every model trained that way under AGPL-3.0, so
  they stay under it. [LICENSE in the README](../README.md#license) says what that means for the program as a whole.
- **The matcher's checkpoint** holds weights of Meta's [DINOv2](https://github.com/facebookresearch/dinov2), changed by our training. DINOv2 is under Apache-2.0, which has to stay with changed copies.

`LICENSE.md` on the page has the same list with the origin of each file.

## Good to know

- **Two files differ from the ones we run in their bytes, not in their weights.** In both robot finders the names of our folders were taken out of the stored training settings. So
  their sha256 is not the one a match's log names (`2eeef677`, `675d0177`).
- **`.pt` files can run code when opened.** The reader, the matcher and the angle model are opened in PyTorch's safe mode, the robot finders cannot be: Ultralytics stores whole Python
  objects. Check them against `SHA256SUMS`. There are no safetensors copies, because the code could not load them.
- **The empty photo library** means that an event's first matches have no photos to compare with. The season queue uses a library of earlier events' photos, which is not on the page.
- **Not in the current version:** the adapter for the large text model (the fallback reader) and the reader of 25 Dec 2026, because both learned partly from strips with painted numbers. Where
  `small_bumper_reader.pt` is missing, the large model reads without an adapter (`uv run hf download microsoft/trocr-large-str`); leave `FRC_IDENTITY_ADAPTER` unset.
  The page's versions of 23 Dec 2026 still hold the adapter; do not use it.
- **The compiled detector** (`FRC_DETECT_COMPILED`) is `robot_pose.pt` translated for one graphics card, no model of its own.

A new version: put the file in the page's folder, bring `SHA256SUMS`, `LICENSE.md`, the page's README and the table above up to date, and look through the file for paths and names first.
