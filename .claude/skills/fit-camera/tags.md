# Which tag is where (2026 field, usual side: blue on the left)

Seen from the usual camera, on the long side. "Near" is towards the camera. With red on the left, turn the picture by 180 degrees: near and far change places as well.
Check at least one tag of each hub by decoding it (`ref_tags.py`) before you trust the side.

| Where | Blue | Red |
|---|---|---|
| Hub, face towards the camera | 27 left, 18 right | 5 left, 8 right |
| Hub, face towards the middle of the field | 19, 20 | 3, 4 |
| Trench, near | 17 | 6 |
| Alliance wall, tower | 31 lower and left, 32 higher and right | 16 lower and right, 15 higher and left |
| Alliance wall, outpost | 29 nearer, 30 farther | 14 nearer, 13 farther |

- Key in `make_picks.py`: `tag<number>_c` = the middle of the tag; the corners are `_tl`, `_tr`, `_br`, `_bl`.
- The feet of the tower's posts: `<blue|red>_upright_<far|near>_bottom`. Read where the post meets the floor. In this usual view "far" is the one that stands **lower** in the picture, nearer to you: the names do not mean what you expect.
- The names and places come from `src/frc_vision_scout/field_geometry.py` (`landmark_xyz`); when this table and that file differ, the file is right.
- The wall tags are the two small white panels at each end. Read the middle of the black square, not the panel's.
- At a few events a tag on a tower hangs in another place than the rules say. When the lines lie on the tower's feet and only that tag is off, name it with the reason in the first fit's `landmark_picks.json`:
  `"wall_tags_elsewhere": {"event": "<event>", "tags": {"31": "<where it hangs, seen in which matches>"}}`. The program leaves it out only when the rest of the picture proves the fit (`docs/pipeline.md`).
  A tag that was only read wrongly goes into `"wall_tags_misread"` in `landmarks.json`.
