# Draw a simulated match yourself

One of our simulated matches is packed ready to draw: Waterloo, qualification 9. With a graphics card you can draw a few seconds of it, from the same
cameras or your own, and get the exact answers for every picture: where each robot and each piece of fuel is, and a mask of every robot.

You need a computer with Linux, an NVIDIA RTX card (the scene uses about 4 GB of its memory), 16 GB of memory and about 5 GB of free disk.
We tried every step below on a rented Ubuntu machine with an RTX 5080, on 28 December 2026. Baku also draws on AMD cards, but this guide has not been tried on one.
Commands are typed in a terminal, in the folder where you keep your work.

## 1. Get the pieces

```bash
git clone --depth 1 https://github.com/jonathannorris/frc-vision-scout
curl -LO https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onwat_qm9_ready_to_draw_dec28.zip
unzip -q sim_2026onwat_qm9_ready_to_draw_dec28.zip
```

- **[uv](https://docs.astral.sh/uv/)**, which runs the Python parts, and **ffmpeg**, which writes the videos.
- **[Baku 0.7.5](https://github.com/anomalyco/baku/releases/tag/v0.7.5)**, a Blender that is run by scripts (free, GPL):

```bash
curl -LO https://github.com/anomalyco/baku/releases/download/v0.7.5/baku-0.7.5-linux-x64.tar.zst
tar --zstd -xf baku-0.7.5-linux-x64.tar.zst
export BA=$PWD/baku-0.7.5-linux-x64/bin/ba
```

On a bare Ubuntu machine Blender also wants these: `apt-get install -y libgl1 libice6 libsm6 libx11-6 libxext6 libxt6 libopengl0 libxrender1 libxi6 libxkbcommon0 libvulkan1 libegl1 zstd`

- **The field.** FIRST's model of the 2026 field is not ours to pass on. Download "FE-2026-rev-rebuilt-playing-field.step" from
  [FIRST's playing field page](https://www.firstinspires.org/resources/library/frc/playing-field) and convert it, which takes under a minute:

```bash
uv run --no-project --python 3.13 --with cadquery-ocp==8.0.1.2.0 python -I frc-vision-scout/experiments/synthetic/step_to_glb.py FE-2026-rev-rebuilt-playing-field.step field.glb
```

It should end with "kept 1,818 (2,149,388 triangles)". Keep the field model to yourself: FIRST shows no licence for it.

## 2. Draw

```bash
uv run --no-project --python 3.13 --with numpy --with pillow bash frc-vision-scout/experiments/synthetic/draw_match.sh sim_2026onwat_qm9 field.glb clip 300:450
```

`300:450` is five seconds, from picture 300 to 449; the match has 4,933 pictures, 30 a second. `clip` is a name you choose. The first run also builds the scene.
On the RTX 5080 the scene took a little over a minute and the five seconds of match took 8 minutes, about 3 seconds for each moment from all three cameras.

The pictures are in `sim_2026onwat_qm9/render_clip/`: `beauty_` is the field camera, `view_red_` and `view_blue_` the two end cameras, `id_…` the masks.

## 3. Finish

This bends the pictures through the real camera's lens, puts the broadcast screen together, makes the video and writes the answers:

```bash
uv run --no-project --python 3.13 --with numpy --with opencv-python-headless --with pillow python frc-vision-scout/experiments/synthetic/finish.py \
    --job sim_2026onwat_qm9 --render render_clip --strict --integer-raster --video --ontario-video --compact-bars
```

`sim_2026onwat_qm9/render_clip/final/` then holds `broadcast.mp4` (the whole screen), `frames.mp4` (the field camera alone) and `truth.json` (robots and fuel,
picture by picture). It takes under a minute. What the fields mean is in the README of any [training package](DATA.md).

## Change it

`job.json` is the whole scene as plain data: every box, light, robot and camera, and where the moving things are in each picture. `baku_render.js` only draws what is
in it, and its first lines list the settings. To move the field camera, change `camera`; to try a surface, change `materials`. Delete `scene.blend` after any change.

Making a job for *another* match takes a match that our pipeline has already followed, a camera fit for that event and models of its robots. That is
`build_job.py`, `apply_look.py` and `render_prep.py`, in the order the [render-sim-match skill](../../.claude/skills/render-sim-match/SKILL.md) gives. It still
expects our own folders in places, and we have not tried it from a fresh copy.

## What differs from our video

The [finished video](https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev/sim_2026onwat_qm9_dec28_broadcast_1080p.mp4) shows FIRST's artwork on the field. The download has plain signs that say
"SIMULATED". The score bar carries plain words where the broadcast has logos.
