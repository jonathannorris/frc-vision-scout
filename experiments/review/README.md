# Robot ID review page (experiment 57, 18 Dec 2026)

A phone-first page where the project owner says which team a robot really is, for the 218 stretches of
experiment 56 where the bumper reader and the visual matcher name the same robot differently.

## What is in this folder

| File | What it is |
|---|---|
| `index.html`, `style.css`, `app.js` | The page: plain HTML, CSS and JavaScript, no build step, no outside files. |
| `build_pack.py` | Builds the data pack beside the page: `cases.json`, `teams.json`, `cases/<case id>.jpg`, `teams/<team>.jpg`. |
| `detector_cases.json`, `detector_teams.json`, `detector/` | The Detector check pack; only in the publishable folder, see "Detector check". |
| `check_pack.mjs` | Checks a built pack with node: ids, order, sheets, cell geometry, publishing limits. |
| `dev_stub.js` | A fake db for local tests only. `index.html` does not load it and it is never published. |

The publishable folder is `data/work/exp57_review_ui_20261218/site/` (page files plus the pack).

## Who decided what

- **Answers are the owner's.** The page records exactly the button tapped and when, and nothing else. It never
  pre-selects or highlights a suggested answer.
- **Reference photos are not person-checked.** "Site library, checked by Claude": photos from the site's photo
  library, approved by Claude agents. "From bumper reads in other matches, unchecked": crops cut at frames where the
  bumper reader named the team in another match of the same event (exp56 `store_seed`); nobody checked them, and for
  some teams they show more than one robot. Photos from the 26 matches under review are never used.
- **Earlier judgements are a Claude agent's**, from three stills per stretch (exp56 `differences.csv`). The page
  shows one only after the owner has answered that case.
- **The 12 Championship (Daly) matches were flagged for an identity check**, so they are harder than average.

## Building the pack

Run on the home PC (CPU only; it decodes the broadcast videos from the NAS):

    PYTHONDONTWRITEBYTECODE=1 nice -n 10 /home/deck/frc-train/venv/bin/python build_pack.py build --workers 2 \
        --out "/home/deck/nas/Backup/FRC Match Tracker Data/exp57_review_ui_20261218/pack"

`build_pack.py plan` chooses frames and photos without decoding (light). Then copy the pack next to the page files
and check it: `node check_pack.mjs <site dir> [<second build dir>]`.

How cases are made:
- **Match time only** (page version "f" on, the owner's rule): only rows of exp56 `tables/differences.csv` in match
  time become cases, and photos are chosen only from frames between the start of autonomous and the final buzzer by
  the match clock the pipeline recorded (`meta.json` `events_t` `match_start` and `match_end`, 0.05 s tolerance).
- **Something to judge** (page version "g" on): a stretch that crosses the start of autonomous or the final buzzer
  needs at least 1.0 s inside the match (`MIN_IN_MATCH_S`); short stretches wholly inside the match are kept. After
  the software verdicts are attached, a case whose every photo is flagged (`auto.hide`) is left out and the rest are
  renumbered (`drop_all_flagged`). The builder does not know the owner's answers; for the live pack see "Set aside".
- One case per such row. Case id = `<match>_<slot>_<frame_start>`, so a rebuilt page
  keeps saved answers on the same cases.
- The two sides are paired per frame by field position as exp56's `score56.py` did (its `pairs_<match>.csv.gz`).
  4 to 6 frames are taken evenly from the frames where the pair disagrees; each crop is cut around the bumper side's
  box from the video at its own resolution (about two robot widths square, at least 120 px), scaled to 360 px.
  White corners mark that box. When the visual side's box at that frame is clearly elsewhere (overlap under 0.3 or
  centres more than 0.6 box apart), pink corners mark it too.
- One wide field frame per case (the middle crop's frame) with the robot ringed.
- Sheets: crops in a 3-column grid of 360 px cells, the 1080 x 304 field frame below; team photos in a 4-column grid
  of 256 px cells. Cell positions are in the JSON.

Order of cases: the ones no agent could settle first, then the ones settled by an agent. Inside each group a match's cases stay together; matches with the longest stretch come
first, and cases go longest first.

Team photos (at most 12 per team): Ontario teams use the site library (same event first, at most 3 per match), topped
up with seed crops when fewer than 8; Daly teams use seed crops (spread over matches, at least 3 s apart, no other
robot within 1.2 m), plus up to 4 Ontario library photos for the two Ontario teams that played there.

## Saving answers

The page is meant to be a private Claude artifact with the `db` capability.

- One document per case: `answers/<case id>`, written only when the owner taps an answer or undoes one.
- Document shape:

      { case_id, match, alliance, slot, bumper_team, visual_team,
        answer_kind: "team" | "cannot_tell" | "not_a_robot", answer_team: <team number or null>,
        note, answered_at: <ISO time of the tap>, page_version }

  `bumper_team` and `visual_team` are the two methods' names (`visual_team` is null where the visual matcher left the
  robot unnamed). Undo of a first answer deletes the document; undo of a changed answer writes the previous one back.
  `note` is the case's comment at the moment of the answer tap (from page version "c" on); editing the comment later
  does not rewrite the answer. Answers from versions "…18" and "…18b" may carry a note typed in the old note box; the
  page shows such a note as the case's comment until the owner edits it.
- Photo marks and comments: one document per case, `marks/<case id>`, written when the owner taps "No robot" or
  "Can't tell" on a top photo (or in its zoomed view) or saves a comment. Marking or commenting never answers a
  case; the photo's "Can't tell" ("can't tell from this photo") is separate from the case's "Can't tell" answer.

      { case_id, match, alliance, slot,
        no_robot_frames: [video frame numbers of the top photos marked "no robot", ascending],
        no_robot_moments: [1-based positions of those photos among the top photos, same order],
        cant_tell_frames: [video frame numbers of the top photos marked "can't tell", ascending],
        cant_tell_moments: [1-based positions of those photos, same order],
        crops_total: <number of top photos>, comment: <up to 1,000 characters, "" if none>,
        updated_at: <ISO time of the tap>, page_version }

  Frame numbers are the crop records' `frame` in `cases.json`. A photo holds at most one of the two marks (tapping
  one clears the other). `cant_tell_*` were added in page version "d": documents and device copies from version "c"
  have no such fields, load as "none marked can't tell" and are not rewritten on load. The document is deleted when
  both mark lists are empty and the comment is empty. Undo covers answers only; a mark is undone by tapping it again.
- Answers and marks are read once on load (10 s limit; a timeout shows "Could not load saved answers", never
  "nothing saved"). Nothing is written on load. Taps made before loading finishes are written once it succeeds;
  items kept only on this device from an earlier visit are written only when the owner taps "Save device-only
  items". Writes go one at a time per document, latest wins.
- Every answer is mirrored in `localStorage` (`robotIdReview.answers.v1`) and every marks document in
  `robotIdReview.marks.v1`; without the db the page says they are only on this device. "Copy my answers" copies
  answers, marks and comments as JSON.

## Match time only (page version "f")

The live pack was built before this rule (218 cases, 1,085 top photos). `data/work/exp57_review_ui_20261218/
f3_match_time_only.py` cut it down without a rebuild:
- It removed the 20 cases outside match time and 136 top photos: the photos of those cases, plus 28 out-of-match
  photos in 11 kept cases.
- It cut 11 kept stretches that ran past the final buzzer at the buzzer: `seconds`, `match_s_end`, `video_s_end` and
  `frame_end` were clamped, and the originals kept in `stretch_before_cut`. The case order still follows the stretches
  as built, so cases kept their relative order.
- It dropped 5 field views outside match time. The sheet holds no other field view, so none is shown for those cases.
- 198 cases and 949 photos remain. Case ids, frame numbers, sheet geometry and `auto` are unchanged; only `order` was
  renumbered.
- The 28 removed photos in kept cases stay as cells in their sheet images but are never shown. The removed cases'
  sheets were taken off the artifact.

Saved answers and marks for removed cases or photos stay in the database untouched:
- The page ignores answer and marks documents for cases it no longer has; progress counts only current cases.
- A marks document's frames that are no longer listed are not shown.
- When the owner next changes that case's marks, the document is rewritten with the current photos only.
- Device copies (`localStorage`) for removed cases are kept as they are.

## Moving on after a mark

Tapping "No robot" or "Can't tell" on a top photo (setting a mark, not undoing one) moves the gallery, after 250 ms,
to the next photo after it that has no mark; on the last unmarked photo it stays. In the zoomed view the same tap moves
the zoom to that photo. Undo never moves.

## Photos hidden by software (page version "e")

Each top photo was sent alone (cut from its case sheet, no file names, team numbers or names) to Google's
gemini-decision-2 with one fixed question: is an FRC robot, whole or most of one, inside the white corners (`robot`,
`no_robot`, `unsure`, with a probability each). Scripts, the rule and its measured counts against the owner's marks:
`data/work/exp57_review_ui_20261218/` (`f1_ask.py`, `f2_filter.py`, `tables/FILTER_RESULTS.md`,
`tables/photo_filter.csv`); raw answers and the request ledger on the NAS folder of exp57.

- `cases.json` crops carry `"auto": {"verdict", "p", "hide", "by": "gemini-decision-2"}`. `hide` is true when the
  rule calls the photo clearly not a robot; `verdict` and `p` are the software's answer and its probability.
  `build_pack.py` attaches it from `tables/photo_filter.csv` when that file exists (keyed by case id and frame), so a
  rebuild keeps it; crops, frames, sheets and case ids are unchanged.
- The page leaves a `hide` photo out of the gallery unless the owner marked it; a line under the photos says how many
  are hidden and "Show" brings them back, tagged "Hidden by software" (they can be marked as usual). The photo count
  counts the photos shown; moment numbers in captions stay the original ones.
- Cases where every photo is hidden show "Software found no robot in any photo of this case" with "Show photos". From
  page version "g" they are set aside unless the owner already answered or marked them (next section).
- The software's verdict is never written into answers or marks documents and is always labelled as the software's.

## Set aside: nothing to judge (page version "g")

The owner was handed case 66 (Ontario Playoff 9, red R2, 0.7 s) with every photo hidden: the box sat on a drive-team
member and a referee in front of the field, with the robot behind them. `data/work/exp57_review_ui_20261218/
f4_set_aside.py` takes such cases out of the queue without a rebuild:
- A case is set aside when the owner has neither answered nor marked it (newest `owner_snapshots/` pair, read-only
  copies of the database) and (a) the software flags every photo, or (b) it was cut at the buzzer to under 1.0 s.
- Result on 18 Dec: 2 set aside, both (a): `2026oncmp2_sf9m1_R2_1459` (was case 66) and `2026oncmp2_qm96_R3_4351`
  (was case 87). None for (b): the shortest cut stretch is 4.3 s. `2026oncmp2_qm13_B1_792` (all flagged, answered
  and marked by the owner) stays in the queue. Short stretches that were never cut (26 under 1.0 s) stay too.
- `cases.json`: the queue is renumbered 1..196 in the same order; set-aside cases follow (197, 198) and carry
  `"set_aside": {"reason", "text", "old_order", "resume_id"}`, `resume_id` being the queue case that came right after.
  The previous file is on the NAS as `cases_198_before_set_aside.json`; the run's record is `set_aside_cases.json`.
- The page never lands on a set-aside case when stepping (answer buttons, Back, Skip, arrow keys) and does not count
  them in "Case N of M" or the answered count. The list shows them last, under "Set aside: nothing to judge
  (software)", with the reason on each row; opened from there, the header says "Set aside", a note says why, and the
  case can be answered as usual. From one, Skip goes to `resume_id` and Back to the queue case before it. A saved place
  on a set-aside case moves on to `resume_id`.
- No database document was written, changed or deleted.

## Detector check (experiment 88, 21 Dec 2026)

A second set of cases on the same page, behind the switch at the top: one picture, one question, two to four big buttons.
It shares nothing with the Robot ID part but helpers: own case file, own collection, own device copies. Robot ID starts
only when it is first shown.

- **Which part opens:** Detector check while it has unanswered cases, else Robot ID. Tapping the switch is remembered on
  the device (`reviewPage.mode.v1`) for that set of cases; a new set starts from the rule again. Without a readable
  case file the page opens on Robot ID.
- **Case file:** `detector_cases.json`, `{set, title, cases: [{id, kind: box|place|name, match, match_label, t, clock,
  question, options: [{key, label}], img, wide, clean}]}`. At most 60 cases, 2 to 4 options. Every field is checked:
  picture paths must match `detector/[a-z0-9_]+\.jpg`, keys and ids `[A-Za-z0-9_-]+`; a case that fails is left out and
  the page says how many were. Unknown fields are ignored. `t` is not shown.
- **Reference photos:** `detector_teams.json`, `{set, teams: {"<team>": {"<event>": [up to 3 pictures]}}}`, each a `data:` picture (or a path; a version of the page may hold at most 512 files), shown for the
  numbers among a `name` case's option keys and in a `place` case's question; the case's event picks the list. The
  photos come from the site's photo library (status approved, rule number_visible). **A Claude agent approved them, not
  the owner or any other person**; the enlarged view says "Claude-checked". A team without photos shows
  "no photo".
- **Nothing on the page, in the files or in the documents may say where a box came from.** The answer key stays out.

Saving, one document per case, `detector_marks/<set>_<case id>`:

    { set, case_id, kind, match, option: <option key or null>, comment, answered_at: <ISO time of the tap or null>,
      updated_at: <ISO time of the last change>, page_version }

- Written only when the owner taps an option, taps "Clear" or saves a comment. `option: null` means not answered (cleared,
  or only a comment so far). Nothing is ever deleted. The set is in the document name, so a later set that reuses case
  ids cannot overwrite this one.
- Loading, the 10 s limit, device copies (`detectorCheck.marks.v1.<set>`), "Not saved" with "Try again", and "only on
  this device" with "Save" follow the Robot ID part. The newer of the device copy and the document wins. Changes made
  before the database was read are written once it is; a comment made then keeps an answer already stored.
- Database rule: none is needed when the page declares `db` without `rules` (the owner may read and write every path).
  If the declaration has rules, add `{path: "detector_marks", read: "owner", write: "owner"}`.

## Testing locally

Serve the site folder (`python3 -m http.server`) and open `index.html` (no db: device-only mode). To test saving,
serve a copy of the page whose HTML loads `dev_stub.js` before `app.js`; `?stub=null|slow|fail|writefail` switch the
stub's behaviour (`devStubMode("ok")` in the console switches it on an open page), and `&seed=oldmarks` (one load only) stores version "c" marks documents to check that they still load;
`&seed=removed` (one load only) stores documents for a removed case and for removed photos of a kept case.
