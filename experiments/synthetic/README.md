# Simulated match video with exact truth: findings

**Videos:** every finished simulated video is on the public share bucket; the running list with links is [VIDEOS.md](VIDEOS.md).
**Downloads for others:** exact data, training packages with masks, bumper pictures and the modelled people are listed in [DATA.md](DATA.md).

**Settings** (environment variables, the same names as in the rest of the repository):

| Variable | Names | Default |
|---|---|---|
| `FRC_SHARE_DIR` | the folder that holds `FRC Match Tracker Data` (FIRST's files under `field_assets_2026`, archives) and `FRC <year> Match Videos` | `~/nas/Backup` |
| `FVS_PC` | the Linux PC with the graphics card, as in the ssh settings, for `render_on_pc.sh` and `render_clip_on_pc.sh` | `frc-pc` |

Without FIRST's files `build_job.py` prints "plain stand-ins" and draws the signs without the logos.


Status as of 12 Dec 2026: **two rounds complete** (the second, the field rebuilt to the official drawings and the
autonomous period of a match rendered, is section 8). Blender renders were run on the Linux PC's graphics card through
Baku (a headless Blender 5.3 for agents, suggested by the owner) and scored with the project's own stages on the Mac.
Sections say what was measured and what was not.

All checks here were made by a Claude agent; none is person-checked.

A shorter illustrated explainer is `explainer.html` in this folder, published as a private Claude artifact.

## The short answer

- **Blender can make the video, and fast enough.** Through Baku, the 703-object Waterloo scene builds in 0.12 s and
  EEVEE renders it on the PC's AMD card in 1.2 s per frame (3.5 megapixels, 16 samples, motion blur), plus 0.1 s for a
  flat-colour pass that gives the exact truth boxes. 24 stills took 33 s in all. That is about 2 hours of PC time for
  a whole 4,800-frame match, or about 1 hour at 4 samples (estimated from the stills, not run).
- **Cycles now runs on the PC's graphics card** (second round, section 8): AMD's HIP runtime unpacked in the home
  folder plus stock Blender 4.5.9. One 3.5 megapixel frame takes 8.9 s at 64 samples on the card; on the processor a
  16-sample frame took 14.1 s. EEVEE stays about 4 to 7 times faster per frame. Baku's own Blender cannot use the card for Cycles.
- **Lighting is what the detector needed first.** The live detector found 2 of 143 flat-shaded box robots, and 66 of
  140 of the same box robots once Blender lit them (recall 0.471, no false alarms). Real robot pictures pasted at known
  positions were found 137 of 144 times, so the rest of the gap is the robots' shape and detail.
- **Testing the camera fit on simulated frames works.** On the Blender frames the project's automatic first fit, with
  no hand picks, landed 1.3 ft from the true camera with floor positions off by at most 0.15 ft (median 0.06 ft). On
  the flat stand-in frames the same fit reported a good 0.32 px residual while sitting 5.3 ft from the true camera, so
  a low residual alone does not prove a good fit. No real video can show that, because the true camera is never known.
- **A whole match renders in 75 minutes** on the home PC (Cycles on the card, 0.88 s a frame with the mask, section 8,
  "Render speed"), and in 66 minutes on a rented RTX 4090 with the new robots and surroundings (0.75 s a frame).
  The whole broadcast frame (field view, mask, both hub views, moving people) took 2 h 55 min on a rented RTX 4080
  (2.1 s a frame for the four pictures) and cost $0.99 with setup and the copy back.
- **Not measured:** any score on the current scene (FIRST's CAD, photo-library robots); detector results at fewer samples; bumper-number reading
  on rendered numbers; the launch finder on rendered balls; whether a detector trained on simulated frames finds real
  robots; EEVEE in stock Blender; Baku on the Mac.

![Blender frame with the detector's boxes](images/baku_eevee_check.jpg)

*Blender (EEVEE through Baku) through the fitted Waterloo camera. White boxes are the truth, coloured boxes are what
the live detector found.*

## What was built

| File | What it does |
|---|---|
| `synth_camera.py` | Converts the pipeline's fitted fisheye camera into something a renderer can produce: a plain perspective render plus an exact warp, or Cycles' polynomial fisheye settings |
| `build_job.py` | Builds a render job: the REBUILT field, the fitted camera of a real event, six robots driven by a real match's exported tracks, floor fuel, balls in flight from its detected launches, and the 3D truth |
| `field_model.py` | The field as drawn: every element built to the game manual and field drawings (see section 8), plus the first bare surroundings |
| `venue.py` | What stands around the field: floor, scoring table, chairs, barriers, boards, stands and people, laid out for two events from their real pictures; also draws a flat preview through the fitted camera (section 8, the surroundings) |
| `people.py` | The figures the venue places: standing, walking and seated people, referees, drive teams (second version, 13 Dec); `--out` draws a line-up flat-shaded |
| `hub_cams.py` | The broadcast's two bottom views: a wide-angle camera by each alliance wall, fitted to a real frame |
| `broadcast.py` | Puts the whole 1920 x 1080 frame together: field view, the two hub views in their borders, the title and score bars |
| `robot_kit.py` | Robots built from parts to look like the real teams' robots, one profile per team written from the robot photo library; second version with drive base, mechanisms, hoppers and heaped fuel; also draws a robot flat-shaded without a render (section 8) |
| `robot_compare.py` | Puts each simulated robot beside library photos of the same team, to judge the likeness by eye |
| `ride_sim.py`, `contact_sim.py` | How robots ride over the bumps, and how they press against structures and each other instead of passing through |
| `field_art.py` | Makes the printed graphics (tower wall, hub side panels, sponsor band) from FIRST's logo pack and field photos, into the job's own folder; FIRST's files are not in the repo |
| `step_to_glb.py` | Converts FIRST's field CAD (STEP) to a mesh file the renderer can load; needs its own Python environment (section 8) |
| `fuel_sim.py` | Simple top-down physics for the floor fuel: robots push, scatter and collect it. Invented, for looks and exact truth |
| `shot_sim.py` | Launched fuel as balls with mass: flight with air drag, bounces, the hub's funnel and net, the trip through the hub and out onto the carpet, where `fuel_sim.py` takes over |
| `overlay_check.py` | Draws the field model as a wireframe over a real picture from the same camera, to check the model against the real field |
| `blender_render.py` | Draws the job in Blender, headless (Cycles or EEVEE; full scene or robots-only for laying over a real picture). **Untested** |
| `baku_render.js` | The same renderer for Baku, which is scripted in JavaScript instead of Python. **This is the one that was run** |
| `cv_render.py` | Stand-in renderer: the same job drawn with OpenCV and a depth buffer. One light, no shadows, no motion blur |
| `finish.py` | Warps the render to the broadcast lens, adds optional blur, noise and JPEG artefacts, writes the 2D truth and an H.264 clip |
| `score.py` | Runs the project's own tag decoder, automatic camera fit and robot detector on the frames and scores them against the truth |
| `cad_cull.py` | Leaves out of the CAD the parts the event's camera never sees, found by rendering every part in its own colour (`baku_render.js` with `cad_probe`). Written, not run (section 8, render speed) |
| `explainer.html` | The short illustrated explainer of all this, published as a Claude artifact with two pictures from `images/` |
| `render_diff.py` | Measures how far two renders of the same frames are apart, pictures and ID masks, to check a speed-up has not changed them |
| `pdf_read.swift` | Reads a PDF on the Mac with macOS's own PDF engine (text search, page to PNG); nothing to install |
| `baku_hip.diff` | The change to Baku's own build scripts that turns on Cycles for AMD cards (section 8). GPL-3.0-or-later like Baku, not MIT |
| `render_on_pc.sh`, `render_clip_on_pc.sh` | Send a job to the PC, render it there with Baku (stills, or a whole clip as a background service), bring the frames back and finish them |
| `sprite_test.py` | Control: real robot crops pasted at known positions on the real empty-field picture |

The pipeline package is imported read-only. Bulky outputs are in `data/work/synth_20261212/` (about 520 MB).

![Real pre-match picture, Waterloo](images/real_prematch_median.jpg)

*Real: the Waterloo field camera (median of the first seconds of qualification 22).*

![Stand-in render through the same fitted camera](images/standin_full.jpg)

*Simulated: the stand-in renderer through the same fitted camera. Robot positions are qualification 22's tracks at
one moment; headings, robot shapes and floor balls are invented.*

## 1. Feasibility and tooling

- Blender was not on the Mac. Two copies are in the PC's home folder: stock Blender 4.5.9 LTS (378 MB download,
  1.2 GB unpacked, in `~/frc-synth/tools/`) and **Baku 0.5.1** (https://anoma.ly/baku/, GPL-3.0-or-later, no account;
  302 MB download from its signed release, 963 MB unpacked in `~/.local/share/baku`, command `~/.local/bin/ba`).
  Neither needed admin rights.
- **Baku is what was used.** It is Blender 5.3 built as a library with a command-line tool made for agents: one warm
  Blender per named session, scenes edited in JavaScript with Blender's own data names, a failed script rolled back,
  and render commands that return timings and brightness figures. The port of the Python script ran after three small
  fixes (the script has to be fed on standard input or live in the job folder; EEVEE takes no device setting; exposure).
  Its error messages named each fix.
- Limits seen with Baku: it has no Python, so anything written for stock Blender has to be ported; the warm session
  ends when the SSH connection that started it closes, so each run builds the scene again (0.12 s here) or would have
  to run under `systemd-run`; its notes say Linux GPU rendering needs an NVIDIA driver, which is true for Cycles but
  not for EEVEE, which ran on the AMD card through Vulkan.
- `blender_render.py` for stock Blender has still not been run. Stock Blender was only asked which Cycles devices it
  sees (none in the first round; the AMD card since the HIP runtime was added, section 8).
- A whole simulated frame can be produced from a script with no Blender at all: the stand-in renderer does it in
  0.33 to 0.36 s per frame on one Mac core. That is about 29 minutes for a 4,800-frame match on one core.
- FIRST's field CAD was not downloaded and its licence terms were not checked. The field here is built from the
  dimensions already in `field_geometry.py`.

## 2. Matching the real camera

Measured, for all 13 stored camera fits (12 distinct cameras):

- **Perspective render plus warp is exact.** Round-trip error of the conversion is under 0.00001 px for every fit.
  The render has to be bigger than the 1920x540 result: 3.3 to 6.8 megapixels against 1.04, because the warp needs
  spare pixels and the lens centre is not the picture centre. An off-centre render would cut that by about a
  quarter; not done yet.
- **Cycles' polynomial fisheye lens** can follow 7 of the 12 cameras to within 0.25 px and two more within 0.8 px,
  but misses by 6 to 8 px on the three widest (Scarborough, Windsor Essex, and the qm27/qm31 camera). This is a fit of the
  numbers only; it has not been rendered. The warp route works for all of them in any engine, so the polynomial lens
  is not needed.
- Three stored fits have lens terms that stop making sense before the picture corners (the field never reaches
  them). The conversion handles this; 2.9% of the Scarborough picture has no valid ray.
- **End-to-end check:** tags decoded from the simulated frames by the pipeline's own decoder sit a median 0.35 to
  0.46 px (worst 1.05 px) from where the true camera puts them. The same check on the real picture against its own
  fit gives a median 0.44 px. Three or four hub tags decode in simulated frames; the real Waterloo fit also used three.

**Engine.** EEVEE on the graphics card is the practical choice on the PC: 1.2 s per frame against 14.1 s for Cycles
on the processor (one frame measured). The end-to-end lens check on the EEVEE frames gives a median 0.41 px (worst
0.92 px), four hub tags decoded, the same as the stand-in. The polynomial lens was not rendered: it is Cycles-only,
and the warp route is exact.

## 3. Scene

What the job contains now: carpet, centre and starting lines, guardrails, alliance walls, hubs with funnel, bumps,
trenches, towers, depots, all 32 tags at their published positions, about 380 floor balls, six robots (bumper ring in
alliance colour, team number on four sides, a per-team random body, a few balls in the hopper), balls in flight, a
plain arena with a scoring table and a noisy back wall, nine ceiling lights. 703 objects.

What matters for the gap to real video, as far as measured:

| Factor | Evidence |
|---|---|
| Robot appearance | Decides the detector result: 0.014 to 0.084 recall for box robots, 0.951 for real robot crops |
| Background | Little effect on the detector: box robots over the real background still 0.084 |
| Field edges and rails | Matter for the camera fit: its line tracer collected 18 samples on the simulated far rail and 7 on the centre line against 85 on the near rail (165 in all; the real Waterloo fit had 234), so rail and line contrast needs to look more like the real thing |
| Lighting and shading | Large effect on the detector: the same box robots go from 0.014 recall flat-shaded to 0.471 lit by Blender. Also helps the camera fit: 196 line samples against 165 |
| Shadows | EEVEE's shadow buffer overflowed (about 6,100 of 4,096 pages with nine lights and 700 objects), so some shadows may be missing. Not fixed |
| Motion blur | On in every Blender frame; costs no measurable time in EEVEE. Its effect on the detector was not separated out |
| Video compression | Not measured on Blender frames |

![Box robots over the real picture: none found](images/standin_over_real_check.jpg)

*Box robots laid over the real picture (white boxes are the truth). The detector marked none of them in this frame.*

![Blender box robots over the real picture](images/baku_eevee_over_real_check.jpg)

*The same box robots lit by Blender and laid over the real empty-field picture: 61 of 140 found.*

![Real robot crops pasted at known positions: found](images/cut_paste_check.jpg)

*Real robot crops pasted at truth positions. Coloured boxes are the detector's.*

A new game's field at kickoff: the pipeline needs a new `field_geometry.py` anyway (dimensions from the manual and
drawings). On top of that, `field_scene()` in `build_job.py` is about 60 lines that turn those dimensions into boxes.
My estimate is half a day to a day of agent work once the drawings are out, not measured. The cameras do not need
to wait for a broadcast: the fitted 2026 cameras can be reused, since the same venues tend to mount the camera in
the same place.

## 4. Motion and truth

Measured: a 10-second clip (300 frames at 30 fps, frames 3600 to 3899 of Waterloo qualification 22) was built from
the exported tracks in `data/dashboard/`, with 69 ball flights drawn as arcs between each detected launch's fitted
launch and landing points. Robot speeds in the clip: median 1.7 ft/s, top 7.9 ft/s.

Truth written per frame (`truth.json` beside the frames):

- per robot: slot, team, alliance, field position, heading, speed, bumper point in pixels (the detector's own label
  definition), box around the whole robot, box around the visible pixels, visible share;
- per flying ball: position in the field and in pixels, launch and end frame, launcher slot, target;
- floor ball positions, the true camera, the launch list, and the real match's score-bar count timeline.

Limits: headings are invented (robots face the way they drive). Flights reuse the real match's detected launches, so
the simulated match has only the launches the software saw. Floor balls do not move and robots do not pick them up.
The score bar and the two hub close-up views (bottom half of the broadcast frame) were not simulated in this round;
they are now (section 8, "The whole broadcast frame").

![One frame of the clip](images/clip_frame_150.jpg)

*Frame 150 of the clip, after blur, noise and a JPEG round trip.*

## 5. Cost

| What | Measured |
|---|---|
| Stand-in renderer, Mac, one core | 0.33 to 0.36 s per frame; about 29 min per 4,800-frame match |
| Warp, truth and JPEG step | 0.15 s per frame |
| Project's automatic camera fit on simulated frames | 52 s without picks, 23 s with |
| Detector on the Mac | 0.15 to 0.24 s per frame |
| Baku scene build, PC | 0.12 s for 703 objects and 615 keys |
| EEVEE on the PC's AMD card, 3158x1096, motion blur | 0.42 s per frame at 4 samples, 0.68 s at 8, 1.21 s at 16 (first frame 3.7 s while shaders compile) |
| Truth pass (flat colours), same size | 0.11 s per frame |
| Cycles on the PC's processor, 16 samples | 14.1 s (one frame) |
| Blender on the Mac | **not measured** (not installed there) |

Estimated from those, not run: a 4,800-frame match at 16 samples is about 97 min of rendering, 9 min of truth pass
and 12 min of warping, close to 2 hours; at 4 samples about 55 minutes. A 10-second clip is 6 to 7 minutes. The
render is 3.5 megapixels for a 1.04-megapixel result; an off-centre render would cut about a quarter. Frames are
2.1 MB each as PNG pairs, so a full match would be about 10 GB before warping: warp and encode on the PC, or write to
the NAS.

## 6. Usefulness, measured

24 still frames spread over Waterloo qualification 22, 143 or 144 robots in view. Detector: the live version 3
weights at confidence 0.3 with the project's own matching rule.

| Frames | Robots found | Recall | Precision | Bumper point error on the floor |
|---|---|---|---|---|
| Stand-in, fully simulated | 2 of 143 | 0.014 | 2 of 2 | too few to say |
| Stand-in box robots over the real picture | 12 of 143 | 0.084 | 12 of 62 | median 0.52 ft |
| **Blender (EEVEE), fully simulated** | **66 of 140** | **0.471** | 66 of 66 | median 0.77 ft |
| **Blender box robots over the real empty-field picture** | **61 of 140** | **0.436** | 61 of 65 | median 0.61 ft |
| Real robot crops pasted on the real picture | 137 of 144 | 0.951 | 0.958 | median 0.22 ft |
| For comparison, real frames (from the project docs) | | 0.963 at training venues, 0.832 at unseen venues | 0.957, 0.856 | |

The 50 false alarms in the second row all sit at three fixed spots where real robots stand in the real pre-match
background picture; they are not errors. The Blender rows count 140 robots because each renderer's own truth pass
decides which robots are in view. The detector's bumper point sits a median 10 px from the truth on box robots, so
position error is worse than on real crops. The pasted crops come from the same match and Waterloo is a training venue, so the third row shows that
placement and compositing work, not that the detector handles new robots.

Camera fit (the pipeline's `build_auto` then `field.run`, unchanged):

| Run | Residual | Camera position error | Floor error, median / worst |
|---|---|---|---|
| Tags and traced lines only | 0.32 px | 5.3 ft | 0.24 ft / 0.98 ft |
| Plus six simulated hand picks (1.5 px noise) | 0.65 px | 1.1 ft | 0.07 ft / 0.11 ft |
| **Blender frames**, tags and traced lines only | 0.16 px | 1.3 ft | 0.06 ft / 0.15 ft |
| **Blender frames**, plus six simulated hand picks | 0.29 px | 1.3 ft | 0.06 ft / 0.16 ft |

The first two rows are the flat stand-in frames.

Verdict:

- **For testing the field model and camera fit:** yes, now. This needs only the field, tags and a camera.
- **For testing the detector:** partly. Box robots under Blender lighting are found about half the time, against
  0.95 for real crops. Better robot models or pasted real crops are needed before detector numbers mean anything.
- **For the tracker, fuel split and identity logic,** which sit after the detector: either realistic robots or
  detections made straight from the truth; not tried.
- **For training:** not measured.

## 7. Alternatives

- **Cut-and-paste of real robot crops over a real empty-field picture.** Measured above: the detector treats it as
  real. Positions, teams and boxes are exact. It needs robot pictures, which exist for 2026 and not for a new game
  before its first event.
- **Truth-level simulation, no pictures.** Write `detections.csv`, bumper reads and the score-bar file straight from a
  scenario, with misses and noise added, and feed the tracker and fuel stages. The cheapest way to test everything
  after the detector. Not tried.
- **The three.js replay** already has a fuller field model and robot models than this stand-in, and runs in a
  browser. It would need a headless browser to save frames and the same warp. Its robots are also generic, so the
  detector result is unlikely to differ. It belongs to another session and was not touched.
- **A game engine** adds physics (balls, collisions) at the cost of a new toolchain. Nothing measured here needs it.

## 8. Second round: the field rebuilt to the drawings, and the autonomous period of a match

Asked for by the owner on 12 Dec 2026: make the field as accurate as possible from the official material, and render
the autonomous period of a match.

### What the field is built from

A research agent read the official documents and wrote the numbers, each with its drawing sheet or manual section,
to `data/work/synth_20261212/field_research/FIELD_REFERENCE.md` (git-ignored, 17 sections). Read: the 2026 game
manual, the field dimension drawings (all 31 pages), the game-specific drawing package (196 pages, text; the trench
sheets as pictures), the evergreen package, the welded-field acceptance checklist, the field manual and the tag
guide. The field tour videos were not watched. Real appearance came from this project's own Waterloo broadcast frames.

FIRST's field CAD (a 34 MB STEP file) and official photo album (1.3 GB, 119 photos) were downloaded later the same
day at the owner's request, to the NAS at `Backup/FRC Match Tracker Data/field_assets_2026/` with a `SOURCE.txt`
giving the links, checksums and terms (no licence is shown beside the links, FIRST's site terms allow personal,
non-commercial use, and the drawings are marked proprietary, so they stay private and out of the repo). A Claude agent
looked through 36 of the photos after the model was built. They agree with the model's shapes: trench base, arm and
tag mount, fixed and hinged arms, ridge bumps, hub body, funnel and net, tower, depot, outpost and wall. They differ
in appearance only, and the model was not changed for these:

- The hub roof is white translucent panels lit from inside in the alliance colour, not solid red or blue.
- The "REBUILT" graphics on the hub and tower wall are a bright teal; the broadcast shows them greyer, and the model
  follows the broadcast.
- The fuel is a deeper orange-yellow under studio light than in the broadcast.
- One photo shows a depot holding more than the 24 fuel the manual gives.
- The guardrail's top member is a round tube; the model uses square bars.

The CAD file has not been opened: Blender cannot read STEP files without a converter, which is not installed.

`field_model.py` now builds, with the source noted beside each number:

| Element | Built as | Not from a printed number |
|---|---|---|
| Carpet | Two grey rolls, 360 x 888 in, black taped seam down the field, white centre line, alliance-colour starting lines, the two black fuel staging lines | Carpet colour (matched to the picture) |
| Guardrail | 20 in, clear panels in aluminium rails, posts and outside feet | Post spacing (about 72 in, scaled off the drawing) |
| Alliance wall | 36.8 in diamond plate, 42 in clear sheet, sponsor band, shelf, team signs and lights | Station widths, sign size |
| Hub | 47 in square body to 49.75 in; faces toward the guardrails black with the teal graphic, the other two clear under a black tag band; white exit ramp inside; roof; six clear funnel panels to the hexagonal rim at 72 in; light bars; net to 120.36 in on slanted poles | Roof rise and flat-top size; roof drawn alliance-coloured as at Waterloo (the drawings show light panels) |
| Bump | Ridge of two 15 degree ramps, 73 x 44.4 in, 6.56 in peak, 0.61 in lip | |
| Trench | Steel base 47 x 12 in with sloped ends, about 22 in tall; one tube arm lying on it and reaching over the 50.34 x 22.25 in opening to a levelling foot at the guardrail; grey tag mount with the two tags back to back. Fixed arm (6 x 4 in, black brackets) on the scoring-table side, hinged arm (4 x 4 in) on the other | Length of the base's top; how the 70.8 in fixed arm sits in the 65.65 in width |
| Tower | Black base plate, two uprights, three rungs at 27, 45 and 63 in (47 in long), supports, black tower wall with the teal graphic | Upright distance from the wall is the pipeline's value |
| Depot | U frame of 3 x 1 in tube, open to the wall, 24 fuel | |
| Outpost | Clear wall with the corral opening (bottom 1.88 in) and chute opening (bottom 28.13 in), 15 degree chute holding 24 fuel, low clear corral outside | Chute length |
| Tags | All 32 at their published positions, on white panels | |
| Fuel | 12 x 30 block in the neutral zone split by the divider gap along the seam (360), 24 per depot, 24 per chute | The manual allows 360 to 408 and says the block is not a perfect grid |
| Surroundings (Waterloo) | Wooden floor, mats, scoring table, back wall, cable covers, a referee display by each near trench | All estimated from the picture |

**Check against the real field.** `overlay_check.py` draws the model's edges through the fitted camera onto the real
Waterloo picture. Hub bodies, tags, tower uprights, rungs, base plates, bumps, trench bases and depots sit on the
real ones (checked by eye by a Claude agent; no number was computed).

![Model edges over the real picture](images/field_v3_overlay.jpg)

*Green: the model's edges drawn through the fitted camera over the real Waterloo picture.*

### The autonomous period of Waterloo qualification 22

Source frames 278 to 879 (20.03 s, 602 frames at 30 fps). Robots follow the match's exported tracks; flights are its
detected launches.

| Measure | Result |
|---|---|
| Scene | 973 objects, 77 ball flights, 408 floor fuel at the start |
| Render | EEVEE through Baku on the PC's graphics card, 3.5 megapixels, 16 samples, motion blur, plus the truth pass |
| Render time | 854 s for 602 frames: 1.42 s per frame all in, 14.2 minutes for 20 s of match |
| Lens check | 3 tags decoded (2, 11, 24); corners a median 0.38 px from the truth, worst 1.31 px |
| Camera fit, no hand picks | 0.62 ft from the true camera; floor error median 0.05 ft, worst 0.12 ft; 131 line samples |
| Live detector at confidence 0.3 | 2,035 of 3,491 robot appearances found (recall 0.583), 119 false alarms (precision 0.945); bumper point a median 0.69 ft off on the floor |
| Floor fuel | 309 of 408 balls moved; 53 collected by the end (15 by one red robot, 38 by one blue) |

One run of a Baku script may hold at most 2,000,000 live script objects, which this scene reaches after 286 frames.
`render_clip_on_pc.sh` therefore renders in runs of 100 frames inside one background service on the PC, and can
resume. The video is `data/work/synth_20261212/auto1/render_full/final/frames.mp4`; simulated above real, frame for
frame, is `data/work/synth_20261212/auto1/auto_qm22_sim_over_real.mp4` (both git-ignored).

Detector recall on these box robots was 0.746 for blue and 0.415 for red. Only 3 of the tags in view decode, against
the 0.41 px median of the first round's stills, where more decoded; why fewer decode on the new hub was not looked
into.

![Simulated above real, 10 s into the autonomous period](images/auto_sim_vs_real.jpg)

*Top: simulated. Bottom: the real broadcast at the same moment (source frame 578).*

**Floor fuel now moves** (`fuel_sim.py`). Each ball is a disc on a flat floor: robots' bumper outlines push it, balls
bounce off each other, the rails, walls and hubs, and roll to a stop. A ball met by the leading side of a moving robot
is collected with a 45% chance. The exact position of every ball in every frame is saved (`floor_fuel.npz`). This is
invented physics tuned by eye: bumps and trenches do not stop a ball, scored fuel does not come back out of the hub,
and the simulated block breaks up less than the real one did.

**Fuel on the bumps (19 December 2026, the default from then on).** Up to then a floor ball's centre always sat one
radius above the carpet, also on a bump, so a ball resting on or crossing a bump was drawn sunk into it, by up to the
whole 6.56 in peak: 71,787 ball-frames of `ham_qm47_v3` and 68,090 of `dal_qm45_v4` (median 3.0 and 3.9 in deep). Now
`field_model.py` holds one bump surface (`bump_surface`, `bump_ramp`, and `ball_rest_height` for the centre of a ball
lying on it, including the ridge, the 0.61 in lip and the bump's ends); `ride_sim.py` uses the same numbers for the
robots, and differs only in rounding the lip for a tyre. `fuel_sim.py` rolls a ball over that surface: it is pushed
down the 15 degree faces (5/7 g sin 15 for a rolling ball), cannot rest on a face or balance on the ridge, loses
speed at the lip, and needs about 7 ft/s to get over a bump from the carpet; slower balls climb and roll back.
`shot_sim.py` bounces landing balls off the faces with the faces' normal and hands a ball to `fuel_sim.py` when it lies
on a face. The ball tracks in `job.json`, `truth3d.json` and `floor_fuel.npz` now carry the centre's height.
`build_job.py --fuel-floor flat` gives the old behaviour back byte for byte (checked on the Daly job, every file);
`--fuel-seed` re-deals only the fuel's chance (collection draws), a yardstick for how much scoring moves by chance.
`ball_cut_check.py` measures every drawn ball against the bump, robots' bumpers and the field CAD. Notes, numbers and
before/after pictures: `data/work/synth_20261212/bump_balls_20261219/NOTES.md`.

**Fuel against the field's other parts (19 December 2026, `--fuel-floor field`, the default from then on).** The CAD
check then found balls drawn inside the trench bases (a closed sheet-metal box on the carpet, 12 in wide, its roof 8.5
to 19.8 in high; the bump's frame runs under it), the depots (a U of 3 x 1 in tube, top 1.12 in) and the tower base
plates (0.20 in plate, 0.275 in rims and angle flanges, the uprights with their gussets). `field_model.py` now holds
those parts as measured from FIRST's CAD (`trench_bases`, `ball_steps`, `ball_walls`, `flight_solids`,
`FieldSurface`); `contact_sim.py` takes its trench-base rectangles from there too, so robots are unchanged. A floor ball
stops against a trench base, an upright, the tower's lower plastic and the outpost panel; it rolls onto a depot tube
or the tower plate only if fast enough (a 1.12 in step keeps 73 % of the speed, about 3 ft/s is needed to climb it;
the 0.2 in plate needs about 1.5 ft/s), rests on them at the right height, and rolls back off a tube's edge. Flights
bounce off the trench base's sloped roof, its riser, arm and tag mount, and the tower uprights. A ball resting
against a hub's side is now handed to the floor (before it could stay a flight there for good). `--fuel-floor bumps`
rebuilds a job made between the two changes byte for byte, `--fuel-floor flat` one made before both; `job.json` and
`truth3d.json` record the mode as `fuel_floor`.

### Cycles on the PC's AMD card: working

Asked for by the owner. AMD's HIP runtime now sits in the PC's home folder and stock Blender 4.5.9 uses it. No
container, no sudo and no system change; it lives in the home folder, which restarts and SteamOS updates leave alone
(a future SteamOS graphics driver could still stop it working; not tested across an update).

- **What was installed:** AMD's ROCm 10.2.0 no-root package for this card family,
  `therock-dist-linux-gfx120X-all-10.2.0.tar.gz` from `stable.repo.amd.com/rocm/core/tarball/` (2.79 GB download,
  11 GB unpacked in `~/frc-synth/tools/rocm-10.2.0`; MIT-style licence files inside). It contains HIP 7.17, which is
  the `libamdhip64.so.7` Blender 4.5.9 asks for. The download was deleted after unpacking.
- **How it is used:** `. ~/frc-synth/tools/hip_env.sh` sets the library path, then run
  `~/frc-synth/tools/blender-4.5.9-linux-x64/blender`. Blender lists "AMD Radeon RX 9070 XT (HIP)" and has a
  ready-made kernel for it, so nothing is compiled.
- **Baku as released cannot use it:** its Blender 5.3 library is built with AMD support switched off. A rebuilt
  library can; see "Baku rebuilt with AMD support" below.

Measured, one frame of the autonomous clip (the scene Baku saved, opened in Blender 4.5.9; 3.5 megapixels, motion
blur, denoised):

| Renderer | Time per frame |
|---|---|
| EEVEE on the card (Baku), 16 samples | 1.2 s |
| Cycles on the card, 16 samples | 5.0 s (first frame, includes loading) |
| Cycles on the card, 64 samples | 8.9 s: 5.3 s tracing on the card, 3.3 s denoising on the processor |
| Cycles on the card, 256 samples | 24.6 s |
| Cycles on the processor, 16 samples (first round, older scene) | 14.1 s |

Blender's default test scene at 1920 x 1080 and 64 samples takes 0.38 s on the card.

![Cycles on the card above EEVEE](images/cycles_hip_vs_eevee.jpg)

*Top: Cycles on the AMD card (64 samples, before the lens warp). Bottom: EEVEE, same moment. In the Cycles test all
ball flights show at once, because per-frame hiding is done by the Baku renderer and was not repeated in the test.*

#### Baku rebuilt with AMD support

*Superseded on 14 December: Baku 0.6 ships Cycles HIP, and the released 0.6.1 with AMD's runtime on its path
(`~/frc-synth/tools/ba-amd`) now does this job on the PC. See "Baku 0.6.1" below. What follows is the record of the
rebuild.*

Asked for by the owner, ahead of raising it with Baku's authors. Baku's 0.5.1 release source was rebuilt on the PC
with one setting changed (`-DWITH_CYCLES_DEVICE_HIP=OFF` to `ON` in its `tools/build-blender.sh`), and the 19 AMD
kernel files (21 MB) were copied in from the official Blender 5.3.0 package, the way Baku's script already copies the
NVIDIA ones. The whole change is `baku_hip.diff` in this folder (written against Baku's `dev` branch; it changes
Baku's files, so it is under Baku's licence, GPL-3.0-or-later).

- **How it was built:** in the Rocky Linux 8 container Baku's own release workflow uses (SteamOS has no compiler),
  run with podman as the ordinary user, everything under `~/frc-synth/baku-build`. 19 minutes in all on the PC: 6
  fetching tools and sources, 13 compiling with 10 jobs.
- **How it is used:** `~/frc-synth/tools/ba-hip` is the released `ba` command running on the rebuilt library with
  AMD's runtime on its path; it takes the same arguments as `ba`. The installed Baku is untouched.
- **Result:** `render.frame` with device GPU reports device `HIP`, and `baku_render.js` runs unchanged, so ball
  flights and fuel pickup are right (unlike the stock-Blender test above).

| Renderer (same two or three frames of the autonomous clip) | Time per frame |
|---|---|
| Cycles on the card through rebuilt Baku, 16 samples | 5.0 s |
| Cycles on the card through rebuilt Baku, 64 samples | 9.1 s |
| Cycles on the processor through rebuilt Baku, 16 samples | 15.3 s |
| EEVEE on the card through rebuilt Baku, 16 samples | 1.2 s (unchanged) |

![Cycles on the AMD card through the rebuilt Baku](images/baku_hip_cycles.jpg)

*Frame 300 of the autonomous clip, Cycles at 64 samples through the rebuilt Baku, before the lens warp.*

The card's picture and the processor's picture of the same frame at 16 samples match (mean difference 0.04 of 255;
0.013% of pixels differ by more than 16 levels; compared by Claude). `baku_hip.diff` keeps the setting off for
Baku's macOS build; the build here flipped it in place, which gives the same Linux build.

**The whole autonomous clip in Cycles.** Asked for by the owner. 602 frames at 16 samples through the rebuilt Baku
took 19 min 50 s on the card (2.0 s a frame: 1.7 s picture, 0.2 s ID pass). The first attempt ran at 5.0 s a frame
because Cycles' denoiser was running on the processor (3.3 s of each frame); the setting `denoising_use_gpu` moves it
onto the card, and a frame denoised either way differs by at most 1 level of 255. `baku_render.js` takes such settings
as `"cycles": {"denoising_use_gpu": true}`, and `render_clip_on_pc.sh` picks the rebuilt Baku with `BA_ON_PC`. The
denoiser's faster modes saved only 0.1 s more. What is left is ray tracing (about 1.3 s), which scales with pixels
times samples: rendering at 70% size or 8 samples would each roughly halve it (estimated, not run).

Scores for the Cycles clip beside the EEVEE clip of the same job (same checks, made by Claude):

| Check | EEVEE clip | Cycles clip |
|---|---|---|
| Tags decoded for the lens check | 3 (2, 11, 24) | 4 (2, 11, 21, 24) |
| Tag corner error | median 0.38 px, max 1.31 px | median 0.51 px, max 1.09 px |
| Camera fit without picks: distance from the true camera | 0.62 ft | 4.25 ft |
| Camera fit: floor error | median 0.052 ft, max 0.122 ft | median 0.104 ft, max 0.234 ft |
| Camera fit: line samples used | 131 | 237 |
| Detector recall (of 3,491 robot views) | 0.583 (blue 0.746, red 0.415) | 0.557 (blue 0.720, red 0.390) |
| Detector precision | 0.945 (119 false alarms) | 1.000 (none) |
| Bumper point error on the floor | median 0.69 ft | median 0.70 ft |

The camera fit is worse on the Cycles clip although it found more line samples; why was not looked into. The stacked
review video is `data/work/synth_20261212/auto1/auto_qm22_cycles_over_real.mp4` (git-ignored).

Without AMD's runtime on the library path the rebuilt library refuses device GPU with Baku's usual error, so it
changes nothing for machines without an AMD card. Not tested: AMD's ray-tracing add-on
(HIP-RT, left off), and NVIDIA rendering on the rebuilt library. The build tree takes 11 GB on the PC, of which 1 GB
(`install/`) is needed to run; the PC's home disk is at 99% with 35 GB free. The owner raised it with Baku's authors on 12 Dec 2026:
[anomalyco/baku#146](https://github.com/anomalyco/baku/issues/146).

Not done: a whole clip in Cycles (it needs `blender_render.py`, the stock-Blender renderer, brought up to date with
the new field and fuel; it has still never been run); denoising on the card; detector or camera-fit scores on Cycles
frames. The unpacked package also holds maths libraries Blender does not need (about 6 GB that could be trimmed).

### Robots that ride the bumps and touch things

Asked for by the owner after watching the Cycles clip. Three additions to `build_job.py`, all on by default:

**Riding the bumps** (`ride_sim.py`, off with `--flat`). The track still says where a robot is on the floor plan; its
height, pitch and roll are simulated as a rigid body on four sprung tyres, with the underside of the chassis and the
bottom edge of the bumpers scraping the ridge. A robot climbs the 15 degree ramp nose up, tips over the ridge and
bounces a little when it lands. The truth file carries `z`, `pitch` and `roll` for every robot and frame, and the
bumper point and boxes are computed from the tilted robot. In the autonomous clip of qm22, 3683 sits on the red ramp
for the whole clip (3.2 in up, pitch to 11 degrees) and 5409 crosses the far blue bump (5.1 in up, pitch to 18
degrees). Not modelled: drive forces, so a robot never slows, slips or gets stuck on a bump.

**Contact** (`contact_sim.py`, off with `--no-contact`). Robots are their square bumper outline; hubs, trench bases
and tower uprights are rectangles on the floor plan. Each robot chases its track at up to 20 ft/s and anything
overlapping is pushed apart along the shortest way out, so bumpers press against structures and each other instead of
passing through. The raw tracks of the qm22 autonomous clip overlap a great deal (frames of 604 with an overlap:
4308/3683 603, 3683/red hub 596, 11227/blue hub 398, 8089/red trench base 169, 8089/red tower upright 89, 5409/blue hub
62, 4308/red hub 9); after the pass none remain. The furthest a robot is moved off its track is 2.06 ft (3683) and
1.81 ft (8089). A robot whose path goes under a trench arm is built low enough to fit. Not modelled: bouncing, turning
on impact, and tall robot bodies against the hub's funnel or net.

Those overlaps say something about the real tracks, not only the simulation: a robot standing on a bump is placed too
far from the camera because the pipeline assumes the flat floor (Claude's reading; not confirmed), which is how 3683's
track comes to sit inside the red hub for 596 frames.

**A track that is not a robot** (`--exclude-slots B2`). The pipeline always builds six tracks and hands out all six
scheduled team numbers. In qm22 only five robots are on the field: the owner saw 6725 in the simulated clip where no
robot is, and the main session confirmed its track is a phantom (detected in 12% of frames; the other five are
detected in 77% to 87%). `build_job.py` now prints each track's detected share, flags any under 20%, and leaves out
the slots named with `--exclude-slots`. The fix in the pipeline itself is the main session's.

**The clip with all three** (`data/work/synth_20261212/auto2/auto_qm22_contact_over_real.mp4`, git-ignored; still the
box robots and the hand-built field) scores as follows with the same checks, made by Claude: detector recall 0.753 of
2,892 robot views (blue 0.919, red 0.639) with no false alarms, against 0.557 of 3,491 for the clip before; bumper
point error on the floor median 0.79 ft; camera fit without picks 4.3 ft from the true camera, floor error median
0.105 ft. The two clips are not a like-for-like test of the detector: this one has five robots instead of six and
robots no longer overlap each other.

### Robots from the photo library, the field from FIRST's CAD

Asked for by the owner: make the robots look like the real ones, using the robot photo library, and use the CAD for
the field; test stills first, no full video until it looks right. Both are in, and both are test stills only so far.

**Robots** (`robot_kit.py`, the default; `--robots boxes` gives the old ones). Claude looked through each team's photos
in `data/dashboard/library/<event>/<team>/` (read only) and wrote a profile per team: how tall it is, what stands on
the drive base, and the colours that stand out. A robot is then built from a small kit of parts: bumpers with numbers,
drive base and wheels, dark mechanism blocks with belt loops and rollers, clear hoppers stacked with fuel, tube cages,
panels, a turret, light strips.

| Team | Photos looked at | Built as |
|---|---|---|
| 5409 | 23 | black mechanism tower with orange belts; big clear hopper of fuel reaching past the bumper |
| 11227 | 22 | tall black block with a yellow belt loop each side in an aluminium frame; clear fuel basket folded out |
| 3683 | 21 | low open aluminium frame, wide clear basket of fuel, white card on the side, pink light strip |
| 4308 | 16 | low and flat: clear cover over a white deck with fuel under it, small dark turret |
| 8089 | 8 | red tube cage, white lower panels, dark mesh above, orange roller along one top edge, fuel inside |

Sizes are read off the pictures by eye against the bumper, not measured, and the mechanisms are stand-in shapes: at
broadcast size each robot is recognisably the right kind of machine in the right colours, not a copy.
`robot_compare.py` puts simulated crops beside library photos (compared by Claude; the sheet is git-ignored because it
shows real photos). A team with no profile gets one of these layouts with sizes and accent colours varied. Headings are
still invented, so a hopper may face the wrong way. Not tried: pasting the photos themselves onto the robots as
textures (they are about 130 px across and include whatever stood behind the robot).

**Field from the CAD** (`build_job.py --cad <file on the PC>`). Blender cannot read STEP, so `step_to_glb.py` converts
FIRST's file with OpenCascade. That needs the `cadquery-ocp` package (8.0.1.1 from PyPI, Apache-2.0, 63 MB download),
which the owner approved; it lives in its own environment at `data/work/synth_tools/cadenv` (895 MB, git-ignored), not
in the project's. The conversion takes 8 seconds and writes a 16 MB `.glb` beside the download on the NAS
(`field_assets_2026/converted/rebuilt-field_d1.5mm.glb`). The CAD holds 6,186 part uses and 5.2 million triangles; 3.1
million of those are rivets, bolts, nuts and cable ties, which are left out along with the tape, carpet and staged fuel,
leaving 1,818 part uses and 2.1 million triangles. The CAD's origin is the centre of the field with red toward -x, so
it is turned half a turn into this project's frame; it then lines up with the tags, lines and bumps of the hand-built
model without any adjustment (the hub faces sit at exactly 47 in / 2).

`baku_render.js` imports the file (Baku has Blender's glTF importer), joins it into one object so a clip's two passes
stay cheap, and gives the CAD's flat colours usable surfaces: clear parts become polycarbonate, mid greys become
aluminium, the CAD's pure red and blue become the red and blue already matched to the Waterloo picture, the hub's net
and funnel become nearly invisible and the hub's top is lit in alliance colour as it is in the picture. Kept from the
hand-built model, because the CAD has no pictures on it: the floor and its lines, the tag images, the teal graphic on
the hubs (now with its word), the signs on top of the alliance walls, the fuel waiting in the outposts, and the venue.
238 of the 396 hand-built parts drop out. Colour choices were made by Claude against one real frame.

Cost, measured on four stills: building the scene takes 37 s instead of under 1 s (22 s of it the import), and a
frame takes 3.7 s plus 0.7 s for the ID pass, against 1.9 s plus 0.2 s with the hand-built field (Cycles on the card,
16 samples), so the autonomous clip would take about 45 minutes instead of 20 (estimated from those stills). Not
done: a whole clip with the CAD field, scores on CAD-field frames, the overlay check against the CAD, and EEVEE with the
CAD field. `contact_sim.py` and `ride_sim.py` still use the hand-built dimensions for what a robot can touch or climb.

The CAD is FIRST's, with no licence shown and its drawings marked proprietary, so the converted file stays on the NAS.
Pictures rendered with it are public only as the finished videos and small stills of them (`sim_matches_images/`, `dashboard/img/landing/sim_*.jpg`), by the owner's choice.

### Launched fuel that scores, and the look items of 12 December

Asked for by the owner after the stills above. Checked on half-size test stills only (`"percentage": 50`; no clip was
rendered with these changes). All checks below were made by Claude.

**Launched fuel** (`shot_sim.py`). Before, a launched ball followed a fixed arc and was hidden when it reached the top
of the hub. Now each launch the real match's export lists becomes a ball that is simulated in three dimensions, 8 steps
per frame, from the start of the match:

- A launch the export calls a shot at the alliance's own hub is aimed at the middle of that hub's opening with an
  aiming error of about 6 in; any other launch is aimed at the spot where the real track ended (skipped if that is
  outside the field). Flight time is the real one, lengthened where a ball could not otherwise come down into the
  funnel; a human player's throw starts 5.9 ft up, outside the field.
- Flight has gravity and air drag. Balls bounce off the carpet and bumps, guardrails, alliance walls, the outside of
  a hub and each other; the net (one sheet across the back, one down each side under the slanted poles) takes most
  of a ball's speed.
- The hub's funnel is a cone from the rim to the throat. A ball through the throat drops down the chute onto the
  sloping ramp, rolls to the neutral-zone side, is carried through one of four lanes at 5.2 ft/s and leaves over a
  lip 30 in above the carpet. Inside sizes are from FIRST's CAD part boxes; the roller speed is an estimate.
- Once a ball rolls on the flat carpet it joins the floor fuel (`fuel_sim.py` now accepts balls that arrive already
  rolling), so robots can push or collect it.

Autonomous of qualification 22, one seed: 63 of the export's 75 launches used (12 skipped as ending outside the
field), 43 aimed at a
hub, 36 went in, 35 were back out on the carpet by the last frame and 1 was still inside; time inside the hub 0.17 to
1.27 s (median 0.43 s); scored balls came to rest 3.9 to 9.4 ft from the centre of their hub, in the neutral zone;
3 balls ended outside the field; launch speed median 24 ft/s, fastest 31 ft/s; highest point 12.4 ft; none got stuck.
Not compared with the real match's ball paths or scoring count: the numbers describe the simulation only.
The truth file gives every launched ball's position and state (flight, in_hub, floor, outside) per frame, and per
launch the frames it scored, left the hub and joined the floor fuel.

**The look.**

| Item | What changed |
|---|---|
| Net behind the hubs | The CAD's net part is decorative and does not hang like the real one; it is left out. Three sheets are drawn instead (back and two sides), with a diamond mesh material: 0.4 in black cord on a 1.6 in cell, open between the cords. Against a dark background the net hardly shows, as on the real field |
| Hub lights | On while that hub is active, from the export's `hub_active_by_period` and `shift_changes`; off, the panels are plain grey-white. Both hubs are active for all of autonomous, so the dark state was only looked at with the renderer's `hub_off` test switch |
| Team number displays, timer, light stacks | Rebuilt on 12 December (evening) from FIRST's Field Manual, section 3.4.4.2 and figures 3-10 to 3-12 and 3-16; the public CAD and the game manual give no position or size for them. Each station has a team sign hung under the top rail at the drivers' left end, on the drivers' side of the clear sheet, showing its team number from the official schedule in the alliance colour; a light stack hangs at the middle of the station (two alliance lamps lit, the amber stop lamp dark); station 2 also has the match timer at its other end, beside the tower, in white, counting down the period (00:20 to 00:00 in autonomous, then the teleop time). Sizes scaled off the figures against the 72 in station: sign and timer 16 in wide and 7.5 in tall, centres 20 in either side of the station's middle, top edge 76 in above the carpet. Station 1 is on the drivers' left (figure 3-16), so from the stands the order along the red wall, far to near, is 1, 2, tower, 3. Checked by Claude against the real 7 s frame: the lit displays sit in the same places along both walls. The digits are Blender's plain font, not the sign's dot pattern |
| Carpet | Mottled colour (patches, scuffs about 2 in across, grain under 1 in) and a pile bump. Measured on the 7 s still against the real frame, clean patches: fine contrast 4.0 against 6.4 grey levels, patch contrast 5.1 against 4.4, brightness 117 to 127 against 126 to 129 |
| Tape | The two black lines beside the fuel block now run guardrail to guardrail, as at Waterloo (they were 206 in long) |
| Printed graphics | `field_art.py` makes three textures: the game graphic on the tower wall (40 x 33 in, top edge 76 in up), the same graphic in its wide form on the two side panels of each hub (bottom edge following the bump's ridge), and the sponsor band of each driver station (70 x 6 in, CAD part GE-26901). The word REBUILT and "presented by" are FIRST's logo file as it is; the block icon and the sponsor band are flattened out of FIRST's photo `red-alliance-wall.jpg` (the logo pack draws the block at a different angle from the field's print); the aqua field and dashed border are drawn to the layout measured on FIRST's photos. The hub panel was measured on `full-field-high4.jpg` flattened with the panel's two tags as the ruler, and the word came out at the logo file's proportions, which checks the measurement. Without FIRST's files (`--art ''`) the plain stand-ins are drawn instead |
| Driver station sheet | The CAD's clear sheet rendered milky; it is now nearly invisible, as in the video, so the displays behind it show |

Cost at half size (1579 x 548 before the lens warp, upscaled to 1920 x 540 by `finish.py`): 1.43 s a frame for the
picture and 0.62 s for the ID pass, against 3.7 s and 0.69 s at full size; scene build 38 s as before. A 602-frame
clip would take about 25 minutes instead of about 50. Fine detail (carpet grain, the net's mesh, bumper numbers) is
softer at half size.

### Render speed: what was slow, and what fixed it

Measured on the PC (Cycles on the RX 9070 XT, the autonomous clip `auto4`, two-thirds size = 2116 x 734, with the ID
pass). The owner noticed the card's load came in spikes: it was busy about half of each frame and waited on one
processor thread for the rest.

| Setup | Picture | ID mask | Scene builds per clip |
|---|---|---|---|
| As first run: one render call per frame, 16 samples | 1.95 s | 0.62 s | one per 100 frames (38 s each) |
| CAD mesh made an instance, each pass rendered as animation, 16 samples | 1.48 s | 0.15 s | 1 |
| The same at 8 samples, light-giving CAD parts in a mesh of their own | 0.95 s | 0.14 s | 1 |

The 602-frame autonomous clip took 16 min 49 s with the second setup (it would have been about 31 min with the first).

What was wrong, found with `perf` on the render process (over half the processor samples in the ID pass were in
Cycles' `BVHObjectBinning`):

- **The whole CAD went into the scene's ray-search tree, which was rebuilt every frame.** This Baku build traces with
  Cycles' own tree (BVH2), not AMD's hardware ray tracing. A mesh used by one object has its position baked in and its
  triangles put straight into the top-level tree, and that tree is built again whenever anything moves: 2.1 million
  CAD triangles, every frame, in both passes. `"cad_twin": true` gives the CAD mesh a second user (a speck 500 m under
  the floor), which makes it an instance with a tree of its own, built once.
- **One render call per frame threw the loaded data away each time.** With one call per frame the CAD cost 0.43 s on
  every call even when nothing had changed (0.59 s with the CAD, 0.16 s with it hidden), with "persistent data" on or
  off, through Baku's `render.frame` or Blender's own operator. Rendered as an animation the same frames keep their
  data. `"order": "sequence"` renders every beauty picture, then every ID picture, each as animation renders
  (`bpy.ops.render.render` with `animation`); what the script used to set frame by frame is keyed instead (flight
  balls and collected floor fuel: `hide_render` keys), and a run of frames ends where the script still has to change
  something by hand (the timer's digits, a hub's lights), about once a second. Pictures come out named by Blender
  frame (`beauty_b00101.png`) and `finish.py` renames them to the frame's index.
- **The scene was rebuilt every 100 frames** because one Baku script run was thought to be limited to 2,000,000 live
  objects. That is a default, not a limit: `ba script --max_objects N --max_heap_mb N`. Both shell scripts now raise
  it, and a clip is one run. (A whole match's job file, 43 MB, needs the raised limit even for stills.)

Checked, by Claude: against the first setup the ID masks are identical pixel for pixel (8 frames), and the pictures
differ by 0.5 brightness levels on average, the visible part being thin lines along the tower panel's edges where
two surfaces lie 12 mm apart. Two renders of an unchanged setup differ by 0.05.

Tried and found to change nothing: handing the device, size and samples to each call as overrides or setting them on
the scene; "persistent data" on its own; rendering in one tile; PNG compression 0; the instance trick without the
animation render.

**Samples.** Six frames at each setting against a 256-sample render of the same frames (mean difference in brightness
levels, 0 to 255): 16 samples 1.60 at 1.51 s; 12 samples 1.77 at 1.24 s; 8 samples 1.96 at 0.97 s. Turning the light
tree off saves about 0.2 s a frame but costs more quality than it saves time (16 samples without it: 1.92 at 1.30 s),
so it stays on. Side by side at twice size, 8 and 16 samples could not be told apart by Claude; the full match below
was rendered at 8. The stills the owner approved were 16 samples.

Not done: the mask from the same render as the picture (Cycles' Object Index pass; it would drop the 0.14 s ID pass
but the mask would be taken at one jittered sample, not at pixel centres); Baku rebuilt with AMD's hardware ray tracing
(HIP-RT; needs a download the owner has not been asked about); a second Baku session on the same card. A sub-agent's
survey of these and more, with sources, is in the shared notes folder as `render-speed-research.md`.

**A whole match.** Qualification 75 of the Ontario provincials' second field (`2026oncmp2_qm75`), match start to
match end: 4,943 frames, 1,346 objects, 445 launches, the event's one stored camera fit (from qualification 27),
picture 1907 x 779 before the lens warp. One scene build (125 s; the 43 MB job takes longer to lay out than the
autonomous clip's), then 168 animation runs per pass: 0.76 s a picture and 0.12 s a mask on average, 75 minutes in
all, 4.9 GB of raw frames. The frames with a hub dark came out as the job asks (red 1,512, blue 1,507). Team 9098 has
no photos in the library and is drawn as the generic robot. The render and its finished frames are on the NAS under
`synthetic_20261212/cmp2_qm75/render_match720` (the job's `render_match720` is a link to it). The match was rendered a
second time on 13 December after the hub's glow was matched (below), into `render_match720g2` beside the first:
75 minutes again (4,519 s), the same 4,943 frames, and a truth file identical to the first byte for byte, since only
surfaces changed. Checked by Claude on an eight-frame contact sheet. Both runs have the first bare surroundings.

**The whole match, third render: new robots and the arena.** The owner approved six single frames (rendered on the
home PC at these settings) and the match was rendered again on 13 December with the second robot kit and the
provincials arena's surroundings, on a rented RTX 4090 (host CPU an EPYC 9374F) with OptiX, checked on the card
before the run. Same settings as before (8 samples, two-thirds size): 1,412 objects, scene build 253 s, then
0.45 s a picture and 0.29 s a mask on average, 66 minutes in all (3,978 s), 7.4 GB of raw frames. Against the home
PC's first two renders the picture is faster (0.76 s there) and the mask slower (0.12 s there); the scene is not the
same one, so this is not a like-for-like card comparison. The machine was rented for about 87 minutes including
setup and the copy back, and cost $0.73. All 9,887 files were checked by checksum after the copy to the NAS, where
they sit under `synthetic_20261212/cmp2_qm75_v3/render_match720v3` beside the job file as rendered; the two earlier
renders are untouched. Warping the frames, writing the truth and encoding the videos took 24 minutes on the Mac
(`finish.py`, 1,466 s): 4,943 frames at 1920 x 540, `truth.json` (240 MB, 445 launches), `frames.mp4` and
`frames_1280w.mp4` (1280 x 360, 2 min 45 s, 10 MB). In the truth, all six robots have visible pixels in 4,709 of
the 4,943 frames and at least five in every frame. Checked by Claude on an eight-frame contact sheet; `score.py`
has not been run on it, and no detector has been scored on these robots or with people in the frame.

**The hub's glow.** The owner saw on the first clips that the hub's glow did not look like the real one. Measured by Claude
against a Waterloo broadcast frame (7 s into qualification 22), on four patches: each hub's front diffuser band and
its top. The real band is close to white with a tint (red hub 249, 218, 216; blue hub 190, 232, 241) and the top is a
saturated alliance colour all the way down the funnel. The render had a saturated band (197, 79, 71) and a dark
funnel. Two causes:

- The diffusers' colour was a saturated red and blue. They are now near white with a tint, and brighter.
- At the scene's exposure (-5 stops, set for the venue lights) an emission strength near 1 adds almost nothing, so
  the "lit" parts were only ever seen by the venue's light on their colour. The roof panels still are. The parts
  seen down the funnel (the ramps, the internal walls and the funnel base), which that light does not reach, now
  have a surface of their own (`red_inner`, `blue_inner`) with an emission strong enough to show.

Mean difference from the real frame over the four patches, in brightness levels: 68 before, 8.8 now (band: red 244,
221, 214; blue 192, 227, 229). All three surfaces go grey and dark when that hub is inactive. The values are in
`field_model.py`; the part rules in `build_job.py`. Not matched: the warning pulse near the end of a shift, and any
venue other than Waterloo. The whole match above was rendered before this change, and again after it. Two renderer options were added
for this kind of trial, without rebuilding a job: `"materials": {"red_glow": {"emission": 6}}` changes a surface and
`"cad_rules": [["Hub Funnel Base", "{al}_inner"]]` gives CAD parts a surface.

**A slimmer CAD.** With its tree built once, the CAD's triangle count no longer costs time per frame, so this was not
taken further. What exists: `step_to_glb.py --deflection-mm 3 --angle 2.5` gives 764,000 triangles instead of 2.1
million (`rebuilt-field_d3mm_a2.5.glb` on the NAS, not rendered), and `cad_cull.py` with the renderer's `cad_probe`
mode finds the parts the event's camera never sees (written, not run).

### Robots, second version: mechanisms instead of boxes

The owner's request of 13 December: make the robots more realistic. The first kit drew a robot as a few clean boxes
with fuel in rows. Beside the library photos the gaps were plain: real robots are dense with small dark and silver
parts, their outline is uneven, their fuel lies in a heap, and their bumpers have round corners and heavy white
numbers. `robot_kit.py` was rewritten around the parts a real robot is made of:

- **Bumper.** One padded section swept round a square with rounded corners; numbers 4.1 in tall, thickened in the
  renderer (`"bold"` on a text part), in a whiter surface.
- **Drive base.** Frame rails, belly pan, four swerve modules each with a wheel at its own steering angle and two
  motors standing up, a battery, two control boards, wires.
- **Mechanism tower** (`mech`). Two side plates with a sloped top, a dark core, shafts across the front and top
  carrying rollers and wheels, a belt on two pulleys outside each plate, motors and gearboxes on top, a board, a
  gearbox, a shaft and wires on the back.
- **Hopper.** Walls of clear sheet, black sheet or net that can lean outward, posts and a rim, white labels, and
  fuel dropped in one ball at a time so it lies in a jumbled heap that can stand above the rim.
- **Also:** a shooter (launch wheels on a shaft under a curved hood, a motor each side), an intake reaching over
  the bumper (two arms, a wheeled roller, a clear guard), a turret, a leaning cover, loose clutter, light strips,
  and the orange signal light every robot carries.

New profiles, written by Claude from the photos, for the provincials match's teams:

| Team | Photos looked at | Built as |
|---|---|---|
| 10554 | 32 | open black bin, wider at the top, white labels, fuel heaped in it; a lower grey shooter in front |
| 2852 | 25 | tall tube frame packed with grey mechanism and pink printed parts; clear hopper on one end |
| 2935 | 36 | net hopper heaped high with fuel; behind it a dark mechanism under a large flat black cover |
| 610 | 16 | low and wide: dark mechanism with silver shafts across the whole base, fuel riding on top, red light |

The five Waterloo profiles were rewritten with the new parts. A team with no photos (9098 in this match) is now put
together from the kit with layout, sizes and colours drawn at random, instead of copying another team's robot.

Everything but the fuel and the numbers is merged into one mesh per surface, so a robot is 30 to 47 objects and
1,200 to 1,950 faces. Cost in the render, six full-size stills of the provincials match at 16 samples on a rented
RTX 4080 Super with OptiX, one run each: 2.29 s a picture and 1.31 s a mask with the new robots, 2.36 s and 1.40 s
with the old ones (the old job has 100 more objects), so no slower. The whole provincials match has since been
rendered with them (section 8, "The whole match, third render").

`robot_kit.py --teams 10554,2852 --out kit.jpg` draws robots flat-shaded from three sides in a few seconds, for
shaping parts without a render. Compared by Claude with `robot_compare.py` against the library photos, old and new
side by side: 10554, 2935 and 5409 are now close in kind and colour; 2852, 610 and 11227 are the right kind of
machine but the real ones are darker and more tightly packed than the kit draws them.

Not done: mechanisms do not move (no intake dropping, no wheels turning, fuel in a hopper never changes); headings
are still invented; a robot that drives under a trench arm is squeezed to fit, as before (all six in the
provincials match, to 18 to 21 in); the signal light does not blink. `cv_render.py` and `blender_render.py` do not
draw mesh parts, so with this kit they would show only a robot's fuel and numbers; they were not updated (the Baku
renderer is the one in use).

### The surroundings: people, furniture and the hall

The owner's request of 13 December: fill out the area around the field so it looks more like the real thing. Until
then the scene had a floor, a table and a dark wall. `venue.py` now lays out two venues, each from one real picture
of that event's field camera, with positions read off the picture through the fitted camera (estimates to about a
foot, not a survey):

- **Arena** (the Ontario provincials, Technology division; used for any event nobody has laid out). A sealed
  concrete floor; the scoring table with monitors, laptops and clutter and a row of people seated behind it; rows of
  seated students either side; drive teams of three behind each driver station; field staff, two referees and a
  broadcast camera on its tripod at the near rail; floor boards, mats and the orange cable ramp; a see-through black
  drape with chairs on both sides; a row of sponsor boards nearest the camera; ten rows of chairs with a crowd beyond
  the far aisle. 106 still objects, 122,000 faces.
- **Gym** (the Waterloo district event). The wooden floor, the scoring table and its people, people standing round
  the field, a camera operator, drive teams, and pulled-out bleachers with a crowd. 60 still objects, 97,000 faces.

`build_job.py --venue auto` (the default) picks by the event of the camera fit; `--venue plain` gives the old bare
surroundings.

**People** were lofted figures of a few hundred triangles (legs, body, arms, head, hair), standing or seated, with
random height, build, clothes, hair and arm pose; they were rebuilt on 13 December ("The whole broadcast frame",
below). The far crowd uses a plainer figure. **The boards' print** is invented here (a bar, blocks, a badge):
no sponsor's or FIRST's artwork is used for it.

**Cost in the render.** Everything is merged into one mesh per surface, so a venue adds about forty objects however
many people it holds, and each mesh asks the renderer for a second user (`"instance": true`), the same device as
`cad_twin`, so Cycles builds its search structure once. Four half-size stills of the provincials match at 16
samples took 0.93 s a picture with the arena against 0.86 s with the bare surroundings (one run each, on a rented
RTX 4090 with OptiX; a whole clip has not been timed). The venue's random choices have their own generator: the
3D truth of the stills job is identical with and without it.

**Light.** Three more lights sit above and behind the near side, so that what faces the camera (boards, chair
backs, people's backs) is lit as the hall lights it. The far crowd is dim on the broadcast because the field's
lights do not reach it; the scene's lights are broad, so the far crowd's surfaces are darkened copies instead
(`far_*`, 0.30 of the colour). Mean brightness of one arena still against the real picture: 0.351 against 0.395.

**Placing things without a render:** `venue.py --match <match> --out preview.jpg` draws the venue flat-shaded
through the match's fitted camera under the real picture, in about three seconds.

Not done: real sponsor artwork; the other nine events' venues (they get the arena); scores of the detector on frames with
people in them. A whole match with the arena has been rendered ("The whole match, third render" above); none with
the gym.

### The whole broadcast frame: hub views, bars, the hall, and people rebuilt

Asked for on 13 December: people and referees that look more real, and the bottom half of the broadcast in the
video. Status: one whole match rendered this way on 14 December ("The whole match, fourth render", below).

**The frame.** The broadcast is 1920 x 1080: the field view on top (1920 x 540, unchanged), under it the red hub's
view on the left and the blue hub's on the right, each 955 x 535 inside a 5-pixel border in its alliance's colour,
with a title bar over the field view and the score bar over the bottom views (measured by Claude on real frames of
the provincials' qualification 75).

**The two cameras** (`hub_cams.py`). Each was fitted by Claude to one real frame from hand-picked points (the hub's
corners and band, the tower's uprights, a trench corner), with the pipeline's lens model, one distortion term, both
cameras sharing the lens. Fit error on those points: 5 px for red and 10 px for blue (root mean square), so they
are look-alikes, not calibrations. Both came out just outside the near guardrail, about 3 ft from their alliance
wall and 2 ft 8 in up, looking across the field at their hub. Other events get the provincials' cameras. The
renderer draws these views with Cycles' polynomial fisheye at their final shape, so nothing is warped afterwards
(the lens polynomial is within 3.3 px of the fitted model). They are pictures only: no mask pass and no truth is
made for them. Job option `--views auto|none`; render params `views` and `view_percentage`.

**The bars** (`broadcast.py`). Drawn after the render, in a system font, at the measured positions and colours. What
they show is the real match as the pipeline read it from the real broadcast (`frames.json`'s overlay: timer,
scores, fuel counts and targets, the shift and its countdown, the arrows), each value holding from its source frame
to the next, plus the event's name, the match's label and the six team numbers. No logo, avatar or artwork is
used: the two logo boxes carry the plain words "FRC" and "REBUILT", the team boxes plain numbers.

**The hall.** The bottom cameras look level across the field, at what the field camera never shows: the ceiling,
the walls, the seats beyond. `venue.hall()` adds a ceiling at 36 ft with beams and rows of lights, walls, fourteen
tiered rows of seats with a dim crowd behind the floor seats, and a black drape with a blank banner beyond the red
end; laid out by eye from the real hub views, not measured. These surfaces glow by themselves, are seen by cameras
only (`camera_only`: they neither light nor shade anything) and are hidden while the field view renders
(`views_only`), so the approved field view does not change. The hall is 131,170 of the arena's 329,692 faces.

**People, second version** (`people.py`). Still lofted tubes and ellipsoids made here (no scanned or downloaded
body), but to a person's proportions and postures: legs with a knee and ankle, shoes with a toe, hips, waist, chest
and sloping shoulders as one loft, arms placed by where the hand should be (hanging, in pockets, on hips, folded,
behind the back, holding a tablet, filming on a phone), weight on one leg, a head with eyes, brow, nose and ears
that is turned a little, eight hair and hat styles, T-shirts with bare forearms, long sleeves and hoodies, shorts
or trousers, a print on some backs. Referees wear narrower stripes on body and sleeves and black trousers. Drive
teams are two students at the controls and a coach behind, with their team's number on their backs. Seated people
sit back, look at a phone or lean forward. `people.py --out lineup.jpg` draws a line-up, front and back.

**Finishing.** `finish.py` puts the whole frame together when the render has the views: stills as `full_<i>.png`, a
clip straight into `broadcast.mp4` (and `broadcast_<w>w.mp4`). The field frames and the truth are unchanged; truth
pixels are the same in the whole frame because the field view is its top.

**Measured** (three stills of the provincials' qualification 75 on the PC's AMD card, production settings, one
run): 1.5 s a field picture, 0.75 s a mask, about 1.0 s for each bottom view (1.2 s at full size against 1.0 s at
two-thirds, so their cost is mostly not pixels). The sequence route gives the same frames as stills (mean
difference 0.05 brightness levels). Checked by eye by Claude against the real frame of the same moment: layout,
bars and values agree (the timer read differs by one second at that frame); the simulated hall is brighter and
cleaner than the real one.

**People who move** (asked for on 13 December, after the frames above). A figure is now rigid pieces (pelvis, body,
head, upper arms, forearms with hands, thighs, shins with shoes) built once in its rest posture; a motion says where
its hips, feet, hands and head are at any moment, and arms and legs follow by two-bone reach. What each kind does:

| Who | Motion | Moving pieces |
|---|---|---|
| Standing people, drive-team students, seated people near the field | sway from the hips, head looks about and glances aside; students livelier, seated calmer | 2 (body with arms, head) |
| The two referees at the near rail | walk a few steps along the rail, turn, stop facing the field, now and then raise or point an arm | 11 |
| Six drive coaches | shift a step sideways, point at the field now and then | 11 |
| One field-crew member, ten people in the far aisle | walk back and forth along a line with short stops | 11 |
| The far crowd, the tiered seats | still | 0 |

In the provincials arena that is 103 moving people in 377 pieces (70,671 faces). Everything is a fixed function of
the match video's time and each person's own random numbers, so a job always gives the same motion, and stills and
clips of the same moment agree. The job carries each piece's place and turn at chosen frames (`job["movers"]`:
sampled every third frame, then thinned where a straight line is within 3 mm and half a degree); the renderer
builds one object per piece with its own keys, black in the mask pass like the rest of the venue, so moving people
hide robots and balls in the truth exactly as they do in the picture. Walking feet are planted: a step's length is
tied to the distance walked. Lettering on a back rides on the body.

Measured on the PC (one run each): three stills cost 1.53 s a field picture against 1.47 s with still people, 0.81 s
a mask against 0.75 s, 1.08 s a bottom view against 1.02 s; the scene is 1,986 objects (each piece has a second user
for Cycles) and builds in 42 s against 37 s. Twelve consecutive frames through the sequence route: 1.02 s a field
picture, 0.33 s a mask, 0.54 s each bottom view (short run, start-up included). Checked by Claude: a flat-shaded
clip of a line-up (`people.py --out x.mp4 --seconds 24`) and of the arena through the field camera
(`venue.py --match <m> --motion 20 --out x.mp4`), three stills, and the difference between frames 11 apart in the
consecutive run (people's outlines shift slightly, walkers move, nothing jumps). A first try smeared walking people
in stills: a still had no keys either side of it for the motion blur; stills now get the frame before and after.

Limits of the motion: no one sits down, stands up, cheers, claps, carries anything or reacts to the match; drive
teams do not follow their own robot; walkers keep to straight lines and can pass through one another or through a
standing person; turning on the spot pivots the feet; hands do not work controls; the far crowd is still; the
camera operator is not drawn.

**The whole match, fourth render: the whole broadcast frame with moving people (14 December).** The owner asked for
a full match on the most cost-efficient rented machine. Job `cmp2_qm75_v4`: the same match and frames as the third
render (2026oncmp2_qm75, source frames 248 to 5190, 4,943 frames), now with the two hub views, the bars, the hall
and moving people (377 pieces, 230,205 keys); the job file is 81 MB. Machine: an RTX 4080 with a Core i7-13700KF at
$0.247 an hour with disk, picked over cheaper-per-hour hosts because those charged about 5 cents a GB for traffic,
which on 11 GB of frames costs more than the render. OptiX was checked on the card first, and a 60-frame trial of
every pass was run before the long one (`frame_range` in the params). Settings as before (8 samples, two-thirds
size). Measured, one run: 2,218 objects, scene build 153 s, then 0.68 s a field picture, 0.52 s a mask, 0.48 s the
red hub view and 0.41 s the blue, 2.08 s a frame in all, 2 h 55 min (10,496 s), 168 animation runs per pass, no
renderer notes, 11 GB of raw frames (19,773 files). The mask is slower than on the third render's machine (0.29 s);
different card, processor and scene, so not a like-for-like comparison.

Two things went wrong and were worked round:

- Baku refuses to read a file over 64 MB from a script (`script_max_source_bytes`), and the job is now 81 MB. Raised
  for the session with `ba --session <name> config.set --script_max_source_bytes 268435456` after the daemon starts.
- The copy back to the NAS crawled at about 0.5 MB/s on the large pictures while a `du` and several `ls` of the same
  NAS folder were running from this Mac. Pulling the last 748 pictures to the Mac's own disk took 21 s, and the NAS
  took them in 24 s once nothing else was listing the folder. That cost about 45 minutes of rental. Lesson: do not
  list or measure the destination folder while a copy is writing to it.

The machine was rented for 3 h 52 min and cost $0.99; all 19,773 files were checked by checksum on the NAS before it
was destroyed. They sit under `synthetic_20261212/cmp2_qm75_v4/render_match720v4` beside the job file as rendered.
`finish.py` took 34 minutes on the Mac (2,051 s): 4,943 field frames, `truth.json` (241 MB), `broadcast.mp4`
(1920 x 1080, 2 min 45 s, 50 MB), `broadcast_1280w.mp4` (1280 x 720, 27 MB), `frames.mp4` and `frames_1280w.mp4`
(the field view alone). In the truth, all six robots have visible pixels in 4,705 of the 4,943 frames (4,709 with
still people in the third render) and at least five in every frame. Checked by Claude on four frames cut from the
video (3 s, 40 s, 100 s and 150 s in): bars, both hub views and the hall are there and the people stand in
different places. Not checked: the video watched through from start to end; `score.py` has not been run on it, and
no detector has been scored on it. The bottom views still have no mask or truth.

**Not done:** no mask or truth for the bottom views; FIRST's and sponsors' marks and team avatars in
the bars are plain words and numbers; the real cameras' softness, glare and exposure are not imitated; only the
provincials' bottom cameras and hall are laid out; a whole match has not been rendered with any of this.

### Scoring truth: scripted shooting (14 December)

The aim of these videos: a series to train and test the models on, with exactly known robot positions and exactly known
fuel scored and missed by each robot, with more misses than before.

The first four whole-match renders were not that. They replayed the launches the pipeline had detected in the real
match, so the truth carried the pipeline's own gaps: of 445 launches, 236 had no robot attached, only 12 missed, and
the score bar replayed the real match's numbers whatever the drawn balls did.

`--shots scripted` in `build_job.py` (code in `shot_plan.py`) replaces that. The robots still drive the real match's
tracks. What they launch is planned:

- **Each robot has its own shooter**, fixed by the seed and its team number: scatter (0.10 to 0.42 m at 10 ft, one
  value per robot), a steady error in range, a firing rate (2.5 to 5 a second), a longest range (4.5 to 6.5 m), and
  a small share of misfed balls that come out anyhow.
- **It shoots when it could**: the match is in play, its own hub is lit, it is between 1.7 m and its longest range
  from the hub, slower than 1.2 m/s, and has been so for 0.3 s; and it has fuel, which is its preload of 8 plus what
  it has collected from the floor less what it has launched (hopper limit 45).
- **Passes**: far from its hub (over 6.5 m) with at least 6 balls, a robot sometimes lobs 3 to 12 toward its own
  end. These are launches that are not shots, and are labelled so.
- **Nobody decides the outcome.** `shot_sim.py` flies each ball with its aiming error; a ball that drops through the
  hub's throat has scored. A miss is sorted by where it came down: short, long, wide, or off the funnel or rim.
- **Collecting and shooting depend on each other** (a robot can only launch what it has picked up, and launched
  balls come back to the floor), so the plan is run three times, floor fuel and flights in turn. In the built job
  no robot launches more than it holds.
- **The score bar counts the simulated balls**: fuel is balls through a hub while it was lit; score is that plus
  whatever the real bar showed beyond its own fuel count (points that are not fuel). Timer and shift are unchanged.
- The human players' throws are still the real match's detected ones, replayed (13 in the clip).

`scoring_truth.json` in the job folder lists every launch (frame, robot, team, where from, distance, robot speed,
aiming scatter, shot or pass, outcome, the frame it scored, whether the hub counted it, the kind of miss and how far
off) and the totals per robot and per alliance, and the bar's values. `truth_pack.py` puts it beside a compact
`positions_truth.json` (every robot's place, heading, speed and visible pixels in every frame) for handing over.

**The bar's clock where the real reading has gaps (18 December 2026).** The bar's values are the pipeline's read of the
real match's bar, each holding until the next; where the reader got nothing, the clock stood still (Waterloo qm10 at
0:53 for its last 53 s, McMaster qm47 for 12-14 s three times and its last 3 s). `finish.py --fill-clock` fills such
gaps by `clock_fill.py` (count down from the reading before, back up from the reading after, never rising within a
period; the shift counter, its countdown and the arrows by the shift rule where the match's readings follow it).
`truth.json` then carries `render.bar_clock`, and `truth_pack.py` puts it in both handed-over files as `bar_clock`:
which stretches were filled rather than read, and the clock, shift and arrow values the bar shows. `bar_check.py` with
a job now also reports the drawn clock standing still inside auto or teleop for more than 2 s (CLOCK HELD), and how
far it is off the match's events (a real recording's cut also shows there: Windsor Essex qm11 and qm61 jump from 0:12 and
0:09 to 0:00, Humber f1m1 from 0:02). The scene's own
timer digits (on the field's displays) come from the match's events, not from this read, and never stood still.

**Which hub is active where the export lacks a shift change (18 December 2026).** The hubs' lights, the robots'
shooting (a robot shoots only at its own lit hub) and whether a ball counts follow the export's `shift_changes` and
`hub_active_by_period` (`build_job.hub_lit_fn`). Waterloo qm10's export has no shift 6 (the bar's reading stopped at
0:53), so red stayed dark from 0:30 to the end: no red robot shot, and the 14 red human-player balls that went in did
not count, while the filled bar showed both arrows on. McMaster qm2 and qm47's bar has arrows but no shift counter, so
their exports have no shift changes at all, and both hubs stayed lit through teleop while the bar's arrows alternated.
`build_job.py` now places a missing change by `clock_fill.fill_hub_schedule`: where the bar, its clock filled, changes
shift (at the arrows' swap when within 1.5 s, else where the clock reaches 2:10, 1:45, 1:20, 0:55, 0:30), with the
active hub from the export's alternation, else the bar's arrows, and both in shifts 1 and 6; the job's
`overlay.hub_schedule_fill` and `scoring_truth.json`'s `hub_schedule_fill` list what was placed. For a bar with arrows
but no shift counter, `clock_fill.fill` now also swaps the arrows at the clock's shift boundaries inside a filled
stretch, when the match's own swaps fall on them. All 27 matches of batch24 and batch24b: the 24 with shifts 1-6 are
untouched (job files byte-identical); for Waterloo qm10 and McMaster qm2 and qm47 the lights and the bar's arrows then
agree on every teleop frame. Jobs built before this keep the old schedule until rebuilt.

**The fifth job, `cmp2_qm75_v5`** (the same match, camera and frames as the fourth render; built in 125 s; job file
115 MB, 2,618 objects):

| Robot | Shooter scatter | Collected | Shots | Scored | Missed (short / long / wide / rim) | Passes |
|---|---|---|---|---|---|---|
| R1 10554 | 0.42 m | 170 | 102 | 48 | 54 (18 / 15 / 21 / 0) | 48 |
| R2 2852 | 0.33 m | 117 | 98 | 71 | 27 (8 / 4 / 11 / 4) | 7 |
| R3 8089 | 0.15 m | 143 | 148 | 128 | 20 (14 / 0 / 5 / 1) | 0 |
| B1 2935 | 0.26 m | 139 | 131 | 76 | 55 (37 / 4 / 13 / 1) | 0 |
| B2 610 | 0.20 m | 169 | 135 | 87 | 48 (20 / 4 / 22 / 2) | 0 |
| B3 9098 | 0.10 m | 198 | 157 | 145 | 12 (8 / 1 / 3 / 0) | 6 |

771 robot shots: 555 scored (72%), 216 missed. 61 passes, none of which fell into a hub. 13 human-player throws, 1
into the red hub. Into the red hub 248 balls, 241 while it was lit; into the blue 308, 301 while lit. The bar ends
at red 241 fuel and 246 score, blue 301 fuel and 316 score (the real match: 353 / 358 and 626 / 641). The first
build, with scatters of 0.12 to 0.48 m, missed 37% of shots; the scatters were lowered to the values above.

Limits of the scripted shooting: a robot's heading is not turned toward the hub when it shoots (headings are still
invented); every ball leaves from 0.55 m above the robot's centre, whatever the robot looks like; shooters do not
adjust after a miss; there is no defence, and nothing blocks a shot; the pass rule is invented, not taken from any
match; the real match's own launches play no part, so this is a different game on the same driving.

### The fifth whole-match render: four parts at once on one card (14 December)

The fifth job (scripted shooting, above) was rendered on a rented RTX 4090 with an EPYC 9474F at $0.464 an hour,
Baku 0.5.1, OptiX checked. A 60-frame trial with one session gave 1.0 s a picture, 0.66 s a mask and 0.63 s and
0.59 s for the two hub views: 2.9 s a frame after a 447 s scene build, a little over 4 hours for the match. The card
was about half busy, as the speed experiment below also found, so the match was cut into four parts of 1,236 frames
and all four rendered at once, each in its own Baku session (`ba --session cfg config.set --gpu_slots 4 --persist
true`; every part's settings on its own command line, since a shared `params.json` would be read by all four).

| | One session (60-frame trial) | Four at once (whole match) |
|---|---|---|
| Scene build | 447 s | 1,121 to 1,133 s each |
| Picture, per frame of the match | 1.0 s | 0.53 s (2.11 s in each part) |
| Mask | 0.66 s | 0.45 s (1.79 s) |
| Red hub view | 0.63 s | 0.48 s (1.92 s) |
| Blue hub view | 0.59 s | 0.34 s (1.35 s) |
| Whole match, builds included | about 4 h 6 min (my sum) | 2 h 49 min (measured) |

All 19,772 pictures came out with no error and no note. They were copied straight onto the NAS in 8 streams in
302 s (11 GB) and every file's checksum matched the machine's list before the machine was destroyed. The rental was
3 h 38 min and cost $1.82 by Vast's invoice ($1.54 card, $0.13 disk, $0.15 traffic), of which about 20 minutes was
the Baku 0.6.1 trials below. The four builds slowing each other from 447 s to about 1,125 s was the cost of running
them together; building once and reopening a saved scene in each session would avoid it (the saved-scene fix below
makes that possible; not tried).

`finish.py` assembled the match in 36 minutes on the Mac: 4,943 field frames, `truth.json`, and four videos
(whole broadcast frame at 1920 x 1080 and 1280 x 720, field view at 1920 x 540 and 1280 x 360; all four are in
`VIDEOS.md`). `truth_pack.py` wrote `positions_truth.json` (1.7 MB) and copied `scoring_truth.json` beside it.
Checked by Claude on four frames of the video (10 s, 50 s, 90 s and 163 s in): the bar's fuel counts and scores are
the truth file's at each (18 and 28; 45 and 112 with scores 45 and 127; 150 and 171 with 150 and 186; 241 and 297
with 246 and 312). The video and the two truth files were handed to the main scouting session on 14 December to
analyse without reading the truth (results in the next section). `score.py` has not been run on it.

### The pipeline's blind test on the fifth match (14 December, the main session's experiment 36)

The main scouting session ran the whole pipeline on `broadcast.mp4` as if it were a new match of 2026oncmp2, froze
the outputs, and only then opened the truth files. One video, one run. These are its numbers (full write-up:
`data/work/exp36_sim_match5_20261214/RESULTS.md`); judgements by eye there were a Claude agent's.

- **It ran end to end with no code change**: 136 s of processing on the home PC for the 165 s video.
- **Camera:** reuse of the stored qm27 fit was refused (no field tag decoded, image shift 1.60 px against a 1.0 px
  limit), so it made an automatic fit pinned to qm27: 0.43 px residual, floor error against the true camera median
  0.18 ft.
- **Identity:** all six robots named from bumper reads (530 reads). 91.7% of robot-frames within 3.3 ft of the true
  robot, 1.0% on an alliance partner (n 29,652).
- **Position:** median error 1.03 ft, 90th percentile 2.78 ft (0.91 ft where the robot was detected, 2.02 ft where
  its place was estimated). The detector found 70.0% of the truth's robot boxes: 95.7% of those with over 2,500
  visible pixels, 58.3% at 1,001 to 2,500, 8.8% at 301 to 1,000.
- **Launches** (845 in the truth, 823 reported; a match is within 8 frames and 6.6 ft): 603 found (71.4%), precision
  73.3%. Hub shots 564 of 771, passes 27 of 61, human-player throws 12 of 13. Of 591 matched robot launches, 360
  were given to the right robot, 31 to a wrong one, 200 to none. Launch point error median 1.22 ft.
- **Fuel per robot** (estimate against balls scored while the hub was lit): 10554 50 against 44; 2852 93 against 71;
  8089 94 against 125; 2935 70 against 73; 610 75 against 83; 9098 151 against 145. Mean absolute error 12.7, and the
  true count was outside the pipeline's stated range for all six. Alliance totals were right (red 241 of 241, blue
  300 of 301).
- **Score bar:** the small fuel counters were read right in every frame. The large digits were not: 5 read as 6 and
  3 read as 8 in the score, clock and shift cells (blue's final score read as 816 for 316). Only one of the six team
  numbers on the bar was read.

**What in the video hurt the test** (the main session's list; the two marked were checked here by Claude):

1. The bar's large 3 and 5 are not the broadcast's shapes, and five of six bar team numbers went unread.
2. The hub views gave no bumper reads: the red end's pose failed on "2 tags", the blue end's came out implausible.
3. **Robots move too fast in places (checked).** The truth has stretches of 20 to 29 ft/s against a 95th percentile of
   8 to 10 ft/s: 15 to 17 stretches a robot for five of the six, the longest 36 frames (10554, video frames 905 to
   940, up to 27 ft/s). They are jumps in the real match's exported tracks, driven as they are.
4. No field tag decodes in the field view, so reuse of a stored camera rests on image shift alone.
5. **Human-player throws have no launch point in `scoring_truth.json` (checked):** `launch_xy` is missing.

**What flatters it:** bumper numbers are easier to read than real ones (530 reads; the real qm75 gave 311 and none
for 9098 or 610); almost no people or clutter that look like robots; the camera centre and lens are exactly the
stored qm27 fit; no pre-roll, results screen or camera cuts; clean flat lighting with little motion blur (judged
from two stills).

So the simulated match already does its job for identity, position and launch finding: it gives error figures no
real match can. Four of the five items are fixed for the next renders (next section); the fifth match's own files
are unchanged.

### Four of the test's five flaws fixed (14 December)

The owner approved fixing items 1, 3, 4 and 5 before more matches are made; the hub views (item 2) are left for a
later pass. All four are in the build and finishing scripts, checked on the Mac and on four single frames rendered on
the home PC's card. Nothing was rented, and no whole match has been rendered with them yet. The job with the fixes is
`data/work/synth_20261212/cmp2_qm75_v6` (same match, same camera, same seed).

**1. The score bar reads right (`broadcast.py`, `bar_check.py`).** The numbers the pipeline reads are now drawn to
fit the reader's own digit templates: font, digit height and centre line per cell (score 37.8 px, clock 31.1, fuel
18.2, shift 16.5 and 14.4, team numbers 14.0), with the slash and colon drawn as shapes fitted to the templates.
`bar_check.py` draws the bar and reads it back with the pipeline's reader (`frc_vision_scout.overlay`, imported, not
changed):

| Check | Frames | Result |
|---|---|---|
| Drawn bar, random values | 400 | every cell right in every frame; team numbers 2,398 of 2,400 |
| The same through JPEG quality 50 | 400 | every cell right |
| The sixth job's own values, through H.264 (crf 23), every 10th frame | 495 | score, clock and fuel cells 495 of 495; shift cells 422 of 422 (the rest show no shift); team numbers 2,970 of 2,970 |

In the fifth match the reader got the fuel counters right and the large digits wrong (5 read as 6, 3 as 8), and read
one of six team numbers. The bar is drawn at the finishing step, so this needs no new render.

**3. Robots drive like robots (`contact_sim.py`).** A robot used to chase its exported track at up to 20 ft/s with no
limit on how hard it could start or stop, so a jump in the track became a dash. Now it follows the track's own
velocity plus a pull toward the track, within a top speed of 14.8 ft/s (4.5 m/s) and an acceleration of 23 ft/s2
(7 m/s2), and a push from another robot or a structure sets its velocity. Rebuilt job against the fifth, from
`truth3d.json` (n 4,943 frames a robot):

| Robot | Top speed, fifth | Top speed, sixth | Frames over 17 ft/s, fifth | sixth |
|---|---|---|---|---|
| R1 10554 | 28.1 ft/s | 14.8 | 148 | 0 |
| R2 2852 | 29.2 | 14.8 | 45 | 0 |
| R3 8089 | 26.7 | 14.8 | 17 | 0 |
| B1 2935 | 28.2 | 17.1 | 101 | 0 |
| B2 610 | 47.8 | 14.8 | 94 | 0 |
| B3 9098 | 27.2 | 14.8 | 37 | 0 |

The 95th percentile is unchanged (8 to 11 ft/s). B1's 17.1 ft/s is one frame of being pushed. Contact still moves a
robot at once: the 99th percentile of frame-to-frame acceleration is 41 to 75 ft/s2 (it was 92 to 345), the largest
246 to 433 ft/s2 (a robot stopped by a hub or wall in one frame). Where the exported track jumps across the field the
robot now takes seconds to get there, so it is away from its track meanwhile: up to 33 ft for 10554, 10 to 22 ft for
the others. Because shooting depends on where a robot is and how fast, the sixth job's scoring differs from the
fifth's: 837 launches (824 by robots, 13 human-player throws), 751 robot shots at a hub, 517 scored, 234 missed, 73
passes; red hub 217 balls (214 counted), blue 301 (292 counted).

**4. Field tags decode (`tag_redraw.py`, `finish.py --tags`).** Cause: the match is rendered at two-thirds size and
bent to the lens, which leaves a hub tag about 14 pixels across, 1.2 rendered pixels to a tag cell. The pipeline's
tag finder reads four hub tags (2, 11, 21, 24) in each of six frames of the real qm27 video, 15 to 17 pixels across,
and none in twelve frames of the fifth simulated match, nor in the raw render. Rendering at full size would double
the render time for a few hundred pixels. Instead the finishing step redraws each tag from its own image at the place
the known camera puts it, with black and white taken from the rendered tag and only where the mask shows the tag, so
whatever stands in front still hides it. For that, tags now have their own colour in the mask (mid grey, `id_colors`
`tag`, `idkey` on the tag's quad). Checked by Claude:

- Four frames of the sixth job rendered on the home PC (video frames 400, 1,931, 2,495, 3,071): the pipeline's finder
  decodes tags 2, 11, 21 and 24 in all four, each centre within 0.3 px of the stored qm27 camera model (the reuse
  check allows 2 px). 43 of 44 tag views were redrawn (11 tags face the camera; one was mostly hidden in one frame).
- A pretend robot painted into the mask over half of a tag: no pixel under it changed; over the whole tag: nothing
  redrawn.
- The fifth match's existing frames, redrawn without a mask as a trial only (not saved): four tags decode in six of
  six frames.

Not measured: the pipeline's whole reuse check on a simulated video with the fix (it needs a rendered clip), and the
image-shift figure (1.60 px in the test), which this does not change. The seven smaller tags on the walls (6 to 9
pixels across) are redrawn too but did not decode in these frames. `finish.py --tags always` redraws on an older
render whose mask has no tag colour: a tag then shows wherever the mask has no robot or ball, so it shows through a
person in front of it.

Corrected the same day: the tag's quad stands 8 mm proud of its surface so the render does not flicker, and the first
redraw put the tag there. Test frames through the North Bay camera showed it: decoded centres about 0.7 px from the
stored camera, in opposite directions for tags facing opposite ways. The redraw now uses the tag's true position
(`true_corners`). Decoded centres are then within 0.18 px of each event's stored camera for the provincials job
(tags 2, 11, 21, 24, four frames), 0.32 px for North Bay (tags 2, 9, 10, 11, 22, two frames) and 0.22 px for McMaster
(tags 2, 11, 21, 24, two frames).

**5. Human-player throws have a launch point (`build_job.py`).** `launch_xy` and `launch_height_m` (1.8 m) are now in
every replayed throw's record: 13 of 13 in the sixth job, and no launch is left without one (the fifth had 13
without).

Not done: the fifth match's videos still carry the old bar and unreadable tags. Finishing it again from its kept
render would fix both without a new render (about 36 minutes on the Mac); its robot speeds and throw records would
need a new render.

### Three whole matches through three events' cameras (14 December)

The owner's budget: three matches, up to $7. All three use the fixes above, scripted shooting, and the fast recipe
(four parts at once on one rented RTX 4090, Baku 0.5.1, OptiX, 8 samples, two-thirds size). Each drives a real match's
tracks through that event's own stored camera; the two new cameras were shown to the owner as single frames first.

| Job | Match driven, camera | Frames | Robot shots | Scored | Missed | Passes | Human-player throws (into a hub) | Render | Rented |
|---|---|---|---|---|---|---|---|---|---|
| `cmp2_qm75_v6` | 2026oncmp2_qm75, provincials camera (side-on, arena) | 4,943 | 751 | 517 | 234 | 73 | 13 | 2 h 21 min | 2 h 44 min at $0.464 an hour |
| `nob_qm18_v1` | 2026onnob_qm18, North Bay camera (end-on from the red end, gym) | 4,924 | 422 | 267 | 155 | 99 | 30 (18) | 2 h 17 min | 2 h 50 min at $0.464 |
| `ham_qm22_v1` | 2026onham_qm22, McMaster camera (side-on and high, gym) | 4,978 | 595 | 326 | 269 | 72 | 47 (36) | 2 h 02 min | 2 h 35 min at $0.454 |

Rent by time and price: about $3.75 for the three (storage and traffic not separated; the account's credit is shared
with the main session's machines, so the invoice was not split). All three machines were destroyed after their
pictures were copied to the NAS and every file's checksum matched (19,772, 19,696 and 19,912 files).

Checked by Claude on each finished match:

| Check | Championship | North Bay | McMaster |
|---|---|---|---|
| Bar read by the pipeline's reader through H.264, every 10th frame: score, clock, fuel cells | 495 of 495 | 493 of 493 | 498 of 498 |
| Same, shift cells (shown from teleop on) | 422 of 422 | 420 of 420 | 423 of 423 |
| Team numbers on the bar | 2,970 of 2,970 | 2,958 of 2,958 | 2,988 of 2,988 |
| Field tags the pipeline's finder decodes, 50 frames spread over the match | 2, 11, 21, 24 in 50 of 50 | 2, 9, 10, 11, 22 in 50 of 50 | 2, 11, 21, 24 in 50 of 50 |
| Largest distance of a decoded tag centre from the event's stored camera | 0.23 px (20 frames) | 0.27 px | 0.31 px |
| Tag redraws (tags in view x frames where any of the tag shows) | 53,168 (11 tags) | 68,936 (16) | 59,727 (18) |

Not checked: the pipeline end to end on any of the three (the main session's test), the hub views (they still give no
bumper reads; the two new matches use the provincials' hub-camera fit because only that event has one), and
`score.py` on a whole match.

Files: `data/work/synth_20261212/<job>/<render>/final/` (`render_match720v6` for the provincials job,
`render_match720` for the other two; the folders are links to the NAS): `broadcast.mp4`, `broadcast_1280w.mp4`,
`frames.mp4`, `frames_1280w.mp4`, `field_<i>.png`, `positions_truth.json`, `scoring_truth.json`, `truth.json`. The
twelve videos are on the share bucket and in `VIDEOS.md`.

Two things went wrong and were put right:

- The first assembly of the provincials match ran without the render's `timing.json` (the copy-back script kept the
  four parts' records in the scratch folder only), so `finish.py` took the scale as 1 and wrote every frame shrunk
  into the top-left corner. The line "field tags redrawn 0 times" gave it away. The merged record is now written into
  the render folder, `finish.py` stops when it is missing and the pictures are not the planned size, and the match
  was assembled again (37 minutes). Nothing from the wrong run was uploaded.
- The Mac's disk filled during assembly (1.1 GB free). The cause found was 8.7 GB of swap files, not the assembly's
  own output, which goes to the NAS. Four old test render folders (`auto4/render_clip720b`, `auto1/render_cycles`,
  `auto1/render_full`, `auto2/render_cycles`; 4,887 files, 2.9 GB) were moved to the NAS under the same names with
  every checksum compared, and links left in their place.

Assembly on the Mac took 37 to 43 minutes a match when nothing else was reading the NAS.

### Batch of 18 December: one simulated match per event

The owner asked for up to 24 simulated matches. 24 jobs were built, ranked so that each stored event camera gets one
match first (plan and build record: `data/work/synth_20261212/batch24/PLAN.md`; jobs on the NAS under
`synthetic_20261212/batch24_jobs/`). Whole matches were rendered on rented RTX 4090s with the recipe of 14 December
(four parts at once, Baku 0.5.1, OptiX, 8 samples, two-thirds size, both hub views). Measured cost: $1.37 to $1.50 a
match ($1.37 on average from Vast's own charge lines for a wave of five; $4.47 of credit for a wave of three, about
$1.49 each), rent, disk and traffic included. Each finished pass of pictures came home as one tar in four pieces,
md5-checked on the NAS, and was unpacked with every picture checked against the machine's list. Finishing ran on the
Mac's external disk with `finish.py --workers 4`, about 4.5 minutes a match.

Published, all ten (all four videos of each on the share bucket and in `VIDEOS.md`):

| Job | Match, camera | Frames | Robot shots | Scored | Missed | Passes | Human-player throws (into a hub) | Render, scene build included |
|---|---|---|---|---|---|---|---|---|
| `bar_qm46_v1` | 2026onbar_qm46, Georgian (side-on), arena backdrop | 4,937 | 788 | 478 | 310 | 0 | 112 (83) | 2 h 45 min |
| `tor_qm48_v1` | 2026ontor_qm48, Humber (closer, side-on), arena backdrop | 4,938 | 733 | 419 | 314 | 58 | 48 (42) | 2 h 35 min |
| `ham_qm47_v3` | 2026onham_qm47, McMaster (side-on, high), gym; render 2 | 5,000 | 648 | 426 | 222 | 170 | 30 (19) | 43 min |
| `wel_qm7_v1` | 2026onwel_qm7, Niagara (side-on, from further back), arena backdrop | 4,944 | 681 | 375 | 306 | 72 | 78 (55) | 2 h 24 min |
| `cmp2_qm3_v1` | 2026oncmp2_qm3, provincials Technology division (high, side-on), the hall's own arena | 4,935 | 726 | 401 | 325 | 95 | 20 (2) | 2 h 22 min |
| `win_qm61_v1` | 2026onwin_qm61, Windsor Essex (high, side-on), arena backdrop; ends at 0:09 | 4,688 | 645 | 394 | 251 | 107 | 45 (42) | 2 h 31 min |
| `cmp1_qm60_v1` | 2026oncmp1_qm60, provincials Science division (high, side-on), the hall's own arena | 4,922 | 828 | 567 | 261 | 51 | 52 (30) | 2 h 31 min |
| `nob_qm2_v3` | 2026onnob_qm2, North Bay (from the red end), gym | 4,928 | 597 | 416 | 181 | 11 | 30 (15) | 51 min |
| `cmp_f1m1_v1` | 2026oncmp_f1m1, provincials final 1 match 1 (high, side-on), the hall's own arena | 4,923 | 662 | 413 | 249 | 138 | 14 (9) | 2 h 27 min |
| `wat_qm10_v2` | 2026onwat_qm10, Waterloo (high, side-on), gym; render 2; clock filled for the last 53 s | 4,933 | 746 | 496 | 250 | 0 | 80 (55) | 49 min |

Checked by Claude: the bar read by `bar_check.py` every 10th frame with every cell right (494 of 494 for Georgian and
Humber, 500 of 500 for McMaster, 495 of 495 for Niagara, 494 of 494 for provincials Technology division, 469 of 469 for
Windsor Essex, 493 of 493 for division 1, North Bay and the final, 494 of 494 for Waterloo; team numbers all right); all
four videos of a match have the same frame count at 30 frames a second; eight frames of each broadcast video looked at
(and the first 40 frames of North Bay and division 1), and its clock read once a second. Known limits: Georgian, Humber
and Niagara use the arena backdrop, though their real venues look different; every hub view uses the Ontario
provincials' hub-camera fit (its own only for division 2); Windsor Essex's real recording stops with 0:09 on the clock, so
its simulated match ends there too (2 min 36 s; the bar holds 0:09 for its last 14 frames), a short recording, not a
clock fault; robots that begin the match on a bump can jolt in the first second (in Georgian, Niagara, Windsor Essex and
division 1 the pose data shows at most 7.5 in of lift and 20 degrees of tilt, the robots staying on their wheels;
nothing of it was seen in division 1's frames 0, 10, 20 and 30); North Bay qualification 2 is published as render 2
(`nob_qm2_v3`, rendered with the fix in `ride_sim.py`, 51 min with the 18 December recipe): red robot 8884 starts on
its wheels on the red bump and drives off it, on the flat floor from frame 20, as seen in frames 0, 10, 20 and 40;
render 1 (`nob_qm2_v2`, rendered before the fix) stays listed as the earlier version and keeps the fault, the robot
starting inside the bump, so it begins upside down in the air, tumbles about 12 ft toward the middle for 0.9 s past
the side of the red hub (never through it), lands on its wheels on open floor and is settled from frame 39 (1.3 s),
with its truth recording that motion as rendered; like every published match, North Bay's render 2 still shows black
balls in about one picture in seven (it was rendered without `vis_tick`); the plans of Georgian and Waterloo have no
passes; division 1's blue fuel counter ends a little over its target (371 / 360); Georgian's blue fuel counter runs past
its target (194 / 100 at 0:25) because the target changes when the real match's did, and Waterloo's red counter
likewise (199 / 100 at the end, its real target turning to 360 only after the video ends); McMaster's bar has no shift
counter (the real export had none). Clock fill: where the real match's export has no clock reading (Waterloo's last
53 s; McMaster's four stretches of 14.2 s, 12.8 s, 12.3 s and the last 3 s) the bar's clock, and at Waterloo the shift
counter and arrows, are filled by `clock_fill.py` rather than read, and the truth files list the filled stretches;
both clocks, read once a second, count down with no hold over 1.3 s outside the pause before the driver period and no
upward jump. Waterloo and McMaster are published as render 2 (`wat_qm10_v2`, `ham_qm47_v3`, rendered again on 18
December with the hub shift-change repair, the bump-start fix and without the black-ball fault): the hubs now go dark
and lit in turn to the end of the match (Waterloo's render 1 left the red hub dark from the last shift change to the
end, so its red robots stopped shooting, 286 red robot shots against 347 now; McMaster's earlier versions never had a
dark hub), and the black balls are gone (896 and 752 frames before, none now by the same scan). The earlier versions
stay listed in `VIDEOS.md`: Waterloo render 1, McMaster render 1b (clock filled) and render 1 (with the clock gaps).
Render 2's times in the table are one part's render, four parts at once. Not checked: the pipeline end to end on these
matches, `score.py`, and the hub views (still no bumper reads).

### A faster render recipe, and the cause of the black balls (18 December)

The owner asked for the render to be made cheaper before rendering a match for every event. Trials on a rented RTX
4090 (records: `data/work/synth_20261212/batch24/opt/OPT.md`) found three changes that leave the pictures as they
were, all options that are off unless asked for:

- **Build once.** Each of the four parts used to build the scene itself, about 19 to 21 minutes each. With
  `bulk_keys` the keys of an object are written a whole curve at a time (the same curves, about 1.1 million keys),
  the scene builds in about 80 s, is saved, and every part opens it in about a second (`ONCE=1` in
  `vast/start_parts.sh`).
- **Parts that share the card.** Baku's sessions took turns on the card. With CUDA MPS started first (`MPS=1`) they
  work at the same time: 2.3 to 2.9 times the speed.
- **Six parts** instead of four (the third argument of `start_parts.sh`); 21.8 of 24.6 GB of card memory at the peak.

Proved on one whole match: North Bay qualification 2 rebuilt with the start fix as `nob_qm2_v3` (4,928 frames, picture,
mask and both hub views, 8 samples, two-thirds size, OptiX). From the start of the build to the last picture 51.3
minutes, 0.61 s of wall time per match frame, the machine rented for 54.9 minutes, about $0.62 for the match ($0.44
rent and disk, $0.18 for 14.8 GB of traffic out), against about 2 h 25 min and $1.37 with the recipe of 14 December.
Against `nob_qm2_v2`: the thrown robot is fixed (frames 0 to 60 differ; the red robot tops out 5.4 in up and 20.7
degrees over while driving off the bump); from frame 60 on 4,653 of 4,868 masks are identical and the rest differ by
edge pixels of one blue robot (to frame 730) and the last two frames; `bar_check.py` every 10th frame: every reading
right, team numbers 2,958 of 2,958. Cheaper picture settings were also tried and save little (hub views at half size
and 4 samples: 6%; the field at 52% size: 15%; 4 samples: 21%); leaving the hub views out would save about 25 minutes.

**Black balls.** About one picture in seven of every whole match so far has a ball drawn black, sometimes half black
or with a dark smear (the detector `blackball.py` finds 669 such frames in `nob_qm2_v2` and 666 in v3, and misses
some behind clear panels). The mask is never wrong, only the picture. Cause, found in trials of 120 frames
(`data/work/synth_20261212/batch24/wave3/blackball/`): with `order: 'sequence'` Cycles keeps the scene on the card
between frames, and on frames where only positions change that kept scene goes wrong for single balls. Frames on
which some object is shown or hidden, and the first frame of a run, reload more of the scene and never have a black
ball (0 of 669 hits fall on the 1,018 such frames; about 140 would by chance). Ruled out: the saved scene, the
denoiser, several parts sharing the card. Turning motion blur off or not keeping the scene (`seq_persistent: false`)
both remove them, the first at the cost of the blur and the second at 1.9 times the time. The fix that costs nothing
is `vis_tick: true`: a 0.1 mm speck 500 m under the floor, shown on every other frame, so something is shown or
hidden on every frame. With it: 0 black-ball frames in two runs of the 120 frames (55 and 53 without), the two runs
alike, masks identical to the match's on all 120, the hub views fixed too.

Since confirmed on whole matches: waves 4 and 5 rendered four whole matches with `vis_tick` (Waterloo qualification 10
and McMaster qualification 47 again, `wat_qm10_v2` and `ham_qm47_v3`; Daly qualification 45 and Einstein semifinal 5,
`dal_qm45_v4` and `ein_sf5m1_v2`) and none has a real black ball. `blackball.py` still flags a few frames (1, 3, 6 and
128); the crops looked at (all of the first three matches', 8 of Einstein's 128) show shadowed ball edges against the
wall, balls in a ramp slot, slots in the structures and a bumper shadow. Against 896 and 752 black-ball frames in the
earlier Waterloo and McMaster renders. Matches published before wave 4 still have the fault.

### Copying the real broadcast's layout (19 December)

The owner's rule: a simulated match copies the screen layout of the real broadcast of its event,
always, starting with two matches of the 2026 Championship. `broadcast.py` holds named layout records (`ontario`,
`cmp2026`, `cmp2026_einstein`), picked by event key in `build_job.py` (`--layout auto|<name>`). A job without a
`layout` key is drawn by the old Ontario code, byte for byte as before: proved on re-finishes of two jobs and light
re-builds of two more (records: `data/work/synth_20261212/champs_layout_20261218/NOTES.md`; code in commit 76128d3).

The championship layout was measured on 8 real frames each of Daly qualification 45 and Einstein semifinal 5 match 1:

- Field picture rows 0 to 702 of the 1920 x 1080 frame; the pipeline's 540-row window is rows 160 to 699 (Ontario's
  is rows 0 to 539).
- Bottom views: blue on the left, 935 x 334 at (0, 746); red on the right, 930 x 334 at (990, 746). Ontario has red
  on the left, both 955 x 535 from row 545.
- A stone strip in rows 703 to 745 and a pillar between the views; the banner at x 510 to 1408, rows 983 to 1056.
- The small score bar 900 rows higher than Ontario's, blue on the left. Einstein has the playoff bar: alliance
  names, team numbers in a row underneath, the bracket label, fuel counts only.
- Stand-ins: the stone, pillar, arches and banner are flat colour; no logos, team icons, division icons or sponsor
  marks. The field view shows the venue hall's wall and a thin crowd where the real one shows a dark, full arena.
  Other divisions were not measured (assumed to match Daly).
- Truth, `field_*.png` and tags stay in the 540-row window (`truth.json` records `window_y0` 160).

Rendered on a rented RTX 4090, five parts at once (six ran out of card memory at 23.2 GB), with `vis_tick`. Daly:
104 min 41 s from the start of the build to the last frame, 1.26 s of wall time per match frame; Einstein 96 min 19 s,
1.16 s. About $1.15 a match against $0.60 to $0.66 for an Ontario match; the whole run $2.35. The cause is the field
picture: rendered at 5.0 MP (Daly) and 4.3 MP (Einstein) against 1.6 MP for Ontario, and the time follows the pixels.
Not tried: rendering only the rows that are shown, or a lower render percentage.

| Job | Match, layout | Frames | Robot shots | Scored | Missed | Passes | Human-player throws (into a hub) | Render, build to last frame |
|---|---|---|---|---|---|---|---|---|
| `dal_qm45_v4` | 2026dal_qm45, Daly division, championship division layout | 4,984 | 775 | 544 | 231 | 73 | 59 (38) | 1 h 45 min |
| `ein_sf5m1_v2` | 2026cmptx_sf5m1, Einstein semifinal 5 match 1, Einstein layout (playoff bar) | 4,989 | 638 | 464 | 174 | 190 | 1 (1) | 1 h 36 min |

Checked by the render agent: `bar_check.py` every 10th frame with every value right (Daly team numbers 2,994 of 2,994;
Einstein's team numbers are not read on the playoff bar), the clock never off by more than 1 s; the black-ball scan's
6 hits (Daly) and 128 frames (Einstein), crops looked at (all 6, and 8 of the 128), none a real black ball; frames at
five moments beside the real frames and the test stills. Start pose: Daly's R3 starts on the bump crest (2.6 in, 12.5
degrees), all else flat. Checked by Claude when publishing: frame count and rate of all eight videos, the clock once a
second over both matches (even, no hold or jump), six broadcast frames of each in the championship layout, nothing
black or torn. The simulated scores run well below the real ones (Einstein's endgame 214 to 244 against the real 658
to 573; Daly 331 to 258 against the real 290 to 383 at 0:04): the shot simulation, not the layout. All eight videos
are on the share bucket and in `VIDEOS.md`.

### First whole renders with the new ball physics (19 December)

The owner's complaint was that balls clipped into the bumps; every video published until then shows it. Two matches
were built again with the new floor fuel (`--fuel-floor field`, commit a70d31a: balls ride the bumps and stop against
the trench bases, depots, towers and outpost; see "Fuel on the bumps" and "Fuel against the field's other parts" above)
and rendered whole, with the same arguments as their published builds, so the robots drive exactly as before.
`ball_cut_check.py` on both builds: 0 ball-frames inside any part of FIRST's field model (the published renders had
71,787 and 68,090 inside a bump alone).

| Job | Match, layout | Published as | Frames | Robot shots | Scored | Missed | Passes | Human-player throws (into a hub) | Render, build to last frame |
|---|---|---|---|---|---|---|---|---|---|
| `ham_qm47_v5` | 2026onham_qm47, McMaster, Ontario layout, gym | render 3 (`sim_2026onham_qm47_r3_*`) | 5,000 | 670 | 451 | 219 | 184 | 30 (20) | 47 min 25 s, six parts |
| `dal_qm45_v6` | 2026dal_qm45, Daly division, championship layout | render 2 (`sim_2026dal_qm45_r2_*`) | 4,984 | 785 | 552 | 233 | 74 | 59 (40) | 1 h 52 min 58 s, five parts |

Both on one rented RTX 4090 (EPYC 9474F host, $0.49 an hour with its disk), one after the other: Cycles on OptiX with
the card in use and the processor not (the setup probe and every part's timing record say so), `vis_tick`, card memory
at most 21.6 GB. Rented 2 h 46 min, $1.82 in all with traffic. Every picture (20,000 and 19,936) md5-checked against
the machine's list; the tar pieces are on the NAS under `synthetic_20261212/batch24c_renders/<job>/w6_tars/`, the
finished results under `.../render_match720/final/`, the jobs' small files under `batch24c_jobs/`. Daly took 8 min longer
than its first render (1 h 45 min): 4.63 s against 4.38 s per part-frame for the field picture.

Checked by Claude, not by a person: `bar_check.py` every 10th frame, every value right (McMaster 500 of 500 frames,
team numbers 3,000 of 3,000; Daly 499 of 499, shift counter 424 of 424, team numbers 2,994 of 2,994; the clock never
more than 1 s off the match's events); the black-ball scan (McMaster one hit in 5,000 frames, a ball inside a robot's
hopper behind its dark side, not a black ball; Daly none); five moments of each with zoomed crops of the near bumps,
trench bases, depots and towers; hubs lit and dark as the shifts say. Side by side with the old render on the same
frames (8 s at a near bump): the old one shows flat yellow caps of balls sunk in the bump's faces, the new one whole
balls on the faces that roll down to the foot. Still not right: balls do not stack, so the piles at a bump's foot,
against a depot tube or along a wall are one layer deep and often a neat row; Einstein semifinal 5 and every other
published match still have the old ball physics. Not checked: the pipeline on these renders, the field videos frame by
frame, the clock once a second (only the bar check's reading of every 10th frame). Records, contact sheets and the two
side-by-side clips: `data/work/synth_20261212/bump_balls_20261219/render/`.

### An outside review of the whole setup (19 December)

A second model (OpenAI's Codex, GPT-6.3-Astra at its xhigh effort) read all of this folder, the notes and the saved
results, and compared single frames of four real broadcasts with our simulated ones (McMaster 47, Waterloo 10, Daly 45,
Einstein semifinal 5). It rendered nothing and changed nothing. Its report and 33 real-against-simulated sheets are in
`data/work/synth_20261212/codex_review_20261219/` (`REVIEW.md`, `sheets/`, the brief it was given in `BRIEF.md`; made
from real broadcast frames, so they stay out of git). Its conclusion: the simulated matches are good for catching
tracking failures after a code change, and not a fair test for choosing between the bumper reader and the visual
matcher. Findings re-checked by Claude against the files, all of which hold and none of which is fixed yet:

- **The simulation favours reading numbers.** Reads that agree with the final name, four matches: 1,777 on the real
  exports, 3,693 on the simulated ones (`identity_reads`); each of the 24 teams has more in simulation.
- **Robot bodies are mostly generic.** `robot_kit.py` has nine named profiles; in these four matches only 5409 and
  11227 use one. The other 22 are generic kits with the same upright lettering on all four sides.
- **The ID mask treats clear panels as solid.** Every CAD part gets `id_none` in the ID pass (`baku_render.js`,
  `setPass`), so a bumper number readable through the rail panel is marked hidden (Einstein frame 0, 3506 and 6329).
  The hidden-or-visible bands of the reader-against-matcher scoring rest on this mask.
- **Aiming skill repeats by slot.** `shot_plan.profiles` deals the six aiming spreads by slot order from the seed, and
  every job used seed 1: blue slot 3 is always the best shooter and red slot 1 the worst.
- **Scoring truth at the edges.** Robots can launch fuel they never held (`launched_more_than_held`: 8 for 1727 in
  `dal_qm45_v4`, 6 for 5031 in `bar_qm46_v1`), and `f_end = max(src) + 1` can credit a ball one frame after the video.
- **The machine-release check ignores a failed merge.** `finalize.sh` of the fifth and sixth waves prints `DESTROY-OK`
  without using the merge's exit status. The runs so far had complete frame counts.

Reported and not re-checked: the two lower hub views at Ontario events are off by up to 191 pixels (a borrowed fit)
while the main view is within 3.5 pixels at shared field markers; leaving North Bay 2 and Ontario Science 60 out of the
twelve-match comparison reverses its result; one lighting setup for every venue (Daly's real carpet much darker,
Einstein's balls brighter, our carpet grain 2 to 8 times too strong); no people at the near rail; Einstein's simulated
match counts 448 balls where the real one had 1,259; `finish.py` would let a missing picture shift the video against
the truth without an error; score-bar targets are copied from the real bar.

### A realism study on one match, by the same outside model (19 December)

The owner asked for a long Codex run (GPT-6.3-Astra, goal mode, one rented RTX card with a spending cap) to make one
team 610 match, `2026oncmp2_qm75`, look as close to its real broadcast as it could, and to speed the render up. It
ran about 5 h 15 min and ended by itself. Its own report, notes and comparison sheets are in
`data/work/synth_20261212/codex_realism_20261219/` (`REPORT.md`, `RUN.md` to repeat it, `CHANGES.md` file by file);
the jobs, movies and the training package are on the work disk under `frc-synth-work/codex_realism/`. None of that is
in the repository: the sheets show real broadcast pictures, and the new broadcast movie carries small marks and six
team icons cut from a real frame (`broadcast_marks.py` cuts them at run time on the Mac; no picture is stored here).

Everything below is **Codex's measurement, not re-checked by Claude**, except where it says so.

What it built (all opt-in; the earlier recipe keeps its defaults):

- **Six team-specific robots** in place of the stand-in kit: `robot_profiles.json` (one description per team),
  `competition_kit.py` (upper structures on the kit drive), `sleeve.py` (bumper cloth and digits from geometry),
  put on a job with `apply_look.py --profiles`.
- **A look per event**: `event_looks.json` + `event_look.py` (venue, lamps, carpet, metal, nets, camera fits) and
  `finish_camera.py` (lens falloff, response curve, grain, compression); `venue.py`, `people.py`, `broadcast.py`,
  `tag_redraw.py`, `synth_camera.py` changed to serve it.
- **Headings read from the real video** in place of travel direction: `heading_study.py`, `heading_views.py`;
  `build_job.py --headings-file`. Also per-robot hoppers and intakes (`fuel_sim.py`, `shot_plan.py`,
  `contact_sim.py`, `build_job.py --hopper-profiles` and related switches).
- **A faster render**: `render_prep.py` (rigid parts merged 279 -> 12 objects, flight keys 947,700 -> 242,111, a
  cropped field render), `baku_render.js` (instanced fuel in 18 groups, grouped ID frames, a reusable field scene, an
  OptiX guard), `vast/realism_range.sh`, `vast/realism_pull.py`, and `finish.py --strict` / `--no-field-pngs`.
- **Checks and exports**: `truth_check.py`, `replay_check.py`, `sequence_check.py`, `camera_study.py`,
  `hub_study.py`, `realism_refs.py`, `realism_study.py`, `realism_score.py`, `identity_study.py`,
  `speed_compare.py`, `matcher_crops.py`, `training_archive.py`; `truth_pack.py` gained a precise whole-match pack.

| Measure | Before | After |
|---|---|---|
| Median robot crop colour error, 102 matched crops | 30.85 | 12.18 |
| Same, team 610 | 28.39 | 10.13 |
| Right robot of three by simple image features, 211 real crops from 18 other matches | 103 | 168 |
| Heading miss against the real crops | 61.9 deg | 11.3 deg |
| Tracker detections more than 2 ft from the replay, of 23,444 | 1,782 | 196 |
| Render time, the same 24 stills, per still | 6.32 s | 5.24 s (17.1% faster) |
| A 240-frame test | 160.4 s | 111.4 s |

The whole match (4,943 frames) rendered on OptiX with 5 workers in 44 min 18 s, about $0.55 to $0.59 of rental; its
estimate for 24 such matches is about $14, plus 15 to 35 min of review per repeat match and 2 to 4.5 h of modelling
per six new teams. Tried and rejected after measuring: turning off sampling of decorative lamps, the OptiX
denoiser, lower bounce caps.

Checked by Claude: two comparison sheets viewed (the six robots, and one whole frame at 1:23 left: the new robots
and lighting are clearly closer to the broadcast); the whole-match movie is 1920 x 1080 with 4,943 frames; every
changed Python, JSON and shell file compiles or parses, and `baku_render.js` parses when wrapped the way Baku runs
it; the changed files hold no private paths, hosts or keys. The rented machine was destroyed; the run cost about
$3.20 of a $4.50 cap.

Not checked, or not done:

- Codex's numbers above, its claim that the earlier recipe still builds byte for byte the same (its own test:
  `compatibility.json`, a 300-frame build of this match with no differences on the files it compared), and its
  evidence that the timings ran on OptiX.
- The trained visual matcher was not run on the new crops; the identity test used simple image features only.
- It says the render can still be told from the broadcast: repeated spectators, no reflections in the glass, 2935
  too full of balls, blue robots confused when bumpers are hidden. Simulated scores are 190 and 355 against the real
  353 and 626.
- No existing simulated match was re-rendered with the new look.

### A second realism pass: how each robot shoots, the carpet, the field and the people (20 December)

The owner asked for the same kind of Codex run to keep going on `2026oncmp2_qm75`: some robots send several pieces of
fuel at once from a wide mechanism, others from one or more turrets. The carpet and everything in and around the field
were part of it too. It ran 6 h 4 min on one rented RTX 4090 and ended by itself. Its report
and sheets are in `data/work/synth_20261212/codex_realism2_20261220/` (`REPORT.md`, `RUN.md`, `SHOOTERS.md`,
`TRIALS.md`); jobs, movies and the training package are on the work disk under `frc-synth-work/codex_realism2/`.
Six short review clips went to the owner as each piece was finished, then one whole-match render (`VIDEOS.md`, last
section). As before, the sheets and the score bar's small marks come from real frames and stay out of the repository.

Everything below is **Codex's measurement** unless it says "checked by Claude".

What it built (all behind options; the earlier recipes keep their defaults):

- **A shooter per team**, read from the real video of several matches: 610 has two heads that aim separately, about
  13 inches apart; 2935 a wide hood with two paths; 8089 and 10554 wide rollers with three; 2852 one turning head;
  9098 one fast fixed stream. `robot_profiles.json` holds the descriptions, `shooter_feed.py` the feed (it cannot
  release a ball the tray does not hold), `shot_plan.py` and `shot_sim.py` the aim and flight, `competition_kit.py`
  and `apply_look.py` the moving parts. `build_job.py --team-shooters` switches it on, with `--driver-cues`,
  `--hub-returns`, `--outpost-cues`, `--rolling-start`, `--fuel-pen` and `--position-marks`.
- **Human players** who reach, lift and throw (`outpost.py`).
- **Carpet, field and hall for this venue** (`arena_detail.py`, `arena_venue.py`, `event_looks.json`,
  `people.py`, `venue.py`, `finish_camera.py`): carpet colour and grain per camera, wheel tracks, tape, glass
  reflections, field paint, camera crew, desk, seating, lamps. `apply_look.py --venue-detail carpet|field|arena`.
- **Checks**: `shooter_check.py`, `pile_check.py`, `carpet_study.py`, `field_study.py`, and a per-frame load check
  in `truth_check.py`.

| Measure | 19 December | 20 December | Real match |
|---|---|---|---|
| Simulated fuel score, red / blue | 190 / 355 | 323 / 625 | 353 / 626 |
| Average gap on the score timeline, red / blue | 74 / 66 balls | 20 / 18 balls | |
| Carpet colour gap in the finished movie, wide / red / blue view | 17.3 / 12.2 / 11.2 | 5.7 / 6.7 / 7.0 | |
| Whole match on one RTX 4090, five workers | 44 min 18 s | 43 min 40 s | |
| Peak card memory | 18,176 MiB | 20,149 MiB | |

The whole match (4,943 frames) passed its truth checks; rent and picture traffic about $0.54, or $0.66 counting the
time the card waited for transfers.

Checked by Claude: the whole-match movie is 1920 x 1080 H.264 with 4,943 frames; four frames looked at (12 s, 55 s,
100 s, 148 s) are coherent, with the score bar, both hub views and people in place; with the old options the
Championship job `2026dal_qm45` builds byte for byte as it did before this code (39 files, SHA-256); the changed
files compile and hold no private paths, hosts or keys. The rented machine was destroyed.

Not checked, or still wrong by Codex's own account:

- Its numbers above, and its shooter readings (it rates them high for 610's two heads, 2852 and 9098's single
  stream, moderate for exactly three paths on 8089 and 10554, lower for 9098 being fixed).
- 10554 picks up too few balls at the wall late in the match; red runs short; blue gets up to 65 ahead mid-match.
- Piles of balls look too yellow and bright; the stands repeat and the crowd stands still; shadows under bumpers are
  too dark.
- With the lower half hidden, a simple image test confuses 610 with 9098 or 2935. No gain in telling robots apart
  was shown, and the trained visual matcher was not run.
- Only this match and this venue. No other simulated match was re-rendered: the owner wants one rendering called
  final first.

### The render made cheaper: section 4 of the performance review, implemented (20 December)

A second Codex run the same day implemented and measured six proposed changes, on `2026oncmp2_qm75` and the Championship job
`2026dal_qm45`, on its own rented RTX 4090. Report: `data/work/synth_20261212/codex_perf_20261220/REPORT.md`
(`RUN.md` has the commands).

| Per match (Codex's measurement) | Before | After |
|---|---|---|
| Championship (Daly), whole match rendered | 111 min, 21.9 GB, $1.22 | 44 min, 5.2 GB, $0.44 |
| Ontario, projected from 240-frame pairs | 44 min, 15.3 GB, $0.56 | 41 min, 5.3 GB, $0.42 |
| Job build on the Mac, Ontario / Championship | 713 s / 207 s | 247 s / 92 s |

What changed in the code:

- **On by default:** the faster job build (`build_job.py`, `field_model.py`, `fuel_sim.py`, `synth_camera.py`; same
  bytes out); the timer and hub lights keyed in the scene, so each pass of a contiguous range renders in one call
  per worker (`baku_render.js`, `"continuous":false` restores the cuts); for wide layouts, `render_prep.py --border 67`
  keeps the picture's origin and drops only unused rows.
- **Options:** `BAKU_VERSION=0.7.5` in `vast/realism_range.sh` (private settings with `gpu_slots` and
  `max_gpu_sessions` equal to the worker count; with the installed limit of three sessions 0.7.5 is 45 to 53%
  slower, with them it is 5 to 10% slower than 0.5.1, masks identical, which is inside the owner's 10% limit);
  `vast/realism_pull.py --webp` (lossless packed transfer, 65 to 76% fewer bytes, `vast/webp_stream.py`);
  `"sample_floor_curves":true` when building a scene with grouped fuel (this is what halves the Championship
  render); `render_prep.py --fisheye` (faster field picture, visibly different, off).
- **Tried and dropped:** no light sampling on camera-only emitters, a re-aimed ID camera, binary upload of fuel and
  keys, CAD decimation.

Checked by Claude: the records behind the headline rows; three comparison sheets; the Mac-side code read; the
Championship job built from the original code and from the new code gives the same 39 files (204 s against 91 s);
after merging with the realism code, the same Championship job again gives those 39 files and the realism job (test 54 recipe) gives the same 41 files as the job that was rendered, in 104 s. **Not re-run by Claude:** any GPU timing or mask comparison, and
the merged `baku_render.js` has not rendered a frame yet (both rented machines were gone by then), so the first
rented render with it starts with a short checked clip.

One open fault: on the rebuilt Championship scene a thin strip of background along the far rail is brighter on some
frames; cause unknown; no robot pixel involved.

### Twelve events in one night: per-event robots, layouts and venues (20 to 21 December)

The owner asked for one whole simulated match for each Ontario district event, the two Ontario provincials events and
two Houston events, each with that event's real screen layout and six robots modelled on that event's real robots,
as ground-truth matches to test models against. Three Codex agents (model `gpt-6.3-astra`) worked one rented
RTX 4090 each from 22:30 on 20 December to about 07:45 on 21 December, four matches an agent, in the new look of
19 and 20 December. All twelve finished and were packaged. Rented-card cost of the night: about $15.15 of Vast credit.

| Match | Event | Frames | Simulated score | Real score |
|---|---|---:|---|---|
| `2026onham_qm47` | McMaster | 5,000 | 378–391 | 423–458 |
| `2026onnob_qm2` | North Bay | 4,928 | 213–231 | 221–278 |
| `2026ontor_qm48` | Humber | 4,938 | 302–246 | 281–220 |
| `2026onosh_qm55` | Durham | 4,932 | 231–253 | 205–242 |
| `2026onwat_qm10` | Waterloo | 4,933 | 103–406 | 117–439 |
| `2026onwin_qm61` | Windsor Essex | 4,688 | 156–427 | 158–496 (at the broadcast's cut, 9 s left) |
| `2026onbar_qm46` | Georgian | 4,937 | 405–144 | 381–133 |
| `2026onwel_qm7` | Niagara | 4,944 | 215–280 | 218–276 |
| `2026oncmp1_qm60` | Ontario provincials, Science division | 4,922 | 305–599 | 286–671 |
| `2026oncmp_f1m1` | Ontario provincials, Final 1 | 4,923 | 553–572 | 645–609 (winner reversed) |
| `2026dal_qm45` | Championship, Daly division | 4,984 | 382–290 | 387–280 |
| `2026cmptx_sf5m1` | Championship, Einstein semifinal 5 | 4,989 | 643–607 | 672–589 at the last live display |

Red first. Card time 54 to 94 minutes a match. The packages (one zip a match: `broadcast.mp4`, the clean field
picture `frames.mp4`, `truth.json`, `positions_truth.json`, `scoring_truth.json`, robot masks for every frame of
all three cameras, matcher crops, a guide and checksums) are private and listed with sizes, checksums and cautions
in `data/work/synth_20261212/events13_20261220/PACKAGES.md`; the whole videos are in `VIDEOS.md`. The agents'
reports (how each robot was modelled, how fast each shoots, every check) are `a1/`, `a2/`, `a3/REPORT.md` beside it.

**What is new in the code** (merged into one code base on 21 December, commit `a6b5ab1`):

- `robot_profiles_<event>.json` (78 profiles of 67 teams with the reference match's) and `event_looks_<event>.json`
  (camera fits, venue, seating, fuel pen, hub returns) for each of the twelve events. Eight teams are modelled at
  more than one event, each appearance on its own: 865 (3), 2056 (4), 1334, 2935, 4678, 7480, 7558, 10611 (2 each).
- District venues (`district_gym.py`), the district score bar (`district_bar.py`), new robot mechanisms
  (`district_kit.py`, `preload_rack.py`, `modular_rack.py`, `modular_launcher.py`), exact flight truth
  (`precise_flights.py`).
- Truth for the two alliance cameras, in three formats because each agent made its own: `view_truth.py`
  (`views/` in the package: McMaster, North Bay, Humber, Durham), `district_alliance_truth.py` (`ends/`: Waterloo,
  Windsor Essex, Georgian, Niagara) and `alliance_truth.py` (`alliance/`: both provincials events and both Houston events).
  `training_archive.py` packages each (`--views`, `--alliance-masks`, `--alliance`). Each package's own index file
  gives the layout; they were not renamed to one form.
- `baku_render.js`, `vast/probe.js` and `vast/ray_probe.js` are wrapped in `return (async () => { ... })();` so
  `node --check` can read them. A wrapped script returns its result as before (checked by Claude with a two-line
  script on the home PC's Baku 0.7.2).
- `replay_2026.py` with `replay_sources/` recovers the exact script text an overnight job recorded, for rebuilding
  one of the twelve to the byte. New work uses the live script.

**Proof that one code base still makes all twelve** (the merge agent's, repeated in part by Claude): the reference job
of `2026oncmp2_qm75` rebuilt to 47 of 47 identical files; the twelve match jobs to 590 of 602 identical files, the
other twelve differing only in the build time recorded in `look.json`; the truth of three packages (Durham, Georgian,
Daly) re-made to 61,327 of 61,327 identical zip members; 78 Python files compile, the JavaScript passes
`node --check`. Claude read all 20 checksum lists (62,128 of 62,140 pairs equal, the twelve `look.json`), compiled
the files again, and rebuilt Georgian itself: 50 of 51 files identical, `look.json` differing only in `elapsed_s`.
Not tested by the merge: a fresh render with the merged script (the first is the black-ball re-render below).

**Checked on the packages**: by the agents, every score-bar reading, positions and masks, launches against fuel
totals; by Claude, eight packages (zip test, frame counts of both videos against truth and masks, checksums) and a
frame of each match's clip; by the main session, all twelve (checksums, counts with no off-by-one, masks against
`visible_px` and `box_visible` on 23,766 robot-frames, 0 mismatches). The real match window could not be checked for
Durham, Daly and Einstein. No person has reviewed them.

**Shimmer on the robots (21 December).** The owner saw the robots shimmer in the field picture. A study
(`data/work/synth_20261212/aa_20261221/REPORT.md`) found two causes, too few samples on thin robot parts and
frame-to-frame noise on robots standing still, and the fix now in the scripts: `"field_aa":{"samples":16}` on the
sequence field colour pass and `finish.py --steady-robots`. The ten Ontario matches were rendered again that way
(field colour only, IDs and truth kept; packages `<match>_synthetic_s16.zip` under
`frc-synth-work/s16/delivery/` on the work disk, videos with `_s16` in the name). The raw alliance-camera colour
pictures had been deleted after the first finish, so each new `broadcast.mp4` reuses those windows from the first
video (a second encode, 43.4 to 46.6 dB by the agent's measure) through `finish.py --reuse-broadcast`. Keep the
raw end-view colour if a match may need its field redone. Daly and Einstein use the screen layout, which the
steadying filter first refused; the agent added a window-safe path for it. Both are delivered.

To redo only the field picture of a finished match:
1. Render with `BAKU_VERSION=0.7.5 vast/realism_range.sh` and `EXTRA='"view_percentage":100,"group_id":true,
   "field_aa":{"samples":16},"cycles":{"denoising_use_gpu":true},"views":false,"id":false'` (one line). Workers now start five seconds apart (`STAGGER`), because five OptiX workers opening Daly's scene at
   once failed.
2. Pull with `realism_pull.py --colour-only --webp --keep-records`. It keeps the small lossless `.wpr` records
   (`vast/field_records.py`) instead of PNGs. Link the match's saved `id_*.png` files into the render folder.
3. Check with `fuel_guard.py --kept-ids --reference <first render>`; repair stretches go in with `--replace`/`--stage`.
4. Finish with `finish.py --strict --video --steady-robots --reuse-broadcast <first broadcast.mp4>`
   (`reuse_broadcast.py`). `package(..., readme=...)` in `training_archive.py` takes the first README plus a dated note.

`vast/test_records.py` covers the records and the guard. The run's own scripts (queues, early transfers, package
comparison) are archived in `data/work/synth_20261212/s16_20261221/scripts/`.

**Known faults and limits.** In the first versions every ball on the floor was drawn black in the field picture for
32 frames in three matches (Georgian 3564 to 3575, McMaster 3990 to 3994 and 4882 to 4894, Windsor Essex 4458 and 4459);
found by a scan of every frame of all twelve field videos on the home PC, which found none in the other nine.
Corrected on 21 December (packages and videos with `_r2` in the name; truth, labels and masks byte-identical). The
fault is not understood: the same saved scene rendered again in full went black at other frames (Georgian 4415 to
4424, McMaster 3649 to 3675) though `vis_tick` was on, so it comes and goes with the state of a long GPU render of
the instanced balls. The workaround is a check and repair step before finishing: `vast/fuel_guard.py` compares the
raw field colour with the white ball IDs, a flagged stretch is rendered again alone
(`FRESH_FIELD=1 realism_range.sh`, pulled with `realism_pull.py --field-only`) and staged in place of the bad
frames. A plain range without the guard can still go wrong. A Codex agent's scan for single black balls in the
other matches gave 47 candidates (37 Daly, 10 Einstein), all yellow balls with dark edges by its review; not
checked by this session. The provincials final's winner is
reversed. No climbs at Einstein. Crowds are sparse or repeat. Look-alike tests against real crops are weak for
several robots (the agents' own numbers: 62% of 1,536 crops for agent 1's 24 models, 484 of 864 for agent 2's,
24 of 71 at Einstein). Provincials Science and Final 1 share teams with the reference match, so they belong on the
test side of a mixed split; keep every frame of a match in one split.

**Building a match for another event** (the merge agent's recipe, checked against its rebuild runner):

1. Write `robot_profiles_<event>.json` (keyed by team) and `event_looks_<event>.json` (keyed by event: field and
   alliance camera fits, materials, seating, venue detail, fuel pen, hub returns). Exported tracks, calibration,
   headings, cues, corrections, art and score-bar marks stay private.
2. `build_job.py --match … --dashboard … --camera-from … --calibration … --clip START:STOP --art … --cad … --out …
   --hopper-profiles <robots> --fuel-pen <event file> --hub-returns <event file>` with `--shots scripted --fuel-floor
   field --venue auto --guide-crossings --intake-fuel --aimed-fuel --reach-intakes --p-collect .94 --team-shooters
   --rolling-start`, plus `--headings-file`, `--driver-cues`, `--outpost-cues`, `--position-marks` as the match has
   them (`--sim-targets`, `--sync-wall-clock`, `--precise-flight-truth` are optional).
3. `apply_look.py --job <physics> --out <look> --all-vertices --profiles <robots> --event <event> --settings <event
   file> --dashboard … --venue-detail arena` (`--keep-field-camera` keeps the physics calibration), then
   `render_prep.py --job <look> --out <job> --thin-flight --merge-rigid --border 67` and `shooter_check.py`.
4. Choose the alliance-camera truth format before rendering (`view_ids`, `view_percentage` 100), render as in the
   20 December recipe, finish strictly, then `truth_check.py --labels`, the matching camera exporter,
   `truth_pack.py --precise`, `matcher_crops.py --rate 2` and `training_archive.py` with the matching option.

### A third realism pass: tags, bumpers, foam and per-event colours (22 December)

Made overnight on `2026oncmp2_qm75` by an Opus 5.6 agent, reviewed by Claude, not yet accepted by the owner. Everything
sits behind one option, `apply_look.py --refine refine_2026.json`. Without it a job builds as before, to the byte.
Full record, run commands and sheets (private): `data/work/synth_20261212/realism3_20261222/` (`REPORT.md`, `RUN.md`).

- **Tags.** The hub tags glowed (`tag_gain`), and the denoiser cannot see a pattern that is only glow, so the end views
  smeared it. They are now printed paper under real light. Keep `tags.gain` at 0. On twelve frames, tags read at least
  twice, red / blue: real 4 / 6, before 2 / 2, now 4 / 5; at Durham real 3 / 5, before 2 / 1, now 4 / 5.
- **Robots** (`refine_kit.py`, per team under `teams`): square, tight covers, thinner nets, clear panels that reflect at
  a grazing angle, worn metal, loose heaps of balls, and parts redone from pictures for the six teams of this match.
  Names of extras are checked, and nothing may move a ball, an outlet or the contact size.
- **Scene** (`refine.py`): lamps behind the driver stations, foam without glow, dirt and litter on the carpet, plainer
  and darker spectators. `tone`, `hall`, `lights`, `raise` and `desk` are set for the provincial hall only.
- **Per event** (`refine_fit.py`): foam, carpet, paint and exposure come from the event's own video. Run it with
  `--suggest` twice, look at the picture, then count the tags. All twelve other matches have a block, tried on stills
  only. Daly and Einstein also turn off the `far_focus` blur, which had covered the hub tags in the blue view.
- **Cost:** 1 to 4% more per frame.
- **Still wrong:** people look like shop dummies, robots carry a different load at a given moment, their insides
  glitter less, balls in the wide view have too many pale tops, Einstein has no crowd and its end views are too pale.
- **Not done:** no whole match, and no tracker, matcher or detector on the new pictures. Colours were tuned on the
  frames they were measured on. The other matches need a rebuild and a full render, about 14.5 card hours.

`replay_2026.py` now takes the renderer it edits from git (`a6b5ab1`), so later changes to `baku_render.js` no longer
stop it. Checked: it gives the archived render script for all twelve matches.

### Modelled people, and the shimmer fix in every camera (22 December)

The owner asked for more real people and for the anti-aliasing the realism clips lacked. Made and checked by Claude on
`2026oncmp2_qm75`.

- **People** (`people_kit.py`, `people_kit_build.py`, switch `apply_look.py --people-kit FOLDER`). 29 bodies from Microsoft's
  Rocketbox avatars (MIT licence, download approved by the owner) replace the figures lofted from tubes: the cast near
  the field, the outpost players and the 883 spectators. `people.py` still decides who stands where and how they move.
  Each body is bent into the figure's rest pose by its own joint weights and cut into the same moving pieces, so every
  key, the throwers' hands and the whole ground truth are unchanged (`truth3d.json` equal in every field but the look).
  Shirts take the scene's colours: the cloth is stored as grey folds with a mask. Officials get printed stripes.
  The packs are not in the repository: `data/work/synth_20261212/people_kit/` (17 MB, 512 px pictures; at 1024 px
  five workers used 24.0 of the card's 24.6 GB) and on the NAS as `people_kit_rocketbox.tar`. Without the switch a job
  is the same as before, to the byte apart from the recorded source fingerprint.
- **Shimmer.** The fix of 21 December only reached the wide view, at 16 samples, and only robots standing still. The
  end cameras had 8 samples and no filter. `realism_range.sh` now asks for 16 samples in all three cameras and for the
  end cameras' robot IDs, and `finish.py` steadies every robot in every camera: `steady_robots.follow()` moves the two
  pictures before and after onto the current one along the robot's own optical flow and averages where they agree.
  Both are the default now (`--no-follow-robots` turns the filter off).
  Crawl on robots over 120 frames, in levels, measured in the same places on the real video:

  | | real | last night's clips (240 frames) | now |
  |---|---:|---:|---:|
  | wide view, slow robots | 1.90 | 2.64 | 1.92 |
  | wide view, moving robots | 3.71 | 4.78 | 2.96 |
  | red camera, moving robots | 3.09 | 5.06 | 3.21 |
  | red camera, slow robots | 1.41 | 3.19 | 1.86 |
  | blue camera, moving robots | 2.38 | 3.18 | 1.95 |
  | blue camera, slow robots | 0.88 | 2.79 | 1.82 |

  Fine detail on the robots did not fall (12.7 to 13.2 levels in the wide view, before and after). In the end cameras
  slow robots still crawl more than real ones, and our robots hold more fine detail there than the real picture does.
- **Cost.** The whole match (4,943 frames, five workers, one RTX 4090) took 1 h 44 min of rendering, 1.27 s of wall time a
  frame; the realism clips of the night before took 0.68 to 0.71 s (600 to 650 frames each), so about 1.8 times as
  long. Seconds per frame inside one worker, before and now: field picture 1.41 and 1.59, the two end cameras 1.54 and
  2.56, their robot ID pictures 0 and 1.89. The ID pictures are about three fifths of the extra. How much of the end
  cameras' rise is samples and how much is people was not measured apart.
- **Still wrong:** the cast's places are the old ones, no hats or beards beyond the 29 bodies, hands do not close round
  what they hold. In the ID pictures loose hair counts as solid, so a robot seen between locks is labelled hidden.

### Where the render time went, and 41% less of it (22 December)

The people and the shimmer fix had made a match 1.8 times as slow to render. The owner asked for the render to be made
faster before any more matches. Measured by Claude on one rented RTX 4090 (EPYC 9684X), `2026oncmp2_qm75`, Baku 0.7.5,
five workers, 240 frames (1650 to 1890) including start-up:

| | Wall time | Wide view | Red | Blue | End-camera masks (two) |
|---|---:|---:|---:|---:|---:|
| Before | 416 s | 1.81 | 1.68 | 1.66 | 2.52 |
| Masks by Workbench | 332 and 334 s | 1.83, 1.87 | 1.69, 1.67 | 1.64, 1.63 | 0.68, 0.66 |
| All four changes | 246 s | 1.43 | 1.07 | 1.05 | 0.66 |

(The last four columns are seconds a frame inside one worker.) Once a worker is running, its frames take 1.1, 0.95 and
0.9 s in the three cameras, so a whole match should take about an hour in place of 1 h 44 min. **That is a projection:
no whole match has been rendered with the new recipe.** The longest range so far is 300 frames.

What was slow, and what is now the default:

1. **The end cameras' robot masks** were ray traced. Workbench draws them in a quarter of the time, but only through a
   straight lens. So it draws a wide straight picture, twice as fine, and `vast/lens_masks.py` looks every pixel of the
   real lens up in it (`"view_id_engine":"BLENDER_WORKBENCH"`, set by `realism_range.sh`). Against the ray-traced masks
   over 50 frames: a robot's area is the same at the median, within 1% for 90% of robots over 400 pixels, overlap 98.3%.
   Almost all of the difference is one pixel along edges. The wide view's masks are the same to the pixel.
2. **Anything new in the picture made Cycles rebuild all it holds**: 0.7 s for a normal frame, 1.3 to 1.8 s for that one,
   on a third of the frames. The cause was the load in the robots' hoppers, stored as many meshes of which a few show:
   every launch and pickup showed another. Now all are always drawn and those not in use wait as specks far below the
   floor (`holdSteps`). The timer's digits too. The balls get a fixed number of slots, 473 for 1,739 balls
   (`"fuel_slots"`); on its own that did not remove a slow frame.
3. **Every object costs time in every picture, moving or not.** Six hundred moving pieces of people each had
   a hidden duplicate, and so did some of the still objects. Now ten group objects draw them from tables and no duplicates are kept
   (`"people_instances"`). Making the people stand still saved 3%; leaving them out saved 41%.

Items 2 and 3 are set when the scene is built and are on by default with `"fuel_instances":true`. A scene built before
has to be built again (about 45 s).

Tried and left out: 8 samples in the end cameras (9% less in steady frames, and it works against the shimmer fix); motion
blur off (slower: the wide view took 7.3 s a frame, cause not found).

Checked: the truth is untouched (the job file is the same); `truth_check.py` passes on the 300-frame stretch (3700 to
4000); its pictures were looked at beside the old ones. Balls keep their size and place, but which ball gets which of the
slightly different yellows has changed. The old render had 18 frames with black floor balls (2465, 2466, 3851, 3852,
3877 to 3890), redrawn with `FRESH_FIELD=1`; the 300 frames of the new recipe had none, which does not prove that they
are gone. Scan every whole match as before.

**A mistake to learn from:** the first full video of the day went out without the shimmer fix. `fuel_guard.py --stage`
left the end cameras' masks behind, and `finish.py` then quietly skipped the filter. The masks are now carried over and
`finish.py` prints a warning when it cannot steady the robots.

Balls touching in the air, asked by the tracking session, counted from this match's truth: 276 pairs in 1,331 launches,
433 balls (33%) touch another at least once while in flight; 188 of the pairs before either ball reached a hub. 176 pairs
are from one shooter. None pass through each other (`shot_sim.py` bounces them). The tracking session then split
the 1,283 robot launches by place: 7% (91) hit another ball in free air, 40% first meet one at the hub's mouth, where
real balls pile up too in the frames it looked at. How often balls meet in free air in real matches is not known.

For later matches, also from the tracking session (experiment 95): the heading files that turn the simulated robots are
about 14 degrees off the real robots' headings. The truth is exact for its own pictures. Real headings can now be
measured, so use those when a new job is built.

### All twelve matches again in the new look, and three new ones (22 December, evening)

The twelve matches were rendered again, and three with movement never simulated before were added (the final test of the
tracker). Run by Claude on three rented RTX 4090s, five workers each (four for Houston), Baku 0.7.5.

- **The twelve:** the movement of 21 December rebuilt (same fuel totals and launch counts), with the third realism pass, the modelled people, 16
  samples and robots steadied in all cameras. Truth check passed on every frame of every match.
- **Time and black balls** (card minutes from start to last picture):

  | Match | Minutes | Frames with black balls, redrawn |
  |---|---:|---:|
  | North Bay Q2 | 69 | 0 |
  | Durham Q55 | 76 | 0 |
  | McMaster Q47 | 83 | 0 |
  | Windsor Essex Q61 | 59 | 41 |
  | Humber Q48 | 75 | 0 |
  | Waterloo Q10 | 82 | 79 |
  | Georgian Q46 | 73 | 89 |
  | Niagara Q7 | 75 | 0 |
  | Provincials Science Q60 | 87 | 32 |
  | Provincials Final 1 | 77 | 0 |
  | Daly Q45 (Houston) | 121 | 0 |
  | Einstein semifinal 5 (Houston) | 130 | 21 |

  The three new Ontario matches took 69, 83 and 88 minutes, with no black balls. All checks passed there too.

  So a black stretch came in 5 of the 15 matches. `vast/scan_box.py` now finds them on the rented machine right after the render, and
  the stretch is drawn again there (`FRESH_FIELD=1`) and scanned again before the machine goes on. Every redraw was clean at the first try.
- **Cost:** $12.48 for all fifteen, traffic and idle time included: 23.6 card hours at $0.48 to $0.53 an hour.
- **One format for the end cameras' masks.** Drawn by Workbench they always come out as `id_view_red` and `id_view_blue`, at every event.
  `alliance_truth.py` and `training_archive.py --alliance` package all of them.
- **Houston's stands.** At Daly and Einstein the main camera stands on the other side of the field, so the simulated stands were behind every
  camera. `stands` in `refine_2026.json` now builds them where the cameras look (`venue.across`), full and in the event's colours, on a dark floor.
- **Shirt numbers.** The tracker read one "2852" shirt as a robot 16 times in qualification 75. `shirt_print` in `refine_2026.json` makes the print a
  worn grey, and smaller for people at the near rail. Qualification 75, McMaster Q47, Durham and North Bay were drawn before this and keep white numbers.
- **Measured headings, tried and dropped for the twelve.** The rotation study (`experiments/orientation`) measures a robot's angle on the real video;
  our heading files are 5 to 25 degrees off it. `measured_headings.py` corrects them to 1 to 5 degrees, but the shooting and the pickups were
  tuned on the old headings, and scores fell by 8 to 39% on the four matches compared. So the twelve keep the old headings.
- **Robot models.** 188, 8729 and 7407 shoot over the intake side, not over the back (`bearing_note` in their profiles says who saw what; 9562 is
  open). Corrected after these renders, so Durham, North Bay and Einstein still show the old side. Rebuild them from the commit before this one.

**Three new matches:** McMaster qualification 59, provincials Science semifinal 1 and Niagara semifinal 11. They were the tracker's held-back test, which is over; nothing
is tuned on them. Their videos are in `VIDEOS.md`, their exact data on the website's Data page. What made a new match of a known event quick (about an hour of preparation for all three):

1. The event's camera fits and venue were there. The wide cameras had not moved since the old match. The end cameras had, by up to 17 degrees: each
   was turned to its new place from points matched between the old and the new video (left over: 0.2 to 0.9 px at the median).
2. Most robots had a model from another match. The rest were made from the closest existing model.
3. Headings are the measured ones from the start. Which side is the front was found along the whole match from the study's own front, the shots of
   robots whose shooter does not turn, and driving, and checked on close pictures with the front drawn in.
4. When each robot may shoot comes from the real match's own launches: windows of 14 to 16 frames around them, with a rate from their number.
   Every simulated shot is within 0.6 s of a real one of the same robot, and the most balls in one second are like the real match.
5. Fuel totals stay below the real ones where robots pick balls up very fast. Human players' throws are borrowed from the event's other match.

**To fix later: robots drawn too low** (owner, 22 December: fine for now). 1114 is a tall robot: a closed hopper with a red top, about 2.5 ft high on
the real video. Its model is open and about 22 in high, the height that fits under a trench, like nearly all our models. These teams never drive under
a trench in their simulated matches either, so they may be too low too; none has been compared with the real video yet: 188, 865, 1334, 2609, 3683, 4678,
4940, 4951, 5409, 7757, 9580, 9589, 10015, 11227. Check each against its real video, then show stills before rendering anything again.

**To add later: fuel that moves at the bump without being sent.** On real video the pass counter takes such fuel for passes, and the simulated matches do
not show it, so they say nothing about that error. In this order, from real examples in North Bay's semifinal 7: loose fuel pushed over the bump in a row
by a robot's intake, the load in an open hopper jumping there, and single pieces bouncing after a robot hits them. Each gets its own kind in the truth,
never a pass. (The only fuel today that leaves a robot without being sent is the 8 pieces that roll off 8349's roof rack at the start of provincials
Final 1, kind `spill`.)

**The old raw pictures are gone (23 December).** With the owner's yes, 645.5 GB of raw render pictures, trial scenes and replaced overlay videos of 13 to
20 December were deleted from the NAS. Every old match keeps its videos, exact truth and job file, so it can be drawn again but not finished again. Older
sections that point to those pictures, to `mac_2tb_archive_20261220/`, `codex_realism_20261219_jobs/` or `overlay_610_cmp2/` describe what was there. The raw
pictures of the fifteen matches of 22 December and of qualification 75 went the same way on 27 December ("just keep the latest version"): the finished videos are in the share bucket, and the jobs and truth
on the Mac's 2TB disk can draw them again.

Work folder with the scripts of this night (private): `data/work/synth_20261212/realism4_20261222/`.

### The recorded data drawn on a real match video (14 December)

**The NAS copies in `FRC Match Tracker Data/overlay_*` were deleted on 22 December 2026; the public address is the only copy.** Never remove those files from the bucket.

The owner asked for a video of what the main session records, laid over the match's own video, for the Ontario
provincials' qualification 75, and settled on plain 2D drawing instead of a Blender render. `data_overlay.py` does
it from the dashboard export of a match (`frames.json`, `meta.json`) and the broadcast video. It measures nothing:
every mark is a number the export holds, drawn where the export says it is.

After the first version the owner cut it down to what shows whether the robots are tracked correctly. So the default
draws the robots only:

- Robots: the tracked box in the alliance's colour, solid where the detector saw the robot in that frame. Where the
  tracker carried the position over a gap the export has a point but no box, so a dashed stand-in box of a fixed size
  is drawn around the point. A dot at the tracked point, team number and speed in ft/s above the box (a crowded label
  goes below, or further up with a line back to its box), and the last 1.5 s of the track behind it.
- `--launches` (reworked 15 December to show when robots are scoring and passing) marks
  a robot while the export has it launching: a second frame round its box and a word beside its label, SHOOTING
  (yellow) for a launch at its own hub, PASSING (green) for a pass, LAUNCHING (grey) where the export has no target.
  A robot is marked from the first to the last frame of each launch the export gave to it plus 8 frames, and wherever
  the export's own shooting flag is set (inside a detected burst), where the word is that of its nearest launch in the
  burst. Each detected launch is also a line from where it was first seen to where it was last seen, in the same
  three colours: solid with the team number when the export gave it to a robot, dashed when it gave it to none.
- Smoothed boxes (15 December, asked for by the owner): by default a box's
  size and its place round the tracked point are averaged over 7 frames each side (triangle weights), and a dashed
  box takes its size from the detections either side of the gap instead of a fixed stand-in. On qualification 75 the
  frame-to-frame change in box size falls from 5.0-6.8 px to 1.2-1.6 px (mean, per robot); a smoothed edge sits a
  median 2.5-3.5 px from the exported one (95th percentile 10-16 px, largest 71 px). The dot and the trail are the
  export's own. `--raw-boxes` draws every box exactly as exported.
- `--table` adds the row under the field view: per robot the fuel estimate so far with its stated range, hub launches
  given to it and the confidence grade; per alliance the bar's fuel count split into robots, human player and
  unassigned.

Videos of 2026oncmp2_qm75 (5,721 frames, 3 min 11 s, with the broadcast's sound), drawn on the home PC's processor in
1 to 3 minutes each, on the NAS under `synthetic_20261212/overlay_qm75/`:

| File | What |
|---|---|
| `shots_2026oncmp2_qm75_1080p.mp4` (124 MB), `..._720p.mp4` (23 MB) | 15 December: robots with shooting and passing marks (`--launches`) and smoothed boxes, from the export of 15 December (after the season rerun). The 720p copy went to the owner |
| `tracks2_2026oncmp2_qm75_1080p.mp4` (122 MB), `..._720p.mp4` (23 MB) | Robots only, boxes as exported, from the export of 14 December. The 720p copy went to the owner |
| `tracks_...`, `overlay_...` | Earlier tries (robots only; robots, launches and table). Every mark is one frame early in these: do not use |

The one-frame fault: this video's first frame is at 0.033 s, not 0. ffmpeg, asked for raw frames, repeats the first
frame to fill the gap, so its frame n is the pipeline's frame n - 1 (the pipeline counts decoded frames with OpenCV).
Measured on the PC against OpenCV: plain decode is one frame late from the second frame on, `-fps_mode passthrough`
matches on the first four frames, and a seek to `frame / fps` gives frame 1,565 for 1,566 while a seek to the stream's
start time plus `(frame - 0.5) / fps` gives 1,566. The script now does both the right way.

They contain the real broadcast picture, so they are not on the public bucket and not in `VIDEOS.md`. Checked by
Claude on five frames only (817, 1,566, 2,880, 4,200, 4,327): the boxes sit on robots, and with the table on, the
alliance fuel counts equal the broadcast bar's (208 and 253 at 1:17 left). Not checked: every frame, and whether each
box carries the right team number, which is what the video is for.

What the shooting and passing marks rest on, for qualification 75 (export of 15 December): 628 detected launches, 364
at a hub, 92 passes and 172 with no target; the export gives 275 of them to a robot and 353 to none (298 because two
robots were as likely). So a robot can be launching with no mark: only launches given to it, and its bursts, mark it.
Checked by Claude on six frames (438, 589, 1,234, 1,918, 2,799, 3,567): the words and frames are on the robots the
export names. Not checked: whether the robot was really shooting or passing in the picture.

**All of team 610's matches at the Ontario provincials (15 December).** The owner asked for the same overlay on
every 610 match there: 14 have an export and a video (qualification 8, 13, 29, 41, 46, 53, 59, 67, 75, 85, 96 and
playoff sf4m1, sf6m1, sf9m1). The other 13 were drawn in one batch on the home PC's processor in 15 minutes (about
1 minute 10 seconds a match), each video with as many frames as its export (5,719 to 6,535). They are on the NAS under
`synthetic_20261212/overlay_610_cmp2/` as `shots_<match>_1080p.mp4` (105 to 132 MB) and `..._720p.mp4` (22 to 25 MB),
copied with matching md5; the 720p copies went to the owner. Qualification 96's video is a .webm that starts at time
0; the others are .mp4 starting at 0.033 s. Exports are the dashboard's as of 15 December: six from the rerun of
that day (qualification 8, 29, 41, 46, 75 and sf4m1), eight from 9 and 10 December (qualification 13, 53, 59, 67, 85,
96, sf6m1 and sf9m1). An earlier version of this line said seven and seven; the files' dates say six and eight. Checked by Claude: one frame from four of the videos (qualification 8, 29, 96 and
sf6m1), where boxes sit on robots and team numbers agree with the broadcast bar. Not checked: the other nine.

The main session's agents take turns on the PC through a lock folder (`~/frc-cmp-lock`); the batch waited
for it, held it with its own marker file for the 15 minutes and released it (`lock_batch.sh`, `overlay_batch.sh` in
the PC's `~/frc-synth/overlay/`).

**What the owner saw in it: shots recorded as passes.** Some scoring attempts of blue robots at the blue hub were
marked as passes, although a robot in its own zone is sending fuel at its own hub. The drawing
is right; the label is the export's. Launches joined to the launcher's zone at the launch frame (launcher = `slot`,
else `best_slot`; human-player rows left out):

| Matches | Robot passes | Launched from the robot's own alliance zone or hub strip |
|---|---|---|
| 2026oncmp2_qm75 | 78 | 29 |
| All 14 of 610's matches | 955 | 321 |

In qualification 75, 84 of the 172 "unknown" launches also start there. The pipeline's target rule has no zone term
(`shots.py` `classify`). The fix is the main session's (started 15 December on its own branch); the videos above
were drawn before it.

**Redrawn with the rule in (15 December, evening).** The main session merged the rule (a launch whose fit says
"pass" becomes a shot at the robot's own hub when the launcher's tracked centre is in its own alliance zone, its own
hub band, or up to 0.40 m past that line) and refreshed the dashboard's exports that afternoon. Against the exports
the first videos used, 288 launch labels change across the 14 matches (232 of them on launches given to a robot; most
in qualification 46 with 40, 75 with 37, 96 with 30, 59 with 29 and 13 with 25), the fuel tables change, and nothing
else does: tracks, boxes and every other launch field are the same, so the eight matches exported on 9 and 10 December
still have no position correction. Passes over all launches go from 1,107 to 819, and over launches given to a robot
from 612 to 380. All 14 were drawn again from the refreshed exports on the PC's
processor in 15 minutes (the batch waited 34 minutes for the lock folder, then held and released it): every video has
as many frames as its export, and the files are on the NAS under `synthetic_20261212/overlay_610_cmp2_passfix/` as
`passfix_<match>_1080p.mp4` (105 to 132 MB) and `..._720p.mp4` (23 to 26 MB), copied with matching md5. The first set
stays where it was. The 720p copies went to the owner.

`--corrected <folder>` is new: it reads a corrected `launches.csv` (and `shooting.csv`) of the same run, takes each
launch's target and the shooting marks from it, and stops if a launch is not in the table. Against the refreshed
exports it changes nothing in any of the 14 matches (all 6,411 launches and all shooting marks agree), so the redraw
did not need it; it is there for an export that predates a label change.

Checked by Claude: old and new stills of qualification 75 at frames 438 and 2,799, where teams 9098 and 2935 went
from PASSING to SHOOTING; and one frame from each of the 14 new videos at a launch whose label changed, where the
launcher carries the yellow frame and SHOOTING in 13 (in qualification 8 the frame pulled was one later than asked,
where a second launch with no target has taken over, as the export has it). Not checked: whether those launches are
hub shots in the picture, and anything else in the videos.

**Uploaded and listed (15 December).** The owner asked for all overlay videos to be uploaded and listed. Until then anything showing the real broadcast picture had been kept off the public
bucket (this session's rule, not the owner's). Uploaded to `frc-share-clips`: the 14 redrawn overlays in both sizes
(`overlay_<match>_v2_*.mp4`), the tracks-only overlay of qualification 75 in both sizes, and the three clips of the
simulated autonomous period next to the real broadcast: 33 files, 2.16 GB. Every one of the 67 links in `VIDEOS.md`
answers with its listed size (checked by Claude with a header request each). Not uploaded: the first overlay set,
whose pass labels the redraw replaced, and two earlier tracks-only drafts. The explainer page now carries the whole
list; `videos_html.py` writes it from `VIDEOS.md`, so a new video is added in one place.

**A page of their own (15 December).** The overlay videos got a page of their own, with most of
the short explanation on it. Source: `overlay_page.html` (one file, no pictures of the broadcast): what the videos are,
a drawn legend of the marks, what to look for, the 14 matches with links, and the limits. Artifact "Tracker overlay
videos", https://claude.ai/artifact/Fa1xqieDjpE6CW8d6sepD9, public. Its table is
written by `videos_html.py` from `VIDEOS.md`, like the explainer's list. Looked at once by Claude in the app's
browser at desktop width before publishing; not looked at on a phone.

**1080p only (15 December, the owner's choice).** The 720p copies had existed only because a file over 30 MB cannot be sent to a phone. All 15 720p
overlay files were deleted from the bucket (each link then answered "not found"); the last, the 720p copy of
qualification 75 with marks, was held back at first because its link was in a message drafted for sharing, and
deleted once the owner said to. The tracks-only video of
qualification 75 stays on the bucket and is off both pages. `VIDEOS.md` now lists 51 videos and names the
unlisted one at its end. `pc/overlay_batch.sh` and the overlay skill make one 1080p video a match. The copies on the
NAS were not touched, and the simulated videos' smaller copies are unchanged.

**Scripts and skills that were outside the repo (15 December).** The owner asked whether every detail of the renders
and the overlays was committed, then for skills on making both. The code and this README were; the scripts that drove
the rented machines and the PC batch were not (they sat in a scratch folder and in the user's own skills folder).
They are now here: `vast/setup.sh`, `vast/start_parts.sh`, `vast/run_part.sh`, `vast/run_frames.sh`, `vast/pull.sh`
and `vast/probe.js` for a whole-match render in four parts on a rented card, and `pc/overlay_batch.sh` and
`pc/overlay_lock_batch.sh` for the overlay batch on the home PC. The `vast/` scripts are the ones run on 14 December
with their paths made relative to the repo, and `start_parts.sh` and `pc/overlay_batch.sh` take the job and folder
names as arguments where the originals had them fixed; none has been run again since, only syntax-checked. Two
project skills walk through each job from start to finish: `.claude/skills/render-sim-match/` and
`.claude/skills/overlay-video/`. Still outside the repo, on purpose: job folders, pictures, videos and truth files
(`data/work/` and the NAS), FIRST's CAD and artwork and the textures made from them, the Baku build (NAS
`synthetic_20261212/vast_kit/`), and the renting rules themselves (the user's `vast-gpu` skill).

```bash
uv run python experiments/synthetic/data_overlay.py --data data/dashboard/<match> --video <match.mp4> \
    --stills 817,1566,4327 --out <folder>                                # single frames (fine on the Mac)
python data_overlay.py --data <folder> --video <match.mp4> --out-video tracks.mp4 --small tracks_720p.mp4
python data_overlay.py --data <folder> --video <match.mp4> --launches --out-video shots.mp4 --small shots_720p.mp4
python data_overlay.py --data <folder> --video <match.mp4> --launches --corrected <folder with launches.csv> ...
```

The second line decodes the whole video, so it is run on the PC, not the Mac. It needs numpy, Pillow and ffmpeg only.

**Labels that say how sure the name is (19 December).** The owner found the overlays accepted low-certainty name
matches too readily. The decision: grade every named frame and stop drawing a team number while the name is unknown.
The dashboard's exports of the 222 Ontario provincials matches were re-installed that day with the combined names
(bumper reader plus visual matcher, experiment 71) and a grade per robot and frame (`frames.json`
`tracks[slot].id_state`: confirmed, probable, unknown, none). `data_overlay.py` now follows it as the main renderer
does: states shorter than 0.5 s take a neighbour's state first (the same smoothing as `render.py`; Claude compared
the two on all 1,332 graded slots, none differ), then a confirmed name is the filled label with the team number as
before, a probable one an outlined label (dark, alliance-colour border) with the number, and an unknown one the slot
(R1 ... B3) in grey with no number. The same rule holds for the launch line's number, the "no position" list and the
`--table` cell ("name probable" / "name unknown"). A key to the three labels sits top left, and labels are drawn after
all boxes so no frame covers one. In comparison mode a pair whose name is unknown on either side is labelled
"unknown" in grey and not counted as named differently. An export without the field, or `--no-certainty`, draws as
before: Claude compared the md5 of 8 stills against the old script (two matches without the field, and an Ontario
match with `--no-certainty`, with and without `--table` and `--compare`), all identical.

Team 610's 14 matches were redrawn from those exports (`data/dashboard/<match>/` as of 19 December), with
`--launches` as on 15 December, 1080p only, on the home PC's processor: 17 minutes for the 14 under the lock folder,
57 s to 98 s a match. Every match exited 0 with as many frames as its export (5,719 to 6,535), every file was copied
to the NAS under `synthetic_20261212/overlay_610_cert_20261219/` as `cert_<match>_1080p.mp4` (105 to 131 MB) with
matching md5, and uploaded as `overlay_<match>_v3_1080p.mp4` (each link answered 404 before and its file size after).
The `_v2` videos stay on the bucket and in `VIDEOS.md`'s last section, off both pages.

How sure the names are in these 14 exports, share of robot-frames after the display smoothing (the track window, the
same as the match here; every robot has a position in every frame and no frame is "none"):

| Match | Robot-frames | Confirmed | Probable | Unknown |
|---|---|---|---|---|
| qm8 | 29,634 | 77.1% | 20.4% | 2.5% |
| qm13 | 29,634 | 59.4% | 28.2% | 12.4% |
| qm29 | 33,216 | 69.6% | 23.0% | 7.4% |
| qm41 | 32,592 | 72.4% | 19.4% | 8.2% |
| qm46 | 32,358 | 67.9% | 22.7% | 9.3% |
| qm53 | 29,580 | 65.7% | 25.0% | 9.3% |
| qm59 | 29,676 | 59.2% | 25.9% | 15.0% |
| qm67 | 29,682 | 75.7% | 18.1% | 6.3% |
| qm75 | 29,652 | 60.3% | 28.1% | 11.7% |
| qm85 | 33,222 | 62.9% | 28.9% | 8.2% |
| qm96 | 33,210 | 50.4% | 30.8% | 18.8% |
| sf4m1 | 29,598 | 69.0% | 23.4% | 7.6% |
| sf6m1 | 29,790 | 75.6% | 20.5% | 3.9% |
| sf9m1 | 29,640 | 70.6% | 23.4% | 6.1% |

Smoothing moves each share by under 0.6 points. Checked by Claude: 10 stills from six matches drawn on the Mac before
the batch, and one frame from 6 of the 14 videos (qualification 8, 29, 46, 53, 85 and playoff match 9), each at a
frame with probable and unknown robots: every label has the style its export's grade gives, and no label is covered.
Not checked: the other 8 videos, whether a confirmed or probable name is the right robot (the grade is the pipeline's,
not a person's), and the comparison mode on a pair where both exports are graded (it was tried only with one graded
side). The overlay page's own text (the legend of marks, the limits and the note on what was checked) was brought up
to date by hand the same day; `videos_html.py` rewrites only the tables.

**A robot not seen for over a second is not drawn (19 December).** Prompted by the owner's note on qualification 96 at
video frame 545 (17.9 s), where team 610 was drawn on the tracker's guess: it had not been detected since frame 479.
The main session's rule, the whole-gap rule: a gap is an unbroken run of `status` "c" (no detection, position
estimated) in the export. A gap longer than round(1.0 s x fps) frames, so 31 frames or more at 30 fps, makes the robot
"not seen" for the whole gap, from the gap's first frame to its last. A gap of 30 frames or fewer is drawn as before,
a dashed box all through. The export is complete, so the gap's length is known on its first frame and nothing drifts
along the guess first. While a robot is not seen, `data_overlay.py` draws no box, label, speed, SHOOTING or PASSING
frame and no trail for it, and its trail starts afresh when it is seen again. The top-left box gets a key line ('no
box during a gap longer than 1 s ("not seen")') and lists it as "not seen: 610 2 s", the time counted from its last
detected frame (rounded to the second, so the first half second of a gap reads "0 s"). Its `--table` cell says "not
seen N s" in place of the launches line. A launch whose robot is not seen at the launch frame is drawn as a launch
given to no robot (dashed, no number), and gives the robot no SHOOTING or PASSING frame; the hub-launch counts in the
table still use the export's attribution. In comparison mode a robot not seen on a side has no position on that side,
so it is never paired and that moment is not counted as named differently. The rule needs only `status`, so it applies
to every export, graded or not. `--draw-unseen` draws every robot as before: Claude compared the md5 of 6 stills with
the committed script of the name-certainty change (a graded and an ungraded match, with and without `--table`,
`--compare` in both directions), all 6 identical. Nothing in `render.py` or the site's code had this rule before; the
boundary (30 frames dashed, 31 not seen) is this script's and the site and 3D view would have to copy it to agree. A
first version that hid a robot only from a gap's 31st frame on was replaced the same day, before any video was
uploaded.

In qualification 96, 610 (R3) was detected up to frame 479, then not from 480 to 746 (267 frames, 8.9 s), and again
from 747. Under the rule it is drawn solid at 479 and not at all from 480 through 746, back with a fresh trail at 747.
Its later gap of 12 frames (835 to 846) stays dashed. Its launches at frames 900 and 906 fall in a 42-frame gap (876
to 917), so both are drawn without a shooter.

Share of robot-frames in the 14 exports under the rule (all six slots, the track window; every robot has a position in
every frame), with team 610 alone, and the launches given to a robot that are now drawn without one:

| Match | Seen | Estimated (gaps of 1 s or less) | Not seen | 610 seen | 610 estimated | 610 not seen | Launches without a shooter |
|---|---|---|---|---|---|---|---|
| qm8 | 84.1% | 7.7% | 8.2% | 78.5% | 13.6% | 7.9% | 22 of 176 |
| qm13 | 77.9% | 6.7% | 15.5% | 74.3% | 8.6% | 17.1% | 28 of 251 |
| qm29 | 78.2% | 8.7% | 13.1% | 62.5% | 13.1% | 24.4% | 29 of 162 |
| qm41 | 79.3% | 6.0% | 14.8% | 84.4% | 8.4% | 7.2% | 38 of 199 |
| qm46 | 79.9% | 7.0% | 13.1% | 80.9% | 6.2% | 12.9% | 24 of 356 |
| qm53 | 76.2% | 8.1% | 15.7% | 78.4% | 8.6% | 13.0% | 35 of 263 |
| qm59 | 77.1% | 9.7% | 13.1% | 75.0% | 15.4% | 9.6% | 37 of 284 |
| qm67 | 82.9% | 6.8% | 10.3% | 72.3% | 8.5% | 19.2% | 43 of 293 |
| qm75 | 79.1% | 8.9% | 12.1% | 85.1% | 8.9% | 5.9% | 45 of 276 |
| qm85 | 79.2% | 8.7% | 12.1% | 74.3% | 10.3% | 15.4% | 24 of 209 |
| qm96 | 70.1% | 8.2% | 21.7% | 53.7% | 6.1% | 40.1% | 31 of 248 |
| sf4m1 | 77.8% | 10.0% | 12.2% | 76.9% | 11.7% | 11.4% | 19 of 276 |
| sf6m1 | 76.7% | 8.8% | 14.5% | 79.1% | 8.1% | 12.8% | 68 of 290 |
| sf9m1 | 76.0% | 8.5% | 15.5% | 82.7% | 7.5% | 9.8% | 59 of 351 |
| **All 14** | 78.1% | 8.1% | 13.7% | 75.4% | 9.6% | 15.0% | 502 of 3,634 |

Under the first version (hidden only from a gap's 31st frame) the not-seen share was 3.4% to 14.8% a match and 32.0%
for 610 in qualification 96; counting whole gaps adds each long gap's first second.

Checked by Claude: 7 stills of qualification 96 drawn on the Mac (frames 479, 480, 495 and 747, a `--table` still at
545, a short 12-frame gap still dashed at frame 840, both launches at 900 and 906 without a shooter at 909), and from
the finished videos frames 479, 480, 545, 746 and 747 of qualification 96 (610 solid at 479, gone from 480 to 746,
back at 747) and one frame each from qualification 8, 29, 41, 53 and 85 and playoff match 9 at a moment when a robot
is not seen: in each the robot is left out and listed top left, and nothing else changed. Not checked: the other 7
videos (qualification 13, 46, 59, 67 and 75, playoff matches 4 and 6), whether the tracker's guess during a long gap
was in fact wrong (the rule hides it either way), and the site and 3D view, which do not use this rule.

Team 610's 14 matches were redrawn from the same exports as the `_v3` videos (`data/dashboard/<match>/` of 19
December; Claude compared the PC's copies by md5 first, all the same), with `--launches`, 1080p only, on the home PC's
processor under the lock folder, at nice 19 and held to 4 of its 16 cores: 16 min 48 s for the 14, 63 s to 84 s a
match. Every match exited 0 with as many frames as its export (5,719 to 6,535), every file was copied to the NAS under
`synthetic_20261212/overlay_610_unseen2_20261219/` as `unseen2_<match>_1080p.mp4` (102 to 138 MB) with matching md5,
and uploaded as `overlay_<match>_v4_1080p.mp4` (each link answered 404 before and its file size after). The `_v3` and
`_v2` videos stay on the bucket and in `VIDEOS.md`'s last section, off both pages. The overlay page's legend (a "not
seen" item, the dashed-box item, the drawing's numbers), its limits and its note on what was checked were brought up
to date by hand.

**Robots seen only in an alliance camera (20 December).** The exports installed in `data/dashboard/` on 20 December
add, for each robot, where it was seen at every frame: `pos_state` (`d` a detection in the field picture, `v` seen
only in one of the two alliance cameras under the field, `c` the tracker's estimate, `-` no row), and for each `v`
frame the camera (`pos_view`, red or blue) and the robot's box in that camera picture (`pos_vbox`, in the broadcast's
1920 x 1080 pixels). `data_overlay.py` now uses them. A `v` frame counts as seen: it ends a gap, so the not-seen rule
(more than 30 frames without a sighting at 30 fps, hidden for the whole gap) is counted on `pos_state` instead of the
field detections alone, the same as `render.not_seen_mask` and the site. The robot's box is drawn round it in that
camera picture, with its label and a violet "alliance cam" chip, no dot, and no trail for those frames; the key box
gains a line for the chip, and labels are kept clear of the key box. `--no-views` draws as before; an export without
the fields also draws as before. Claude checked:

- the not-seen count per robot equals `render.not_seen_mask(pos_coasted(...))` frame by frame, for all 84 robots of
  the 14 matches, with the cameras on and off; all 84 have the three fields in step;
- 13 stills drawn without the fields or with `--no-views` are byte for byte the same as the 19 December script's (one
  control with the cameras on differs, as it should);
- the 6,074 camera boxes all sit below the field picture (row 540) and off the score bar; 244 cross the line between
  the two camera pictures by 6 pixels or less, and 15 are smaller than 30 x 20 pixels.

What it changes, over all 14 matches (robot-frames, 30 a second):

| | Seen in field | Alliance cam | Estimated | Not seen |
|---|---|---|---|---|
| All 14, 19 December rule | 78.0% | - | 8.0% | 14.0% |
| All 14, 20 December | 78.0% | 1.4% | 8.4% | 12.3% |
| Team 610, 19 December rule | 75.5% | - | 9.3% | 15.1% |
| Team 610, 20 December | 75.5% | 1.4% | 9.5% | 13.6% |
| 610 in qualification 96, 19 December rule | 58.2% | - | 6.3% | 35.5% |
| 610 in qualification 96, 20 December | 58.2% | 2.0% | 7.5% | 32.3% |

The 431,484 robot-frames hold 572 camera-only runs; 290 of them start inside what was a gap of over a second. Launches
drawn without a shooter (their shooter is not seen) fall from 517 to 483 of 3,662. Some estimated frames rise because
a camera sighting splits a long gap into short ones that stay dashed. By match (not seen in brackets under the 19
December rule on today's exports):


| Match | Seen in field | Alliance cam | Estimated | Not seen (before) | 610 not seen before -> after | Launches without a shooter before -> after |
|---|---|---|---|---|---|---|
| qm8 | 84.1% | 0.5% | 7.8% | 7.6% (8.5%) | 9.5% -> 7.9% | 22 -> 21 of 178 |
| qm13 | 77.5% | 1.6% | 6.7% | 14.1% (16.1%) | 17.1% -> 17.1% | 42 -> 31 of 262 |
| qm29 | 78.1% | 0.3% | 8.9% | 12.7% (13.3%) | 24.4% -> 24.4% | 29 -> 29 of 163 |
| qm41 | 79.1% | 1.7% | 6.0% | 13.2% (15.0%) | 7.2% -> 6.4% | 42 -> 42 of 206 |
| qm46 | 79.8% | 0.8% | 7.4% | 12.0% (13.2%) | 12.9% -> 12.2% | 25 -> 24 of 356 |
| qm53 | 76.0% | 0.6% | 8.6% | 14.8% (16.0%) | 13.5% -> 11.2% | 35 -> 34 of 263 |
| qm59 | 77.0% | 0.4% | 10.0% | 12.6% (13.3%) | 10.0% -> 8.2% | 39 -> 36 of 286 |
| qm67 | 83.0% | 0.6% | 7.3% | 9.0% (10.1%) | 19.4% -> 19.3% | 43 -> 43 of 292 |
| qm75 | 79.0% | 0.8% | 9.6% | 10.6% (11.7%) | 5.9% -> 4.1% | 43 -> 43 of 275 |
| qm85 | 79.0% | 1.2% | 8.5% | 11.3% (12.5%) | 16.9% -> 15.7% | 26 -> 26 of 210 |
| qm96 | 69.5% | 6.0% | 8.7% | 15.8% (22.9%) | 35.5% -> 32.3% | 29 -> 24 of 256 |
| sf4m1 | 77.6% | 2.9% | 10.3% | 9.2% (12.4%) | 14.3% -> 7.0% | 17 -> 14 of 277 |
| sf6m1 | 76.5% | 1.2% | 9.1% | 13.2% (14.9%) | 12.8% -> 12.7% | 69 -> 63 of 289 |
| sf9m1 | 75.6% | 0.8% | 8.5% | 15.0% (15.9%) | 9.9% -> 9.2% | 56 -> 53 of 349 |

Team 610's 14 matches were redrawn with `--launches`, 1080p only, on the home PC's processor under the lock folder, at
nice 19 and held to 4 of its 16 cores (lock taken 05:52:50, released 06:12:01: 19 min 11 s for the 14, 73 s to 90 s a
match), while another session's tracking job ran on the same machine. The PC's copies of the exports were compared by
md5 with `data/dashboard/` first; the 19 December script, exports and logs were kept beside them with a `.v4` ending.
Every match exited 0 with the same frame count as its 19 December video (5,719 to 6,535; ffprobe on the NAS copies
agrees), every file was copied to the NAS under `synthetic_20261212/overlay_610_views_20261220/` as
`views_<match>_1080p.mp4` (102 to 138 MB) with matching md5, and uploaded as
`overlay_<match>_v5_1080p.mp4` (each link answered 404 before, and 200 with the file's size after). The `_v4` videos
stay on the bucket and in `VIDEOS.md`'s last section, off both pages. The overlay page's legend (an "alliance cam"
item and its drawing, the solid, dashed and not-seen items), its limits and its note on what was checked were brought
up to date by hand.

Checked by Claude, from the finished videos: one frame from each of the 14 and a second from qualification 96, each at
a moment when a robot is seen only in an alliance camera. All 15 camera boxes sit on a robot. The bumper number could
be read in 4: it matches the label in qualification 29 (3543) and 46 (5031); in qualification 96 at frame 4000 the box
is on 854 with the name still unknown (R1); in qualification 96 at frame 2683 the box labelled 610 is on 854, which is
wrong (the camera-only run of frames 2670 to 2697 was given to 610's track). In the other 11 the number is too small or
blurred to read. Not checked: whether the other camera-only sightings are on the right robot (only these 15 frames
were looked at, and the names in 11 of them could not be read), how often a camera sighting is given to the wrong
track, any video watched from start to finish, and the site and 3D view.

**The same 14 as HEVC files (20 December, `_v6`).** The owner asked for the 14 to be drawn again with the faster
overlay code once it was merged (`b035147`), which writes HEVC by default (the
owner's choice: about the quality of YouTube is enough). The site data for the
14 had not changed since `_v5` (the PC's `frames.json` and `meta.json` matched `data/dashboard/` by md5 for all 14), so
the pictures are the same and only the file differs. One batch on the home PC (`pc/overlay_batch.sh`, called directly,
pinned to four cores at low priority, `--launches`, default encoder `libx265` superfast CRF 26, tag `hvc1`,
faststart): 16 min 12 s for the 14, 63 to 73 s a match (the 36 s a match measured in the speed review used more
cores). It was the first real run of the edited batch scripts and showed no fault. Every file has the frame count and
length of its `_v5` file. Sizes are 71.8 to 91.7 MB (2.7 to 3.8 Mbit/s) against 102 to 138 MB, 1,115 MB in all against
1,672 MB. On the NAS as `synthetic_20261212/overlay_610_hevc_20261220/hevc_2026oncmp2_<match>_1080p.mp4`, on the
bucket as `overlay_2026oncmp2_<match>_v6_1080p.mp4` (each link 404 before, 200 with the file's size after). The `_v5`
files stay on both pages beside them for comparison. Checked by Claude agents, not by a person: one frame by exact
index from qualification 46, qualification 96 and playoff match 6 in both files (boxes, labels and marks the same;
the HEVC picture is slightly softer in the crowd, text stays sharp; mean difference 2.5 to 3.5 levels of 255), and
qualification 46 played and seeked from the bucket in the Claude app's browser (Chromium 156, on the Mac). Not
checked: phones, Firefox, Windows, and any video watched from start to finish.

**The overlay page shows only the latest set (20 December).** The page now opens
with the list of the 14 `_v6` videos, then the explanation. The `_v5` rows moved to `VIDEOS.md`'s last section (off
both pages, still on the bucket). The two comparison sections (bumper reader against visual matcher on 26 real
matches, and on the simulated matches) are hidden on that page with `<section hidden>`; their videos are still listed
on the simulated-video page and nothing was removed from the bucket or the NAS.

### Bumper reader against visual matcher, drawn on the match video (18 December)

These videos compare naming by bumper number with naming by looks. Experiment 56 named the robots of 26 matches two ways from the same detections, camera fit and video:
by the bumper-number reader, and by the new appearance ("visual") matcher. The 26 matches are team 610's 14 at the
Ontario provincials and 12 Daly-division matches of the world Championship that had been flagged for an
identity check. It kept both dashboard exports
(`exp56_matcher_v2_20261218/out_bumper/dashboard/<match>/`, `out_visual/dashboard/<match>/` on the NAS) and listed
218 stretches where the names differ (`tables/differences.csv`). A Claude agent judged each stretch from three
stills: visual right 23, bumper right 6, could not tell 189. `data_overlay.py --compare` draws both namings in one
video a match.

**What the two exports hold** (checked by Claude on all 26):

- The two exports share frames, detections and fps. They do not share tracks: each side's tracker joins tracks
  round its own names, so a slot is a different stretch of robot on each side.
  - 13.9% of paired robot-frames pair slots of different names.
  - In qualification 85 the slot-to-team map itself differs.
  - So boxes cannot be matched by slot.
- The experiment's own comparison (`score56.py`) pairs robots per frame and alliance on field position: least total
  distance, pairs over 0.75 m dropped. "Unnamed" counts as different. Runs of at least 15 frames on one bumper
  slot, joined over gaps of up to 15, are the stretches. Their frame numbers are the export's.
  - The same pairing on the exports' `x`, `y` gives all 824,513 rows of the experiment's 26 `pairs_*.csv.gz`, with
    the same partners.
  - The robot-seconds equal `agreement.csv`.
- 3.8% of robot-frames on each side, always equal in number, have no partner within 0.75 m. They are mostly the same
  robot placed apart by the two trackers (coasted positions), so they are drawn but not counted.
- Unnamed robots occur only on the visual side (Daly qualification 25: B2 and B3 for most of the match).
- **The Championship videos are 60 fps** (59.5 to 60). The pipeline read every second frame (`video_frame_step`,
  derived because `match.json` does not set it), so export frame f is video frame 2f.
  - The tool had no frame step until now: a Daly video would have been drawn with every mark at half speed.
  - `--frame-step` (default: the pipeline's rule, 1 up to 45 fps, else round(fps / 30)) passes only frames 0, k,
    2k, … to the drawing and writes the video at the analysis rate. Stills seek to frame k·f.
  - Videos up to 45 fps go through exactly the old path. All Ontario videos are 30 fps.

**What is drawn.** The bumper export is `--data` and the visual export is `--compare`.

- A robot both name alike: the usual box, trail, label and marks.
- A robot named differently: a magenta ring and a magenta label `B 4414 | V 8393  #3  1 ft/s`. `#3` is the listed
  stretch; a difference shorter than a listed stretch gets no number.
- No partner within 0.75 m: a grey "B only" tag, and the visual side's robot drawn light (thin dashed box, small
  "V 8789").
- Labels are drawn after all boxes, at the first free spot (above, below, sideways, further up).
- A panel under the field view (from `meta.field_view`: y 546 at Ontario, 706 at Daly, so only the roof or the
  wall-and-crowd part of the views below is covered). It holds:
  - the legend;
  - the robot-seconds named differently so far, of the match total;
  - the listed stretches begun, of N;
  - each active stretch (at most 4 at once here), with "Claude check: visual right (sure)" / "bumper right" /
    "could not tell" / "not judged" and the agent's note.
- Geometry, speeds and the shot and pass marks are the bumper export's. 1080p, crf 21, the broadcast's audio.

With the old flags nothing changes: the committed and the new script drew qualification 75 frames 817, 1,566 and
4,327 with no option, `--launches`, `--launches --table` and `--raw-boxes`. All 12 PNGs were byte-identical
(checked by Claude on the PC).

| Flag | What |
|---|---|
| `--compare <folder>` | The second export (visual matcher). `--data` is the first (bumper reader). Stills become JPEG `compare_<match>_<frame>.jpg` |
| `--differences <csv>`, `--match <id>` | The experiment's stretches table; its rows for this match (default: the export's id), numbered by start frame |
| `--frame-step <k>` | Every k-th video frame is an export frame; 0 (default) as the pipeline decides |

```bash
# on the PC, in ~/frc-synth/overlay_compare (copied from pc/): stills, then the batch under the lock folder
./overlay_compare_stills.sh stills 2026oncmp2_qm53:2600 2026dal_qm81:2603,5040
systemd-run --user --collect --unit=overlay-compare ~/frc-synth/overlay_compare/overlay_compare_lock_batch.sh \
    ./overlay_compare_batch.sh overlay_compare_20261218 compare            # no match named: all of manifest.csv
```

**The 26 videos.** They were drawn on the home PC with the processor only. The batch ran under the shared lock folder
from 08:42 to 09:08 on 18 December, and qualification 81 had been drawn as the sample earlier.

- Drawing took 53 to 68 s a match, about a third of the match length. The Daly ones took longer (61 to 68 s) because
  the decoder reads twice the frames.
- Each video is copied to the NAS (`overlay_compare_20261218/compare_<match>_1080p.mp4`), checked by md5, and only then
  removed from the PC.
- Sizes: 106 to 133 MB at Ontario, 151 to 168 MB at Daly. In all, 3.6 GB.
- All 26 are on the public share bucket as `overlay_<match>_compare_1080p.mp4`. They are listed in `VIDEOS.md` and on
  the overlay page, whose table is built by `videos_html.py` from the new `VIDEOS.md` section.

**Checked by Claude.** Each upload was read straight from the NAS, and a HEAD request on its public address answered
200 with the file's byte length.

On every video (ffprobe):

- The frame count equals the export's.
- 1920 x 1080.
- The duration is within 0.1 s of the source video.
- The sound is there (AAC; Opus for Ontario qualification 96, whose source is WebM).
- The frame rate is 30 at Ontario. At Daly it is exactly half the source's own rate (30, 29.97, 29.84 or 29.74).

Frames looked at in the finished videos:

| Match | Frames | What was checked |
|---|---|---|
| Ontario qualification 41 | 3952 (#4, #5), 2112 | |
| Ontario qualification 96 | 1097 (4 stretches at once), 2366 | |
| Ontario qualification 13 | 1500 | |
| Ontario playoff 9 | 5384 (#3, #5), 2254 | 5384 is after the match, on a crowd shot: the boxes are coasted positions there |
| Daly qualification 25 | 700 | "V unnamed" beside "B only" |
| Daly qualification 111 | 5259 (three stretches), 2196 | |
| Daly qualification 38 | 2832 (#6, #7), 2300 | |

In every frame looked at:

- Labels sit at their robots.
- The panel's counters match the frame.
- Chips and notes read as `differences.csv` says.
- The Daly frames land on the right broadcast clock.

Nothing had to be redrawn.

**What the data showed** (the experiment's numbers, recomputed here):

- 218 listed stretches. Robot-seconds named differently, of all paired robot-seconds: 1,564 of 15,161 (10.3%) at
  Ontario, 748 of 12,345 (6.1%) in the Daly matches.
- The Claude agent judged visual right 23 times, bumper right 6, and could not tell 189. The agent's notes
  on the "could not tell" stretches looked at here name no legible bumper digits (far or blurred robots, a box on a
  person or on empty floor, crowd shots after the match). The 189 were not all read.
- The 12 Daly matches were flagged ones, so they are harder than average. Do not read their rate as the
  Championship's.

**Not checked:**

- Every frame of every video. 15 frames in 7 videos were looked at, plus the 9 stills and 3 sample frames of stage A.
- Whether the visual or bumper name is right beyond the agent's three-still judgements. No person has judged them.
- How the videos play on a phone over mobile data (150+ MB each).
- Box sizes and speeds on the visual side, which are not drawn.

### Field view only against the alliance-camera tracker, drawn on the match video (20 December)

The main session's experiment 81 left two complete site exports of team 610's 14 matches at provincials,
with the same frame ranges: the tracker on the field picture only (`staged_field_only/<match>/`), and a trial build
that also uses the two alliance camera pictures under the field plus an appearance check (`staged_looks/<match>/`;
not installed on the site). The comparison mode got named sides so it can draw this pair: `--data` the
alliance-camera export (side A, its geometry drawn, camera boxes included), `--compare` the field-only one (side F).

**What changed in `data_overlay.py`.**

| Flag | What |
|---|---|
| `--side-a "<letter>,<phrase>"`, `--side-b "<letter>,<phrase>"` | Name the `--data` and `--compare` sides. Every B / V becomes the letter (`A 610 \| F 854`, `A only`, the light `F 854`, `A unknown \| F 854`, truth chips); the phrases go in the panel's header and legend and in a caption top left |

- The pairing is unchanged (per frame and alliance on field position, 0.75 m), so "A only" also covers a robot that
  F has lost and one that the two put more than 0.75 m apart; the same team can be "A only" and "F only" at once.
- The legend takes two lines in this mode, with an entry for the light robot only F has.
- The counts line gives robot-seconds so far and, in brackets, of the whole match: named differently, A only, F only,
  A named F unknown, F named A unknown (`Compare.only_seconds`, `Compare.half_seconds`). A pair unknown on both sides
  is not counted.
- "No position" lists both sides, on the right of the alliance-camera key line.
- Without `--differences` the stretch parts and the "Claude check" note are left out.
- The caption, 26 px bold, sits left of the Ontario title bar. No label is put on the panel or the caption.
- The panel covers rows 546 to 706, the top of the alliance camera pictures. Camera boxes in these 14 exports start
  at row 782 or lower, so none is covered.
- Without the two options nothing changes. The code before and after drew 4 comparison stills of experiment 56
  (qualification 53 frames 2600 and 3250, Daly qualification 81 frames 2603 and 5040, stretches active, 60 fps
  frame step) and one plain still (`--launches --table`): all 5 had the same md5, checked by Claude on the PC after
  the last change.

**The batch.** `pc/overlay_views_batch.sh` on the home PC, in `~/frc-synth/overlay_views/`, as a
`systemd-run --user` unit under `nice -n 19 taskset -c 12-15` (processor only, no lock folder, one match at a time),
20:01 to 20:19 on 20 December. 64 to 79 s a match. HEVC (libx265 superfast CRF 26, the default), 1080p, the
broadcast's sound. Each video went to the NAS (`FRC Match Tracker Data/overlay_views_compare_20261220/
viewscompare_<match>_1080p.mp4`), md5 compared, then removed from the PC. On the share bucket as
`overlay_<match>_viewscompare_1080p.mp4`, in `VIDEOS.md` and on the overlay page (`viewscompare:start` / `:end`).

**Checked by Claude.**

- ffprobe on all 14: HEVC tagged hvc1, 1920 x 1080, 30 fps, sound present (AAC; Opus for qualification 96, whose
  source is WebM). The frame count equals the source video's own packet count (`ffprobe -count_packets`) on every
  match (5,719 to 6,535), and the duration is within 0.08 s of the source.
- Each upload: the address answered 404 before, and a HEAD request answered 200 with the file's byte length after.
- 8 frames pulled from 4 finished videos (qualification 13: 1500, 3900; qualification 75: 3205, 4500; qualification 96:
  2690, 5190; playoff 4: 930, 2537), looked at: each lands on its export frame (the panel's frame number and the
  broadcast clock agree with the stills of stage 1), labels sit at their robots, the panel's text reads cleanly.
- 14 stills before the batch (qualifications 13, 75, 96 and playoff 4), chosen where the sides differ.

**Robot-seconds over each whole match** (from the Compare rows, the same counts as the video's panel):

| Match | Named differently | A only | A only in a camera | F only | A named F unknown | F named A unknown | Both unknown | MB |
|---|---|---|---|---|---|---|---|---|
| Qualification 8 | 0.0 | 5.6 | 1.8 | 0.0 | 0.0 | 0.0 | 19.3 | 76.8 |
| Qualification 13 | 0.0 | 20.7 | 12.7 | 6.0 | 11.1 | 0.7 | 68.4 | 71.8 |
| Qualification 29 | 0.0 | 6.3 | 1.4 | 2.1 | 0.1 | 1.5 | 47.7 | 76.2 |
| Qualification 41 | 0.0 | 18.8 | 14.9 | 0.3 | 2.4 | 0.1 | 53.2 | 73.1 |
| Qualification 46 | 0.0 | 12.7 | 7.8 | 1.1 | 0.8 | 0.4 | 69.5 | 80.0 |
| Qualification 53 | 0.0 | 12.8 | 4.4 | 2.6 | 0.1 | 0.2 | 60.9 | 70.8 |
| Qualification 59 | 0.0 | 5.9 | 1.7 | 0.1 | 0.4 | 1.1 | 84.1 | 77.0 |
| Qualification 67 | 0.0 | 12.5 | 3.9 | 0.2 | 0.1 | 3.5 | 50.0 | 71.1 |
| Qualification 75 | 0.0 | 16.9 | 4.9 | 4.3 | 4.3 | 2.1 | 82.9 | 83.0 |
| Qualification 85 | 0.0 | 16.2 | 9.8 | 6.6 | 1.7 | 0.2 | 73.8 | 79.7 |
| Qualification 96 | 1.6 | 85.3 | 67.1 | 14.1 | 28.0 | 4.9 | 78.2 | 78.1 |
| Playoff 4 | 0.0 | 39.6 | 24.7 | 6.4 | 4.2 | 0.6 | 44.6 | 85.5 |
| Playoff 6 | 0.0 | 18.1 | 7.9 | 3.4 | 0.1 | 0.0 | 22.8 | 90.1 |
| Playoff 9 | 0.0 | 10.1 | 4.3 | 3.5 | 1.9 | 0.0 | 35.3 | 85.8 |
| **All 14** | 1.6 | 281.5 | 167.3 | 50.7 | 55.2 | 15.3 | 790.7 | 1099 |

- Named differently is 1.6 robot-seconds in all: qualification 96, frames 5168 to 5214, where A names the robot 610
  and F names it 854. Most differences between the two show up as a name unknown on one side or as a position only
  one side has.
- 167 of the 282 robot-seconds "A only" are robots A has in an alliance camera picture at that frame. Qualification
  96 alone has 85 (67 in a camera).

**Not checked:**

- Every frame of every video: 8 frames in 4 videos, plus the 14 stills.
- Which side is right. Nobody has judged it.
- Playback on a phone or over mobile data (70 to 90 MB each).

#### The two-line strip, redrawn as `_v2` (20 December evening)

The owner found too much text on the first set, and a sample label in the legend ("2056") that looked like a robot of the
match. The panel was cut to two lines.

- **Default panel, every comparison mode** (with or without `--side-a` / `--side-b`): a dark strip of two lines in
  the lowest 62 rows of the field picture (`meta.field_view`), rows 478 to 540 on the provincials layout, over the
  near barrier and the audience. Nothing is drawn over the alliance camera pictures. Line 1: the match, "A = with
  alliance cameras · F = field view only" (or "B = bumper-number reader · V = visual matcher"), and frame, period and
  time on the right (bold 21 px). Line 2 (20 px): robot-seconds so far and, in brackets, of the whole match: named
  differently, A only, F only, A named F unknown, F named A unknown; with truth marks each side's wrong by truth. On
  its right, where room is left: the active `--differences` stretches in short form (`#8 B 9098 | V 9589: Claude
  check: visual right`), else the robots with no position on either side, cut by whole entries.
- No key, no sample labels, no caption top left. The marks on the robots are unchanged. The overlay page's list is
  now the key.
- **Where, checked:** every frame of the 14 exports was run through the drawing code (71,914 frames, 380,649
  robot-frames): no robot box and no label reaches into the strip; the lowest box on the field picture ends at row
  359. Labels are kept off the strip.
- **Championship layout** (score bar on top, `meta.broadcast.bar` ending `_top`): that field picture ends at the
  near field edge, and a box reached into its lowest 62 rows in 58% of Daly qualification 81's frames. There the
  strip goes just under the field picture (rows 700 to 762, the arch): a box reaches into it in 2.6% of frames, no
  label. One still checked.
- **`--legend`** draws the old full panel instead. Its sample labels are now this match's own teams (610 first when
  it plays); a simulated match keeps 1234 and 5678.
- Plain overlays (no `--compare`) are byte-identical before and after: two stills (qualification 53 frame 2600 with
  `--table`, and qualification 96 frame 5178 from the alliance-camera export), `pc/overlay_plain_md5.sh`.

The batch ran again as `viewscompare_v2` (same script, same settings): NAS
`overlay_views_compare_20261220/viewscompare_v2_<match>_1080p.mp4`, bucket
`overlay_<match>_viewscompare_v2_1080p.mp4`. The first set stays on the NAS and the bucket, listed in `VIDEOS.md`'s
last section.

**The `_v2` batch:** 22:16:59 to 22:34:13 on 20 December, 65 to 102 s a match (another session's job shared the
PC), all exit 0, each copied to the NAS with the same md5. All 14 on the bucket: the address answered 404 before,
and HEAD answered 200 with the file's byte length after.

| Match | Frames | MB |
|---|---|---|
| Qualification 8 | 5,722 | 78.5 |
| Qualification 13 | 5,721 | 73.5 |
| Qualification 29 | 6,524 | 77.4 |
| Qualification 41 | 6,511 | 75.1 |
| Qualification 46 | 6,532 | 82.1 |
| Qualification 53 | 5,719 | 72.3 |
| Qualification 59 | 5,721 | 78.8 |
| Qualification 67 | 5,722 | 72.6 |
| Qualification 75 | 5,721 | 85.4 |
| Qualification 85 | 6,535 | 81.6 |
| Qualification 96 | 6,501 | 79.4 |
| Playoff 4 | 5,721 | 88.1 |
| Playoff 6 | 5,721 | 91.5 |
| Playoff 9 | 5,721 | 88.2 |
| **All 14** | 84,092 | 1,124.5 |

**Checked by Claude:** ffprobe on all 14 (HEVC hvc1, 1920 x 1080, 30 fps; frame count equal to the source's packet
count; duration within 0.08 s of the source; AAC sound, Opus for qualification 96). 8 frames pulled from 4 finished
videos (qualification 13: 1500, 3900; qualification 75: 3205, 4500; qualification 96: 2690, 5178; playoff 4: 930,
2537): each strip shows its own frame number, the strip sits at rows 478 to 540 with nothing over the camera pictures,
and the labels and alliance-camera boxes are where the stills had them. **Not checked:** every frame of every
video; playback on a phone; the strip on a simulated match (truth marks) and on a layout without alliance pictures.

#### Team 610's 35 district matches: plain overlays and the same comparison (21 December)

The owner asked for overlay videos of all of 610's matches once they had been through the latest pipeline, and for
the field-view-only comparison on the same matches. The main session's experiment 80 rebuilt North Bay (16 matches)
and Waterloo (19) on the night of 20 December and staged each match twice
(`data/work/exp80_district_rerun_20261220/staged/`, alliance cameras in use, the build the site is given, and
`staged_field_only/`). Drawn on the home PC from those two folders, 70 videos, 1080p HEVC with sound:

- **Plain overlays** (`data_overlay.py --launches`): `overlay_<match>_1080p.mp4`, on the NAS under
  `FRC Match Tracker Data/overlay_610_district_20261221/`, same name on the bucket. About 70 s a match on four
  cores (07:10 to 07:52 for 35).
- **Field view only against alliance cameras** (two-line strip): `viewscompare_v2_<match>_1080p.mp4` under
  `FRC Match Tracker Data/overlay_views_compare_district_20261221/`, on the bucket as
  `overlay_<match>_viewscompare_v2_1080p.mp4` (07:52 to 08:34 for 35).

`pc/overlay_views_batch.sh` and `pc/overlay_views_stills.sh` now take `EXPORTS=<folder>` (default `exports`) and
`MODE=plain`, and look the video up in the match's own event folder, so one script draws both sets for any event.
With the encoder left to pick its own thread count the PC's load average went to 12 on four cores; `THREADS=4`
keeps it near 8 at the same 70 s a match.

What the numbers say (robot-seconds over the whole match, from the two exports with the overlay's own pairing; they
equal what each run log prints): no robot is named differently by the two sides in any of the 35 matches. "A only"
is 20 to 103 at North Bay (11 to 70 of it camera sightings) and 1 to 19 at Waterloo. North Bay's blue alliance
camera is fitted about 3 ft (0.92 m) off in one direction (the main session's finding), so part of North Bay's "A
only" is one robot the two sides place more than 2.5 ft apart. "A named, F unknown" reaches 64 at Waterloo
qualification 30 and 51 at North Bay qualification 7. Nobody has judged which side is right. Many robots carry a
slot label instead of a team number in these matches: the exports do not know the name at those frames.

In nine of the Waterloo videos (qualification 33, 40 and 43, playoff matches 3, 8, 11 and 13, finals 1 and 3) the
broadcast picture stalls twice for about 9 to 10 seconds and then repeats a few seconds, so the match window is
about 184 s of video instead of 164 s (the main session checked Final 1 from the clock readings). The overlays draw
those frames as recorded.

Checked by Claude, not by a person: three stills before the batch (North Bay qualification 3, Waterloo
qualification 2 in both styles), one frame of a finished video of each kind (North Bay qualification 22), the frame
count of all 35 comparison videos against their exports, each NAS copy's md5 against the PC's, each bucket file's
size against the NAS copy, and that all 136 links on the overlay page answer. `videos_html.py` now writes one table
an event on the overlay page (plain and comparison alike), and the provincials overlay table in `VIDEOS.md` has an
Event column for that.

### Bumper reader against visual matcher on simulated matches, marked by truth (18 December)

The comparison videos above, redrawn on the ten simulated matches of the 18 December batch, where it is known which
robot is which (the main session's experiment 64: side A the bumper reader, side B_reads the visual matcher with
references cut from the same match, on the reader's confident tracks, from the other half). `data_overlay.py` got
`--truth-a` / `--truth-b` (each side's per-frame table, checked row by row against its export: team of the slot and
position to 0.005 m) and `--simulated` (a fixed caption: a robot wearing number N is not the real team N). Each label
carries ✓ right, ✗ wrong ("truth N" when neither side is right) or ? (track on no robot); the panel keeps each side's
robot-seconds wrong so far and lists experiment 64's disagreement stretches with their outcome by truth
(`sim_differences.py`). Side B is two fold runs; `splice_folds.py` joins them at half time into one export (frames
before the cut from the run that took references from the second half, and the other way round) and checks every row
of the table against it: 0 mismatching rows in all ten jobs; no slot renaming was needed (it was on the first North
Bay render). Without the new options the script's output is byte-identical to before (8 stills and a 151-frame video
of experiment 56's real comparisons compared by md5).

Robot-seconds wrong by truth (rows of the tables / 30; equal to experiment 64's per-job figures):

| Match | Reader (B) | Matcher (V) | Named differently |
|---|---|---|---|
| Georgian qm46 | 0.0 | 0.1 | 0.0 |
| Humber qm48 | 0.0 | 0.0 | 0.0 |
| McMaster qm47 (render 2) | 0.0 | 0.0 | 0.0 |
| Niagara qm7 | 7.3 | 4.4 | 14.7 |
| Championship div. 2 qm3 | 2.2 | 3.6 | 4.2 |
| Windsor Essex qm61 | 2.3 | 0.0 | 2.2 |
| Championship div. 1 qm60 | 2.0 | 11.8 | 17.3 |
| Championship final 1 | 3.2 | 2.0 | 1.0 |
| Waterloo qm10 (render 2) | 0.0 | 0.0 | 0.0 |
| North Bay qm2 (render 2) | 8.1 | 20.9 | 27.4 |
| **Ten matches** | **25.2** | **42.9** | **66.8** |
| Daly qm45 (Championship layout, 19 Dec) | 0.0 | 0.0 | 0.0 |
| Einstein sf5m1 (Championship layout, 19 Dec) | 0.0 | 2.7 | 2.8 |
| **Twelve matches** | **25.2** | **45.6** | **69.6** |

Ten matches: of 9,674.0 (reader) and 9,656.0 (matcher) robot-seconds on a true robot; twelve: of 11,624.0 and
11,605.5. The main session's pooled table gives 25.1
and 42.8 (sums of per-job figures rounded first). On the first North Bay render (start fault) the matcher had blue
7480 and 10015 swapped for half the match (193.3 s wrong); that did not repeat on the re-render although only its
first 60 frames differ visibly, so that result is sensitive to small picture differences.

Drawn on the home PC (4 cores, low priority, under the lock): about 55 s a match (121 s for North Bay while the PC was
busy). On the NAS in `synthetic_20261212/sim_compare_20261218/`, on the bucket as `sim_<match>_<render>_compare_1080p.mp4`
(VIDEOS.md). Checked by a Claude agent, not a person: frame count and rate of all ten equal to their broadcasts;
frames looked at in each (an early one, the two frames either side of the splice, one at a difference or late; no
jump at the splice in any); the last frame's tally equal to the table above in all ten; md5 equal on the NAS and
before upload; each link answers with the file's size. Not checked: no video was watched start to finish; label
overlaps with other robots' boxes happen as in the real-match comparisons (labels drawn last, readable). Notes:
`data/work/synth_20261212/sim_compare_20261218/NOTES.md`.

Waterloo qm10 and McMaster qm47 were redrawn on 19 December on their corrected render 2 (`wat_qm10_v2`, `ham_qm47_v3`:
hubs change with the shifts, no black balls), from experiment 64's re-run tables; the render 1 / 1b videos stay on the
bucket as earlier renders. Same checks: broadcast md5 equal to the one the tables were made from, splice 0 mismatching
rows (29,592 and 29,994), 4,933 and 5,000 frames equal to the broadcasts, frames looked at, last-frame tally 0.0 / 0.0
on both as the tables say. The ten-match totals stay 25.2 and 42.9 s; the robot-seconds on a true robot moved from
9,666.7 / 9,648.5 to the figures above.

Two matches in the 2026 Championship's screen layout were added on 19 December: `dal_qm45_v4` (Daly qualification 45)
and `ein_sf5m1_v2` (Einstein semifinal 5 match 1), videos `sim_2026dal_qm45_r1_compare_1080p.mp4` and
`sim_2026cmptx_sf5m1_r1_compare_1080p.mp4`. That layout has the score bar on top, blue on the left and a 703-row field
picture. The dashboard exports already carry full-video rows (`field_view` [0, 160, 1920, 700]), so the boxes needed
no shift (the hand-over CSVs' pixel boxes, 160 rows higher, are not drawn). `data_overlay.py` in simulated mode now
keeps labels below the bar when the export's `broadcast.bar` is a top bar (field window top + 8 px), and seeks stills
at the video's own rate when the export's differs (Einstein's export says 29.994 fps for a 30 fps video). Without those
two cases nothing changed: experiment 56's 8 stills and 151-frame video, and 6 simulated stills plus a 150-frame
simulated clip (North Bay and Waterloo), all byte-identical before and after. Same checks as above: broadcast md5 equal
to the tables', splice 0 mismatching rows (29,886 and 29,922), 4,984 and 4,989 frames equal to the broadcasts, frames
looked at (boxes on the robots, nothing over the bar), last-frame tally equal to the tables: Daly 0.0 / 0.0, Einstein
reader 0.0, matcher 2.7 s (red 9470 named 5940, frames 2,327 to 2,408).

### Baku 0.6.1: the released build on both kinds of card (14 December)

Baku 0.6.0 (13 December) ships Cycles HIP for AMD cards on Linux, which closes the issue raised from this project
(https://github.com/anomalyco/baku/issues/146). So our own build is no longer needed.
Release 0.6.1 (336 MB, checksum matching the release's own list) is kept on the NAS
beside the 0.5.1 kit.

- **0.6.1 refuses Blender's own render operator** ("Use ba.render.frame or ba.render.sequence for isolated
  rendering"), which `order: "sequence"` used. `baku_render.js` now tries the operator and, when refused, renders
  each run with `ba.render.sequence`, which writes `<pass>/frame_<blender frame>.png`. `finish.py` reads either
  layout. `seq_via` (`auto`, `ops`, `baku`) forces one way.
- **The mask can be drawn by Workbench** (`"id_engine": "BLENDER_WORKBENCH"`), in single-frame renders too.
- **On the rented RTX 4090** (the same machine, the same 60 frames, each run alone except where said), seconds per
  frame:

  | | Picture | Mask | Red view | Blue view | Build |
  |---|---|---|---|---|---|
  | 0.5.1, script as it was, Cycles mask | 1.0 | 0.66 | 0.63 | 0.59 | 447 s |
  | 0.5.1, updated script, Workbench mask | 0.81 | 0.09 | 0.62 | 0.55 | 428 s |
  | 0.6.1, updated script, Workbench mask | 1.05 | 0.30 | 0.84 | 0.77 | 439 s |
  | 0.6.1, the same, while the copy back ran | 1.05 | 0.33 | 0.80 | 0.74 | 435 s |

  The 0.6.1 pictures differ from the 0.5.1 ones by 0.013 to 0.031 of 255 on average; both runs' devices were
  reported as OptiX. The Workbench mask differs from the Cycles mask in 0.0003 to 0.0005% of pixels (4 to 8 pixels
  of 1.48 million), on both versions.
- **0.6.1 is slower here by 0.2 s a frame in every pass.** The 60 frames are three runs per pass; my reading (not
  profiled) is that each `ba.render.sequence` call prepares the scene again, which the speed experiment's single
  60-frame call (0.03 s slower) would not show. So rented NVIDIA machines stay on 0.5.1 for whole matches for now:
  2.07 s a frame against 2.95 s in this trial. The updated script runs on either.
- **The Workbench mask is the production setting from here**: the mask goes from 0.66 s to 0.09 s a frame on this
  machine (the experiment's 0.054 s was on a faster processor).
- **On the home PC's Radeon RX 9070 XT**, 0.6.1 is unpacked beside 0.5.1 (988 MB) and is now what `ba` runs.
  Without the AMD runtime on the path it finds no card ("no usable Cycles GPU device here"); with it
  (`~/frc-synth/tools/hip_env.sh`) Cycles reports HIP. `~/frc-synth/tools/ba-amd` is the stock `ba` with that
  runtime loaded. Four frames of the fifth job rendered that way: device HIP, no errors, scene build 201 s, 1.6 to
  2.1 s of rendering a picture (7 to 10 s a call, since separate calls prepare the scene each time). Against the
  rented card's render of frame 190 the mask is identical and the picture differs by 0.26 of 255 on average. A
  12-frame animation run also went through `ba.render.sequence` on HIP: 1.51 s a picture, 0.61 s a mask, 1.04 s a
  hub view, first-call costs included.
- **The rebuilt library (`~/frc-synth/baku-build`, 11 GB, and `ba-hip`) is no longer needed** for anything measured
  here. The owner said to delete it on 14 December: both are gone, and the PC has the 11 GB back. Its build script,
  build log, source change and wrapper are kept on the NAS (`synthetic_20261212/vast_kit/baku_hip_rebuild_record/`).
  The AMD runtime (`~/frc-synth/tools/rocm-10.2.0`,
  11 GB) has to stay: the released build loads it.

Not measured: a whole clip on the PC with 0.6.1 (full renders go to rented machines); 0.6.1 with four sessions at
once; why 0.6.1's sequence call costs more per run.

### Baku 0.7.2 on the home PC (16 December)

The latest release is 0.7.2, published 16 December (0.7.0 and 0.7.1
came out the same day; nothing between 0.6.1 and 0.7.0).

- **Downloaded** from the release page (https://github.com/anomalyco/baku/releases/tag/v0.7.2):
  `baku-0.7.2-linux-x64.tar.zst`, 333 MB. Its sha256 matches the release's `SHA256SUMS`, and that list's signature
  verifies (`ssh-keygen -Y verify`) with the key the release's installer carries, which is the same key as in the
  0.6.1 installer. The archive, the list and both signature files are on the NAS beside the earlier versions
  (`synthetic_20261212/vast_kit/`, the list as `SHA256SUMS-0.7.2`).
- **Installed on the PC** at `~/.local/share/baku/versions/0.7.2` (966 MB) and `current` points to it; 0.6.1 and 0.5.1
  are still beside it (relink `current` to go back). `ba --version` says 0.7.2, and its own `ba update --check` says
  installed and latest are both 0.7.2 with the signature verified. `ba update` is new in 0.7.0, so later updates on
  the PC are that one command. `ba-amd` runs whatever `current` is, so it needed no change.
- **Checked without the card** (the main session's run held it): a session starts, a script builds a small scene and
  `ba.render.frame` writes a 64 x 64 Cycles frame on the processor. `bpy.ops.render.render` is still refused, as in
  0.6.1, so `baku_render.js` keeps going through `ba.render.frame` and `ba.render.sequence`.
- **On the PC's Radeon card** (ran 16 December 05:35 to 05:39, after waiting an hour for the main session's run to
  release the turn-taking lock): the four single frames of the sixth job that 0.6.1 rendered on 14 December (video
  frames 400, 1,931, 2,495, 3,071), same settings. Device HIP, exit 0, no notes. Against the 0.6.1 frames the
  pictures and hub views differ by 0.013 to 0.018 of 255 on average and the masks are identical. Scene build 163 s
  (223 s under 0.6.1) and 2.3 to 4.8 s a call (5 to 15 s under 0.6.1); the 0.6.1 run was two days earlier with other
  work on the PC, so that is not a speed comparison.

Release notes that touch this project (read by an agent from the release page; not tested here unless said):
0.7.0 moves "cropped Cycles passes" out of the core into an extension (this project crops in `finish.py`, not in
Baku), drops the embedded Python (the render script is JavaScript), and stops counting render time against a
script's time budget; 0.7.2 says a local `render.sequence` "reads active-scene samples directly". Nothing in the
notes mentions AMD or OptiX speed.

**Trial on a rented NVIDIA card (16 December).** One RTX 4090 with an EPYC 9474F at $0.456 an hour, the same kind of machine as the 14 December
trials; the same 60 frames (160 to 219) of the fifth job, production settings (8 samples, two-thirds size, Workbench
mask), one session at a time, each run alone. Seconds per frame:

| Run, in order | Scene build | Picture | Mask | Red view | Blue view | All four | Whole run |
|---|---|---|---|---|---|---|---|
| 0.5.1 | 396 s | 0.754 | 0.106 | 0.582 | 0.538 | 1.98 | 520 s |
| 0.7.2 | 323 s | 0.910 | 0.247 | 0.714 | 0.632 | 2.50 | 476 s |
| 0.5.1 again | 369 s | 0.744 | 0.082 | 0.576 | 0.521 | 1.92 | 489 s |

- **0.7.2 is slower per frame by 0.52 to 0.58 s (about 27 to 30%) and builds the scene 46 to 73 s sooner.** On 60
  frames that makes the 0.7.2 run the shortest; on a whole match the frames decide it: 4,943 frames at 0.55 s more is
  about 45 minutes more for one session. The gap to 0.5.1 was 0.88 s with 0.6.1 on 14 December (2.95 against 2.07),
  so 0.7.2 has closed part of it. One run of 0.7.2, two of 0.5.1.
- **Rented machines stay on 0.5.1 for whole matches.** `vast/setup.sh` sends 0.5.1 by default and the 0.7.2 release
  with `BAKU=0.7.2`; in the trial 0.7.2 was sent and unpacked by hand with the commands that option runs, so the
  option itself is still only syntax-checked.
- **The device was OptiX in both versions:** `setup.sh`'s probe on 0.5.1 (`OPTIX`, GPU on, CPU off) and the same
  probe's render on 0.7.2 (`device: OPTIX`); the 0.7.2 run lists `CYCLES:OPTIX` and `BLENDER_WORKBENCH:GPU`. (On 0.7.2
  the probe's device list shows only the CPU and type `NONE`; the render itself reported OptiX.)
- **Same pictures:** on five frames the picture and hub views differ by 0.012 to 0.059 of 255 on average between the
  versions, and the masks are identical. 0.5.1 went through Blender's animation call, 0.7.2 through
  `ba.render.sequence` (it refuses the other, as 0.6.1 did), three runs per pass in both.
- **Records:** both runs' 241 files each, timings, the probe output and the script are on the NAS at
  `synthetic_20261212/baku072_trial_20261216/` (482 files, every checksum matching the machine's list). The machine
  was destroyed after the copy; no machine of this session is left. Vast credit went from $14.28 to $14.05, so about
  $0.23 by the balance (it may still settle).

Not measured: 0.7.2 with four sessions at once, a whole match on 0.7.2, why its frames cost more, and a second 0.7.2
run.

### Baku 0.7's scene check on a simulated match (16 December)

The owner asked which of 0.7's new features are useful and said to try the scene check (`ba lint`): it reads the
built scene at chosen frames and lists meshes that cut through each other, how deep, and stretched textures. Run on
the sixth job (`cmp2_qm75_v6`, 4,943 frames) on the home PC with Baku 0.7.2; the build renders one frame first.

- **The crowd has to be left out.** With everything in, four frames gave 1,127 "errors" and all 40 listed were the
  crowd figures' own body parts, which overlap by design. `--objects` with every mesh name not starting `arena_`
  fixes that.
- **The list stops at 1,000 findings, deepest first** (`--top` above 1,000 is refused). With the fuel in, a sweep of
  every 25th frame has 3,645 and the list is all fuel 60 to 71 mm deep, so robots need a pass of their own.
- **Robots and field only, every 10th frame (495 frames), complete list of 461:** no robot goes through another
  robot or through the field. One pair of robots touches by 3 mm (0.1 in) on one frame. Robot parts sit up to 20 mm
  (0.8 in) into the field mesh (13 pairs; the same two part numbers of each robot, up to 70 of the 495 frames) and
  up to 13 mm (0.5 in) into the carpet (7 pairs, up to 252 frames). 404 findings are parts of one robot
  overlapping, up to 49 mm (1.9 in), which is how the kit robots are put together.
- **Everything but the crowd, four frames (video frames 400, 1,931, 2,495, 3,071), complete list of 618:** 386 are
  parts of one robot. The rest is fuel, which has no physics here: floor fuel in the field mesh (64, up to 62 mm,
  2.4 in), floor fuel in a robot (46), floor fuel in floor fuel (26), flying fuel in a robot (18, launches start
  inside the robot), flying fuel in the field mesh (17) and in floor fuel (15). Two flying balls cross the red hub's
  back net on one frame (35 and 18 mm).
- **Seen in the crop pictures (six looked at by Claude, about 55 pixels each):** a floor ball drawn half sunk into the
  red bump, which fits floor fuel being placed at floor height wherever it lies; a floor ball under a robot's
  bumper; two floor balls overlapping; a ball at the hub's back net.
- **Stretched textures:** the six sponsor panels on the walls are flagged at 11.7 to 1 and the five boards at
  5.6 to 1 (errors), the four hub graphics at 1.6 to 1 (warnings). Not looked into: these are flat panels given one
  picture each, so it may only mean the picture's shape differs from the panel's.
- **Cost:** scene build about 180 s, then 0.85 s a frame for robots and field (420 s for 495 frames) and 1.2 s a
  frame with the fuel in (230 s for 198). The build peaks at about 11 GB of memory on the PC's 16 GB: two tries died
  when another job started beside them, and a check run after the daemon has died answers from an empty scene with
  no findings and a `_recovered` field. Treat such a result as no result.

`pc/scene_check.sh <job>` does both passes and `pc/scene_check_report.py` counts a result by what crosses what
(generalised from what ran; the script form is syntax-checked, the report was run on today's result). Results, the
crops and the scripts as run are on the NAS at `synthetic_20261212/baku072_scene_check_20261216/`.

Not done: fixing anything it found (fuel on the bump, robots a little into the carpet), a check of fuel over the
whole match, the other matches, and the other 0.7 features (contact sheets from chosen viewpoints, the Workbench
motion preview, binary job data, the render farm).

### The Mac's work folders are on the NAS (16 December)

The Mac's disk was down to 1.9 GB free. Everything under `data/work/synth_20261212/` and `data/work/synth_tools/` except `field_research/` and
`baku_hip_issue.md` went to the NAS: 34 folders, 5.6 GB, one tar archive each in
`FRC Match Tracker Data/synthetic_20261212/mac_work_20261216/` (`synth_20261212__<folder>.tar`,
`synth_tools__<folder>.tar`, each with a `.md5list`). Each archive was read back and compared file by file (count,
size, md5) with the Mac copy before the Mac copy was removed, and all 34 were read again from the NAS on the home PC
against their lists (7,887 files, none differing). The Mac has 7.4 GB free.

That includes every job folder (`job.json`, tags, test stills), the phone-sized overlay copies and the Python
environment used once to convert the field's CAD (`synth_tools/cadenv`, 931 MB). To work on an old job again, bring
its folder back first:
`tar -xf "<NAS share>/FRC Match Tracker Data/synthetic_20261212/mac_work_20261216/synth_20261212__<job>.tar" -C data/work/synth_20261212`.
A pointer file, `MOVED_TO_NAS_20261216.txt`, is in each of the two folders.

### Speed experiment of 14 December: where a frame's time goes

The owner asked what could cut render time a lot, and for the experiment to be run on a second rented machine. A
sub-agent ran it (RTX 4090 with a Ryzen 9 7900X, $0.387 an hour, 47.5 minutes, $0.34 by Vast's invoice) on the fifth
job, frames 160 to 219 (60 frames, the busiest shooting stretch), Baku 0.5.1, OptiX checked. The scene was built once
(312 s), saved, and reopened for each variant; each variant is the 60 frames as one animation render, wall time over
60. The unchanged picture pass run 11 times this way gave 0.58 s (0.55 to 0.65), so a single-run difference under
about 0.04 s is not a result. Seconds per frame:

| Variant | Picture | ID mask | Red hub view | Blue hub view |
|---|---|---|---|---|
| Production settings, one run | 0.625 | 0.382 | 0.452 | 0.372 |
| Unchanged, reopened scene | 0.58 (11 runs) | 0.387, 0.349 | 0.424, 0.426 | 0.364, 0.351 |
| Motion blur off | 0.733, 0.732 | | | |
| Denoising off | 0.517 | | | |
| 1 sample instead of 8 | 0.393 | | | |
| No balls (1,253 objects) | 0.430, 0.460 | 0.299 | 0.299 | |
| No people (754 objects, twins counted) | 0.432, 0.433 | 0.251 | 0.356 | |
| No robots (206 parts) | 0.527 | 0.308 | | |
| No CAD (2.1 million triangles) | 0.376, 0.404 | | | |
| No hall (37 objects) | 0.577 | | 0.313 | |
| Mask drawn by Workbench | | 0.054, 0.056 | | |
| Mask drawn by EEVEE | | 0.068 | | |
| Balls as one point-cloud object (prototype) | 0.533, 0.497, 0.493 | 0.288 | 0.363 | 0.283 |
| Baku 0.6.1 (`ba.render.sequence`) | 0.645, 0.586 | 0.403 | 0.454 | 0.380 |
| Baku 0.5.1 (`ba.render.sequence`) | 0.581, 0.561 | 0.366 | 0.417 | 0.345 |
| EEVEE picture, one call per frame | 0.81 | | | |

What it shows:

- **The card is not the limit.** It was 46 to 52% busy in the picture and view passes with one processor thread at
  60 to 75%, and about 30% busy in the Cycles mask pass. Going from 8 samples to 1 saves only a third of the picture.
- **The count of moving objects costs as much as the CAD.** The 1,253 balls cost about 0.14 s of the picture, the
  754 people pieces about 0.15 s; that is 0.1 to 0.26 ms per moving object per frame, in every pass.
- **The mask does not need ray tracing.** Workbench with flat object colours and no anti-aliasing draws it in
  0.054 s against 0.38 s. Against the Cycles mask over the 60 frames, 0.0002% of pixels differ: each robot's pixel
  count within 0.4 a frame, the balls' within 1.2. Now a renderer option, `"id_engine": "BLENDER_WORKBENCH"`,
  since run from this script on both Baku versions (the 0.6.1 section above).
- **The mask from the picture render itself (Object Index) is free but is a different mask**: it sees through clear
  panels, so 0.21% of pixels differ and a robot behind a panel grows from 74 to 865 pixels. Not adopted.
- **Balls as one object** (one mesh holding every ball's place per frame, made into points by a Geometry Nodes
  modifier that reads the scene time): about 0.07 s off each pass, motion blur kept (looked at by Claude on crops
  of balls in flight). The balls become true spheres, so the picture changes by 6 to 7 brightness levels inside
  ball pixels. The prototype's balls are missing from its mask (the surface swap between passes did not reach the
  modifier). Not adopted yet; it needs that fixed and the mesh built in the scene build.
- **Baku 0.6.1 is no faster** (0.03 to 0.04 s slower per pass, one run each) and refuses Blender's own animation
  operator, which `order: "sequence"` uses; the script would have to call `ba.render.sequence`, which names its
  files differently. Its pictures match 0.5.1's to within the difference between two 0.5.1 renders. The script has since
  been changed to do that (the 0.6.1 section above).
- **Motion blur off is slower**, by 0.15 s (two runs). Cause not found.
- **EEVEE for the picture was not faster as tried** (0.81 s, one call per frame); three stills are kept for the
  owner to judge the look.
- **A saved scene lost its ID surfaces**: they have no user at save time, so Blender leaves them out and a
  reopened scene's mask is black. Fixed (`use_fake_user` in `flatMaterial`).

Not done: a processor profile (`perf` and `gdb` are both blocked inside the rented container); Cryptomatte; people
as fewer objects; the cause of a dark band under two floor pads that lightens when objects are hidden.

By these numbers (my sums, not a measured run): a frame of all four pictures goes from 1.83 s to about 1.50 s with
the Workbench mask, and to about 1.25 s with the balls as one object as well. A match that needs only the field
view and its truth (no hub views) would be about 0.68 s a frame with the Workbench mask.

### Limits of this round

- Robots are built from a kit of stand-in parts per team (above), not from real robot models; headings are invented
  and nothing on a robot moves.
- Colours are matched by eye to one venue. No printed colour values exist beyond powder-coat names.
- The hub's lights follow the export's active periods, on or off; the real ones also flash and change near the end of
  a period, which is not drawn.
- Launched fuel does not hit robots, trenches, towers or outposts, has no spin, and meets floor fuel only once it is
  rolling. 5 of the 63 autonomous launches are ones the export gives to the track that is left out (B2), so those
  balls start where no robot is drawn. 35 are human-player throws, which start outside the field with nobody there.
- The starting fuel block is still a neat grid, and a driven-through pile keeps its rows; the real one is tumbled.
- The team signs, timer and light stacks are placed from the Field Manual's figures, not from a dimensioned drawing:
  position and size are good to about an inch or two. The signs' backs (what the drivers see), the stack lights'
  blinking states and the hub lights' warning pulse are not drawn. `cv_render.py` was not updated for the picture
  panels and was not re-run.
- FIRST shows no licence for the logo pack, photos or manuals, and its brand rules limit logo use: the files and
  the textures stay private (job folders under `data/work`, never the repo or the site). The finished videos and the small
  stills of them show the artwork and are public by the owner's choice; it is FIRST's and not under this repository's licence.
- The hub's net is drawn darker and coarser than the real one looks on the broadcast, where it is close to invisible.
- FIRST's evergreen field drawings (109 pages, read with `pdf_read.swift`) cover the perimeter parts and say nothing
  about the team signs, timer or stack lights; the top rail's 15 holes at 4 in agree with the Field Manual's "8th hole
  from either side" for the stack light.
- People near the field move in set ways ("People who move", above); the far crowd is still. The bottom hub views,
  the bars and moving people have been rendered for one whole match (the fourth render); nothing has been scored on it.
- EEVEE's shadow buffer still overflows, so some shadows are missing. Cycles does not have this problem.
- Headings are still invented, so a robot's mechanisms may face the wrong way.

## Recommended plan for the new game

Effort figures are my estimates, not measurements. Compute figures come from the timings above.

1. **Before kickoff (about half a day).** Move the warp and truth step onto the PC so a whole match never crosses the
   network as PNGs; fix the shadow buffer overflow; render one full 2026 match as a rehearsal (about 1.9 hours of PC
   time at the measured 1.42 s a frame) and run the launch finder and tracker on it.
2. **Kickoff day (half a day to a day).** Write the new `field_geometry.py` from the manual and drawings, which the
   pipeline needs anyway, and the matching `field_scene()` (about 60 lines today). The 12 fitted 2026 cameras can be
   reused, since venues tend to mount the camera in the same place.
3. **Same day (minutes of PC time).** Render 24 stills per camera (33 s each, about 7 minutes for all 12) and run
   the camera-fit check. This proves the new field model, tag map and landmarks before any broadcast exists.
4. **First week (one to two days).** Robots: either better models (frame, wheels, intake, mechanisms) or real 2026
   robot crops pasted onto Blender-rendered frames of the new field. The second is quicker and the detector already
   treats pasted crops as real; the combination has not been tried. Game-piece motion needs new rules per game.
5. **When the first real event streams,** compare simulated and real frames from the same venue and retune.

Open choices for the owner: whether a training experiment on simulated frames is worth a GPU slot; whether stock
Blender 4.5.9 on the PC (1.2 GB) should be removed now that Baku does the work.

## Running it

```sh
J=data/work/synth_20261212/spike1
uv run python experiments/synthetic/build_job.py --match 2026onwat_qm22 --stills 24 --out $J
uv run python experiments/synthetic/cv_render.py --job $J --mode full
uv run python experiments/synthetic/finish.py --job $J --render render_cvflat_full   # --tags auto|always|never
uv run python experiments/synthetic/bar_check.py --job $J --step 10                  # the bar, read by the pipeline's reader
uv run python experiments/synthetic/score.py --frames $J/render_cvflat_full/final --picks none
# Baku on the PC, EEVEE on the graphics card (both refuse when a game is running there):
uv run python experiments/synthetic/build_job.py --match 2026onwat_qm22 --clip 278:880 --out data/work/synth_20261212/auto1
experiments/synthetic/render_on_pc.sh auto1 t1 '{"frames":[0,300,600],"exposure":-5}'     # a few stills
experiments/synthetic/render_clip_on_pc.sh auto1 full '{"exposure":-5}'                   # the whole clip + video
uv run python experiments/synthetic/overlay_check.py --job data/work/synth_20261212/auto1  # model over the real picture
# Add "mode":"composite" for robots only, and finish.py --background <real empty-field picture>.
# build_job.py --field v1 gives the first round's plain field.
# Cycles on the AMD card, a track left out, and the field from FIRST's CAD (convert once, on the Mac):
#   data/work/synth_tools/cadenv/bin/python -I experiments/synthetic/step_to_glb.py <in.step> <out.glb>
#   build_job.py ... --exclude-slots B2 --cad "<the NAS as the PC mounts it>/FRC Match Tracker Data/field_assets_2026/converted/rebuilt-field_d1.5mm.glb"
#   BA_ON_PC='$HOME/frc-synth/tools/ba-amd' experiments/synthetic/render_on_pc.sh auto3 cadtest \
#     '{"engine":"CYCLES","device":"GPU","samples":16,"exposure":-5,"cycles":{"denoising_use_gpu":true},"frames":[199,560],"save":false}'
#   uv run python experiments/synthetic/robot_compare.py --final $J/render_cadtest/final --out $J/robots_vs_library.jpg
# A whole clip, the fast way (section 8, render speed): 0.95 s a picture and 0.14 s a mask at two-thirds size
#   VIDEO_WIDTH=1280 BA_ON_PC='$HOME/frc-synth/tools/ba-amd' experiments/synthetic/render_clip_on_pc.sh auto4 clip \
#     '{"engine":"CYCLES","device":"GPU","samples":8,"exposure":-5,"cycles":{"denoising_use_gpu":true},"percentage":67,"save":false,"order":"sequence","cad_twin":true,"cad_split":true}'
#   uv run python experiments/synthetic/render_diff.py $J/render_a $J/render_b      # are two renders the same?
# Robots flat-shaded without a render: uv run python experiments/synthetic/robot_kit.py --teams 10554,2852 --out kit.jpg
# Surroundings: build_job.py --venue auto|arena|gym|plain; a flat preview without a render:
#   uv run python experiments/synthetic/venue.py --match 2026oncmp2_qm27 --out preview.jpg
# Half-size stills for quick looks: add "percentage":50 to the params; "hub_off":["blue"] shows a hub with its lights off.
# Stock Blender (not run): blender -b --factory-startup -P blender_render.py -- --job <job dir> --engine CYCLES
# A whole match on a rented card, four parts at once (steps and checks: .claude/skills/render-sim-match):
#   build_job.py --match <match> --camera-from <match with a calibration> --clip <first>:<end> --shots scripted \
#       --out data/work/synth_20261212/<job> --cad /root/blender/assets/rebuilt-field_d1.5mm.glb
#   experiments/synthetic/vast/setup.sh <ssh alias> <job>          # then on the machine: ./start_parts.sh <job> <frames>
#   faster, same pictures, no black balls: EXTRA='"vis_tick":true' ONCE=1 MPS=1 ./start_parts.sh <job> <frames> 6
#   experiments/synthetic/vast/pull.sh <ssh alias> <job> <render name>
#   finish.py --job $J --render <render name> --video --video-width 1280; truth_pack.py --job $J --render <render name>
#   bar_check.py --job $J --video $J/<render name>/final/broadcast.mp4 --step 10
# The video list on the explainer page, from VIDEOS.md: uv run python experiments/synthetic/videos_html.py
```

### Earlier seasons: the 2025 Ontario provincial final, first stills (25 December)

The code for 2025 (REEFSCAPE) is in `y2025/`; the renderer is the same one, with two small additions for a job's extra
cameras (`clip_start` and `hide`, a pattern of object names a camera does not draw). Jobs that set neither are unchanged.

- `cad25.py` turns FIRST's 2025 field CAD into a small file with a surface per part, and takes out the six cages, which hang and
  swing. The CAD and what is made from it stay out of the repository.
- `field25.py` adds what the CAD lacks: carpet, tags, displays, barge prints, coral, algae and where each piece sits.
  `venue25.py` is the hall, `robots25.py` the six robots with moving lifts, arms and intakes, modelled from the broadcast.
- `layout25.py` draws that broadcast's screen (it is not this season's), and `finish25.py` puts the pictures into it.
- `build25.py` makes a job from a list of moments. For now it makes stills only: `stills_2025oncmp_f1m1.json` has four, with
  robots and pieces placed by Claude from the video.

Cameras were fitted for this match by Claude: 2.5 px for the field camera, 0.8 and 1.1 px for the end cameras, 4.7 and 2.0 px for the
two cage cameras that replace them in the last 20 seconds. In a full-size still, reef tags 10 and 21 decode in the end views at the
same pixel as in the real broadcast. Colours follow a curve per camera measured on the four real frames; of twelve
patches of carpet, wall and floor checked, most end within 15 levels (of 255); the station wall and one carpet patch are 25 to 35 off. One card (RTX 4090, OptiX) drew the stills.

The robots were rebuilt the same day by an outside model (GPT-6.3 Astra) from real close-ups, with its own test renders on a rented
card (about $0.43): 12,000 to 25,000 faces each instead of 1,600 to 3,700, cloth bumpers with seams, each team's own number
style, printed boards with invented lettering, more moving parts (inner lift stages, wrist, folding intake and funnel).
`robots25_parts.py` holds the shared parts and `robots25_preview.py` the flat preview. It compared 22 views with the video. Checked again
by Claude: every shape valid, every surface known, the same result on every build, and nothing below the floor over 90 poses
per robot. Collisions between a robot's own parts were not tested.

#### The first moving clip (25 December)

`y2025/clip25.py` turns a motion file into a job: `clip_2025oncmp_f1m1.json` is video frames 3140 to 3439 of the Ontario final
(0:55 to 0:45 on the clock).

- **Paths:** the season-2025 tracks, shifted every fourth frame so that a robot's outline covers its bumper colour in all three
  pictures, then smoothed. The tracks give headings only to a quarter turn; the front was read from close-ups. Two turns the
  tracker had joined the wrong way (2056 at the net, 4678 at the far station) were read frame by frame.
- **`apart25.py`** keeps outlines out of the stations, walls, reefs and each other. In the far corners the tracks put robots up to
  half a metre inside a coral station: the camera sees them small and low there. The largest correction was 0.44 m.
- **Mechanisms and pieces:** lifts, arms and 14 pieces in play were read from the video by Claude. For a score, the lift is
  solved so that the held coral arrives at the branch it really went to. The reefs' branches were read with every branch's
  projected place drawn over the picture; red's count agrees with the score bar, blue has one coral no camera shows (put in the
  trough). Loose pieces give way to bumpers and stay where they were pushed.
- **Truth:** `truth3d.json` holds place, heading, lift, arm, intake, held piece and box of every robot for every picture;
  `pieces.json` the place of every piece in play. It is exact for the simulated video, and only a reading of the real one.
- **People** near the field sway and look about; they do not walk. No LED strip changes colour.
- **Render:** `"order":"sequence"`, `"continuous":true`, 67% of the field plan, the end views at full size, 16 samples: about 5.5 s
  a field picture on an RTX 4090 with a Ryzen 9850X3D.

All 300 pictures took 54 minutes and about $0.60 with rent and traffic.

Not done: a whole match, robot masks, the later cage cameras in motion. The scripts that fitted these paths and wrote the motion file
work on one match and are not in the repo yet. Known differences: people do not stand where the real ones
stood, the far crowd is less dense, and robots look cleaner than the real ones.

### Earlier seasons: the 2024 Ontario provincial final, first stills (25 December)

The code for 2024 (CRESCENDO) is in `y2024/`, built like `y2025/` and sharing its parts, its people and the renderer:

- `cad24.py` turns FIRST's 2024 field CAD, which has no colours at all, into a file with a surface per part, chosen by part name.
- `field24.py` adds carpet and tapes, tags, displays, the prints on stage, speaker and subwoofer (drawn here, no artwork copied) and the note.
  `venue24.py` is the dark hall with the bright field, `layout24.py` that broadcast's screen with its "Amplified!" flags.
- `robots24.py` and `robots24_parts.py`: the six robots, modelled by an outside model (GPT-6.3 Astra) from the broadcast and compared by it with
  29 frames; 16,000 to 39,000 faces each. Checked again by Claude: same result on every build, no broken faces, every surface known, nothing
  below the floor over their whole travel. Collisions between a robot's own parts were not tested. `robots24_preview.py` is its flat preview.
- `build24.py` makes a job from a list of moments and `finish24.py` puts the pictures into the screen. `stills_2024oncmp_f1m1.json` has three
  moments (2:09, 1:16 and 0:06 on the clock): places from the season-2024 tracks, fronts and notes read from the video by Claude.

Cameras fitted for this match by Claude: 0.66 px on the tags for the field camera, 0.68 and 0.88 px for the end cameras, which stay the same
for the whole match. The colour curves were set from matching still surfaces.

Not done: anything that moves. Known differences: the people are not where the real ones stood, the first rows are emptier, the station walls
are duller than the real tread plate, and the big screen behind the red end is blank.

### Whole matches of 2025 and 2024 (25 and 26 December)

Six whole matches, two seasons, two halls each: the Ontario provincials' finals 1 and 2 and the first Einstein final of 2024 and of 2025. Each copies its
own broadcast's screen, cameras, light and hall. Videos are in [VIDEOS.md](VIDEOS.md).

**From tracks to a match.** The tools are in `past_seasons/` (set `SYNTH_WORK` to the work folder and `SYNTH_TRACKS` to the season tracks; `pm.py` holds
each match's settings). In order:

1. `closeups.py`, `camfit.py`: median pictures, tags, camera fits. `fit.py`: slides and turns each robot's bumper outline on every fourth picture until it
   covers the bumper's colour in all views.
2. `path24.py` / `path25.py`: the tracks give a heading only to a quarter turn. The best path over the four choices is searched, with every score, pickup and
   front read by hand (`hand.json`) as an anchor. It also decides which robot made each change on the score bar (`ev24.py`, `ev25.py`), by who could have been there with a piece.
   `replace25.py` puts a robot back where the real one is, from places read in an end view, when its track is wrong; a start guess that differs a little can change a facing by up to 10 degrees for half a second.
3. `play24.py` / `play25.py`: lifts, arms, pieces and score bar from that; keeps robots off walls and each other. The result is one motion file, for example
   `y2025/match_2025oncmp_f1m1.json`. `y2024/clip24.py` and `y2025/clip25.py` turn it into a job.
4. `whole.sh` draws it on a rented card in three parts, `fetch.sh` brings the pictures home, `fin.sh` finishes them. `test.sh` and `cmp.sh` do the same for a few
   stills beside the real frames; `crop.py` puts each robot's real and simulated close-up side by side with its assumed front, which is how wrong quarter turns are found.

What is **read from the video** (by Claude, not by a person): places, headings, score times, which piece came from where, climbs. What is **invented but
plausible**: the exact flight of a piece, loose pieces' rolling, lift and arm positions between two known moments. The truth files are exact for the simulated video only.
No climb level is written or read.

**The halls** were measured against the real frames and rebuilt by an outside model (GPT-6.3 Astra): light, carpet with scuffs and seams, clear plastics, dense dark
crowd, staff in varied poses, silhouettes in front, and a camera response per view (edge spread, noise, glow). `y2024/venue24_einstein.py`, `houston.py`, `surfaces24.py`;
`y2025/venue25_einstein.py`, `houston25.py`, `surfaces25.py`, and `ontario25.py` for the 2025 provincials. In the last one the average brightness error over 22 areas fell from 17 to
1.6 levels of 255 while a picture became 17% cheaper to draw. The numbers are its own measurements; Claude looked at the pairs and agreed with what they show.

**End cameras that change.** In 2025 the two lower pictures switch to cameras at the cages for the last 20 seconds. `view_ranges` in the renderer's settings draws each
end camera only while it is on the air.

**Results.** Six videos of 2 min 33 s (4,591 to 4,606 pictures, 1080p, 30 a second). One match takes 85 to 105 minutes on one rented RTX 4090 with a fast server processor
($0.47 an hour), about $0.75. Finishing takes 10 to 15 minutes on the Mac.

| Match | Pictures | MB | Drawn | Moments off place |
|---|---|---|---|---|
| 2025 provincials final 1 | 4,591 | 74.3 | twice: new hall and light | 4.8% |
| 2025 provincials final 2 | 4,593 | 76.9 | twice: facings of 7902 and 1285 | 9.3% |
| 2025 Einstein final 1 | 4,595 | 64.5 | once | 12.1% |
| 2024 provincials final 1 | 4,606 | 116.8 | twice: facings, moving people | 5.4% |
| 2024 provincials final 2 | 4,595 | 103.2 | once | 7.1% |
| 2024 Einstein final 1 | 4,591 | 96.1 | once | 7.5% |

The two machines that drew them cost $7.26 in the night of 25 to 26 December, storage and traffic included: eight whole matches (the six, two of them
twice) and most of the test stills. The first drawing of 2025 provincials final 1 cost $0.79 more on an earlier machine. The reviews and most of the hall and motion work were done by the outside model (GPT-6.3 Astra); every change was looked at beside the real frames by Claude before a whole match was drawn.

**A hall that moves** (2024 provincials, final 1 only so far). A second review by the same outside model compared motion instead of stills. Camera operators pan with the play, three
officials walk, spectators in front shift, robot lights follow the real ones, the "Amplified!" boxes slide, and the clock changes on the broadcast's own pictures (151 of 151 changes; 98 were wrong
before). It costs 25% more drawing time. `y2024/action24.py`, `y2024/video24.py`. Still too quiet: the distant crowd and the drivers at the blue end.

**Checking facings.** A single front read by hand can pull a robot's whole path round with it, since the search prefers few turns. Reading a front about every six seconds for every robot fixed it;
one or two readings are worse than none. Always look at `crop.py` sheets of the finished path before drawing a match. Those sheets follow the assumed place, so they do not show
a robot that is somewhere else: compare whole end views too, and run `places.py` on a cheap small drawing before the full one.

**Known differences**

- Robots sometimes face a quarter or half turn away from the real one where no camera shows a clear front.
- Robots are not always in the right place. `places.py` looks at every moment when a bumper is plain to see in a simulated end view and asks whether the real picture has bumper colour there: 5 to 12% of
  those moments are off (table above), mostly for one to three seconds and by half a metre to a few metres. It cannot see robots whose bumper is hidden or cut off.
- 2025 provincials final 2, from 0:36 to 0:22 on the clock: 3683 used to stand in front of the red reef while the real one was behind it and at the left station, and 4476 was up to 2.5 m off. The tracks
  sat on something false there and called it seen. Put right on 26 December with `replace25.py` (places read by Claude in the end view, refined on bumper colour) and checked by laying both outlines over 18
  real pictures; `splice25.py` then took only those stretches into the accepted match, so no other robot moved. One coral counted at 0:30 was dropped: nobody could have scored it, and the real scorers took two counts back later.
- The red reef of that match keeps algae that were really knocked off.
- 2025 Einstein: 2073 really scores over its own back; ours turns round and scores forwards.
- 2024: 9785's hood does not rise as far as the real one's.
- People keep their places and the crowd hardly moves, except in the 2024 provincials final 1.

### Coral that obeys physics, and the black flashes (26 December)

**The fault.** A coral used to stay in the claw until the score changed and then slid through the air to a set place in seven pictures. On level 4 that place was some 15 cm
too high, on level 1 it floated.

A first version led every tube from the claw to the pipe along the easiest path. The owner rejected it: real robots hook the coral and spit it out with rollers, or shoot it on, each in its own way. The
outside model (GPT-6.3 Astra) then studied all 12 robots in the three videos frame by frame, read what teams have published, and rebuilt it. Its notes are in [y2025/MECHANISMS.md](y2025/MECHANISMS.md).

**`y2025/coral25.py`** takes a motion file and writes one with the scoring in it: `python y2025/coral25.py match.json --out scored.json --report report.json` (15 seconds to two minutes, needs a C compiler).
`y2025/scoring25.py` says for each robot and level how it scores: roller shot (3683, 4476, 1285, 4272, 2073), hook and withdraw (2056, 4414: see below), hook then feed (4678, 2910, 1323), suction cup let go on the
pipe (1690), short feed (7902), and the low ways into the trough. The tube stays in its claw until that robot lets go, the wheels push it out along its own axis at the speed read from the
video, and from then on only physics acts: `coral_sim.c` moves hollow tubes with gravity, hard contact and friction against the pipes, the trough with its lip and the carpet of FIRST's drawings, and
against each other, at 6,000 steps a second. Small variations of the release are tried until the tube ends where it belongs. Robots are brought to where their claw reaches, and none may stand in another
or in the field (`apart25.py`). The path is the piece's last step, `"sim"`, which `clip25.py` draws and which is also the truth.

| Match | Coral | In place at the end | Time |
|---|---|---|---|
| 2025 provincials final 1 | 73 | 73 | 16 s |
| 2025 provincials final 2 | 75 | 75 | 27 s |
| 2025 Einstein final 1 | 114 | 114 | 110 s |

Checked by Claude: two of the three runs give the same file again, every tube at rest recomputed from the written files, and the comparison clip looked at beside the real video for all 12 robots.
The three `y2025/match_*.json` hold the version with scoring; `coral25.py` starts from `play25.py`'s file, not from these.

**2056 and 4414 do not spit the coral out** (owner, 26 December: "it just hooks and the wheels come off as its arm comes down"). `y2025/passive25.py`: the arm carries the tube over, its open end catches
the branch, the arm keeps going down and the wheels slide off along the tube. No wheel speed at all: only tyre contact and friction, the pipe and gravity. All 41 of their branch scores work this way; what
they do at the trough is hidden in the video and still a short feed. The other ten robots kept their accepted motion to the byte: `--reference <accepted motion>` freezes them. To make the three files again
from the motion files without physics, take the reference from commit 8b48511.

Known limits:

- Speeds and angles are read from blurred pictures (±0.5 m/s, 5 to 15 degrees). Clearly seen: 3683, 4476, 1285 on level 3, 2056 on level 4, 4678 on level 2, 1690, 2073 on level 3, 4272 on level 2. The rest, above all
  level 1 and 7902 on level 4, is assumed from the same robot elsewhere.
- Where a track was wrong the robot is moved: by more than half a metre at nine releases, and by up to 1.4 m on the way to one.
- A few lifts rise faster than a real one could (2910 twice, 7902 twice; up to 11.5 m/s), mostly because the tracks leave too little time between pickup and score. Older than this change.
- Coral does not touch algae, and wheels do not spin.

**Black flashes.** In 2024 provincials final 1 black slabs came and went on the speaker 105 times, in final 2 nine times. FIRST's drawings have clear sheets lying exactly on metal. A ray that passes the sheet
first starts again at that same depth and misses the metal, and which of the two it meets first changes as the renderer rebuilds its search structure. `past_seasons/clear_gap.py` moves the
faces of the clear sheets in by half a millimetre (104 shapes in the 2024 field file, 84 in 2025's); give the job that file. `past_seasons/flicker.py` finds such faults in a finished video;
run it on every whole match. The 22 videos then on the list were checked with it: only those two have the fault. Proven in a whole drawn match on 26 December: final 1 of 2024 went from 206 sudden
patches to 2, and both are real movement (a ring flying past, a robot behind a chair).

### Tried: Bloodshot instead of Cycles (25 December)

A sub-agent moved the 2025 clip's field picture to [Bloodshot](https://github.com/anomalyco/bloodshot), a Vulkan and Metal path tracer, and timed
both on one RTX 4090 with an i9-14900KF. Field picture only, 2250 x 753, motion blur:

| | seconds a picture |
|---|---|
| Cycles with `people_instances`, 16 samples and denoiser | 1.0 |
| Cycles without it | 5.5 |
| Bloodshot, 16 samples and an added denoiser | 2.4 |
| Bloodshot, 64 samples and the denoiser, about equal noise | 8.2 |

So we stay with Cycles. Bloodshot also needed changes to draw the scene at all (cloth sheen off, a higher memory limit, shadows through clear
sheets, a denoiser), and it has no fisheye lens for the end views. Equal noise was judged on one picture. `people_instances` (the moving
people as grouped instances) is what made Cycles about six times faster that day, with a mean difference of 0.4 of 255.

### Bumper pictures with random numbers (26 December)

For training a number reader: `bumper_set.py job` takes a finished look job, keeps the field, light, fuel and the people beside the field, and puts six random robot models with random numbers where the match's
robots stood at that moment, each turned by a random quarter. Digits, cut (block, narrow, thin, outlined), size, place on the pad (middle, beside the corner, split round the intake) and cloth are drawn apart
from the model, so a model's looks say nothing about its number. `bumper_set.py cut` warps the pictures, gives each its own sharpness, grain and H.264 pass, and writes one crop a robot with `labels.jsonl` (number,
box, heading, and for each side what is on it, how far it faces the camera and the share left open by everything in front, the robot's own parts included) and a sheet.

- Sample: 9 pictures, 47 crops, 2026 provincials camera. 7.1 s a picture on the home PC's card beside a running training: 1.4 s a crop. At most about 4 GB of card memory and under 4 GB of main memory (`--parts`,
  the light field mesh, no audience).
- One of eight parts crashed on the card (page fault in its own process, no reset).
- The full event look was too soft: beside real crops of the same camera, soft .74 lost the figures. The crops use 0 to .45 with more sharpening.
- The visible share does not count blur or slant. Robots under 20% are left out (`--min-visible`).
- These are simulated: keep them marked as such.
- **Large set** (asked for by the reader's trainer, drawn on the home PC from 26 December): one set per event, 220 moments, 48 robot bodies and about 450 covers with 370 different numbers, meant to give about 1,000 crops. Lengths are
  dealt from a deck (1 to 5 digits: 15, 15, 20, 40, 10%), five digits only from 10000 to 11999, half of the one and two digit numbers beside the corner. At least 40% of the number shows on its best side; about 8%
  of the crops show no part of it and say `readable: false`. A robot's other printed numbers are left off, they would contradict the label.
  `pc/bumper_set.sh` draws one part of every match's set in turn, alone on the card under the shared lock, and stops for good at the first error.
- **Moments that have nothing to do with each other, drawn as one clip.** One render call per picture loaded the scene again each time, and the card stood idle more than half of it. `pack` puts a part's 20 moments three
  Blender frames apart, each with the frames before and after it as they were, and `baku_render.js` draws them with `order: sequence`, `continuous` and the new `frame_step: 3`, the scene kept on the card. 20 pictures of
  one match: 179 s before, 100 s now (18 s of that the scene build; a mask 0.16 s instead of 1.94), at the same settings. The same 20 moments drawn both ways: 97 crops each, the same robots, numbers and boxes.
- **Two matches at a time.** One loads while the other draws: 11 matches of 20 pictures (about 1,100 crops) in 11 min 25 s, 3.1 s a picture and 0.6 s a crop with all loading, against 8.4 s a picture at first. The card is about
  76% busy; memory (3.3 GB free of 16 at the least) leaves no room for a third. The second worker gives its match back when less than 1.5 GB is free. Send the parts ahead packed: unpacked they filled the disk.
- **Finished 26 December, 20:00:** 12,303 crops of 11 matches (946 to 1,203 each), 2,939 different numbers, 478 crops with no number showing, 1 to 5 digits 15, 15, 20, 40 and 10%. No card error over eleven parts.
- **Second set** (asked for by the reader's trainer, 26 December, night): the reader knew set 1 by heart (93% on it, 78% on new pictures), so this one varies more. New in `bumper_set.py`, all as vinyl in the scene:
  slab letters that touch, thin square figures, slanted, stencil, tight and wide spacing, shadows, double outlines, dull and grey vinyl, worn cloth, and "racing" lettering (wide, slanted, touching, one joined white backing:
  the way 10980 is set, which the reader took for 2590). Every cover has a new number (`--uses 1`), `--avoid` keeps out the reader's test numbers, `--fresh` keeps away from the moments of the earlier set, fast and crowded
  moments come up more often. The first try was too hard: half the numbers could not be read by eye. `cut` now measures the digits and the smear on the best side, leaves most unreadable ones out and marks the rest
  `clear: false` (`digit_px`, `smear_px` in the labels). Set 1 was made with the version of commit 756596b.
  Parts 0 and 1 (1,858 pictures) were drawn on the home PC; parts 3 to 14 (11,650 pictures) on a rented RTX 4090 in two hours, about
  $1, four pieces at a time (16 pictures a piece, about 3 minutes; `vast/bumper_draw.sh` there, `vast/bumper_feed.sh` on the Mac). There is no part 2. In all 13,508 pictures, 5,732 numbers, 11,419 marked clear; none of the
  reader's test numbers. Claude compared samples of every part with the labels by eye: right wherever readable.
- **Reserved matches.** 3,061 of the 25,811 pictures of both sets take the robots' places and turns from three of the twelve matches reserved for the final test (`2026oncmp1_sf1m1` 962,
  `2026onham_qm59` 1,096, `2026onwel_sf11m1` 1,003; `match_poses` in the labels). Numbers, lettering and machines are random there too, and nothing of the real pictures is in them, so the reader's
  trainer keeps them. Since 27 December `bumper_set.py job` refuses a reserved match.
  Baku counts card slots over all sessions on a machine: with fewer slots than sessions the second pass of a job fails ("GPU residency slots are held"), so give every session its slot.
- Lighter settings (8 samples, 80% size) saved a third as well but looked a little different side by side, so they are not used.
- Checked without the graphics card on Daly's camera: robots and covers drawn flat by the processor, then cut and labelled; 48 crops looked at, numbers and sides agree with the labels.

### 22 more matches prepared, test stills drawn (27 December)

Asked for by the owner: 22 matches rebuilt from their tracking data in the current look, 14 from Ontario (8 district events and
provincials with two of its divisions) and 8 from Houston (Einstein's final tiebreaker and one from each division but Daly).
Modelled and built by GPT-6.3 Astra, reviewed by Claude on sheets that show every robot beside the broadcast. Jobs, cameras and
truth are ready. Three test stills of each are drawn (see "Test stills" below); no full video yet.

- **Robots:** 110 teams, 77 of them new. Data per match in `profiles_2026/`, shapes in `batch_hardware.py`, `district_hardware.py`,
  `lakes_hardware.py`, `pit_hardware.py`, `division_hardware.py`, `division_detail.py`, `championship_hardware.py`.
- **Checks:** 108,880 frames; no robot stands in another or in the field; the right alliance wins in all 22 against the official
  result. Scores are not copied: they come out of the simulated fuel. Furthest off: Einstein's final tiebreaker, red 381 against
  712, because 4414 finds too little fuel; Niagara Q52, red 335 against 508; North Bay Q36, red 70 against 120.
- **Cameras that move:** `timed_field.py` (field view, `camera.source_ranges`) and `timed_end.py` (alliance views,
  `views[].aim_ranges`) follow a camera that is turned during the match. Needed for Curie, Archimedes, Johnson, Milstein, Hopper
  and Galileo. The camera is drawn once, wide, and turned when the picture is finished, so the renderer is unchanged.
- **One field picture without alliance views** (Humber): `finish.py` and `broadcast.py` handle layout `wide`.
- **Fuel that sits in other fuel or in a robot:** `build_job.py --settle-contacts` and `--settle-corners` (`sample_contacts.py`,
  `packed_corner.py`) push it apart on the floor before the truth is written. Provincials final 2: overlaps 60,687 to 5,842. Off by
  default.
- **Windsor Essex Q11** ends 12 seconds early (source frame 5208), where the broadcast's data end.
- **Old matches stay the same:** built with the code before and after the change, provincials final 2 (movement, look, packed job)
  and 2024's provincials final 1 come out byte for byte the same with the default options, but for one stopwatch value in
  `look.json`.

**Test stills (27 December, evening).** 66 stills on one rented RTX 4090, every one with OptiX, then 18 of them drawn again
after the fixes below: 35 minutes of rent, $0.28 in all. Compared with the broadcast frame by frame by Claude. The truth check
passes on all 22. What the stills showed, and what was changed:

- **A rail across the alliance views** (both of Newton's, Einstein's blue one). The cameras had been fitted just outside the
  guardrail, at the height of its top. They are now held on top of the rail, where the real ones are clamped, and fitted again to
  the tags: Newton 1.3 and 1.6 pixels, Einstein's blue view 4.3 (its near tag does not agree with the rest).
- **Score bars that jumped** (Curie most, 176 times): digits of the real bar misread for a moment went into the match's other
  points. `bar_clean.py` leaves out what does not last, and `build_job.py` now does this by default (`--raw-bar` for the old way).
- **Staff who looked bare-shouldered:** one figure wore a pale vest top that no dye reached. `people_sleeves.py` gives it a T-shirt;
  `people_kit_build.py` does it for new kits.
- **Houston's stands were too colourful:** `crowd_mute.py <job>` after the build, for the dark halls.
- **Event title and match label** come from the broadcast itself, as the logos and team marks do:
  `broadcast_marks.py --words VIDEO JOB --out MARKS`. They stay on the machine that finishes the video, never in the repo.
- **Truth check:** `truth_check.py` follows a field camera that turns, and allows a flat ID colour to be one level off.
- **Still different from the broadcast:** Einstein's alliance views are yellower and its red score too low (see above); no FTA
  staff or field antenna in front at Houston.

**The whole matches (28 December).** All 22 drawn on four rented RTX 4090 machines, about $16.50 with traffic and waiting, and all public
(`VIDEOS.md`, `DATA.md`). Every one passed the truth check, the scan of every frame for black flashes and repeats, the reading of its
score bar, and a look beside the real broadcast at four moments, all by Claude. What was learned:

- **Flags.** The halls' flags were rough shapes. `flags.py` now draws the Canadian, Ontario and United States flags to their real
  proportions. Georgian qualification 60 and North Bay qualification 36 had only their end cameras drawn again, with robots and fuel checked
  to be the same; the first versions stay on the bucket.
- **Flagged frames that were right.** The scan marks sudden changes of brightness. In Galileo, Newton and Archimedes it was a robot passing close
  to an end camera; in Hopper somebody turns the end camera by hand with about 1:38 left, and in Milstein one gets a small bump. The real recordings show the same at the same frames.
- **The real recordings' clocks** drift by up to two seconds against the frames (Windsor Essex most). Ours follows the score bar.
- **Pictures stay packed.** `vast/keep_packed.py` stores the lossless records (5 to 10 GB a match) and compares them; `vast/feed_packed.py` and
  `finish.py --stream` finish a match from them with about 2 GB of disk. One frame of Georgian qualification 30 finished on two
  computers, the old way and this way, differed clearly in 756 of its 2 million pixels.
- **Frame rate.** Milstein was recorded at 29.97 pictures a second and Einstein's final 3 at 29.91. `finish.py` rounded that to 30; it now
  keeps the recording's own rate. The other 20 are at exactly 30.
