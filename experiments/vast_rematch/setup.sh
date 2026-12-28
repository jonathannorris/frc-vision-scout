#!/bin/bash
# setup.sh: on the rented machine, once. Usage: bash /root/fvs/kit/setup.sh   (kit.tar unpacked in /root/fvs)
# Python 3.13 venv with the PC's package versions, a CUDA build of the PC's torch version, the two public Hugging Face models
# (pinned revisions, compared with the PC's sha256), then a check. Safe to run again. NO_CARD=1: for score bars and camera fits only, the card is not asked for.
set -eo pipefail
R=/root/fvs; K=$R/kit; cd $R; touch /root/.no_auto_tmux; t0=$(date +%s)
nvidia-smi --query-gpu=name,driver_version,memory.total,power.limit,power.default_limit --format=csv,noheader   # a limit far below the default: a slow host
export UV_CACHE_DIR=$R/uvcache UV_PYTHON_INSTALL_DIR=$R/python UV_LINK_MODE=hardlink
need=(); for c in pgrep:procps rsync:rsync curl:curl ffmpeg:ffmpeg; do
  command -v ${c%%:*} > /dev/null || need+=(${c##*:}); done
[ ${#need[@]} -gt 0 ] && { apt-get update -qq; DEBIAN_FRONTEND=noninteractive apt-get install -y -qq "${need[@]}" > /dev/null; }
command -v uv > /dev/null || { curl -LsSf https://astral.sh/uv/install.sh | sh > /dev/null 2>&1; export PATH=$HOME/.local/bin:$PATH; }
[ -x venv/bin/python ] || uv venv -q -p 3.13 venv
# torch: the PC runs 2.15.0; cu134 needs a CUDA 13.4 driver, cu132 a 13.2 one
cuda=$(nvidia-smi | grep -oE 'CUDA (UMD )?Version: *[0-9.]+' | grep -oE '[0-9.]+$'); idx=cu132; [ "$(printf '%s\n13.4\n' "$cuda" | sort -V | head -1)" = 13.4 ] && idx=cu134
echo "driver CUDA $cuda -> $idx"
uv pip install -q -p venv/bin/python torch==2.15.0 torchvision==0.29.2 --index-url https://download.pytorch.org/whl/$idx &
A=$!; wait $A
uv pip install -q -p venv/bin/python -r $K/requirements.txt
uv pip install -q -p venv/bin/python --no-deps ultralytics==8.4.224 ultralytics-thop==2.2.5 ultralytics-platform==0.1.132   # its opencv-python needs X libraries
# the image's ffmpeg 4.4 does not know -fps_mode: the score bar would be read from whole frames, twice as slow or worse (bar_video.py)
ln -sf $(ls $R/venv/lib/python3.13/site-packages/imageio_ffmpeg/binaries/ffmpeg-linux*) venv/bin/ffmpeg; venv/bin/ffmpeg -version | head -1
echo "packages after $(( $(date +%s)-t0 )) s"
HF_HOME=$R/hf venv/bin/python - <<'P'
import hashlib
from pathlib import Path
from huggingface_hub import snapshot_download
WANT = {("microsoft/trocr-large-str", "1105e441eaa192e99f3991d2958134348c623f4f", "pytorch_model.bin"): "1ed7e3cff471bcc919812450bc3cee3e7143d2849cdf97fe44fe3995769ba949",
        ("facebook/dinov2-base", "f9e44c814b77203eaa57a6bdbbd535f21ede1415", "model.safetensors"): "d73036b56966966d07975d696bde331762f37297e2f095de8cea0040c3aa0841"}
for (repo, rev, f), sha in WANT.items():
    # revision by name, so that refs/main exists for the offline runs; then compared with the pinned one
    d = Path(snapshot_download(repo, revision="main", allow_patterns=["*.json", "*.txt", f]))
    assert d.name == rev, f"{repo}: main is {d.name}, the PC has {rev}"
    h = hashlib.sha256()
    with open(d / f, "rb") as fh:
        while b := fh.read(1 << 24):
            h.update(b)
    assert h.hexdigest() == sha, f"{repo} {f}: not the PC's file"
    print(repo, "same as on the PC")
P
( cd $K && sha256sum -c --quiet MANIFEST.sha256 ) || { echo "the kit is not whole: send it again"; exit 1; }      # behind && a failure would not end the script
echo "kit files complete"
CUDA_VISIBLE_DEVICES=$([ -n "${NO_CARD:-}" ] || echo 0) NO_CARD=${NO_CARD:-} PYTHONPATH=$K/code/src HF_HOME=$R/hf HF_HUB_OFFLINE=1 venv/bin/python - <<'P'
import os
import torch, torchvision, cv2, numpy, scipy, pandas, transformers, ultralytics
card = not os.environ.get("NO_CARD")      # an old card cannot even name its cuDNN
print("torch", torch.__version__, torchvision.__version__, "cudnn", torch.backends.cudnn.version() if card else "-", "cv2", cv2.__version__, "numpy", numpy.__version__)
if card:
    assert torch.cuda.is_available(), "no GPU in torch"
    x = torch.randn(8, 3, 640, 640, device="cuda"); torch.nn.Conv2d(3, 16, 3).cuda()(x).sum().item()
import frc_vision_scout.batch, frc_vision_scout.views, frc_vision_scout.season_queue
print("pipeline imports;", f"GPU {torch.cuda.get_device_name(0)}" if card else "no card asked for")
P
echo "setup done in $(( $(date +%s)-t0 )) s; CPUs $(nproc), memory $(free -g | awk '/Mem/{print $2}') GB, disk free $(df -BG --output=avail $R | tail -1)"
