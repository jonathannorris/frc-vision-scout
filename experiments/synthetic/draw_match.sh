#!/usr/bin/env bash
# Draw a few seconds (or all) of a simulated match on one computer. RENDER_YOURSELF.md explains every step.
#   ./draw_match.sh JOB_FOLDER FIELD.glb TAG FIRST:END
# FIRST and END count pictures from 0, 30 a second; END is not drawn. The pictures go to JOB_FOLDER/render_TAG.
# BA names Baku's program if it is not on the PATH. The first run builds the scene; later ones open it again.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd); ba=${BA:-ba}
[ $# = 4 ] || { sed -n '2,6p' "$0"; exit 2; }
job=$(cd "$1" && pwd); field=$(cd "$(dirname "$2")" && pwd)/$(basename "$2"); tag=$3; first=${4%:*}; end=${4#*:}
[[ $tag =~ ^[a-z0-9_]+$ && $first =~ ^[0-9]+$ && $end =~ ^[0-9]+$ ]] || { echo "TAG: small letters, digits and _. Last argument like 300:450"; exit 2; }
[ -s "$job/job.json" ] || { echo "no job.json in $job"; exit 2; }
[ -s "$field" ] || { echo "no field mesh at $field"; exit 2; }
[ ! -e "$job/render_$tag" ] || { echo "$job/render_$tag exists: pick another tag"; exit 2; }
command -v "$ba" >/dev/null || { echo "Baku not found: set BA=/path/to/ba"; exit 2; }
export BAKU_GPU=1
common='"job_dir":"'$job'","cad_path":"'$field'","engine":"CYCLES","device":"GPU","samples":8,"exposure":-5,"cycles":{"denoising_use_gpu":true},"percentage":67,"view_percentage":100,"cad_twin":true,"cad_split":true,"id_engine":"BLENDER_WORKBENCH","group_id":true,"field_aa":{"samples":16},"view_samples":16,"vis_tick":true'
draw(){ # name, further settings
  local s=draw$1 e=0
  "$ba" --session $s daemon restart >/dev/null 2>&1 || true
  "$ba" --session $s config.set --script_max_source_bytes 536870912 >/dev/null
  "$ba" --session $s script --timeout_ms 86400000 --max_objects 400000000 --max_strings 400000000 --max_heap_mb 12288 \
    --root "$job" --params "{$common,\"tag\":\"$1\",$2}" - < "$here/baku_render.js" > "$job/log_$1.json" 2>&1 || e=$?
  "$ba" --session $s session.shutdown >/dev/null 2>&1 || true
  [ $e = 0 ] || { echo "Baku stopped with an error; the end of $job/log_$1.json:"; tail -c 1500 "$job/log_$1.json"; exit 1; }
}
t=$SECONDS
if [ ! -s "$job/scene.blend" ]; then
  echo "building the scene"
  draw scene_$tag '"frames":[300],"order":"pass","bulk_keys":true,"save":true,"cache_visibility":true,"fuel_instances":true,"sample_floor_curves":true'
  echo "scene built in $((SECONDS-t)) s"
fi
native=; if command -v nvidia-smi >/dev/null; then native=',"native_optix":true'; fi
t=$SECONDS
draw "$tag" '"frame_range":['$first','$end'],"order":"sequence","save":false,"open":"'$job'/scene.blend","seq_via":"baku","view_ids":true,"view_id_engine":"BLENDER_WORKBENCH"'$native
python3 "$here/vast/lens_masks.py" "$job/render_$tag"
python3 - "$job/render_$tag" <<'PY'
# Baku numbers a camera's pictures by Blender's frame, in a folder a camera; finish.py wants them side by side, by picture
import json, pathlib, sys
out = pathlib.Path(sys.argv[1])
for f in json.loads((out / "timing.json").read_text())["frames"]:
    for kind in ("beauty", "id", "view_red", "view_blue", "id_view_red", "id_view_blue"):
        (out / kind / f"frame_{f['blender_frame']:04d}.png").rename(out / f"{kind}_{f['index']:05d}.png")
for kind in ("beauty", "id", "view_red", "view_blue", "id_view_red", "id_view_blue"):
    (out / kind).rmdir()
PY
echo "$((end-first)) pictures of each camera in $((SECONDS-t)) s, drawn on: $(python3 -c 'import json,sys; print(json.load(open(sys.argv[1])).get("device"))' "$job/render_$tag/timing.json")"
