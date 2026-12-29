---
name: render-sim-match
description: Make a simulated FRC match video in Blender with exact ground truth (robot positions, every launch's shooter and outcome), from a processed real match, on a rented GPU machine, then finish it, check it and publish it. Use when asked to "render a simulated match", "make a synthetic match video", "render another match in Blender", "simulate a match through an event's camera", or to re-finish or re-check an existing render.
---

# Render a simulated match

Everything lives in `experiments/synthetic/`. The long record of what was tried and measured is
`experiments/synthetic/README.md`; the commands below were checked against `build_job.py`, `finish.py`,
`truth_pack.py`, `bar_check.py`, `render_on_pc.sh` and the scripts in `experiments/synthetic/vast/`. The `vast/`
scripts are the ones run on 14 December 2026 with their paths made relative to the repo; they have not been run again
since, so read each one before using it.

## Rules

- **Stills first.** Show the owner single test frames (half size is fine) and get a yes before any clip or whole
  match is rendered.
- **Whole matches render on a rented Vast.ai machine**, never on the Mac. Follow the `vast-gpu` skill (in the user's
  own skills): state the card, price an hour, expected hours and total cost and get a yes unless a budget was given;
  on-demand verified hosts only; set a deadline guard; destroy the machine when its pictures are copied and checked;
  no credentials on it. Single test frames may use the home PC (check no game is running and the card is idle first).
- **The render must run on the GPU.** `vast/setup.sh` prints the Cycles device type: it must say `OPTIX` with the
  card in use and the CPU not. A CPU render is not a result.
- **The Mac does one heavy job at a time** (16 GB of memory): build, finish and upload one after another, and nothing
  else heavy meanwhile.
- **Nothing large in the repo.** Jobs, pictures, videos and truth files go under `data/work/synth_20261212/` (git-ignored)
  and on the NAS. FIRST's field CAD, logo pack and photos have no licence shown: read them from the NAS, never commit
  them or the textures made from them. Of the pictures made with them only small stills of finished matches are in the repo:
  `experiments/synthetic/sim_matches_images/` for the video page, `dashboard/img/landing/sim_*.jpg` for the site's Data page.
- **Ask before downloading or installing** software or assets (name, source, size).
- Report counts, what was not checked, speeds in ft/s. A check made by an agent is "checked by Claude", never by the owner.

## What you need

| Thing | Where |
|---|---|
| The real match, already processed | `data/dashboard/<match>/frames.json` and `meta.json` (tracks, launches, bar values) |
| The event's fitted camera | `data/out/<match>/calibration.json`; use `--camera-from <another match of the event>` when this match has none |
| The field as a mesh | NAS `FRC Match Tracker Data/field_assets_2026/converted/rebuilt-field_d1.5mm.glb` (made once by `step_to_glb.py`) |
| Baku for Linux | NAS `FRC Match Tracker Data/synthetic_20261212/vast_kit/`: `baku-0.5.1.tar.gz` (what whole matches were measured on; `setup.sh` sends it by default) and the 0.7.2 release, `baku-0.7.2-linux-x64.tar.zst` (`BAKU=0.7.2 setup.sh ...`; on a rented RTX 4090 on 16 December 2026 it took 2.50 s a frame against 1.92 to 1.98 s for 0.5.1, so whole matches stay on 0.5.1) |

Job folders made before 16 December 2026 are not on the Mac: they are tar archives on the NAS
(`FRC Match Tracker Data/synthetic_20261212/mac_work_20261216/synth_20261212__<job>.tar`). Unpack one into
`data/work/synth_20261212/` before finishing or re-rendering that job, and move finished work back to the NAS
afterwards (the Mac's disk is small).

## 1. Build the job (Mac, about 2 minutes)

```bash
uv run python experiments/synthetic/build_job.py --match <match> --camera-from <match with a calibration> \
    --clip <first>:<end> --shots scripted --venue auto \
    --out data/work/synth_20261212/<job> --cad /root/blender/assets/rebuilt-field_d1.5mm.glb
```

- `--clip` is in the real video's frame numbers: `<first>` is `tracks_f0` in the match's `frames.json` (match start),
  `<end>` is one past the last frame wanted. The three whole matches of 14 December used 248:5191, and 4,924 and
  4,978 frames from their own starts.
- `--shots scripted` plans every shot so each ball has a known shooter and outcome (`scoring_truth.json`). Without it
  the real match's detected launches are replayed and nobody knows what scored.
- `--venue auto|arena|gym|plain` picks the surroundings; `--cad` is the path of the field mesh as the render machine
  will see it, not a path on the Mac.
- It writes `job.json` (about 115 MB), `truth3d.json`, `scoring_truth.json` and `tags/`. Read the printed summary:
  robot shots, scored, missed, passes, human-player throws.
- The screen layout follows the real broadcast's (`--layout auto`, records in `broadcast.LAYOUTS`). Ontario events
  keep the layout they always had; their jobs carry no `layout` key and come out byte for byte as before. The 2026
  Championship divisions (`cmp2026`) and Einstein (`cmp2026_einstein`, the playoff bar with the alliances' division
  names) have a taller field picture (rows 0-702, the truth's 540-row window from row 160), the bar at the top with
  blue on the left, and their own bottom-view cameras. The printed `layout:` line says which was used. The venue's
  hall (otherwise drawn in the bottom views only) is shown in their field view too. Their render plan is about twice
  the pixels (11.2 MP for Daly against 5.5), with no change to `baku_render.js`; on the home PC's card the field
  picture took 1.3 to 1.5 times as long (two frames). Measurements:
  `data/work/synth_20261212/champs_layout_20261218/NOTES.md`. For a championship match pass its own calibration with
  `--calibration` (the cmp2026 run's `out/<match>/calibration.json` on the NAS).
- Floor fuel meets the field (`--fuel-floor field`, the default since 19 December 2026): balls roll over the bumps,
  stop against the trench bases, tower uprights and outpost, climb onto a depot tube or tower plate only when fast
  enough, and flights bounce off the trench base and tower uprights; the tracks carry the ball's height.
  `--fuel-floor bumps` (bumps only) and `--fuel-floor flat` rebuild jobs made with those modes byte for byte; the mode
  is recorded as `fuel_floor` in `job.json`. `--fuel-seed N` re-deals only the fuel's chance. The build prints
  `fuel on the bumps:` and `fuel on the field's other parts:` lines. To check a job's balls against the bumps, robots
  and field CAD: `uv run python experiments/synthetic/ball_cut_check.py --job <job> [--cad <field glb on the Mac>] --out <json>`
  (about 3 minutes and 4 GB of memory for a whole match; on a `field` job its CAD section must be empty). Finishing is unchanged by this.

## 2. Test frames, then the owner's yes

```bash
BA_ON_PC='$HOME/frc-synth/tools/ba-amd' experiments/synthetic/render_on_pc.sh <job> t1 \
    '{"engine":"CYCLES","device":"GPU","samples":8,"exposure":-5,"cycles":{"denoising_use_gpu":true},"percentage":50,"frames":[400,1931,3071],"save":false}'
```

The script refuses when a game is running on the PC. It brings the frames back and finishes them into
`data/work/synth_20261212/<job>/render_t1/final/`. Send the stills to the owner and wait for approval.

**Optional, before renting:** `experiments/synthetic/pc/scene_check.sh <job>` on the home PC (Baku 0.7 or later)
builds the scene and runs Baku's scene check: robots through the field or each other over the whole match, and fuel
on four frames, with crop pictures. About 12 minutes; it needs 12 GB of free memory, so run it alone. Read the
result with `pc/scene_check_report.py`. Parts of one robot overlapping and fuel inside things are expected.

## 3. Rent a machine and set it up

Pick with the `vast-gpu` skill. What worked: one RTX 4090 on a fast processor (EPYC 9474F), about $0.46 an hour.
With the recipe of 18 December 2026 (section 4: scene built once, six parts sharing the card) a whole match took
51 minutes from the start of the build to the last picture and about $0.62, rent and traffic included (one match
measured, `nob_qm2_v3`). The older four-part recipe took about 2 h 45 min and $1.25 to $1.80. A slow processor
doubles the time. Add a temporary `Host` block for it to `~/.ssh/config`, then:

```bash
experiments/synthetic/vast/setup.sh <ssh alias> <job>
```

It sends Baku, the field mesh, the job and the scripts, installs the libraries Blender needs, probes the card and sets
four GPU slots. Check its last lines: the job's md5 is the same on both sides, the device type is `OPTIX`, `gpu_slots 4`.

## 4. Render: build once, six parts at once

On the machine:

```bash
cd /root/blender && EXTRA='"vis_tick":true' ONCE=1 MPS=1 ./start_parts.sh <job> <number of frames in the job> 6
```

- `ONCE=1` builds the scene once (about 80 s) and saves it; every part opens the saved scene in about a second.
- `MPS=1` starts CUDA MPS so the parts use the card at the same time instead of taking turns. Stop it after the
  parts: `echo quit | nvidia-cuda-mps-control`.
- The third argument is the number of parts. Six fit a 24 GB card (21.8 GB at the peak on `nob_qm2_v3`); use five
  on a 16 GB card or for a job with more objects than usual, and watch `nvidia-smi` in the first minutes.
  Championship layouts need five on a 24 GB card: six ran out of card memory at 23.2 GB. Measured on two championship
  matches (19 December 2026): Daly qualification 45 took 104 min 41 s from the start of the build to the last frame
  (1.26 s of wall time per match frame), Einstein semifinal 5 96 min 19 s (1.16 s), about $1.15 a match against $0.60
  to $0.66 for an Ontario match; the field picture is rendered at 5.0 and 4.3 MP against 1.6 MP, and the time follows
  the pixels.
- `"vis_tick":true` stops the black balls: without it about one picture in seven has a ball drawn black, because
  Cycles keeps the scene on the card between frames and mishandles frames where only positions change. It costs no
  time. Confirmed on four whole matches (Waterloo, McMaster, Daly, Einstein): no real black balls. Always pass it,
  and scan each render with `data/work/synth_20261212/batch24/scripts_wave3/blackball.py`; its few hits so far were
  balls in real shadow (look at the crops before believing a hit).

Each part runs in its own Baku session with its settings on its own command line (8 samples, two-thirds size,
picture, mask and both hub views). A part is done when `jobs/<job>/render_part<k>.done` says `exit 0`.
`run_frames.sh <job> <frames>` renders single test frames beside a running job.

Without the options, `./start_parts.sh <job> <frames>` is the recipe of 14 December: four parts that each build the
scene themselves (about 19 minutes each) and take turns on the card.

### The recipe in use since 22 December 2026: realism look, range launcher, cheaper render

All public matches of 22 and 28 December were made this way; `start_parts.sh` above is the older path. `experiments/synthetic/RENDER_YOURSELF.md`
goes through one match on one machine with an example to download. In short:

- **Job:** `build_job.py` with `--headings-file`, `--hopper-profiles robot_profiles.json`, `--aimed-fuel`,
  `--intake-fuel`, and for the per-team shooters `--team-shooters` (plus `--driver-cues`, `--hub-returns`,
  `--outpost-cues`, `--rolling-start`, `--fuel-pen`, `--position-marks` where the match has them). Then
  `apply_look.py --profiles ... --event <event> --venue-detail arena` and
  `render_prep.py --thin-flight --merge-rigid --border 67`.
- **Third pass (22 December 2026):** `apply_look.py --refine refine_2026.json` adds readable hub tags, better covers,
  nets and panels, and per-event foam, carpet and light. Use it for new renders once the owner has accepted the look;
  for a new event fit its block first with `refine_fit.py --suggest` (README, "A third realism pass"). Leave it out to
  rebuild an older job to the byte. No whole match has been rendered with it yet.
- **Before paying for a whole match:** draw three stills of it and put them beside the broadcast at the same moments (the
  field view, both alliance views, the score bar). On 27 December that showed a rail across two events' alliance views and a
  score bar that jumped. A Houston job also wants `crowd_mute.py <job>`; the title and match label come from the broadcast
  with `broadcast_marks.py --words VIDEO JOB --out MARKS`.
- **Render:** `vast/realism_range.sh` in place of `start_parts.sh`, with `BAKU_VERSION=0.7.5` (it writes a private
  Baku configuration with `gpu_slots` and `max_gpu_sessions` equal to the worker count; never rely on 0.7.5's
  installed limit of three sessions, and never pass `"require_optix":true` or `--persist` under 0.7.5). Five workers
  on a 24 GB card; six fitted the Ontario scene of 19 December only. For a Championship layout build the scene with
  `"cache_visibility":true,"fuel_instances":true,"sample_floor_curves":true`: that halves the render.
- **Device proof:** every range's record must list `CYCLES:OPTIX` and `BLENDER_WORKBENCH:GPU`.
- **Pull:** `vast/realism_pull.py --host <alias> --webp` (add `--native` for early pulls under 0.7.5): lossless,
  about a third of the bytes. The host needs Python 3 with Pillow and WebP.
- **Finish:** `finish.py --strict --integer-raster`. Never mix labels from an older finish without
  `--integer-raster` with pictures from a newer one.
- **Shimmer fix (default since 22 December 2026, every camera):** `vast/realism_range.sh` asks for 16 samples in all three
  cameras and for the end cameras' robot IDs, and `finish.py` steadies every robot, moving or not. Pull with
  `realism_pull.py --view-ids`, or the end cameras cannot be steadied. `--no-follow-robots` turns the filter off.
  To redo only the field of an older match, follow "To redo only the field picture" in
  `experiments/synthetic/README.md`. Keep the raw end-view colour until the owner has accepted a match.
- **Modelled people (22 December 2026):** `apply_look.py --people-kit data/work/synth_20261212/people_kit` (used with
  `--refine`) replaces the tube figures with 29 Rocketbox bodies (MIT). The kit is not in the repo; the copy is on the NAS
  as `synthetic_20261212/people_kit_rocketbox.tar`. Keep its pictures at 512 px: 1024 px nearly filled a 24 GB card.
- **Faster scene and masks (22 December 2026, default):** build the scene with `"fuel_instances":true` and it also groups
  the people and keeps the number of drawn objects constant; `realism_range.sh` draws the end cameras' masks with
  Workbench and needs `vast/lens_masks.py` beside it on the machine. 240 frames went from 416 to 246 s. Build older
  scenes again (about 45 s). README, "Where the render time went".
- **Measured cost, whole matches (22 December 2026):** an Ontario match 59 to 87 minutes on an RTX 4090 with five workers, a Houston one 121 to
  130 minutes with four (five do not fit in 24 GB). About $0.60 and $1.05. Copying is 4 to 7 GB a match, 10 to 25 minutes; finishing and checks 15 to 40 minutes, one
  at a time. Unpacked, a match is 25 to 40 GB of pictures; packed on the NAS 5 to 10 GB.
- **Black balls:** after every range run `python3 scan_box.py jobs/<job> <tag> <first> <end> <parts>` on the machine (needs OpenCV there), draw the
  stretches it prints again with `FRESH_FIELD=1` and a margin of three frames, scan those, then stage them with `fuel_guard.py --replace`.
- **A new match of an event already built:** README, "All twelve matches again in the new look, and three new ones": turn the end cameras from matched
  points, reuse robot models by team, measured headings from the start, shooting windows from the match's own launches.
- **Shimmer check:** the finish log must say `robots steadied in all cameras`. A `WARNING: robots NOT steadied` means the end
  cameras' masks are missing: pull with `--view-ids`, and stage black-ball repairs with the current `fuel_guard.py`.
- **Measured by Codex on one RTX 4090:** Ontario about 41 to 44 min and $0.42 to $0.54 a match, Championship 44 min
  and $0.44 (was 111 min and $1.22).
- **What 22 matches on four rented RTX 4090 machines taught (28 December 2026, about $16.50 in all):**
  - Workers: five need a host with more than 40 GB of memory; with 31 GB use four, or three on a slower processor. Houston is always four.
  - Look at three stills of every match before the whole one: brightness of the field and end cameras beside the real frame, the hall's flags
    (`flags.py`; the first two corners of a picture are its top), end cameras lined up (`shift_box` in `refine_2026.json`).
  - An end camera that swings in the finished video may be right: the real one is sometimes turned by hand. Compare the same frames of the recording.
  - The real recording's clock can run a second or two off; ours follows the broadcast bar's own times.
- **Keep the pictures packed, finish anywhere:** `vast/keep_packed.py save` puts the lossless records straight on the NAS (5 GB for an Ontario match, 7 to 10 GB for
  Houston), `check` compares every file. Destroy the machine only after `check`. `keep_packed.py prepare` then writes the two small files that
  `vast/feed_packed.py` and `finish.py --strict --stream` need to finish the match on any computer that can read the NAS, with about 2 GB of its own disk.
  On the home PC's processor, shared with other jobs, that took about 14 minutes for an Ontario match.

### A match of another event (21 December 2026)

Twelve events were made in one night with per-event files: `robot_profiles_<event>.json` (six robots modelled on
that event's real robots) and `event_looks_<event>.json` (camera fits, venue, seating, fuel pen, hub returns). For a
new event write both, then follow "Building a match for another event" in `experiments/synthetic/README.md` (the
section "Twelve events in one night"): `build_job.py` with `--hopper-profiles`, `--fuel-pen`, `--hub-returns`,
`apply_look.py --profiles … --event … --settings …`, `render_prep.py --thin-flight --merge-rigid --border 67`. Pick
the alliance-camera truth exporter before rendering (`view_truth.py`, `district_alliance_truth.py` or
`alliance_truth.py`; `training_archive.py --views | --alliance-masks | --alliance`). To rebuild one of the twelve to
the byte, run `replay_2026.py --job <job>` in place of copying the render script. After any whole-match render, scan
every frame of the field video for black floor balls (a short run of frames with every floor ball black was found
in three of the twelve; `vis_tick` does not rule it out).

### A match of 2024 or 2025 (26 December 2026)

Another path from the one above: per-year code in `experiments/synthetic/y2024/` and `y2025/`, tools in `experiments/synthetic/past_seasons/`. Read "Whole matches of 2025 and 2024" in
`experiments/synthetic/README.md` first. In short, with `SYNTH_WORK` (work folder) and `SYNTH_TRACKS` (season tracks) set:

1. `past_seasons/path25.py <match>`, then `play25.py <match>` write the motion file; for 2025 run `y2025/coral25.py <motion> --out <motion with physics>`
   next (each robot's own way of scoring coral, see `y2025/MECHANISMS.md`; a new robot needs its entry in `scoring25.py`; up to two minutes); `y2025/clip25.py --motion … --out <folder>` the job (4 minutes; new, empty folder).
2. `test.sh DIR JOB "frames" 'EXTRA'` and `cmp.sh` draw stills beside the real frames; `crop.py` shows each robot beside the real one. Look for robots facing a quarter turn
   wrong and add the right heading with `newfront.py`. One front read by hand can pull a robot's whole path round with it: read one about every six seconds, then make the
   sheets again for **every** robot, before drawing the whole match. (On 26 December two matches had to be drawn twice for this.)
   `crop.py` cannot show a robot that is in the wrong place: compare whole end views as well, and run `places.py MATCH TRUTH FIRST SIM` (robots whose real bumper is not where the drawing has it).
3. `whole.sh HOST DIR JOB 3 N PCT EXTRA`, `fetch.sh`, `fin.sh`. PCT is 67 for the Ontario halls and 100 for Einstein, which also needs `"lens":"polynomial"`. 2025 needs `view_ranges` (end cameras
   that change) and `--late-from` for the finish. About 100 minutes on one RTX 4090 with an EPYC 9474F.

Give the job the field file that `clear_gap.py` made (`…_scene_gap.glb`): FIRST's clear sheets lie exactly on metal and flash black otherwise. Run `flicker.py` on every finished
video and look at the pictures it names.

`fetch.sh` counts field pictures; the end views are drawn after them, so a job is done only when the log ends with a date.
The credit on Vast is shared with other sessions: work out when it runs out for all machines together before starting a match.

## 5. Copy the pictures to the NAS, check, destroy

```bash
experiments/synthetic/vast/pull.sh <ssh alias> <job> <render name>      # e.g. render_match720
```

About 19,800 pictures (11 GB) go straight into `FRC Match Tracker Data/synthetic_20261212/<job>/<render name>/` on the
NAS in 8 streams, about 5 minutes. Do not list that folder while it is being written. The script also writes the
merged `timing.json` there (the finishing step needs it) and keeps the machine's checksum list under the job's
`vm_records/`. Compare every file's md5 on the NAS with that list. Only then destroy the machine, confirm
`vastai show instances` no longer lists it, and remove its `~/.ssh/config` block and `known_hosts` line.

Make `data/work/synth_20261212/<job>/<render name>` a link to the NAS folder so the Mac's disk does not fill.

`pull.sh` expects four parts. The six-part run of 18 December was pulled with the scripts kept beside its records,
not in the repo: `data/work/synth_20261212/batch24/scripts_wave3/` (`autopull.sh` fetches each finished pass as tar
pieces to the Mac's external disk, checks md5 per piece and per picture, unpacks, and `finalize.sh` merges the
parts' timing; `nas_tars.sh` then stores the tar pieces on the NAS). The NAS is slow with many small files, so tar
pieces are the stored form.

## 6. Finish (the home PC's processor; not the Mac since 28 December 2026)

```bash
J=data/work/synth_20261212/<job>
uv run python experiments/synthetic/finish.py --job $J --render <render name> --video --video-width 1280
uv run python experiments/synthetic/truth_pack.py --job $J --render <render name>
```

`final/` then holds `broadcast.mp4` (1920 x 1080), `broadcast_1280w.mp4`, `frames.mp4` (field view, 1920 x 540),
`frames_1280w.mp4`, `truth.json`, `positions_truth.json` and `scoring_truth.json`. `finish.py` stops if
`timing.json` is missing; a line saying field tags were redrawn 0 times means something is wrong.

## 7. Check

```bash
uv run python experiments/synthetic/bar_check.py --job $J --video $J/<render name>/final/broadcast.mp4 --step 10
```

Every score, clock, fuel and shift cell and every team number should read right (495 of 495 frames on the
championship match). Also look at a few frames spread over the match and compare the bar with `scoring_truth.json`.
Say what was not checked: the hub views still give no bumper reads, and `score.py` has not been run on a whole match.

## 8. Publish and write up

1. Upload the four videos to the public share bucket and check each link answers with the file's size:
   `wrangler r2 object put frc-share-clips/sim_<match>_r<n>_broadcast_1080p.mp4 --file <path> --content-type video/mp4 --remote`
   (names and rules are at the top of `experiments/synthetic/VIDEOS.md`; never reuse a name; run it from outside
   `hosting/`; do not name a zsh loop variable `path`).
2. Add a row for each at the top of its table in `VIDEOS.md`, then `uv run python experiments/synthetic/videos_html.py`
   to rewrite the list on the explainer page.
3. Add what was rendered, measured and not checked to `experiments/synthetic/README.md` and to
   `experiments/synthetic/explainer.html`, and republish the explainer artifact (it is public: scan the page for host
   names, addresses, emails and paths first).
4. Commit only the files under `experiments/synthetic/` that changed, with a conventional commit message, and push.

To hand a match to someone testing an analysis against it, give them the video and the two truth files and nothing
else.
