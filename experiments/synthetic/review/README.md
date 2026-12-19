# Bumper reader vs visual matcher: review page

A phone-first page for going through the comparison overlay videos one match at a time (26 real matches, 10
simulated ones with truth known). It plays each video at slow speeds, steps frames, zooms, jumps to each stretch
where the bumper-number reader (B) and the visual matcher (V) name a robot differently, and keeps comments and a quick
verdict per stretch.

Static files, no build step, no libraries. They are meant to be served at `/review/` on the project's site.

| File | What |
|---|---|
| `index.html` | The page: markup and inline CSS only (no inline script, so it runs under `script-src 'self'`) |
| `review.js` | All the page's JavaScript. Settings and the notes API's shapes are at the top |
| `data.json` | The match list and every listed stretch, made by `build_data.py` |
| `build_data.py` | Builds `data.json` from the comparison tables |

## Rebuild the data

```bash
uv run --no-sync python experiments/synthetic/review/build_data.py
```

It reads, from the repository root:

- `experiments/synthetic/VIDEOS.md`: the two comparison sections (titles, events, file names) and their published
  counts;
- experiment 56's `data/work/exp56_matcher_v2_20261218/tables/differences.csv` (real matches);
- each simulated job's `data/work/synth_20261212/sim_compare_20261218/exports/<job>/differences.csv`
  (`sim_differences.py`'s output, the same files the videos were drawn from);
- `data/work/synth_20261212/review_ui_20261219/panel_logs.txt`: the line `data_overlay.py` printed when it drew each
  video ("compare: … N listed stretches, X robot-s named differently", "truth: wrong by truth …"), copied from the
  batch's per-match run logs (`run_<match>.log`, `run_<job>.log`) on the machine that drew the videos;
- `data/work/synth_20261212/review_ui_20261219/video_probe.csv`: each bucket file's frame rate, frame count, length
  and size (one `ffprobe` and one `HEAD` per file; header reads only).

The stretches are numbered exactly as the video's panel numbers them: the table's rows for the match, sorted by
(frame_start, slot) with a stable sort, from 1 (`data_overlay.py`, class `Compare`). The script stops without
writing if a count disagrees between the table, VIDEOS.md and the drawing log, or a stretch lies outside the video.

**Adding a video:** add its row to VIDEOS.md as usual, add its drawing-log line to `panel_logs.txt` and its probe row
to `video_probe.csv`. For a simulated video, also add its file name and job to `SIM_JOBS` in `build_data.py`. Then
rerun the script and copy the folder to the site again.

Frames are video frames: the comparison video has one frame per export frame, so stretch frame f is at f / fps
seconds, fps being the video's own rate (a few Championship videos run at 29.74 to 29.94 frames a second, not 30).
The page seeks to the middle of a frame, so the frame shown and the frame number in the readout agree.

## What the page does

- One video at a time, `preload="metadata"`; the old one is released on every match change. Videos play straight
  from the public bucket with a plain `<video src>` (the bucket sends no CORS header; the page never fetches video
  bytes).
- Speeds 0.1×, 0.25×, 0.5×, 1×, 2× (kept across matches and visits on the device); frame back/forward; 1 s and 5 s
  jumps; time and frame readout.
- Zoom: pinch, double-tap or double-click (3×), mouse wheel; drag to move when zoomed; "×" resets. "Full" uses the
  browser's full screen where allowed, else a full-window view (iPhone), with the controls beside the video in
  landscape.
- Disagreements: list with time, length, frames, robot slot, what each side says, the Claude agent's check (real) or
  the outcome by truth (simulated), and its note; marks on the time bar; previous/next; loop over the chosen stretch.
  A jump lands 1 s before the stretch starts.
- Matches: swipe left/right (not on the time bar, not on a zoomed video, not in fields), header arrows, a picker;
  order by event or by most robot-seconds named differently; real only / simulated only; "not yet commented".
- Comments: any number per match, each tied (optional) to the current time and frame and to a stretch; edit, delete.
  Quick verdict per stretch: B right, V right, both wrong, unsure (tap again to clear). "Copy all as text" and
  "Download as JSON".
- Keys on a computer: space play/pause, `,` `.` frame, left/right 1 s (shift 5 s), `n` `p` next/previous
  disagreement, `[` `]` previous/next match, `l` loop, `0` reset zoom.

## Where comments are kept

`SETTINGS.storage` at the top of `review.js`:

- `"auto"` (default): with an access key, comments go to the site's notes API; without one, on the device.
- `"local"`: always on the device (localStorage key `frcReview.records.v1`).

**Access key.** Open the page once as `/review/#k=<key>`. The page stores the key on the device
(`frcReview.key.v1`, storage errors ignored), removes it from the address bar, and sends it on every API call as
`Authorization: Bearer <key>`, never in a query string and never logged. Without a key, or when the API answers 401
or 403, or cannot be reached, the page keeps comments on the device and says so in a notice under the header. When a
working key is in use and comments exist on the device, the notice offers "Send to the server".

### Notes API (assumed shapes; all in the `API` object at the top of `review.js`)

Same origin, relative to the page: `./api/notes`. JSON in and out. Every call carries
`Authorization: Bearer <key>`.

| Call | Request | Answer the page expects |
|---|---|---|
| List | `GET ./api/notes` | `200 {"records": [record, ...]}`. Records with `deleted: true` or a `deleted_at` are ignored |
| Save (create or update, by `id`) | `POST ./api/notes` with body `{"record": record}` | `200 {"record": record}` (the stored record; extra server fields are kept) |
| Delete | `DELETE ./api/notes/<id>` (id URL-encoded) | any 2xx; the body is not read. The server may keep the record marked deleted |

Any other status: 401 or 403 means the key was refused; anything else, or no answer, means the server is down. In
both cases the page falls back to the device for the rest of the visit.

A record:

```jsonc
{
  "id": "c_mxufr9aq_6r5sk",                 // comments: c_<time>_<random>; verdicts: verdict:<match_key>:<stretch>
  "kind": "comment",                        // or "verdict"
  "match_key": "2026oncmp2_qm8",            // data.json key: the match id, or sim_<match>_<render tag>
  "video": "overlay_2026oncmp2_qm8_compare_1080p.mp4",
  "time_s": 12.8, "frame": 384,             // null when not tied to a time; verdicts carry the stretch's start
  "stretch": 3,                             // the panel's #, or null
  "stretch_frames": "331-411",              // the stretch's frames, so a renumbering cannot lose it
  "stretch_robot": "red R1: B 9782 | V 610",
  "verdict": null,                          // verdicts: "bumper" | "visual" | "both_wrong" | "unsure"
  "text": "…",
  "created": "2026-12-19T13:11:18.482Z",    // ISO time, UTC, set by the device
  "updated": "2026-12-19T13:11:40.671Z"
}
```

## Reading the comments back (Claude sessions)

- From the site's notes API: list it with the key (the deploy side's notes say where the records are stored).
- From the owner: "Copy all as text" gives one block per match ("match key · real/simulated · event, match ·
  video", then each comment with its time, frame and stretch, then the verdicts); "Download as JSON" gives
  `{"exported": …, "records": [ … ]}` with the records above.
- Match a record to the data with `match_key` and `stretch` (or `stretch_frames`) in `data.json`.

## Site rules it is written for

Relative paths only; no inline script and no inline event handlers; inline styles only; no outside scripts, fonts or
images; `connect-src 'self'` (data and API only); media from the public bucket only;
`<meta name="robots" content="noindex, nofollow">`.
