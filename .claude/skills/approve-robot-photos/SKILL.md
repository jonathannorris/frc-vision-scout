---
name: approve-robot-photos
description: Approve, reject or leave unchecked the robot photos that the matcher compares with and that the site shows, by two strict rules. Use when asked to "check the robot photos", "approve the photo library", "review training photos", or before a new library is published.
---

# Approve robot photos

**When:** photos in a library that nobody has approved yet. A wrong photo teaches the matcher a wrong name and is shown on the site under that team.
**Not for:** naming robots in a match (`check-robot-names`), and never to change a match's result.

**You need:** a library folder (`<library>/<event>/<team>/*.jpg` or `.png`) and its approvals table. Use a strong model (owner's rule) with pictures at full size.
How photos are used: `docs/identity.md`.

## The two rules (owner's, December 2026)

A photo is approved only when one of these holds:

1. **`number_visible`**: the number on the bumper is clearly readable and is the team's number, every digit of it.
2. **`matches_photo`**: the robot is very clearly the same as in a photo of that team that is **already approved under rule 1 and whose number is very easy to read**. Compare build, colours and bumper, and name
   that photo in `ref_file`. A chain of photos approved by likeness does not count.

Everything else stays `unchecked`. `rejected` only when it is certain: another team's number, another robot, no robot.

## Steps

1. Look at every photo by itself, enlarged, **before** you read the team name of the folder. Write the digits you see, with "?" for one you cannot read.
2. Only then compare with the team. All digits seen and equal: rule 1.
3. For the rest, sheets by team: an approved photo with a clear number on the left, the candidates beside it. Rule 2, or unchecked.
4. Look at teams whose numbers look alike side by side (`3316` and `7716`: a 3 that is flat on top and open to the left was read as a 7), and at two robots of one team.
5. Write the table, one line a photo:

   ```
   file,status,rule,ref_file,checked_by,checked_on,note
   <event>/<team>/<photo>.jpg,approved,number_visible,,Claude agent,2027-01-01,
   <event>/<team>/<photo2>.jpg,approved,matches_photo,<event>/<team>/<photo>.jpg,Claude agent,2027-01-01,same frame and red tower
   ```

6. Check it, then build the page's data: `python -m frc_vision_scout.dashboard_library <library> --approvals <table> --check`, and without `--check` to write `data/dashboard/library`.
   `--out` writes somewhere else. Going live is `publish-site`.

## Rules

- **Only real photos.** No painted, generated or retouched picture goes into a library or into training. Blender renders are used for simulated matches and are kept apart.
- A photo with the digits painted over is a test of the matcher, not a library photo.
- The store that the pipeline builds by itself (`identity_library`) is not an approved library. Never publish it as one.
- `checked_by` names an agent as an agent. Only a person may be entered as a person.
- Photos on the site are plain JPEGs without metadata; `hosting/sync.py` stops at anything else.

## Watch for

- **Reading the folder's name instead of the bumper.** That is why step 1 comes before step 2. A reader who knew what to expect was certain of a team that was not even there.
- **Another robot's number in the picture.** The pipeline itself takes no photo from a crop on which another team's number was read; do the same.
- **Likeness to a photo that was itself only approved by likeness.** One wrong photo then pulls others in.

For scale: the library of December 2026 has 2,804 photos approved by number, 177 by likeness, 27 unchecked and 10 left out.

## Report

Photos looked at; approved by rule 1, by rule 2, rejected, unchecked; teams without any approved photo; the cases you were unsure of, with the file names. Say which model looked.
